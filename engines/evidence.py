from __future__ import annotations

import difflib
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Set, Tuple

import requests

from .crossref import CROSSREF_API, HEADERS, OPENALEX_API, PUBMED_ESEARCH
from .models import ReferenceItem
from .parser import parse_single_reference, split_manuscript_and_references, split_reference_entries
from .citation_audit import extract_in_text_citations

PUBMED_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
EUROPEPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
EUROPEPMC_FULLTEXT = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"

STOPWORDS: Set[str] = {
    # English
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "have", "has", "had",
    "been", "their", "they", "which", "into", "over", "also", "such", "than", "then", "more", "most",
    "very", "some", "other", "these", "those", "between", "through", "during", "after", "before",
    "using", "used", "study", "studies", "paper", "article", "results", "show", "shows", "showed",
    "found", "can", "may", "might", "could", "would", "should", "about", "across", "within", "while",
    # Turkish function words & generic academic verbs/adverbs
    "bir", "ve", "ile", "için", "olan", "olarak", "daha", "çok", "gibi", "kadar", "ancak", "fakat",
    "lakin", "bununla", "birlikte", "ayrıca", "göre", "üzerine", "üzerinde", "arasında", "içinde",
    "tarafından", "yapılan", "edilen", "çalışma", "çalışmada", "makale", "araştırma", "bulgular",
    "sonuçlar", "göstermektedir", "göstermekte", "gösterir", "belirtilmektedir", "bildirilmiştir",
    "vardır", "yoktur", "olanlar", "hangi", "nasıl", "doğrudan", "dolaylı", "dayandığını",
    "dayalı", "dayanan", "temelinde", "şekilde", "biçimde", "açıkça", "net", "kapsamında",
    "biridir", "genelinde", "kullanılmaktadır", "kullanılır", "temel",
    "bu", "şu", "her", "tüm", "bazı", "diğer", "ise", "veya", "ya", "da", "de", "ki", "mi", "mı",
}

