from __future__ import annotations

import io
import re
import uuid
from typing import List, Tuple

from .models import ReferenceItem


REF_HEADING_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?(?:\d{1,4}(?:[\.\)])?\s+)?(?:references|bibliography|works\s+cited|kaynakça|kaynaklar|referanslar|yararlanılan\s+kaynaklar|bibliyografya|literature\s+cited)(?:\s*[/\-–&]\s*(?:references|bibliography|works\s+cited|kaynakça|kaynaklar|referanslar|bibliyografya))?\s*:?\s*$",
    re.IGNORECASE | re.MULTILINE,
)

# Stop parsing references if PDF continues into author bio / next chapter
REF_STOP_RE = re.compile(
    r"^\s*(?:ORCID\s*:|(?:Dr\.|Prof\.|Doç\.|Assist\.|Assoc\.)\s+[^\n]{0,100}\|[^\n]*(?:@|\[at\])|\d{1,2}\.\s+[A-ZÇĞİÖŞÜ\s]{8,}$)",
    re.MULTILINE,
)

# Standalone page numbers or repeating PDF running headers inside bibliography
PDF_NOISE_LINE_RE = re.compile(
    r"^\s*(?:\d{1,4}|Moleküler\s+Biyoloji\s+ve\s+Genetik[^\n]*|DOI:\s*10\.\d+/[^\s]+)\s*$",
    re.IGNORECASE,
)

DOI_RE = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(10\.\d{4,9}/[^\s,;\]\"<>]+)", re.IGNORECASE)
BARE_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;\]\"<>]+)")
URL_RE = re.compile(r"(https?://[^\s,;\]\"<>]+)")
YEAR_RE = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract paragraph text from a .docx file."""
    import docx  # python-docx

    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    return "\n".join(paragraphs)


def _clean_pdf_kerning(text: str) -> str:
    """Fix common PyPDF2 kerning artifacts (split years, spaced hyphens in DOIs, spaced initial dots)."""
    # Fix split 4-digit years anywhere (e.g., "(201 6)", "(2 012)", ", 2 017)", ", 2 020)")
    text = re.sub(
        r"(?<=[\(\s,;])(1\s*9|2\s*0)\s*(\d)\s*(\d)([a-z])?(?=[\)\s.,;]|$)",
        lambda m: re.sub(r"\s+", "", m.group(0)),
        text,
    )
    # Fix spaced hyphens inside doi.org URLs (e.g., B978 -0-12-801238 -3)
    def _fix_doi_spaces(m: re.Match) -> str:
        s = m.group(0)
        s = re.sub(r"\s*-\s*", "-", s)
        return s
    text = re.sub(r"https?://(?:dx\.)?doi\.org/[^\n]{5,120}", _fix_doi_spaces, text)
    # Fix spaced period after single uppercase initial: "P . (2018)" -> "P. (2018)"
    text = re.sub(r"\b([A-ZÇĞİÖŞÜ])\s+\.", r"\1.", text)
    return text


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract clean text from a .pdf file using PyPDF2, stripping running headers and page numbers."""
    import PyPDF2

    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    raw_pages: List[List[str]] = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        if lines:
            raw_pages.append(lines)

    if not raw_pages:
        return ""

    # 1. Detect repeating running headers / footers across pages (appearing on >= 2 pages)
    first_line_counts: dict[str, int] = {}
    last_line_counts: dict[str, int] = {}
    if len(raw_pages) >= 3:
        for lines in raw_pages:
            first_key = re.sub(r"\d+", "", lines[0]).strip().lower()
            if len(first_key) >= 10:
                first_line_counts[first_key] = first_line_counts.get(first_key, 0) + 1
            last_key = re.sub(r"\d+", "", lines[-1]).strip().lower()
            if len(last_key) >= 10:
                last_line_counts[last_key] = last_line_counts.get(last_key, 0) + 1

    repeated_first = {k for k, v in first_line_counts.items() if v >= 2}
    repeated_last = {k for k, v in last_line_counts.items() if v >= 2}

    # 2. Strip repeated running headers/footers
    trimmed_pages: List[List[str]] = []
    for lines in raw_pages:
        cur = list(lines)
        while cur:
            fk = re.sub(r"\d+", "", cur[0]).strip().lower()
            if fk in repeated_first or re.fullmatch(r"\d{1,4}", cur[0]):
                cur.pop(0)
            else:
                break
        while cur:
            lk = re.sub(r"\d+", "", cur[-1]).strip().lower()
            if lk in repeated_last or re.fullmatch(r"\d{1,4}", cur[-1]):
                cur.pop()
            else:
                break
        if cur:
            trimmed_pages.append(cur)

    # 3. Detect sequential page-number prefixes glued to the first line of each page
    #    e.g., "531 Kaynakça / References", "532 https://doi.org/...", "536 Wu, H., ..."
    leading_nums: List[int | None] = []
    for lines in trimmed_pages:
        m = re.match(r"^(\d{1,4})\s+\S", lines[0])
        leading_nums.append(int(m.group(1)) if m else None)

    for idx, lines in enumerate(trimmed_pages):
        num = leading_nums[idx]
        if num is None:
            continue
        is_seq = False
        if idx > 0 and leading_nums[idx - 1] is not None and abs(num - leading_nums[idx - 1]) <= 2:
            is_seq = True
        if idx + 1 < len(trimmed_pages) and leading_nums[idx + 1] is not None and abs(leading_nums[idx + 1] - num) <= 2:
            is_seq = True
        if is_seq:
            lines[0] = re.sub(r"^\d{1,4}\s+", "", lines[0])

    pages_text = [_clean_pdf_kerning("\n".join(lines)) for lines in trimmed_pages if lines]
    return "\n\n".join(pages_text)


