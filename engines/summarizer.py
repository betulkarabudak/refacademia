from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .evidence import VALID_DOI_RE, fetch_source_text_online
from .models import ReferenceItem
from .parser import export_bibtex, export_ris, parse_single_reference
from .styles import STYLE_CATALOG, format_in_text_citation, format_reference

# Section heading regexes (Turkish + English)
SECTION_HEADERS: List[Tuple[str, re.Pattern]] = [
    ("ozet", re.compile(r"^\s*(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:özet|abstract|summary)\s*:?\s*$", re.IGNORECASE)),
    ("giris", re.compile(r"^\s*(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:giriş|introduction|background|amaç|background and objectives?)\s*:?\s*$", re.IGNORECASE)),
    ("yontem", re.compile(r"^\s*(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:yöntem|yöntemler|gereç ve yöntem(?:ler)?|materyal ve metot|metot|methods?|methodology|materials and methods|experimental|study design|data and methods)\s*:?\s*$", re.IGNORECASE)),
    ("bulgular", re.compile(r"^\s*(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:bulgular|results?|findings|results and analysis|experimental results)\s*:?\s*$", re.IGNORECASE)),
    ("tartisma", re.compile(r"^\s*(?:#{1,3}\s*)?(?:\d+\.?\s*)?(?:tartışma|tartışma ve sonuç|sonuç|sonuçlar|sonuç ve öneriler|discussion|conclusions?|discussion and conclusions?|general discussion)\s*:?\s*$", re.IGNORECASE)),
    ("stop", re.compile(r"^\s*(?:#{1,3}\s*)?(?:references|kaynakça|kaynaklar|bibliography|acknowledgments?|teşekkür|appendix|ekler)\s*:?\s*$", re.IGNORECASE)),
]

# Discourse cue patterns for classifying sentences when headings are missing
CUE_PATTERNS: Dict[str, List[str]] = {
    "giris": [
        r"\b(amaç|amacı|amaçlanmaktadır|hedeflenmektedir|son yıllarda|önemli bir|literatürde|bilinmektedir|incelenmektedir)\b",
        r"\b(aim|aims|objective|purpose|background|recent advances|has become|remains a|leading cause|little is known|in this study we|this paper investigates|we investigate)\b",
    ],
    "yontem": [
        r"\b(yöntem|örneklem|katılımcı|veri seti|analiz edildi|uygulandı|ölçüldü|kullanıldı|modeli geliştirildi|randomize|anket|içerik analizi|retrospektif|prospektif)\b",
        r"\b(method|methods|dataset|sample|participants|patients were|we developed|we used|we trained|we evaluated|measured|collected|randomized|retrospective|prospective|protocol|preprocessing|feature selection|cross-validation)\b",
    ],
    "bulgular": [
        r"\b(bulgular|sonuçlar göstermiştir|tespit edildi|elde edildi|oranı|yüzde|anlamlı fark|anlamlı düzeyde|doğruluk|p\s*[<≤=]|%\s*\d+|\d+\s*%)\b",
        r"\b(results? show|findings? indicate|achieved|demonstrated|outperformed|accuracy|f1-score|auc|sensitivity|specificity|significant(?:ly)?|p\s*[<≤=]|increased by|reduced by|up to \d|\d+%)\b",
    ],
    "tartisma": [
        r"\b(sonuç olarak|tartışma|önerilmektedir|sınırlılık|gelecek çalışmalar|klinik uygulama|katkı sağlamaktadır|işaret etmektedir|göstermektedir ki)\b",
        r"\b(in conclusion|conclude|discussion|limitation|limitations|future work|clinical practice|implications|suggests that|highlights|promising|practical|overall)\b",
    ],
}

SECTION_LABELS = {
    "ozet": "Özet (Abstract)",
    "giris": "Giriş (Introduction)",
    "yontem": "Yöntem (Methods)",
    "bulgular": "Bulgular (Results)",
    "tartisma": "Tartışma & Sonuç (Discussion)",
}


def _split_sentences(text: str) -> List[str]:
    protected = re.sub(r"\b(et al|e\.g|i\.e|Fig|Dr|Prof|vol|no|pp|vs|bkz|vd|No)\.", r"\1<DOT>", text, flags=re.IGNORECASE)
    raw = re.split(r"(?<=[.!?])\s+", protected)
    sents = []
    for s in raw:
        clean = re.sub(r"\s+", " ", s.replace("<DOT>", ".")).strip()
        if len(clean) >= 20:
            sents.append(clean)
    return sents