# Turkish stem -> English academic concept equivalents (matched via startswith on exact stem)
TR_STEM_TO_EN: List[Tuple[str, List[str]]] = [
    ("karar", ["decision", "decisions"]),
    ("ağaç", ["tree", "trees"]),
    ("agac", ["tree", "trees"]),
    ("yorumlanabil", ["interpretable", "interpretability", "transparent", "explainable", "understandable"]),
    ("açıklanabil", ["explainable", "interpretable", "transparent"]),
    ("şeffaf", ["transparent", "interpretable", "explainable"]),
    ("sınıflandır", ["classification", "classify", "classifier", "differentiate", "distinguish", "discriminate"]),
    ("sınıflama", ["classification", "classify", "differentiate"]),
    ("ayır", ["differentiate", "distinguish", "separate", "discriminate"]),
    ("glikan", ["glycan", "glycans", "glycomic", "glycomics", "nglycan", "nglycomic"]),
    ("glikozil", ["glycosylation", "glycan", "glycans"]),
    ("biyobelirteç", ["biomarker", "biomarkers", "marker", "markers", "troponin"]),
    ("belirteç", ["biomarker", "biomarkers", "marker", "markers"]),
    ("makine", ["machine"]),
    ("öğrenme", ["learning", "ml"]),
    ("derin", ["deep"]),
    ("yapay", ["artificial", "ai"]),
    ("zeka", ["intelligence", "ai"]),
    ("model", ["model", "models", "modeling", "modelling"]),
    ("algoritma", ["algorithm", "algorithms"]),
    ("özellik", ["feature", "features"]),
    ("öznitelik", ["feature", "features"]),
    ("seçim", ["selection"]),
    ("doğruluk", ["accuracy", "accurate"]),
    ("duyarlılık", ["sensitivity", "recall"]),
    ("özgüllük", ["specificity"]),
    ("kardiyovasküler", ["cardiovascular", "heart", "coronary", "cvd"]),
    ("kardiyak", ["cardiac", "heart", "coronary"]),
    ("mortalite", ["mortality", "death", "deaths", "fatal"]),
    ("ölüm", ["mortality", "death", "deaths"]),
    ("hastalık", ["disease", "diseases", "disorder", "illness"]),
    ("hasta", ["patient", "patients"]),
    ("sağlıklı", ["healthy"]),
    ("kontrol", ["control", "controls"]),
    ("miyokard", ["myocardial", "infarction"]),
    ("enfarktüs", ["infarction", "mi"]),
    ("kanama", ["hemorrhage", "haemorrhage", "bleeding", "sah"]),
    ("subaraknoid", ["subarachnoid", "sah"]),
    ("vazospazm", ["vasospasm"]),
    ("inme", ["stroke", "ischemic"]),
    ("sağkalım", ["survival", "outcomes"]),
    ("erken", ["early", "timely"]),
    ("tanı", ["diagnosis", "diagnostic", "detection"]),
    ("teşhis", ["diagnosis", "diagnostic", "detection"]),
    ("tedavi", ["treatment", "therapy", "therapeutic"]),
    ("dikkat", ["attention", "transformer"]),
    ("mekanizma", ["mechanism", "mechanisms"]),
    ("dil", ["language", "nlp"]),
    ("atıf", ["citation", "citations", "reference", "references"]),
    ("kaynakça", ["bibliography", "references", "citations"]),
    ("risk", ["risk", "burden", "factor", "factors"]),
    ("küresel", ["global", "worldwide"]),
    ("dünya", ["global", "worldwide"]),
    ("önde", ["leading", "primary", "major"]),
    ("neden", ["cause", "causes", "reason", "factor"]),
    ("yük", ["burden"]),
    ("artır", ["increase", "increases", "increased", "improve", "improves", "higher"]),
    ("azalt", ["reduce", "reduces", "reduced", "decrease", "decreases", "mitigate", "lower"]),
    ("etkili", ["effective", "significant", "efficacy"]),
    ("anlamlı", ["significant", "significantly"]),
    ("bağışıklık", ["immune", "immunity", "immunology"]),
    ("kanser", ["cancer", "tumor", "tumour", "oncology", "carcinoma"]),
    ("diyabet", ["diabetes", "diabetic", "glycemic"]),
    ("eğitim", ["education", "educational", "learning"]),
    ("psikoloji", ["psychology", "psychological", "mental"]),
    ("stres", ["stress", "anxiety"]),
    ("uyku", ["sleep", "insomnia"]),
    ("serum", ["serum", "blood", "plasma"]),
    ("protein", ["protein", "proteins"]),
    ("gen", ["gene", "genes", "genetic"]),
    ("hücre", ["cell", "cells", "cellular"]),
    ("veri", ["data", "dataset", "datasets"]),
    ("ağ", ["network", "networks"]),
]

NEGATION_WORDS = {
    "not", "no", "never", "neither", "nor", "none", "without", "fail", "failed", "fails",
    "lack", "lacks", "contradict", "contradicts", "disprove", "ineffective", "insignificant",
    "değil", "yok", "yoktur", "hayır", "hiç", "olmaksızın", "etkisiz", "anlamsız", "çelişmektedir",
    "artırmaz", "azaltmaz", "desteklememektedir", "bulunmamıştır", "görülmemiştir",
}

POSITIVE_DIRECTION = {"increase", "increases", "increased", "improve", "improves", "improved", "higher", "enhance", "enhances", "artırır", "artırmaktadır", "iyileştirir", "yükseltir"}
NEGATIVE_DIRECTION = {"decrease", "decreases", "decreased", "reduce", "reduces", "reduced", "lower", "worsen", "worsens", "azaltır", "azaltmaktadır", "düşürür", "kötüleştirir"}


def _clean_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def _reconstruct_openalex_abstract(inv_index: Optional[Dict[str, List[int]]]) -> str:
    if not inv_index or not isinstance(inv_index, dict):
        return ""
    pos_map: Dict[int, str] = {}
    for word, positions in inv_index.items():
        for p in positions:
            pos_map[p] = word
    return " ".join(pos_map[i] for i in sorted(pos_map.keys()))


