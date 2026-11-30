from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List, Set, Tuple

from .models import RefCheckIssue, RefCheckResult, ReferenceItem, StyleDetectionResult
from .styles import STYLE_CATALOG, _score_single_ref_for_style


SUPER_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _expand_number_group(group_str: str) -> List[int]:
    """Expand '1-3, 5' -> [1, 2, 3, 5]."""
    nums: List[int] = []
    for part in re.split(r"\s*,\s*", group_str.strip()):
        if not part:
            continue
        rng = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", part)
        if rng:
            a, b = int(rng.group(1)), int(rng.group(2))
            if 0 < a <= b and (b - a) <= 50:
                nums.extend(range(a, b + 1))
        elif part.isdigit():
            nums.append(int(part))
    return nums


def extract_in_text_citations(body_text: str) -> List[Dict[str, Any]]:
    """Extract both numeric and author-date in-text citations from manuscript body."""
    if not body_text:
        return []

    citations: List[Dict[str, Any]] = []

    # 1. Bracketed numeric: [1], [1, 2], [1-3]
    for m in re.finditer(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]", body_text):
        nums = _expand_number_group(m.group(1))
        if nums:
            citations.append({
                "raw": m.group(0),
                "kind": "numeric_bracket",
                "numbers": nums,
                "position": m.start(),
            })

    # 2. Parenthetical numeric: (1), (1-3), (1, 2)
    # Skip chemical/IUPAC positional tuples like "fosfatidilinositol (3, 4, 5) trifosfatı"
    for m in re.finditer(r"(?<!\w)\((\d+(?:\s*[-–,]\s*\d+)*)\)", body_text):
        nums = _expand_number_group(m.group(1))
        after = body_text[m.end() : m.end() + 24].lower()
        before = body_text[max(0, m.start() - 28) : m.start()].lower()
        if re.search(r"(?:fosfat|inositol|trifosfat|bisfosfat|kinaz|asit|alkol|etil|metil|hidroksi)", before + " " + after):
            continue
        # Avoid false positives for years like (2023)
        if nums and all(n < 500 for n in nums):
            citations.append({
                "raw": m.group(0),
                "kind": "numeric_paren",
                "numbers": nums,
                "position": m.start(),
            })

    # 3. Superscript numeric: ¹²
    for m in re.finditer(r"([¹²³⁴⁵⁶⁷⁸⁹⁰]+)", body_text):
        val = int(m.group(1).translate(SUPER_MAP))
        if 0 < val < 500:
            citations.append({
                "raw": m.group(0),
                "kind": "numeric_super",
                "numbers": [val],
                "position": m.start(),
            })

    # 4. Parenthetical Author-Year:
    #    (Smith, 2020), (Smith & Jones, 2021; Lee et al., 2019), (Öztürk vd., 2000),
    #    (K. Bukowski vd., 2020), (R. M. Bukowski, 2012), (Tomás vd., 2012)
    _NAME = r"[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿA-ZÇĞİÖŞÜ'’\-]+"
    _INIT_OPT = r"(?:(?:[A-ZÇĞİÖŞÜ]\.\s*){1,3})?"
    for m in re.finditer(
        rf"\(({_INIT_OPT}{_NAME}(?:\s+(?:&|and|ve)\s+{_INIT_OPT}{_NAME}|\s+(?:et\s+al|vd)\.?)?(?:,?\s*(?:19|20)\d{{2}}[a-z]?)(?:,\s*s\.\s*\d+(?:[-–]\d+)?)?(?:\s*;\s*[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][^)]+)*)\)",
        body_text,
    ):
        inner = m.group(1)
        for sub in inner.split(";"):
            sub = sub.strip()
            ym = re.search(r"((?:19|20)\d{2})[a-z]?", sub)
            # Strip optional leading author initials like "K. " or "R. M. "
            sub_no_init = re.sub(r"^(?:[A-ZÇĞİÖŞÜ]\.\s*)+", "", sub)
            am = re.match(rf"^({_NAME})", sub_no_init)
            if ym and am:
                citations.append({
                    "raw": f"({sub})",
                    "kind": "author_year",
                    "author": am.group(1),
                    "year": ym.group(1),
                    "position": m.start(),
                })

    # 5. Narrative Author (Year): Smith (2020), Smith et al. (2021), Öztürk ve Demir (2008), Öztürk vd. (2000)
    for m in re.finditer(
        rf"\b{_INIT_OPT}({_NAME})(?:\s+(?:&|and|ve)\s+{_INIT_OPT}{_NAME}|\s+(?:et\s+al|vd)\.?)?\s*\(((?:19|20)\d{{2}})[a-z]?(?:,\s*(?:19|20)\d{{2}}[a-z]?)*\)",
        body_text,
    ):
        citations.append({
            "raw": m.group(0),
            "kind": "author_year_narrative",
            "author": m.group(1),
            "year": m.group(2),
            "position": m.start(),
        })

    citations.sort(key=lambda c: c["position"])
    return citations