def split_manuscript_and_references(manuscript_text: str, references_text: str = "") -> Tuple[str, str]:
    """If references_text is empty, attempt to split a combined manuscript into body and references."""
    body = (manuscript_text or "").strip()
    refs = (references_text or "").strip()

    if refs:
        return body, refs

    if not body:
        return "", ""

    match = REF_HEADING_RE.search(body)
    if match:
        body_part = body[: match.start()].strip()
        refs_part = body[match.end() :].strip()
        stop_m = REF_STOP_RE.search(refs_part)
        if stop_m:
            refs_part = refs_part[: stop_m.start()].strip()
        return body_part, refs_part

    # Fallback: if user pasted a reference list directly into the manuscript box without a heading
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if lines:
        ref_like_count = sum(
            1 for ln in lines
            if _looks_like_ref_start(ln) or DOI_RE.search(ln) or BARE_DOI_RE.search(ln) or re.search(r"\(\d{4}[a-z]?\)\.", ln)
        )
        if ref_like_count >= max(1, int(len(lines) * 0.6)):
            return "", body

    return body, ""


def split_reference_entries(references_text: str) -> List[str]:
    """Split a block of references into individual reference strings."""
    text = (references_text or "").strip()
    if not text:
        return []

    # Strip PDF running headers (repeated lines appearing >= 2 times) and standalone page numbers
    raw_lines = [ln.strip() for ln in text.splitlines()]
    line_counts: dict[str, int] = {}
    for ln in raw_lines:
        if ln and len(ln) >= 12 and not _looks_like_ref_start(ln):
            line_counts[ln] = line_counts.get(ln, 0) + 1
    repeated_headers = {ln for ln, cnt in line_counts.items() if cnt >= 2}

    cleaned_lines: List[str] = []
    for ln in raw_lines:
        if not ln:
            cleaned_lines.append("")
            continue
        if ln in repeated_headers or PDF_NOISE_LINE_RE.match(ln):
            continue
        cleaned_lines.append(ln)
    text = "\n".join(cleaned_lines).strip()
    if not text:
        return []

    # Check if separated by blank lines first
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
    if len(blocks) > 1:
        # Further check if a single block actually contains multiple single-line refs,
        # and stitch continuation lines across PDF page breaks onto the previous entry.
        entries: List[str] = []
        for block in blocks:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            has_multi = len(lines) > 1 and sum(1 for ln in lines if _looks_like_ref_start(ln)) >= 2
            if has_multi:
                cur = ""
                for ln in lines:
                    if not cur:
                        if entries and not _looks_like_ref_start(ln):
                            entries[-1] = f"{entries[-1]} {ln}"
                        else:
                            cur = ln
                    elif _looks_like_ref_start(ln):
                        entries.append(cur)
                        cur = ln
                    else:
                        cur = f"{cur} {ln}"
                if cur:
                    entries.append(cur)
            else:
                joined = " ".join(lines)
                if entries and not _looks_like_ref_start(lines[0]):
                    entries[-1] = f"{entries[-1]} {joined}"
                else:
                    entries.append(joined)
        return entries

    # Single block with newlines: check line by line
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) <= 1:
        return lines

    # If lines start with [1], 1., or Author patterns, treat each line (or grouped continuation lines) as an entry
    entries = []
    current = ""
    for line in lines:
        if not current:
            current = line
        elif _looks_like_ref_start(line):
            entries.append(current)
            current = line
        else:
            # Continuation line of wrapped PDF reference (e.g. title or DOI on next line)
            current = f"{current} {line}"
    if current:
        entries.append(current)
    return entries