def _fetch_europepmc_fulltext(doi: str = "", title: str = "", timeout: float = 8.0) -> Dict[str, str]:
    """
    Fetch open-access full text (or abstract) from EuropePMC official REST API.
    Returns dict with text, source_label, abstract, pmcid, oa_url.
    """
    out = {"text": "", "source_label": "", "abstract": "", "pmcid": "", "oa_url": ""}
    try:
        if doi:
            q = f'DOI:"{doi}"'
        elif title.strip():
            q = f'TITLE:"{title[:140]}"'
        else:
            return out
        r = requests.get(
            EUROPEPMC_SEARCH,
            params={"query": q, "format": "json", "resultType": "core", "pageSize": 1},
            headers=HEADERS,
            timeout=timeout,
        )
        if r.status_code != 200:
            return out
        results = ((r.json().get("resultList") or {}).get("result")) or []
        if not results:
            return out
        rec = results[0]
        pmcid = rec.get("pmcid") or ""
        is_oa = rec.get("isOpenAccess") == "Y"
        abstract = _clean_html(rec.get("abstractText") or "")
        out["abstract"] = abstract
        out["pmcid"] = pmcid
        if pmcid:
            out["oa_url"] = f"https://europepmc.org/article/PMC/{pmcid}"

        if pmcid and is_oa:
            r_xml = requests.get(EUROPEPMC_FULLTEXT.format(pmcid=pmcid), headers=HEADERS, timeout=timeout)
            if r_xml.status_code == 200 and len(r_xml.text) > 1000:
                xml = r_xml.text
                xml = re.sub(r"<ref-list\b.*?</ref-list>", " ", xml, flags=re.DOTALL | re.IGNORECASE)
                paras = re.findall(r"<p\b[^>]*>(.*?)</p>", xml, flags=re.DOTALL | re.IGNORECASE)
                clean_paras = [re.sub(r"\s+", " ", _clean_html(p)).strip() for p in paras]
                full_text = "\n".join(p for p in clean_paras if len(p) >= 25)
                if len(full_text) > 500:
                    combined = (abstract + "\n" + full_text).strip()
                    out["text"] = combined[:40000]
                    out["source_label"] = f"EuropePMC Tam Metin ({pmcid})"
                    return out

        if abstract:
            out["text"] = abstract
            out["source_label"] = "EuropePMC Özet"
            return out
    except Exception:
        pass
    return out


VALID_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