_TR_ALPHABET = "abcçdefgğhıijklmnoöpqrsştuüvwxyz"
_TR_RANK = {ch: i for i, ch in enumerate(_TR_ALPHABET)}


def _turkish_sort_key(text: str) -> List[int]:
    """Turkish locale-aware alphabetical sort key (e.g., Ö comes before S)."""
    s = text.replace("I", "ı").replace("İ", "i").lower()
    return [_TR_RANK.get(ch, 100 + ord(ch)) for ch in s]


def _ref_first_surname(ref: ReferenceItem) -> str:
    if ref.authors:
        first = ref.authors[0]
        if "," in first:
            return first.split(",")[0].strip().lower()
        tokens = first.split()
        if len(tokens) >= 2 and re.match(r"^[A-Z]{1,3}$", tokens[-1]):
            return tokens[0].lower()
        return tokens[-1].lower()
    m = re.match(r"^(?:\[\d+\]\s*|\d+\.\s*)?([A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+)", ref.raw_text.strip())
    return m.group(1).lower() if m else ""


def run_refcheck(
    body_text: str,
    refs: List[ReferenceItem],
    style_detection: StyleDetectionResult,
) -> RefCheckResult:
    """Run RefCheck audit: in-text vs bibliography cross-check, duplicates, ordering, style compliance."""
    in_text = extract_in_text_citations(body_text)
    style_id = style_detection.selected_style_id
    style_meta = STYLE_CATALOG.get(style_id, STYLE_CATALOG["apa7"])
    is_numeric_style = style_meta["category"] == "numeric"

    issues: List[RefCheckIssue] = []
    cited_ref_indices: Set[int] = set()
    missing_in_refs: List[str] = []

    # 1. Cross-check in-text citations against reference list
    for cit in in_text:
        if cit["kind"].startswith("numeric"):
            for num in cit["numbers"]:
                if 1 <= num <= len(refs):
                    cited_ref_indices.add(num)
                else:
                    missing_in_refs.append(cit["raw"])
                    issues.append(
                        RefCheckIssue(
                            severity="error",
                            category="missing_ref",
                            message=f"Metin içi '{cit['raw']}' atfı #{num} numaralı kaynağa işaret ediyor ancak kaynakçada {len(refs)} kayıt var.",
                            snippet=cit["raw"],
                            suggestion="Kaynakçaya eksik kaydı ekleyin veya atıf numarasını düzeltin.",
                        )
                    )
            if not is_numeric_style:
                issues.append(
                    RefCheckIssue(
                        severity="warning",
                        category="style_violation",
                        message=f"Metin içi '{cit['raw']}' sayısal formatta ancak seçili/algılanan stil ({style_meta['name']}) yazar-yıl formatı kullanır.",
                        snippet=cit["raw"],
                        suggestion=f"{style_meta['name']} için metin içi atıf örneği: {style_meta['example_in_text']}",
                    )
                )
        else:
            c_author = cit["author"].lower()
            c_year = cit["year"]
            # Match surname (supporting initial-disambiguated citations like "(K. Bukowski vd., 2020)" or "(F. Wang vd., 2021)")
            raw_init_m = re.match(r"^\(\s*([A-ZÇĞİÖŞÜ])\.", cit["raw"])
            req_init = raw_init_m.group(1).lower() if raw_init_m else ""
            exact_candidates: List[int] = []
            fallback_candidates: List[int] = []
            author_word_re = re.compile(rf"\b{re.escape(c_author)}\b", re.IGNORECASE)
            for idx, r in enumerate(refs, 1):
                if not (r.year == c_year or c_year in r.raw_text):
                    continue
                r_surname = _ref_first_surname(r)
                if r_surname and c_author == r_surname:
                    exact_candidates.append(idx)
                elif r_surname and author_word_re.search(r.raw_text):
                    fallback_candidates.append(idx)
            candidates = exact_candidates if exact_candidates else fallback_candidates
            matched_idx = None
            if len(candidates) == 1:
                matched_idx = candidates[0]
            elif len(candidates) > 1 and req_init:
                for idx in candidates:
                    first_a = refs[idx - 1].authors[0] if refs[idx - 1].authors else refs[idx - 1].raw_text
                    if f", {req_init}" in first_a.lower() or f" {req_init}." in first_a.lower():
                        matched_idx = idx
                        break
                if matched_idx is None:
                    matched_idx = candidates[0]
            elif candidates:
                matched_idx = candidates[0]
            if matched_idx is not None:
                cited_ref_indices.add(matched_idx)
            else:
                missing_in_refs.append(cit["raw"])
                issues.append(
                    RefCheckIssue(
                        severity="error",
                        category="missing_ref",
                        message=f"Metin içi '{cit['raw']}' atfının kaynakçada karşılığı bulunamadı.",
                        snippet=cit["raw"],
                        suggestion="Bu çalışmayı kaynakçaya ekleyin veya yazar soyadı / yıl yazımını kontrol edin.",
                    )
                )
            if is_numeric_style:
                issues.append(
                    RefCheckIssue(
                        severity="warning",
                        category="style_violation",
                        message=f"Metin içi '{cit['raw']}' yazar-yıl formatında ancak seçili/algılanan stil ({style_meta['name']}) sayısal atıf kullanır.",
                        snippet=cit["raw"],
                        suggestion=f"{style_meta['name']} için metin içi atıf örneği: {style_meta['example_in_text']}",
                    )
                )

    # 2. Uncited references (only if body text was provided)
    uncited: List[int] = []
    if body_text and len(body_text.strip()) >= 20 and refs:
        for idx in range(1, len(refs) + 1):
            if idx not in cited_ref_indices:
                uncited.append(idx)
                issues.append(
                    RefCheckIssue(
                        severity="warning",
                        category="uncited_ref",
                        reference_index=idx,
                        message=f"Kaynakça #{idx} metin içinde hiç atıf almamış.",
                        snippet=refs[idx - 1].raw_text[:100],
                        suggestion="Metinde ilgili yere atıf ekleyin veya kullanılmayan kaynağı listeden çıkarın.",
                    )
                )

    # 3. Duplicate reference detection
    duplicate_pairs: List[List[int]] = []
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            same_doi = bool(refs[i].doi and refs[j].doi and refs[i].doi.lower() == refs[j].doi.lower())
            sim = difflib.SequenceMatcher(None, refs[i].raw_text.lower(), refs[j].raw_text.lower()).ratio()
            if same_doi or sim >= 0.86:
                duplicate_pairs.append([i + 1, j + 1])
                issues.append(
                    RefCheckIssue(
                        severity="error",
                        category="duplicate",
                        reference_index=j + 1,
                        message=f"Mükerrer kaynak tespit edildi: #{i + 1} ve #{j + 1} aynı yayına işaret ediyor.",
                        suggestion="Tekrarlanan kaydı kaldırın ve metin içi atıfları birleştirin.",
                    )
                )

    # 4. Alphabetical ordering check for Author-Date styles (Turkish locale-aware)
    if not is_numeric_style and len(refs) >= 2:
        surnames = [_ref_first_surname(r) for r in refs]
        for i in range(len(surnames) - 1):
            if surnames[i] and surnames[i + 1] and _turkish_sort_key(surnames[i]) > _turkish_sort_key(surnames[i + 1]):
                issues.append(
                    RefCheckIssue(
                        severity="warning",
                        category="ordering",
                        reference_index=i + 2,
                        message=f"{style_meta['name']} alfabetik sıralama gerektirir: #{i + 1} ('{surnames[i].title()}') ile #{i + 2} ('{surnames[i + 1].title()}') sırası bozuk.",
                        suggestion="Kaynakçayı ilk yazar soyadına göre A-Z sıralayın.",
                    )
                )
                break

    # 5. Per-reference style compliance & completeness check
    for idx, ref in enumerate(refs, 1):
        sc, _, mismatched = _score_single_ref_for_style(ref.raw_text, style_id)
        if sc < 65.0:
            issues.append(
                RefCheckIssue(
                    severity="warning",
                    category="style_violation",
                    reference_index=idx,
                    message=f"Kaynak #{idx}, {style_meta['name']} kurallarına düşük uyum gösteriyor (%{sc}). Sorunlar: {'; '.join(mismatched[:2])}",
                    snippet=ref.raw_text[:100],
                    suggestion="EndNote dönüştürücü ile bu kaynağı tek tıkla hedef stile çevirebilirsiniz.",
                )
            )
        if not ref.year:
            issues.append(
                RefCheckIssue(
                    severity="warning",
                    category="completeness",
                    reference_index=idx,
                    message=f"Kaynak #{idx} içinde yayın yılı tespit edilemedi.",
                )
            )
        if not ref.doi:
            issues.append(
                RefCheckIssue(
                    severity="info",
                    category="completeness",
                    reference_index=idx,
                    message=f"Kaynak #{idx} içinde DOI bilgisi eksik (Crossref sekmesinden otomatik tamamlanabilir).",
                )
            )

    # Calculate compliance score
    penalty = 0.0
    for iss in issues:
        if iss.severity == "error":
            penalty += 12.0
        elif iss.severity == "warning":
            penalty += 5.0
        else:
            penalty += 1.0
    compliance = max(0.0, round(100.0 - penalty, 1))

    return RefCheckResult(
        in_text_citations=in_text,
        total_in_text=len(in_text),
        total_references=len(refs),
        matched_count=len(cited_ref_indices),
        missing_in_references=list(dict.fromkeys(missing_in_refs)),
        uncited_references=uncited,
        duplicate_pairs=duplicate_pairs,
        issues=issues,
        compliance_score=compliance,
    )
