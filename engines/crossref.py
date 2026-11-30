from __future__ import annotations

import difflib
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

import requests

from .models import CrossrefVerificationItem, ReferenceItem

CROSSREF_API = "https://api.crossref.org/works"
OPENALEX_API = "https://api.openalex.org/works"
PUBMED_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

HEADERS = {
    "User-Agent": "RefSuite/1.1 (mailto:refsuite-academic@example.org)",
    "Accept": "application/json",
}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9çğıöşü\s]", "", (text or "").lower()).strip()


def _similarity(a: str, b: str) -> float:
    na, nb = _normalize(a), _normalize(b)
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def _extract_work_fields(work: Dict[str, Any]) -> Dict[str, Any]:
    titles = work.get("title") or []
    title = titles[0] if titles else ""
    authors: List[str] = []
    for a in work.get("author") or []:
        fam = a.get("family", "")
        giv = a.get("given", "")
        if fam and giv:
            authors.append(f"{fam}, {giv}")
        elif fam:
            authors.append(fam)
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        dp = (work.get(key) or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            year = str(dp[0][0])
            break
    container = work.get("container-title") or []
    journal = container[0] if container else ""
    is_retracted = False
    for upd in work.get("update-to") or []:
        if "retract" in str(upd.get("type", "")).lower() or "retract" in str(upd.get("label", "")).lower():
            is_retracted = True
    if "retracted" in title.lower():
        is_retracted = True

    return {
        "doi": work.get("DOI", ""),
        "pmid": None,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": journal,
        "volume": work.get("volume", ""),
        "issue": work.get("issue", ""),
        "pages": work.get("page", ""),
        "is_retracted": is_retracted,
        "source_db": "Crossref",
    }


def _search_openalex(query_str: str, doi: str = "", timeout: float = 6.0) -> Optional[Dict[str, Any]]:
    """Fallback lookup via OpenAlex API (covers arXiv, conference papers, DergiPark, books)."""
    try:
        if doi:
            clean = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
            resp = requests.get(f"{OPENALEX_API}/https://doi.org/{clean}", headers=HEADERS, timeout=timeout)
            if resp.status_code == 200:
                w = resp.json()
                return _parse_openalex_work(w)
        if query_str:
            resp = requests.get(
                OPENALEX_API,
                params={"search": query_str[:220], "per-page": 1},
                headers=HEADERS,
                timeout=timeout,
            )
            if resp.status_code == 200:
                results = resp.json().get("results") or []
                if results:
                    return _parse_openalex_work(results[0])
    except Exception:
        return None
    return None


def _parse_openalex_work(w: Dict[str, Any]) -> Dict[str, Any]:
    title = w.get("title") or w.get("display_name") or ""
    doi_url = w.get("doi") or ""
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi_url, flags=re.IGNORECASE)
    year = str(w.get("publication_year")) if w.get("publication_year") else None
    authors: List[str] = []
    for auth in (w.get("authorships") or [])[:12]:
        name = (auth.get("author") or {}).get("display_name", "")
        if name:
            parts = name.split()
            authors.append(f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) > 1 else name)
    loc = w.get("primary_location") or {}
    source = loc.get("source") or {}
    journal = source.get("display_name") or ""
    biblio = w.get("biblio") or {}
    vol = biblio.get("volume") or ""
    iss = biblio.get("issue") or ""
    fp, lp = biblio.get("first_page") or "", biblio.get("last_page") or ""
    pages = f"{fp}-{lp}" if fp and lp else fp
    pmid_url = (w.get("ids") or {}).get("pmid") or ""
    pmid = re.sub(r"\D+", "", pmid_url) or None
    return {
        "doi": doi,
        "pmid": pmid,
        "title": title,
        "authors": authors,
        "year": year,
        "journal": journal,
        "volume": vol,
        "issue": iss,
        "pages": pages,
        "is_retracted": bool(w.get("is_retracted", False)),
        "source_db": "OpenAlex",
    }