def _rank_top_sentences(sentences: List[str], section_key: str, limit: int = 3) -> List[str]:
    """Select the most informative concise sentences for a section."""
    if not sentences:
        return []
    if len(sentences) <= limit:
        return [s[:320] + ("..." if len(s) > 320 else "") for s in sentences]

    cues = CUE_PATTERNS.get(section_key, [])
    scored: List[Tuple[float, int, str]] = []
    for idx, sent in enumerate(sentences):
        score = 0.0
        # Position bonus: first & last sentences of a section are usually topic/summary sentences
        if idx == 0:
            score += 2.0
        elif idx == 1:
            score += 1.0
        if idx == len(sentences) - 1:
            score += 1.0

        # Cue word hits
        for pat in cues:
            if re.search(pat, sent, re.IGNORECASE):
                score += 2.2

        # Quantitative / statistical evidence bonus for results & methods
        if section_key in ("bulgular", "yontem") and re.search(r"\b\d+(?:[.,]\d+)?%?\b", sent):
            score += 1.5

        # Prefer concise academic sentences (12-38 words)
        wcnt = len(sent.split())
        if 10 <= wcnt <= 38:
            score += 1.0
        elif wcnt > 55:
            score -= 1.0

        scored.append((score, idx, sent))

    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = sorted(scored[:limit], key=lambda x: x[1])
    return [s[:320] + ("..." if len(s) > 320 else "") for _, _, s in chosen]


def _extract_explicit_sections(text: str) -> Dict[str, str]:
    """Parse explicit IMRaD sections when headings are present."""
    buckets: Dict[str, List[str]] = {k: [] for k in ("ozet", "giris", "yontem", "bulgular", "tartisma")}
    current: str = ""
    found_any_header = False

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        matched_key = None
        for key, pat in SECTION_HEADERS:
            if pat.match(stripped):
                matched_key = key
                break
        # Also handle inline headings like "Abstract: ..." or "Yöntem: ..."
        if not matched_key:
            inline = re.match(
                r"^(?:özet|abstract|giriş|introduction|yöntem|methods?|bulgular|results?|tartışma|discussion|sonuç|conclusions?)\s*:\s*(.+)$",
                stripped,
                re.IGNORECASE,
            )
            if inline:
                head = stripped.split(":", 1)[0].strip().lower()
                rest = inline.group(1).strip()
                if head in ("özet", "abstract"):
                    current = "ozet"
                elif head in ("giriş", "introduction"):
                    current = "giris"
                elif head in ("yöntem", "method", "methods"):
                    current = "yontem"
                elif head in ("bulgular", "result", "results"):
                    current = "bulgular"
                else:
                    current = "tartisma"
                found_any_header = True
                if rest:
                    buckets[current].append(rest)
                continue

        if matched_key == "stop":
            break
        if matched_key:
            current = matched_key
            found_any_header = True
            continue

        if current:
            buckets[current].append(stripped)

    if not found_any_header:
        return {}
    return {k: " ".join(v).strip() for k, v in buckets.items() if v}


def _looks_like_citation_input(s: str) -> bool:
    """Detect whether text pasted into the body box is actually a single bibliographic künye/DOI."""
    stripped = (s or "").strip()
    if not stripped or len(stripped) > 700 or len(stripped.splitlines()) > 4:
        return False
    # If it contains IMRaD headings, it's an article body, not a künye
    for key, pat in SECTION_HEADERS:
        if key != "stop" and any(pat.match(ln.strip()) for ln in stripped.splitlines()):
            return False
    if re.search(r"\b10\.\d{4,9}/\S+", stripped):
        return True
    has_year = bool(re.search(r"\b(?:19|20)\d{2}[a-z]?\b", stripped))
    has_bib_punct = bool(
        re.search(r"\(\d{4}[a-z]?\)\.|[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s*[A-Z]\.|\d+\(\d+\),\s*\d+|\d+;\d+(?:\(\d+\))?:\d+|vol\.\s*\d+|pp?\.\s*\d+", stripped)
    )
    return has_year and has_bib_punct


def _build_all_citation_outputs(ref_item: ReferenceItem) -> Dict[str, Any]:
    citations_all_styles = [
        {
            "style_id": sid,
            "style_name": smeta["name"],
            "in_text": format_in_text_citation(ref_item, 1, sid),
            "bibliography": format_reference(ref_item, sid, 1),
        }
        for sid, smeta in STYLE_CATALOG.items()
    ]
    return {
        "citations_all_styles": citations_all_styles,
        "bibtex": export_bibtex([ref_item]),
        "ris": export_ris([ref_item]),
        "reference_item": ref_item.model_dump(),
    }