def _looks_like_ref_start(line: str) -> bool:
    if re.match(r"^(?:\[\d+\]|\d+[\.\)]\s+)", line):
        return True
    # Avoid false positive on wrapped journal/vol line like "Cancer Research, 63(9)." or "Oncogene, 38(1)."
    if re.match(r"^(?:In\s+|https?://|doi:|Vol\.|Issue\s)", line, re.IGNORECASE):
        return False
    # Author surname (including accented Latin/Turkish chars, curly apostrophes & hyphens) followed by comma and initial(s): "Smith, J." or "Tomás, G." or "O’Bryan, J."
    if re.match(r"^[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿA-ZÇĞİÖŞÜ'’\-]+(?:\s+[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿ'’\-]+)?,\s+[A-ZÇĞİÖŞÜÀ-ÖØ-Þ](?:\.|[a-zçğıöşüà-öø-ÿ]{2,})", line):
        return True
    if re.match(r"^[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿ'’\-]+\s+[A-Z]{1,3}[,\.]", line):
        return True
    # IEEE style: "J. Smith," or "A. B. Smith,"
    if re.match(r"^(?:[A-Z]\.\s*){1,3}[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿ'’\-]+,", line):
        return True
    return False


def parse_single_reference(raw: str, idx: int = 1) -> ReferenceItem:
    """Heuristically parse a single formatted reference string into structured fields."""
    text = raw.strip()
    clean = text

    # Extract leading number if present
    num_match = re.match(r"^(?:\[(\d+)\]|(\d+)[\.\)])\s+", clean)
    if num_match:
        clean = clean[num_match.end() :].strip()

    # Extract DOI
    doi = ""
    doi_m = DOI_RE.search(clean)
    if doi_m:
        doi = doi_m.group(1).rstrip(".")
        clean_no_doi = clean[: doi_m.start()].strip().rstrip(".,;")
    else:
        bare_m = BARE_DOI_RE.search(clean)
        if bare_m:
            doi = bare_m.group(1).rstrip(".")
            clean_no_doi = clean[: bare_m.start()].strip().rstrip(".,;")
        else:
            clean_no_doi = clean

    # Extract URL (non-doi)
    url = ""
    for um in URL_RE.finditer(clean):
        candidate = um.group(1).rstrip(".")
        if "doi.org" not in candidate.lower():
            url = candidate
            break

    # Extract year
    year = None
    year_paren = re.search(r"\((\d{4}[a-z]?)\)", clean_no_doi)
    if year_paren:
        year = year_paren.group(1)[:4]
    else:
        years = YEAR_RE.findall(clean_no_doi)
        if years:
            year = years[-1]

    authors: List[str] = []
    title = ""
    journal = ""
    volume = ""
    issue = ""
    pages = ""
    publisher = ""
    entry_type = "article"

    # Case 1: IEEE / TÜBİTAK / Chicago quoted title without (Year):
    #   IEEE:    Authors, "Title," Journal, vol. X, no. Y, pp. Z, Year.
    #   TÜBİTAK: Soyad, A. B. 1986. "Title", Dergi Adı, Cilt (Sayı), Sayfa.
    ieee_q = re.search(r'[“"]([^”"]+)[”"]', clean_no_doi)
    unparen_author_year = re.match(r"^(.+?)\.?\s+((?:19|20)\d{2}[a-z]?)\.\s+(.+)$", clean_no_doi)
    if ieee_q and not year_paren:
        author_part = clean_no_doi[: ieee_q.start()].strip().rstrip(",.")
        # Strip trailing unparenthesized year (e.g. "Huth, E. J. 1986")
        author_part = re.sub(r"[.,]?\s*(?:19|20)\d{2}[a-z]?$", "", author_part).strip().rstrip(",.")
        if re.search(r",\s*[A-ZÇĞİÖŞÜ]$", author_part):
            author_part += "."
        title = ieee_q.group(1).strip().rstrip(".,")
        rest = clean_no_doi[ieee_q.end() :].strip().lstrip(",. ")
        authors = _split_authors(author_part)
        vol_m = re.search(r"\bvol\.\s*(\d+)", rest, re.IGNORECASE)
        iss_m = re.search(r"\bno\.\s*(\d+)", rest, re.IGNORECASE)
        pp_m = re.search(r"\bpp?\.\s*([eE]?\d+(?:\s*[-–]\s*[eE]?\d+)?)", rest, re.IGNORECASE)
        if vol_m or iss_m or pp_m:
            if vol_m:
                volume = vol_m.group(1)
            if iss_m:
                issue = iss_m.group(1)
            if pp_m:
                pages = pp_m.group(1).replace("–", "-")
            j_part = re.split(r",\s*(?:vol\.|no\.|pp?\.|\d{4}|\d+\()", rest, maxsplit=1, flags=re.IGNORECASE)[0]
            journal = j_part.strip(" .,")
        else:
            journal, volume, issue, pages = _parse_journal_vol_pages(rest)
    # Case 1B: TÜBİTAK / Author-Year without parentheses and without quoted title (e.g. Books):
    #   Sertöz, S. 2008. Matematiğin Aydınlık Dünyası (28. Basım). Ankara: TÜBİTAK Yayınları.
    elif unparen_author_year and not year_paren:
        author_part = unparen_author_year.group(1).strip()
        if re.search(r",\s*[A-ZÇĞİÖŞÜ]$", author_part):
            author_part += "."
        authors = _split_authors(author_part)
        year = unparen_author_year.group(2)[:4]
        after_year = unparen_author_year.group(3).strip()
        parts = re.split(r"(?<=[.?!])\s+", after_year, maxsplit=1)
        title = parts[0].strip().rstrip(".")
        rest = parts[1].strip() if len(parts) > 1 else ""
        if rest and ":" in rest and not re.search(r"\d+\s*:\s*\d+", rest):
            entry_type = "book"
            publisher = rest.rstrip(".")
        elif rest:
            journal, volume, issue, pages = _parse_journal_vol_pages(rest)
    # Case 2: Author-Date with (Year) right after authors: APA / Harvard / Chicago
    elif year_paren and year_paren.start() > 3 and year_paren.start() < len(clean_no_doi) * 0.7:
        author_part = clean_no_doi[: year_paren.start()].strip().rstrip(",.")
        authors = _split_authors(author_part)
        after_year = clean_no_doi[year_paren.end() :].strip().lstrip(".,: ")
        # Split title from journal
        # Title may be quoted (Chicago/Harvard) or ended by period
        q_title = re.match(r"^[‘'“\"]([^’'”\"]+)[’'”\"]\.?\s*(.*)$", after_year)
        if q_title:
            title = q_title.group(1).strip().rstrip(".")
            rest = q_title.group(2).strip()
        else:
            parts = re.split(r"(?<=[.?!])\s+", after_year, maxsplit=1)
            title = parts[0].strip().rstrip(".")
            rest = parts[1].strip() if len(parts) > 1 else ""
        journal, volume, issue, pages = _parse_journal_vol_pages(rest)
    else:
        # Case 3: Vancouver / AMA / Nature / MLA: Authors. Title. Journal. Year;Vol(Iss):Pages.
        # Split by ". "
        segments = [s.strip() for s in re.split(r"\.\s+(?=[A-ZÇĞİÖŞÜ0-9“\"])", clean_no_doi) if s.strip()]
        if len(segments) >= 3:
            authors = _split_authors(segments[0])
            title = segments[1].strip('“”"\'. ')
            rest = ". ".join(segments[2:])
            journal, volume, issue, pages = _parse_journal_vol_pages(rest)
        elif len(segments) == 2:
            authors = _split_authors(segments[0])
            title = segments[1].strip('“”"\'. ')
        else:
            title = clean_no_doi

    return ReferenceItem(
        id=str(uuid.uuid4())[:8],
        raw_text=text,
        index=idx,
        authors=authors,
        year=year,
        title=title,
        journal=journal,
        volume=volume,
        issue=issue,
        pages=pages,
        doi=doi,
        url=url,
        publisher=publisher,
        entry_type=entry_type,
    )