def fetch_source_text_online(doi: str = "", query: str = "", timeout: float = 8.0) -> Dict[str, Any]:
    """
    Fetch official title, full text (EuropePMC open-access when available) or abstract,
    plus complete bibliographic metadata from OpenAlex, Crossref, EuropePMC, and PubMed.
    """
    clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", (doi or "").strip(), flags=re.IGNORECASE)
    clean_doi = re.sub(r"^doi:\s*", "", clean_doi, flags=re.IGNORECASE).strip().rstrip(".")
    valid_doi = clean_doi if VALID_DOI_RE.match(clean_doi) else ""

    best: Dict[str, Any] = {
        "title": "",
        "abstract": "",
        "raw_abstract": "",
        "authors": [],
        "year": "",
        "journal": "",
        "volume": "",
        "issue": "",
        "pages": "",
        "doi": valid_doi,
        "pmid": "",
        "pmcid": "",
        "open_access_url": "",
        "cited_by_count": None,
        "concepts": [],
        "is_retracted": False,
        "publisher": "",
        "source_db": "",
    }

    search_query = (query or "").strip() or (clean_doi if not valid_doi else "")

    # 1. OpenAlex (metadata + abstract_inverted_index)
    try:
        w = None
        if valid_doi:
            r = requests.get(f"{OPENALEX_API}/https://doi.org/{valid_doi}", headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                w = r.json()
        if w is None and search_query:
            r = requests.get(OPENALEX_API, params={"search": search_query[:220], "per-page": 1}, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                results = r.json().get("results") or []
                if results:
                    w = results[0]
        if w:
            abs_text = _reconstruct_openalex_abstract(w.get("abstract_inverted_index"))
            best["title"] = w.get("title") or w.get("display_name") or best["title"]
            best["year"] = str(w.get("publication_year") or best["year"] or "")
            doi_url = w.get("doi") or ""
            if doi_url:
                extracted_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi_url, flags=re.IGNORECASE)
                if VALID_DOI_RE.match(extracted_doi):
                    best["doi"] = extracted_doi
            loc = w.get("primary_location") or {}
            src = loc.get("source") or {}
            best["journal"] = src.get("display_name") or best["journal"]
            best["publisher"] = src.get("host_organization_name") or best["publisher"]
            best["authors"] = [
                (a.get("author") or {}).get("display_name", "")
                for a in (w.get("authorships") or [])[:12]
                if (a.get("author") or {}).get("display_name")
            ]
            biblio = w.get("biblio") or {}
            best["volume"] = str(biblio.get("volume") or best["volume"] or "")
            best["issue"] = str(biblio.get("issue") or best["issue"] or "")
            fp, lp = biblio.get("first_page") or "", biblio.get("last_page") or ""
            if fp and lp:
                best["pages"] = f"{fp}-{lp}"
            elif fp:
                best["pages"] = str(fp)

            ids = w.get("ids") or {}
            if ids.get("pmid"):
                best["pmid"] = re.sub(r"\D+", "", str(ids["pmid"]))
            if ids.get("pmcid"):
                pm_m = re.search(r"(PMC\d+)", str(ids["pmcid"]), re.IGNORECASE)
                if pm_m:
                    best["pmcid"] = pm_m.group(1).upper()

            if w.get("cited_by_count") is not None:
                best["cited_by_count"] = int(w["cited_by_count"])
            best["is_retracted"] = bool(w.get("is_retracted", False))
            best["open_access_url"] = (
                (w.get("open_access") or {}).get("oa_url")
                or loc.get("pdf_url")
                or loc.get("landing_page_url")
                or ""
            )

            raw_concepts = w.get("concepts") or w.get("topics") or []
            seen_c: Set[str] = set()
            concept_list: List[str] = []
            for c in raw_concepts:
                cname = (c.get("display_name") or "").strip()
                if cname and cname not in seen_c:
                    seen_c.add(cname)
                    concept_list.append(cname)
                if len(concept_list) >= 8:
                    break
            best["concepts"] = concept_list

            if not best["source_db"]:
                best["source_db"] = "OpenAlex"
            if abs_text:
                best["abstract"] = abs_text
                best["raw_abstract"] = abs_text
                best["source_db"] = "OpenAlex"
    except Exception:
        pass

    # 2. Try EuropePMC Open-Access Full Text (upgrades abstract -> full text while preserving raw_abstract)
    epmc = _fetch_europepmc_fulltext(doi=best["doi"], title=best["title"] or search_query, timeout=timeout)
    if epmc["pmcid"] and not best["pmcid"]:
        best["pmcid"] = epmc["pmcid"]
    if epmc["oa_url"] and not best["open_access_url"]:
        best["open_access_url"] = epmc["oa_url"]
    if epmc["abstract"] and not best["raw_abstract"]:
        best["raw_abstract"] = epmc["abstract"]
    if epmc["text"] and (len(epmc["text"]) > len(best["abstract"]) + 300 or not best["abstract"]):
        best["abstract"] = epmc["text"]
        best["source_db"] = epmc["source_label"]
        return best

    if best["abstract"]:
        return best

    # 3. Crossref metadata + abstract fallback
    try:
        work = None
        if best["doi"]:
            r = requests.get(f"{CROSSREF_API}/{urllib.parse.quote(best['doi'], safe='')}", headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                work = r.json().get("message")
        elif search_query:
            r = requests.get(CROSSREF_API, params={"query.bibliographic": search_query[:220], "rows": 1}, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                items = r.json().get("message", {}).get("items") or []
                if items:
                    work = items[0]
        if work:
            titles = work.get("title") or []
            if titles and not best["title"]:
                best["title"] = titles[0]
            if work.get("DOI") and not best["doi"]:
                best["doi"] = work["DOI"]
            if not best["authors"]:
                cf_authors: List[str] = []
                for a in (work.get("author") or [])[:12]:
                    fam, giv = a.get("family", ""), a.get("given", "")
                    if fam and giv:
                        cf_authors.append(f"{fam}, {giv}")
                    elif fam:
                        cf_authors.append(fam)
                best["authors"] = cf_authors
            if not best["year"]:
                for key in ("published-print", "published-online", "issued", "created"):
                    dp = (work.get(key) or {}).get("date-parts")
                    if dp and dp[0] and dp[0][0]:
                        best["year"] = str(dp[0][0])
                        break
            if not best["journal"]:
                container = work.get("container-title") or []
                if container:
                    best["journal"] = container[0]
            if not best["volume"] and work.get("volume"):
                best["volume"] = str(work["volume"])
            if not best["issue"] and work.get("issue"):
                best["issue"] = str(work["issue"])
            if not best["pages"] and work.get("page"):
                best["pages"] = str(work["page"])
            if not best["publisher"] and work.get("publisher"):
                best["publisher"] = str(work["publisher"])
            for upd in work.get("update-to") or []:
                if "retract" in str(upd.get("type", "")).lower() or "retract" in str(upd.get("label", "")).lower():
                    best["is_retracted"] = True
            if "retracted" in (best["title"] or "").lower():
                best["is_retracted"] = True
            if not best["source_db"]:
                best["source_db"] = "Crossref"

            raw_abs = _clean_html(work.get("abstract") or "")
            raw_abs = re.sub(r"\s+", " ", raw_abs).strip()
            if raw_abs:
                best["abstract"] = raw_abs
                if not best["raw_abstract"]:
                    best["raw_abstract"] = raw_abs
                best["source_db"] = "Crossref"
                return best
    except Exception:
        pass

    # 4. PubMed abstract check (efetch XML)
    try:
        term = best["doi"] or best["title"] or search_query
        if term:
            r1 = requests.get(
                PUBMED_ESEARCH,
                params={"db": "pubmed", "term": term[:200], "retmode": "json", "retmax": 1},
                headers=HEADERS,
                timeout=timeout,
            )
            if r1.status_code == 200:
                ids = (r1.json().get("esearchresult") or {}).get("idlist") or []
                if ids:
                    pmid = ids[0]
                    if not best["pmid"]:
                        best["pmid"] = pmid
                    r2 = requests.get(
                        PUBMED_EFETCH,
                        params={"db": "pubmed", "id": pmid, "retmode": "xml"},
                        headers=HEADERS,
                        timeout=timeout,
                    )
                    if r2.status_code == 200:
                        abs_parts = re.findall(r"<AbstractText[^>]*>(.*?)</AbstractText>", r2.text, re.DOTALL)
                        if abs_parts:
                            clean_abs = " ".join(_clean_html(p) for p in abs_parts)
                            clean_abs = re.sub(r"\s+", " ", clean_abs).strip()
                            best["abstract"] = clean_abs
                            if not best["raw_abstract"]:
                                best["raw_abstract"] = clean_abs
                            best["source_db"] = f"PubMed (PMID:{pmid})"
                            return best
    except Exception:
        pass

    return best


def _cognate_normalize(word: str) -> str:
    """Normalize Turkish/English phonetic equivalents for scientific cognates (e.g. glikan <-> glycan)."""
    w = word.lower()
    w = w.replace("ç", "c").replace("ğ", "g").replace("ı", "i").replace("ö", "o").replace("ş", "s").replace("ü", "u")
    w = w.replace("ph", "f").replace("th", "t").replace("y", "i").replace("k", "c").replace("z", "s")
    return w


def _expand_word_concepts(word: str) -> Set[str]:
    """Expand a single content word into its root, cognate form, and TR->EN academic synonyms."""
    w = word.lower()
    out: Set[str] = {w}
    if len(w) >= 6:
        out.add(w[:6])
    cog = _cognate_normalize(w)
    if len(cog) >= 5:
        out.add(cog[:5])

    for tr_stem, en_list in TR_STEM_TO_EN:
        if w == tr_stem or (len(tr_stem) >= 4 and w.startswith(tr_stem)):
            for en in en_list:
                out.add(en)
                if len(en) >= 6:
                    out.add(en[:6])
                ecog = _cognate_normalize(en)
                if len(ecog) >= 5:
                    out.add(ecog[:5])
    return out


def _tokenize_source_words(text: str) -> Tuple[Set[str], List[str]]:
    """Return (expanded_token_set, raw_word_list) for a source sentence or document."""
    raw = [w for w in re.findall(r"[a-zçğıöşüA-ZÇĞİÖŞÜ0-9]+", (text or "").lower()) if len(w) > 2]
    tokens: Set[str] = set()
    for w in raw:
        tokens.add(w)
        if len(w) >= 6:
            tokens.add(w[:6])
        cog = _cognate_normalize(w)
        if len(cog) >= 5:
            tokens.add(cog[:5])
    return tokens, raw


def _word_matches_source(claim_word: str, src_tokens: Set[str], src_raw: List[str]) -> bool:
    """Check if a claim word matches source via exact/stem/synonym/cognate or fuzzy scientific root."""
    expanded = _expand_word_concepts(claim_word)
    if expanded.intersection(src_tokens):
        return True
    # Substring check for compound hyphenated words like N-glycomic vs glycan/glycom
    cog = _cognate_normalize(claim_word)
    if len(cog) >= 5:
        prefix = cog[:5]
        for sw in src_raw:
            if len(sw) >= 5 and prefix in _cognate_normalize(sw):
                return True
    return False


def _extract_numbers(text: str) -> Set[str]:
    return set(re.findall(r"\b\d+(?:[.,]\d+)?%?\b", text or ""))


def _split_sentences(text: str) -> List[str]:
    protected = re.sub(r"\b(et al|e\.g|i\.e|Fig|Dr|Prof|vol|no|pp|vs|bkz|vd)\.", r"\1<DOT>", text, flags=re.IGNORECASE)
    sents = [s.replace("<DOT>", ".").strip() for s in re.split(r"(?<=[.!?])\s+|\n+", protected) if len(s.strip()) >= 15]
    return sents or ([text.strip()] if text.strip() else [])


def evaluate_claim_support(
    claim_text: str,
    source_text: str = "",
    source_citation: str = "",
    source_doi: str = "",
) -> Dict[str, Any]:
    """
    Compare a claim sentence from the user's manuscript against a source text (or fetched full text / abstract).
    Locates the exact supporting sentence(s), checks numeric & polarity consistency, and returns a verdict.
    """
    claim = (claim_text or "").strip()
    src_text = (source_text or "").strip()
    meta: Dict[str, Any] = {
        "title": "",
        "year": "",
        "journal": "",
        "doi": source_doi or "",
        "source_db": "Kullanıcı Metni" if src_text else "",
    }

    # If user did not paste source text, fetch online via DOI or citation query
    if not src_text and (source_doi or source_citation):
        parsed = parse_single_reference(source_citation, 1) if source_citation else None
        doi_to_use = source_doi or (parsed.doi if parsed else "")
        query_to_use = (parsed.title if parsed and parsed.title else source_citation)
        fetched = fetch_source_text_online(doi=doi_to_use, query=query_to_use)
        meta["title"] = fetched.get("title") or (parsed.title if parsed else "")
        meta["year"] = fetched.get("year") or (parsed.year if parsed else "")
        meta["journal"] = fetched.get("journal") or (parsed.journal if parsed else "")
        meta["doi"] = fetched.get("doi") or doi_to_use
        meta["source_db"] = fetched.get("source_db") or "Çevrimiçi Özet Bulunamadı"
        src_text = " ".join(filter(None, [fetched.get("title", ""), fetched.get("abstract", "")])).strip()

    if not claim:
        return {
            "verdict": "error",
            "verdict_label": "İDDİA GİRİLMEDİ",
            "support_score": 0.0,
            "explanation": "Lütfen makalenizden kontrol edilecek cümleyi girin.",
            "matched_passages": [],
            "matched_keywords": [],
            "numeric_notes": [],
            "source_meta": meta,
        }

    if not src_text:
        return {
            "verdict": "no_source_text",
            "verdict_label": "KAYNAK METNİ BULUNAMADI",
            "support_score": 0.0,
            "explanation": (
                "Bu kaynağın tam metni veya özeti açık veritabanlarında (OpenAlex / EuropePMC / Crossref / PubMed) bulunamadı. "
                "Kaynağın özetini veya ilgili PDF/metin bölümünü 'Kaynak Metni' kutusuna yapıştırarak/yükleyerek kesin doğrulama yapabilirsiniz."
            ),
            "matched_passages": [],
            "matched_keywords": [],
            "numeric_notes": [],
            "source_meta": meta,
        }

    # Remove in-text citation markers from claim before matching concepts
    clean_claim = re.sub(r"\([^)]*\d{4}[^)]*\)|\[\d+(?:\s*[-–,]\s*\d+)*\]|\(\d+(?:\s*[-–,]\s*\d+)*\)", "", claim).strip()
    claim_base_words: List[str] = []
    for w in re.findall(r"[a-zçğıöşüA-ZÇĞİÖŞÜ0-9]+", clean_claim.lower()):
        if len(w) > 2 and w not in STOPWORDS and w not in claim_base_words:
            claim_base_words.append(w)

    if not claim_base_words:
        return {
            "verdict": "insufficient",
            "verdict_label": "YETERSİZ İDDİA METNİ",
            "support_score": 0.0,
            "explanation": "İddia cümlesinde karşılaştırılacak yeterli anahtar kavram bulunamadı.",
            "matched_passages": [],
            "matched_keywords": [],
            "numeric_notes": [],
            "source_meta": meta,
        }

    # Score every sentence in the source to locate WHERE the citation came from
    source_sents = _split_sentences(src_text)
    scored_sents: List[Tuple[float, str, List[str]]] = []
    for sent in source_sents:
        s_tokens, s_raw = _tokenize_source_words(sent)
        matched_orig = [w for w in claim_base_words if _word_matches_source(w, s_tokens, s_raw)]
        coverage = len(matched_orig) / max(len(claim_base_words), 1)
        # Reward sentences matching 3+ distinct domain concepts
        multi_bonus = min(0.15, max(0, len(matched_orig) - 1) * 0.03)
        score = min(1.0, coverage + multi_bonus)
        scored_sents.append((score, sent, matched_orig))

    scored_sents.sort(key=lambda x: x[0], reverse=True)
    top_passages = [
        {
            "sentence": sent,
            "score": round(sc * 100, 1),
            "matched_terms": terms,
        }
        for sc, sent, terms in scored_sents[:3]
        if sc > 0.12
    ]

    # Overall document-level coverage across the full source text
    doc_tokens, doc_raw = _tokenize_source_words(src_text)
    doc_matched_words = [w for w in claim_base_words if _word_matches_source(w, doc_tokens, doc_raw)]
    doc_coverage = len(doc_matched_words) / max(len(claim_base_words), 1)
    best_sent_score = scored_sents[0][0] if scored_sents else 0.0

    # Combined support score (60% best matching passage + 40% overall source coverage)
    support_score = round(min(100.0, (0.60 * best_sent_score + 0.40 * doc_coverage) * 100.0), 1)

    # Check numeric consistency (excluding years 1900-2029)
    claim_nums = {n for n in _extract_numbers(clean_claim) if not re.match(r"^(19|20)\d{2}$", n)}
    src_nums = _extract_numbers(src_text)
    numeric_notes: List[str] = []
    numeric_mismatch = False
    if claim_nums:
        found_nums = claim_nums.intersection(src_nums)
        missing_nums = claim_nums - src_nums
        if found_nums:
            numeric_notes.append(f"Sayısal eşleşme doğrulandı: {', '.join(sorted(found_nums))}")
        if missing_nums:
            numeric_mismatch = True
            numeric_notes.append(f"İddiadaki şu sayısal değer(ler) kaynak metinde/özette görülmedi: {', '.join(sorted(missing_nums))}")

    # Check contradiction / polarity flip between claim and best matching source sentence
    contradiction = False
    if top_passages:
        best_sent = top_passages[0]["sentence"]
        c_words = set(re.findall(r"[a-zçğıöşü]+", clean_claim.lower()))
        s_words = set(re.findall(r"[a-zçğıöşü]+", best_sent.lower()))
        c_neg = bool(c_words.intersection(NEGATION_WORDS))
        s_neg = bool(s_words.intersection(NEGATION_WORDS))
        c_pos_dir = bool(c_words.intersection(POSITIVE_DIRECTION))
        c_neg_dir = bool(c_words.intersection(NEGATIVE_DIRECTION))
        s_pos_dir = bool(s_words.intersection(POSITIVE_DIRECTION))
        s_neg_dir = bool(s_words.intersection(NEGATIVE_DIRECTION))

        if support_score >= 30.0 and ((c_neg != s_neg) or (c_pos_dir and s_neg_dir) or (c_neg_dir and s_pos_dir)):
            contradiction = True

    # Determine final verdict
    if contradiction:
        verdict = "contradicts"
        verdict_label = "ÇELİŞKİ / YÖN FARKI ŞÜPHESİ"
        explanation = (
            "Kaynak aynı konudan bahsediyor ancak iddia cümlesi ile kaynak cümlesi arasında olumsuzluk veya etki yönü "
            "(artış/azalış) farkı görünüyor. Lütfen kaynağın tam metnini kontrol edin."
        )
    elif support_score >= 55.0 and not numeric_mismatch:
        verdict = "supported"
        verdict_label = "DESTEKLİYOR"
        explanation = (
            f"İddianızdaki temel kavramlar ({', '.join(doc_matched_words[:7])}) kaynak metindeki ilgili bölümle güçlü biçimde örtüşüyor."
        )
    elif support_score >= 30.0:
        verdict = "partial"
        verdict_label = "KISMEN DESTEKLİYOR"
        explanation = (
            "Kaynak ilgili konuyu içeriyor ancak iddianın tüm ayrıntıları özet/verilen metin içinde doğrudan geçmiyor. "
            "Kaynağın tam metnindeki bulgular/tartışma bölümünü kontrol etmeniz önerilir."
        )
    else:
        verdict = "unsupported"
        verdict_label = "DESTEK BULUNAMADI"
        explanation = (
            "İddianızdaki anahtar kavramlar bu kaynağın metninde/özetinde yeterince karşılık bulamadı. "
            "Yanlış kaynağa atıf yapılmış olabilir veya bilgi yalnızca kaynağın tam metninde yer alıyor olabilir."
        )

    return {
        "verdict": verdict,
        "verdict_label": verdict_label,
        "support_score": support_score,
        "explanation": explanation,
        "matched_passages": top_passages,
        "matched_keywords": doc_matched_words[:10],
        "numeric_notes": numeric_notes,
        "source_meta": meta,
    }


def audit_manuscript_claims(manuscript_text: str, references_text: str = "") -> List[Dict[str, Any]]:
    """
    Extract every sentence containing an in-text citation from the manuscript,
    map it to its reference, fetch the source full text / abstract, and evaluate claim support.
    """
    body, refs_txt = split_manuscript_and_references(manuscript_text, references_text)
    raw_refs = split_reference_entries(refs_txt)
    parsed_refs = [parse_single_reference(r, i) for i, r in enumerate(raw_refs, 1)]
    if not body or not parsed_refs:
        return []

    sentences = _split_sentences(body)
    tasks: List[Tuple[int, str, str, ReferenceItem, int]] = []

    for sent in sentences:
        cits = extract_in_text_citations(sent)
        if not cits:
            continue
        seen_ref_idx: Set[int] = set()
        for cit in cits:
            matched_indices: List[int] = []
            if cit["kind"].startswith("numeric"):
                for n in cit["numbers"]:
                    if 1 <= n <= len(parsed_refs):
                        matched_indices.append(n)
            else:
                a_low = cit["author"].lower()
                yr = cit["year"]
                for idx, r in enumerate(parsed_refs, 1):
                    if a_low in r.raw_text.lower() and (r.year == yr or yr in r.raw_text):
                        matched_indices.append(idx)
                        break
            for r_idx in matched_indices:
                if r_idx not in seen_ref_idx:
                    seen_ref_idx.add(r_idx)
                    tasks.append((len(tasks) + 1, sent, cit["raw"], parsed_refs[r_idx - 1], r_idx))

    if not tasks:
        return []

    tasks = tasks[:15]
    results: Dict[int, Dict[str, Any]] = {}

    def _run_one(item_id: int, sent: str, cit_raw: str, ref: ReferenceItem, ref_idx: int) -> Dict[str, Any]:
        ev = evaluate_claim_support(
            claim_text=sent,
            source_text="",
            source_citation=ref.raw_text,
            source_doi=ref.doi,
        )
        ev["claim_index"] = item_id
        ev["claim_sentence"] = sent
        ev["citation_marker"] = cit_raw
        ev["reference_index"] = ref_idx
        ev["reference_raw"] = ref.raw_text
        return ev

    with ThreadPoolExecutor(max_workers=min(5, len(tasks))) as pool:
        fmap = {pool.submit(_run_one, *t): t[0] for t in tasks}
        for fut in as_completed(fmap):
            cid = fmap[fut]
            results[cid] = fut.result()

    return [results[i] for i in sorted(results.keys())]