def summarize_article_imrad(
    text: str = "",
    doi: str = "",
    citation: str = "",
    max_sentences: int = 3,
) -> Dict[str, Any]:
    """
    Generate ALL outputs of an article from any künye (citation), DOI, pasted text, or uploaded file:
    official metadata, metrics, IMRaD short summaries, statistical highlights, raw abstract,
    all 10 citation styles, and BibTeX/RIS.
    """
    src_text = (text or "").strip()
    kunye_input = (citation or doi or "").strip()

    # Auto-detect if the user pasted a künye/DOI directly into the main text box
    if not kunye_input and _looks_like_citation_input(src_text):
        kunye_input = src_text
        src_text = ""

    meta: Dict[str, Any] = {
        "title": "",
        "authors": [],
        "year": "",
        "journal": "",
        "volume": "",
        "issue": "",
        "pages": "",
        "doi": "",
        "pmid": "",
        "pmcid": "",
        "open_access_url": "",
        "cited_by_count": None,
        "concepts": [],
        "is_retracted": False,
        "publisher": "",
        "source_db": "Kullanıcı Metni" if src_text else "",
    }
    raw_abstract = ""
    parsed: Optional[ReferenceItem] = None

    if kunye_input:
        parsed = parse_single_reference(kunye_input, 1)
        clean_kunye = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", kunye_input, flags=re.IGNORECASE)
        clean_kunye = re.sub(r"^doi:\s*", "", clean_kunye, flags=re.IGNORECASE).strip().rstrip(".")
        doi_candidate = parsed.doi or (clean_kunye if VALID_DOI_RE.match(clean_kunye) else "")
        query_candidate = " ".join(
            filter(None, [parsed.title, parsed.authors[0] if parsed.authors else "", parsed.year or ""])
        ).strip() or kunye_input

        fetched: Dict[str, Any] = {}
        if not src_text:
            fetched = fetch_source_text_online(doi=doi_candidate, query=query_candidate)
            src_text = (fetched.get("abstract") or "").strip()

        meta["title"] = fetched.get("title") or parsed.title or ""
        meta["authors"] = fetched.get("authors") or parsed.authors or []
        meta["year"] = fetched.get("year") or parsed.year or ""
        meta["journal"] = fetched.get("journal") or parsed.journal or ""
        meta["volume"] = fetched.get("volume") or parsed.volume or ""
        meta["issue"] = fetched.get("issue") or parsed.issue or ""
        meta["pages"] = fetched.get("pages") or parsed.pages or ""
        meta["doi"] = fetched.get("doi") or doi_candidate or ""
        meta["pmid"] = fetched.get("pmid") or ""
        meta["pmcid"] = fetched.get("pmcid") or ""
        meta["open_access_url"] = fetched.get("open_access_url") or ""
        meta["cited_by_count"] = fetched.get("cited_by_count")
        meta["concepts"] = fetched.get("concepts") or []
        meta["is_retracted"] = bool(fetched.get("is_retracted", False))
        meta["publisher"] = fetched.get("publisher") or parsed.publisher or ""
        meta["source_db"] = (
            "Kullanıcı Metni"
            if text.strip() and not _looks_like_citation_input(text)
            else (fetched.get("source_db") or ("Ayrıştırılan Künye" if (meta["title"] or meta["authors"]) else "Çevrimiçi Kaynak"))
        )
        raw_abstract = (fetched.get("raw_abstract") or "").strip()
        if not raw_abstract and src_text and "Tam Metin" not in meta["source_db"]:
            raw_abstract = src_text

    ref_item: Optional[ReferenceItem] = None
    if meta["title"] or meta["authors"] or kunye_input:
        ref_item = ReferenceItem(
            raw_text=kunye_input or meta["title"],
            authors=meta["authors"],
            year=meta["year"] or None,
            title=meta["title"],
            journal=meta["journal"],
            volume=meta["volume"],
            issue=meta["issue"],
            pages=meta["pages"],
            doi=meta["doi"],
            publisher=meta["publisher"],
        )

    bib_outputs = _build_all_citation_outputs(ref_item) if (ref_item and (ref_item.title or ref_item.authors)) else {
        "citations_all_styles": [],
        "bibtex": "",
        "ris": "",
        "reference_item": None,
    }

    if not src_text:
        if bib_outputs["reference_item"] is not None:
            empty_sections = {
                k: {
                    "title": SECTION_LABELS[k],
                    "bullets": [],
                    "note": "Açık veritabanlarında tam metin/özet bulunamadı",
                }
                for k in ("ozet", "giris", "yontem", "bulgular", "tartisma")
            }
            return {
                "ok": True,
                "message": "Künye ve 10 stilde kaynakça çıktıları hazırlandı; ancak açık veritabanlarında bu makalenin özeti/tam metni bulunamadı (kapalı erişim olabilir).",
                "source_meta": meta,
                "raw_abstract": raw_abstract,
                "word_count": 0,
                "sections": empty_sections,
                "highlights": [],
                **bib_outputs,
            }

        return {
            "ok": False,
            "message": "Özetlenecek makale metni veya geçerli bir künye/DOI bulunamadı. Künye yapıştırın, metin girin ya da PDF/Word yükleyin.",
            "source_meta": meta,
            "raw_abstract": "",
            "word_count": 0,
            "sections": {},
            "highlights": [],
            **bib_outputs,
        }

    # Remove references section if present
    src_text = re.split(r"\n\s*(?:references|kaynakça|kaynaklar|bibliography)\s*:?\s*\n", src_text, maxsplit=1, flags=re.IGNORECASE)[0]
    word_count = len(re.findall(r"\b[\wçğıöşüÇĞİÖŞÜ'-]+\b", src_text))

    explicit = _extract_explicit_sections(src_text)
    all_sents = _split_sentences(src_text)

    # Fill any missing sections using semantic discourse classification across the text
    classified: Dict[str, List[str]] = {k: [] for k in ("giris", "yontem", "bulgular", "tartisma")}
    for s in all_sents:
        best_sec = None
        best_hits = 0
        for sec, pats in CUE_PATTERNS.items():
            hits = sum(1 for p in pats if re.search(p, s, re.IGNORECASE))
            if hits > best_hits:
                best_hits = hits
                best_sec = sec
        if best_sec:
            classified[best_sec].append(s)

    sections_out: Dict[str, Dict[str, Any]] = {}

    for key in ("ozet", "giris", "yontem", "bulgular", "tartisma"):
        if key == "ozet":
            if explicit.get("ozet"):
                bullets = _rank_top_sentences(_split_sentences(explicit["ozet"]), "ozet", limit=max_sentences)
                method_tag = "Bölümden çıkarıldı"
            else:
                synth: List[str] = []
                if all_sents:
                    synth.append(all_sents[0])
                if classified["bulgular"] and classified["bulgular"][0] not in synth:
                    synth.append(classified["bulgular"][0])
                if classified["tartisma"] and classified["tartisma"][-1] not in synth:
                    synth.append(classified["tartisma"][-1])
                if len(synth) < min(max_sentences, len(all_sents)):
                    for s in all_sents[1:]:
                        if s not in synth:
                            synth.append(s)
                        if len(synth) >= max_sentences:
                            break
                bullets = [s[:320] + ("..." if len(s) > 320 else "") for s in synth[:max_sentences]]
                method_tag = "Otomatik sentezlendi"
        else:
            if explicit.get(key):
                bullets = _rank_top_sentences(_split_sentences(explicit[key]), key, limit=max_sentences)
                method_tag = "Başlıktan çıkarıldı"
            elif classified[key]:
                bullets = _rank_top_sentences(classified[key], key, limit=max_sentences)
                method_tag = "Metin içinden ayrıştırıldı"
            else:
                bullets = []
                method_tag = "Metinde bu bölüme ait belirgin ifade bulunamadı"

        sections_out[key] = {
            "title": SECTION_LABELS[key],
            "bullets": bullets,
            "note": method_tag,
        }

    # Extract key quantitative highlights (numbers, percentages, p-values, sample sizes)
    highlights: List[str] = []
    for s in all_sents:
        if re.search(r"(?:p\s*[<≤=]\s*0?\.\d+|%\s*\d+|\d+(?:\.\d+)?%|n\s*=\s*\d+|f1|auc|accuracy|doğruluk)", s, re.IGNORECASE):
            if s not in highlights:
                highlights.append(s[:240] + ("..." if len(s) > 240 else ""))
        if len(highlights) >= 4:
            break

    return {
        "ok": True,
        "message": "Makalenin tüm çıktıları ve IMRaD özetleri hazırlandı.",
        "source_meta": meta,
        "raw_abstract": raw_abstract,
        "word_count": word_count,
        "sections": sections_out,
        "highlights": highlights,
        **bib_outputs,
    }