def _split_authors(author_str: str) -> List[str]:
    if not author_str:
        return []
    s = author_str.strip().rstrip(".")
    # Remove trailing "et al" marker cleanly
    has_et_al = bool(re.search(r"\bet\s+al\.?$", s, re.IGNORECASE))
    s = re.sub(r",?\s*\bet\s+al\.?$", "", s, flags=re.IGNORECASE).strip()

    # Check if APA/TÜBİTAK-style "Surname, A. B., & Surname2, C. D." or "McCormick, F." or "YazarX, A."
    if re.search(r"[A-ZÇĞİÖŞÜÀ-ÖØ-Þ][a-zçğıöşüà-öø-ÿA-ZÇĞİÖŞÜ'\-]+,\s*[A-ZÇĞİÖŞÜÀ-ÖØ-Þ](?:\.|$|\s)", s):
        s = re.sub(r",?\s*(?:&|and|ve)\s+", " ; ", s)
        # Split after initial period + comma
        parts = re.split(r"(?<=\.)\s*,\s*|\s*;\s*", s)
    elif ";" in s:
        parts = [p.strip() for p in s.split(";")]
    elif re.search(r"\b(?:and|&|ve)\b", s):
        # IEEE / Vancouver / MLA: "A. Smith, B. Jones, and C. Lee" or "Smith JA, Jones BC"
        s_norm = re.sub(r",?\s*(?:&|\band\b|\bve\b)\s+", ", ", s)
        parts = [p.strip() for p in s_norm.split(",")]
    else:
        parts = [p.strip() for p in s.split(",")]

    cleaned = [p.strip(" ,&.") for p in parts if p.strip(" ,&.")]
    if has_et_al:
        cleaned.append("et al.")
    return cleaned