def _search_pubmed(query_str: str, timeout: float = 6.0) -> Optional[Dict[str, Any]]:
    """Fallback lookup via NCBI PubMed E-utilities (ideal for clinical/biomedical papers)."""
    try:
        if not query_str.strip():
            return None
        r1 = requests.get(
            PUBMED_ESEARCH,
            params={"db": "pubmed", "term": query_str[:200], "retmode": "json", "retmax": 1},
            headers=HEADERS,
            timeout=timeout,
        )
        if r1.status_code != 200:
            return None
        ids = (r1.json().get("esearchresult") or {}).get("idlist") or []
        if not ids:
            return None
        pmid = ids[0]
        r2 = requests.get(
            PUBMED_ESUMMARY,
            params={"db": "pubmed", "id": pmid, "retmode": "json"},
            headers=HEADERS,
            timeout=timeout,
        )
        if r2.status_code != 200:
            return None
        rec = (r2.json().get("result") or {}).get(pmid)
        if not rec:
            return None
        title = (rec.get("title") or "").rstrip(".")
        authors = [a.get("name", "") for a in (rec.get("authors") or [])[:12] if a.get("name")]
        pubdate = rec.get("pubdate") or ""
        ym = re.search(r"(19|20)\d{2}", pubdate)
        year = ym.group(0) if ym else None
        doi = ""
        for aid in rec.get("articleids") or []:
            if aid.get("idtype") == "doi":
                doi = aid.get("value", "")
                break
        return {
            "doi": doi,
            "pmid": pmid,
            "title": title,
            "authors": authors,
            "year": year,
            "journal": rec.get("fulljournalname") or rec.get("source") or "",
            "volume": rec.get("volume") or "",
            "issue": rec.get("issue") or "",
            "pages": rec.get("pages") or "",
            "is_retracted": "retracted" in title.lower(),
            "source_db": "PubMed",
        }
    except Exception:
        return None


def fetch_reference_by_doi(doi: str, timeout: float = 8.0) -> Optional[ReferenceItem]:
    """Fetch full bibliographic metadata from Crossref (fallback OpenAlex) for a given DOI."""
    clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.IGNORECASE)
    clean_doi = re.sub(r"^doi:\s*", "", clean_doi, flags=re.IGNORECASE).strip()
    if not clean_doi:
        return None
    fields: Optional[Dict[str, Any]] = None
    try:
        url = f"{CROSSREF_API}/{urllib.parse.quote(clean_doi, safe='')}"
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code == 200:
            fields = _extract_work_fields(resp.json().get("message", {}))
    except Exception:
        pass
    if not fields:
        fields = _search_openalex("", doi=clean_doi, timeout=timeout)
    if not fields:
        return None
    return ReferenceItem(
        raw_text=f"{', '.join(fields['authors'][:3])} ({fields['year']}). {fields['title']}. {fields['journal']}. https://doi.org/{fields['doi']}",
        authors=fields["authors"],
        year=fields["year"],
        title=fields["title"],
        journal=fields["journal"],
        volume=fields["volume"],
        issue=fields["issue"],
        pages=fields["pages"],
        doi=fields["doi"],
    )