def _parse_journal_vol_pages(rest: str) -> Tuple[str, str, str, str]:
    if not rest:
        return "", "", "", ""
    journal = ""
    volume = ""
    issue = ""
    pages = ""

    # Vancouver/AMA: Journal. 2023;12(3):45-60 or Journal 2023;12(3):45-60
    vanc = re.search(
        r"^(?P<j>.*?)(?:\.?\s+(?:19|20)\d{2}(?:\s+[A-Za-z]{3,9}(?:\s+\d{1,2})?)?)\s*;\s*(?P<v>\d+)(?:\((?P<i>[^)]+)\))?\s*:\s*(?P<p>[eE]?\d+(?:\s*[-–]\s*[eE]?\d+)?)",
        rest,
    )
    if vanc:
        return (
            vanc.group("j").strip(" .,"),
            vanc.group("v"),
            vanc.group("i") or "",
            vanc.group("p").replace("–", "-"),
        )

    # APA / Harvard / Chicago: Journal Name, 12(3), 45-60 or Journal Name, 12(3): 45-60
    apa = re.search(
        r"^(?P<j>.*?)[,\.]\s*(?:vol\.?\s*)?(?P<v>\d+)(?:\s*\((?P<i>[^)]+)\)|\s*,\s*no\.?\s*(?P<i2>\d+))?\s*[,:]\s*(?:pp?\.?\s*)?(?P<p>[eE]?\d+(?:\s*[-–]\s*[eE]?\d+)?)",
        rest,
        re.IGNORECASE,
    )
    if apa:
        return (
            apa.group("j").strip(" .,*_"),
            apa.group("v"),
            apa.group("i") or apa.group("i2") or "",
            apa.group("p").replace("–", "-"),
        )

    # Nature: Nature 580, 123-128 (2020)
    nat = re.search(
        r"^(?P<j>[A-Za-z][A-Za-z\s.&]+?)\s+(?P<v>\d+)\s*,\s*(?P<p>[eE]?\d+(?:\s*[-–]\s*[eE]?\d+)?)",
        rest,
    )
    if nat:
        return nat.group("j").strip(" .,"), nat.group("v"), "", nat.group("p").replace("–", "-")

    # Fallback: just strip trailing year/punctuation for journal name
    j_only = re.sub(r"\(?(?:19|20)\d{2}\)?\.?$", "", rest).strip(" .,")
    return j_only, volume, issue, pages


def parse_bibtex(bib_text: str) -> List[ReferenceItem]:
    """Parse BibTeX entries into ReferenceItems."""
    entries: List[ReferenceItem] = []
    raw_entries = re.split(r"(?=@\w+\s*\{)", bib_text)
    idx = 1
    for block in raw_entries:
        block = block.strip()
        if not block.startswith("@"):
            continue
        type_m = re.match(r"@(\w+)\s*\{\s*([^,]+),", block)
        entry_type = type_m.group(1).lower() if type_m else "article"
        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", block):
            key = fm.group(1).lower()
            val = (fm.group(2) or fm.group(3) or fm.group(4) or "").strip()
            fields[key] = re.sub(r"\s+", " ", val)

        raw_authors = fields.get("author", "")
        authors = [a.strip() for a in re.split(r"\s+and\s+", raw_authors) if a.strip()]
        entries.append(
            ReferenceItem(
                id=str(uuid.uuid4())[:8],
                raw_text=block,
                index=idx,
                authors=authors,
                year=fields.get("year"),
                title=fields.get("title", "").strip("{}"),
                journal=fields.get("journal", fields.get("booktitle", "")),
                volume=fields.get("volume", ""),
                issue=fields.get("number", ""),
                pages=fields.get("pages", "").replace("--", "-"),
                doi=fields.get("doi", ""),
                url=fields.get("url", ""),
                publisher=fields.get("publisher", ""),
                entry_type=entry_type,
            )
        )
        idx += 1
    return entries