def verify_single_reference(ref: ReferenceItem, idx: int, timeout: float = 7.0) -> CrossrefVerificationItem:
    """Verify a ReferenceItem against Crossref first, then OpenAlex & PubMed fallbacks."""
    cf: Optional[Dict[str, Any]] = None
    query_str = " ".join(filter(None, [ref.title, ref.authors[0] if ref.authors else "", ref.year or ""]))
    if not query_str.strip():
        query_str = ref.raw_text[:200]

    network_failed = False

    # 1. Crossref lookup (by DOI first, then bibliographic query)
    try:
        work = None
        if ref.doi:
            url = f"{CROSSREF_API}/{urllib.parse.quote(ref.doi.strip(), safe='')}"
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            if resp.status_code == 200:
                work = resp.json().get("message")
        if work is None:
            resp = requests.get(
                CROSSREF_API,
                params={"query.bibliographic": query_str, "rows": 1},
                headers=HEADERS,
                timeout=timeout,
            )
            if resp.status_code == 200:
                items = resp.json().get("message", {}).get("items", [])
                if items:
                    work = items[0]
        if work:
            candidate = _extract_work_fields(work)
            if _similarity(ref.title or ref.raw_text, candidate["title"]) >= 0.45 or ref.doi:
                cf = candidate
    except requests.exceptions.RequestException:
        network_failed = True
    except Exception:
        pass

    # 2. OpenAlex fallback if Crossref didn't find a strong match
    if cf is None:
        oa = _search_openalex(query_str, doi=ref.doi, timeout=timeout)
        if oa and (_similarity(ref.title or ref.raw_text, oa["title"]) >= 0.45 or ref.doi):
            cf = oa
            network_failed = False

    # 3. PubMed fallback for biomedical/clinical articles
    if cf is None and (ref.title or query_str):
        pm = _search_pubmed(ref.title or query_str, timeout=timeout)
        if pm and _similarity(ref.title or ref.raw_text, pm["title"]) >= 0.45:
            cf = pm
            network_failed = False

    if cf is None:
        if network_failed:
            return CrossrefVerificationItem(
                index=idx,
                raw_text=ref.raw_text,
                status="offline",
                source_db="Crossref",
                message="Crossref/OpenAlex/PubMed API'lerine ulaşılamadı (çevrimdışı veya ağ kısıtlı).",
            )
        return CrossrefVerificationItem(
            index=idx,
            raw_text=ref.raw_text,
            status="not_found",
            source_db="Crossref / OpenAlex / PubMed",
            confidence=0.0,
            message="Crossref, OpenAlex ve PubMed veritabanlarında eşleşen kayıt bulunamadı.",
        )

    title_sim = _similarity(ref.title or ref.raw_text, cf["title"])
    discrepancies: List[str] = []

    if ref.year and cf["year"] and ref.year != cf["year"]:
        discrepancies.append(f"Yıl uyuşmuyor: Metinde {ref.year}, {cf['source_db']}'te {cf['year']}")

    if ref.authors and cf["authors"]:
        local_first = _normalize(ref.authors[0].split(",")[0].split()[0])
        cf_first = _normalize(cf["authors"][0].split(",")[0].split()[0])
        if local_first and cf_first and local_first not in cf_first and cf_first not in local_first:
            discrepancies.append(f"İlk yazar farklı görünüyor: '{ref.authors[0]}' vs '{cf['authors'][0]}'")

    if not ref.doi and cf["doi"]:
        discrepancies.append(f"Kaynakçada DOI eksik ({cf['source_db']} DOI: {cf['doi']})")

    if cf["is_retracted"]:
        discrepancies.append("DİKKAT: Bu yayın veritabanı kayıtlarında geri çekilmiş (retracted) görünüyor!")

    confidence = round(title_sim * 100.0, 1)

    if discrepancies and (
        title_sim < 0.78
        or any("uyuşmuyor" in d or "farklı" in d or "retracted" in d.lower() for d in discrepancies)
    ):
        status = "mismatch"
        msg = f"{cf['source_db']} kaydı bulundu ancak bibliyografik uyuşmazlıklar var (Auto-Fix ile düzeltebilirsiniz)."
    else:
        status = "verified"
        msg = f"{cf['source_db']} ile doğrulandı."

    return CrossrefVerificationItem(
        index=idx,
        raw_text=ref.raw_text,
        status=status,
        source_db=cf["source_db"],
        confidence=max(confidence, 88.0) if (ref.doi and status == "verified") else confidence,
        matched_doi=cf["doi"] or None,
        pmid=cf.get("pmid"),
        crossref_title=cf["title"],
        crossref_authors=cf["authors"][:10],
        crossref_year=cf["year"],
        crossref_journal=cf["journal"],
        crossref_volume=cf["volume"],
        crossref_issue=cf["issue"],
        crossref_pages=cf["pages"],
        is_retracted=cf["is_retracted"],
        discrepancies=discrepancies,
        message=msg,
    )


def verify_references_batch(refs: List[ReferenceItem], max_workers: int = 5) -> List[CrossrefVerificationItem]:
    """Verify up to 25 references in parallel across Crossref, OpenAlex, and PubMed."""
    if not refs:
        return []
    targets = refs[:25]
    results: Dict[int, CrossrefVerificationItem] = {}
    with ThreadPoolExecutor(max_workers=min(max_workers, len(targets))) as pool:
        future_map = {pool.submit(verify_single_reference, r, i): i for i, r in enumerate(targets, 1)}
        for fut in as_completed(future_map):
            idx = future_map[fut]
            results[idx] = fut.result()
    return [results[i] for i in range(1, len(targets) + 1)]