def parse_ris(ris_text: str) -> List[ReferenceItem]:
    """Parse RIS (EndNote/Reference Manager) format into ReferenceItems."""
    entries: List[ReferenceItem] = []
    records = re.split(r"\nER\s*-\s*", ris_text)
    idx = 1
    for rec in records:
        rec = rec.strip()
        if not rec:
            continue
        authors: List[str] = []
        title = ""
        journal = ""
        year = None
        volume = ""
        issue = ""
        sp = ""
        ep = ""
        doi = ""
        url = ""
        publisher = ""
        for line in rec.splitlines():
            m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", line.strip())
            if not m:
                continue
            tag, val = m.group(1), m.group(2).strip()
            if tag in ("AU", "A1"):
                authors.append(val)
            elif tag in ("TI", "T1"):
                title = val
            elif tag in ("JO", "JF", "T2"):
                if not journal:
                    journal = val
            elif tag in ("PY", "Y1"):
                ym = YEAR_RE.search(val)
                if ym:
                    year = ym.group(1)
            elif tag == "VL":
                volume = val
            elif tag == "IS":
                issue = val
            elif tag == "SP":
                sp = val
            elif tag == "EP":
                ep = val
            elif tag == "DO":
                doi = val
            elif tag == "UR":
                url = val
            elif tag == "PB":
                publisher = val
        if title or authors:
            pages = f"{sp}-{ep}" if sp and ep else sp
            entries.append(
                ReferenceItem(
                    id=str(uuid.uuid4())[:8],
                    raw_text=rec,
                    index=idx,
                    authors=authors,
                    year=year,
                    title=title,
                    journal=journal,
                    volume=volume,
                    issue=issue,
                    pages=pages,
                    doi=doi,
                    url=url,
                    publisher=publisher,
                )
            )
            idx += 1
    return entries


def export_bibtex(refs: List[ReferenceItem]) -> str:
    """Export ReferenceItems to BibTeX format."""
    blocks = []
    for i, r in enumerate(refs, 1):
        first_author = (r.authors[0].split(",")[0].split()[-1] if r.authors else f"ref{i}")
        cite_key = re.sub(r"[^a-zA-Z0-9]", "", first_author).lower() + (r.year or "") + str(i)
        lines = [f"@{r.entry_type or 'article'}{{{cite_key},"]
        if r.authors:
            lines.append(f"  author = {{{' and '.join(r.authors)}}},")
        if r.title:
            lines.append(f"  title = {{{r.title}}},")
        if r.journal:
            lines.append(f"  journal = {{{r.journal}}},")
        if r.year:
            lines.append(f"  year = {{{r.year}}},")
        if r.volume:
            lines.append(f"  volume = {{{r.volume}}},")
        if r.issue:
            lines.append(f"  number = {{{r.issue}}},")
        if r.pages:
            lines.append(f"  pages = {{{r.pages.replace('-', '--')}}},")
        if r.doi:
            lines.append(f"  doi = {{{r.doi}}},")
        if r.url:
            lines.append(f"  url = {{{r.url}}},")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def export_ris(refs: List[ReferenceItem]) -> str:
    """Export ReferenceItems to EndNote RIS format."""
    blocks = []
    for r in refs:
        lines = ["TY  - JOUR"]
        for a in r.authors:
            lines.append(f"AU  - {a}")
        if r.title:
            lines.append(f"TI  - {r.title}")
        if r.journal:
            lines.append(f"JO  - {r.journal}")
        if r.year:
            lines.append(f"PY  - {r.year}")
        if r.volume:
            lines.append(f"VL  - {r.volume}")
        if r.issue:
            lines.append(f"IS  - {r.issue}")
        if r.pages:
            parts = re.split(r"[-–]", r.pages)
            lines.append(f"SP  - {parts[0].strip()}")
            if len(parts) > 1:
                lines.append(f"EP  - {parts[1].strip()}")
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.url:
            lines.append(f"UR  - {r.url}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
