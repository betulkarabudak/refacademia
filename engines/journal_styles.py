from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

import requests

from .csl_exporter import CustomStyleConfig, generate_endnote_style_guide, preview_custom_style
from .models import ReferenceItem
from .styles import STYLE_CATALOG, _parse_author_parts

CSL_RAW_BASE = "https://raw.githubusercontent.com/citation-style-language/styles/master"
ZOTERO_STYLES_API = "https://www.zotero.org/styles"
TIMEOUT = 10

# In-memory registry of dynamically discovered journal styles
# style_id -> {"config": CustomStyleConfig, "csl_xml": str, "parent_csl_xml": str, "meta": dict}
DYNAMIC_STYLES: Dict[str, Dict[str, Any]] = {}


def _slugify_journal(query: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = (query or "").translate(tr_map).lower().strip()
    s = s.replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def _fetch_text(url: str) -> Optional[str]:
    try:
        r = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "RefAcademia/1.3"})
        if r.status_code == 200 and r.text and "<style" in r.text:
            return r.text
    except Exception:
        return None
    return None


def _search_zotero_style_slugs(query: str, limit: int = 8) -> List[Dict[str, str]]:
    """Search the official Zotero / CSL Style Repository for matching journal styles."""
    results: List[Dict[str, str]] = []
    try:
        r = requests.get(
            ZOTERO_STYLES_API,
            params={"q": query, "format": "json"},
            timeout=TIMEOUT,
            headers={"User-Agent": "RefAcademia/1.3", "Accept": "application/json"},
        )
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                for item in data[:limit]:
                    href = item.get("href") or item.get("id") or ""
                    slug = href.rstrip("/").split("/")[-1] if href else ""
                    title = item.get("title") or slug
                    if slug:
                        results.append({
                            "slug": slug,
                            "title": title,
                            "url": href,
                            "dependent": bool(item.get("dependent")),
                        })
                return results
    except Exception:
        pass

    # Fallback: parse HTML search results from zotero.org/styles?q=...
    try:
        r = requests.get(
            ZOTERO_STYLES_API,
            params={"q": query},
            timeout=TIMEOUT,
            headers={"User-Agent": "RefAcademia/1.3"},
        )
        if r.status_code == 200:
            for m in re.finditer(r'href="https://www\.zotero\.org/styles/([a-z0-9\-]+)"[^>]*>([^<]+)<', r.text):
                slug, title = m.group(1), m.group(2).strip()
                if slug and not any(x["slug"] == slug for x in results):
                    results.append({"slug": slug, "title": title, "url": f"https://www.zotero.org/styles/{slug}"})
                if len(results) >= limit:
                    break
    except Exception:
        pass
    return results


def _parse_csl_xml_to_config(
    style_id: str,
    title: str,
    independent_xml: str,
    parent_name: str = "",
) -> CustomStyleConfig:
    """Inspect an official CSL 1.0 XML stylesheet and map its formatting rules to CustomStyleConfig."""
    ns = {"csl": "http://purl.org/net/xbiblio/csl"}
    root = ET.fromstring(independent_xml)

    # 1. Category (numeric vs author-date)
    category = "author-date"
    for cat in root.findall(".//csl:info/csl:category", ns):
        fmt = cat.attrib.get("citation-format", "")
        if fmt == "numeric":
            category = "numeric"
            break
        if fmt == "author-date":
            category = "author-date"
            break

    # 2. Numeric wrapper (superscript vs bracket vs paren)
    numeric_wrapper = "bracket"
    cit_layout = root.find(".//csl:citation/csl:layout", ns)
    if cit_layout is not None:
        if cit_layout.attrib.get("vertical-align") == "sup":
            numeric_wrapper = "superscript"
        elif cit_layout.attrib.get("prefix", "").startswith("("):
            numeric_wrapper = "paren"
        elif cit_layout.attrib.get("prefix", "").startswith("["):
            numeric_wrapper = "bracket"
        else:
            # Check inner group/text for vertical-align="sup"
            for el in cit_layout.iter():
                if el.attrib.get("vertical-align") == "sup":
                    numeric_wrapper = "superscript"
                    break

    # 3. Language
    lang = root.attrib.get("default-locale", "en-US")
    if not lang.startswith("tr"):
        lang = "en-US"
    else:
        lang = "tr-TR"

    # 4. Author format from bibliography/macro <name>
    author_format = "surname_initials"
    bib_delimiter = ", "
    for name_el in root.findall(".//csl:name", ns):
        init_with = name_el.attrib.get("initialize-with")
        sort_ord = name_el.attrib.get("name-as-sort-order", "")
        and_attr = name_el.attrib.get("and", "")
        if init_with is not None:
            if not sort_ord:
                author_format = "initials_surname"
            elif init_with == "":
                author_format = "surname_compact"
            else:
                author_format = "surname_initials"
        elif sort_ord:
            author_format = "surname_full"

        if and_attr == "symbol":
            bib_delimiter = ", & "
        elif and_attr == "text":
            bib_delimiter = " ve " if lang == "tr-TR" else " and "
        break

    # 5. Title quotes & Year style & Vol/Issue style heuristics from raw XML
    xml_low = independent_xml.lower()
    in_text_connector = "ve" if lang == "tr-TR" else ("&" if "&" in bib_delimiter else "and")
    et_al_term = "vd." if lang == "tr-TR" else "et al."

    title_quotes = "none"
    if 'variable="title"' in xml_low and 'quotes="true"' in xml_low:
        title_quotes = "double_comma"

    # Check if journal style is RSC / Nature / Vancouver / IEEE / APA
    pname_low = (parent_name + " " + title).lower()
    include_doi = 'variable="doi"' in xml_low

    if "royal-society-of-chemistry" in pname_low or "royal society of chemistry" in pname_low:
        category = "numeric"
        numeric_wrapper = "superscript"
        author_format = "initials_surname"
        bib_delimiter = " and "
        year_style = "end_plain"
        title_quotes = "none"
        vol_issue_style = "vol_paren"
    elif "vancouver" in pname_low or "ama" in pname_low or "national-library-of-medicine" in pname_low:
        category = "numeric"
        year_style = "end_plain"
        vol_issue_style = "vancouver"
    elif "ieee" in pname_low:
        category = "numeric"
        numeric_wrapper = "bracket"
        author_format = "initials_surname"
        year_style = "end_plain"
        title_quotes = "double_comma"
        vol_issue_style = "ieee"
    elif category == "numeric":
        year_style = "end_plain"
        vol_issue_style = "vol_paren"
    else:
        year_style = "paren_dot"
        vol_issue_style = "vol_paren"

    return CustomStyleConfig(
        style_id=style_id,
        name=title,
        institution=parent_name or title,
        language=lang,
        category=category,
        author_format=author_format,
        bib_delimiter=bib_delimiter,
        in_text_connector=in_text_connector,
        et_al_term=et_al_term,
        year_style=year_style,
        title_quotes=title_quotes,
        vol_issue_style=vol_issue_style,
        numeric_wrapper=numeric_wrapper,
        include_doi=include_doi,
    )


CROSSREF_JOURNALS_API = "https://api.crossref.org/journals"

PUBLISHER_CSL_MAP: List[Tuple[str, str, str]] = [
    ("elsevier", "elsevier-with-titles", "Elsevier (numeric, with titles)"),
    ("springer", "springer-basic-brackets", "Springer - Basic (numeric, brackets)"),
    ("nature", "nature", "Nature"),
    ("royal society of chemistry", "royal-society-of-chemistry", "Royal Society of Chemistry"),
    ("american chemical society", "american-chemical-society", "American Chemical Society"),
    ("mdpi", "mdpi", "MDPI"),
    ("frontiers", "frontiers", "Frontiers"),
    ("ieee", "ieee", "IEEE"),
    ("institute of electrical", "ieee", "IEEE"),
    ("wiley", "american-medical-association", "Wiley / AMA"),
    ("taylor & francis", "taylor-and-francis-national-library-of-medicine", "Taylor & Francis (NLM)"),
    ("informa", "taylor-and-francis-national-library-of-medicine", "Taylor & Francis (NLM)"),
    ("sage", "sage-vancouver", "SAGE - Vancouver"),
    ("oxford university press", "oxford-university-press-scimed-numeric", "Oxford University Press"),
    ("cambridge university press", "harvard-cite-them-right", "Cambridge University Press"),
    ("plos", "plos", "PLOS"),
    ("public library of science", "plos", "PLOS"),
    ("american medical association", "american-medical-association", "AMA"),
    ("bmj", "bmj", "BMJ"),
    ("lancet", "the-lancet", "The Lancet"),
    ("cell press", "cell", "Cell"),
    ("dergipark", "apa", "APA 7th Edition"),
    ("tübitak", "apa", "TÜBİTAK / APA"),
    ("tubitak", "apa", "TÜBİTAK / APA"),
]


def _search_crossref_journal(query: str) -> Optional[Dict[str, str]]:
    """Query Crossref Journals API + OpenAlex Sources API (250,000+ journals & ISO abbreviations)."""
    try:
        r = requests.get(
            CROSSREF_JOURNALS_API,
            params={"query": query, "rows": 5},
            timeout=TIMEOUT,
            headers={"User-Agent": "RefAcademia/2.0 (mailto:refacademia@example.org)"},
        )
        if r.status_code == 200:
            items = (r.json().get("message") or {}).get("items") or []
            if items:
                q_low = query.lower().strip()
                best = items[0]
                for it in items:
                    t = (it.get("title") or "").strip()
                    if t.lower() == q_low:
                        best = it
                        break
                issns = best.get("ISSN") or []
                return {
                    "title": (best.get("title") or "").strip(),
                    "publisher": (best.get("publisher") or "").strip(),
                    "issn": issns[0] if issns else "",
                }
    except Exception:
        pass

    # Fallback: OpenAlex Sources API (handles ISO abbreviations like 'Comput Biol Med', 'J Biol Chem')
    try:
        r2 = requests.get(
            "https://api.openalex.org/sources",
            params={"search": query, "per-page": 3},
            timeout=TIMEOUT,
            headers={"User-Agent": "RefAcademia/2.0 (mailto:refacademia@example.org)"},
        )
        if r2.status_code == 200:
            results = r2.json().get("results") or []
            if results:
                top = results[0]
                return {
                    "title": (top.get("display_name") or "").strip(),
                    "publisher": (top.get("host_organization_name") or "").strip(),
                    "issn": (top.get("issn_l") or "").strip(),
                }
    except Exception:
        pass
    return None


def _match_publisher_csl(publisher: str) -> Tuple[str, str]:
    p_low = (publisher or "").lower()
    for kw, slug, label in PUBLISHER_CSL_MAP:
        if kw in p_low:
            return slug, label
    return "apa", publisher or "APA 7th Edition"


def fetch_and_integrate_journal_style(query: str) -> Dict[str, Any]:
    """
    Search the official CSL / Zotero Style Repository (10,000+ styles) AND Crossref Journals API
    (100,000+ journals) for any journal or institution style (including abbreviations like 'Comput Biol Med'
    or niche/new journals), resolve its parent/publisher official .csl, and register it dynamically.
    """
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Lütfen bir dergi veya kurum adı yazın (örn. Computers in Biology and Medicine)."}

    slug = _slugify_journal(q)
    style_id = f"journal_{slug.replace('-', '_')}"

    # 1. Try direct hit on official CSL repo (independent or dependent)
    csl_xml = _fetch_text(f"{CSL_RAW_BASE}/{slug}.csl")
    source_url = f"{CSL_RAW_BASE}/{slug}.csl"
    is_dependent = False

    if not csl_xml:
        csl_xml = _fetch_text(f"{CSL_RAW_BASE}/dependent/{slug}.csl")
        if csl_xml:
            source_url = f"{CSL_RAW_BASE}/dependent/{slug}.csl"
            is_dependent = True

    # 2. If not direct hit, search Zotero Style Repository
    candidates: List[Dict[str, str]] = []
    if not csl_xml:
        candidates = _search_zotero_style_slugs(q, limit=6)
        for cand in candidates:
            c_slug = cand["slug"]
            xml_try = _fetch_text(f"{CSL_RAW_BASE}/{c_slug}.csl")
            if xml_try:
                slug = c_slug
                style_id = f"journal_{slug.replace('-', '_')}"
                csl_xml = xml_try
                source_url = f"{CSL_RAW_BASE}/{c_slug}.csl"
                is_dependent = False
                break
            xml_try = _fetch_text(f"{CSL_RAW_BASE}/dependent/{c_slug}.csl")
            if xml_try:
                slug = c_slug
                style_id = f"journal_{slug.replace('-', '_')}"
                csl_xml = xml_try
                source_url = f"{CSL_RAW_BASE}/dependent/{c_slug}.csl"
                is_dependent = True
                break

    # 3. Crossref Journals API fallback (resolves abbreviations, variants, and 100,000+ journals via official title & publisher)
    cr_meta: Optional[Dict[str, str]] = None
    if not csl_xml:
        cr_meta = _search_crossref_journal(q)
        if cr_meta and cr_meta.get("title"):
            cr_title = cr_meta["title"]
            cr_slug = _slugify_journal(cr_title)
            for try_url, dep in (
                (f"{CSL_RAW_BASE}/{cr_slug}.csl", False),
                (f"{CSL_RAW_BASE}/dependent/{cr_slug}.csl", True),
            ):
                xml_try = _fetch_text(try_url)
                if xml_try:
                    slug = cr_slug
                    style_id = f"journal_{slug.replace('-', '_')}"
                    csl_xml = xml_try
                    source_url = try_url
                    is_dependent = dep
                    break
            # 4. If still not in CSL repo individually, fetch the official Publisher's CSL stylesheet
            if not csl_xml:
                pub_slug, pub_label = _match_publisher_csl(cr_meta.get("publisher", ""))
                pub_xml = _fetch_text(f"{CSL_RAW_BASE}/{pub_slug}.csl") or _fetch_text(f"{CSL_RAW_BASE}/apa.csl")
                if pub_xml:
                    slug = cr_slug
                    style_id = f"journal_{slug.replace('-', '_')}"
                    csl_xml = pub_xml
                    source_url = f"{CSL_RAW_BASE}/{pub_slug}.csl"
                    is_dependent = False
                    cr_meta["publisher_label"] = pub_label

    if not csl_xml:
        return {
            "ok": False,
            "error": f"'{q}' için CSL / Zotero ve Crossref dergi veritabanlarında eşleşen kayıt bulunamadı. Dergi adını kontrol edip tekrar deneyin.",
            "candidates": candidates,
        }

    # 3. Parse info & follow independent-parent if dependent (e.g. analytical-methods -> royal-society-of-chemistry)
    ns = {"csl": "http://purl.org/net/xbiblio/csl"}
    root = ET.fromstring(csl_xml)
    title_el = root.find(".//csl:info/csl:title", ns)
    official_title = (cr_meta["title"] if (cr_meta and cr_meta.get("title")) else ((title_el.text or q).strip() if title_el is not None else q))
    issn_el = root.find(".//csl:info/csl:issn", ns) or root.find(".//csl:info/csl:eissn", ns)
    issn = (issn_el.text.strip() if (issn_el is not None and issn_el.text) else "") or (cr_meta.get("issn", "") if cr_meta else "")

    independent_xml = csl_xml
    parent_slug = ""
    parent_title = (cr_meta.get("publisher_label") or cr_meta.get("publisher", "")) if cr_meta else ""
    for link in root.findall(".//csl:info/csl:link", ns):
        if link.attrib.get("rel") == "independent-parent":
            parent_href = link.attrib.get("href", "")
            parent_slug = parent_href.rstrip("/").split("/")[-1]
            if parent_slug:
                p_xml = _fetch_text(f"{CSL_RAW_BASE}/{parent_slug}.csl")
                if p_xml:
                    independent_xml = p_xml
                    p_root = ET.fromstring(p_xml)
                    pt_el = p_root.find(".//csl:info/csl:title", ns)
                    parent_title = (pt_el.text or parent_slug).strip() if pt_el is not None else parent_slug
            break

    # 4. Build CustomStyleConfig & live preview
    cfg = _parse_csl_xml_to_config(style_id, official_title, independent_xml, parent_title)
    prev = preview_custom_style(cfg)

    # 5. Register dynamically in STYLE_CATALOG & DYNAMIC_STYLES
    desc_parent = f" (Temel stil: {parent_title})" if parent_title else ""
    STYLE_CATALOG[style_id] = {
        "id": style_id,
        "name": official_title,
        "category": cfg.category,
        "description": f"Resmi CSL dergi stili{desc_parent}: {prev['article']}",
        "example_in_text": f"{prev['in_text_single']} / {prev['in_text_two']}",
        "dynamic": "true",
    }
    DYNAMIC_STYLES[style_id] = {
        "config": cfg,
        "csl_xml": csl_xml,
        "independent_csl_xml": independent_xml,
        "slug": slug,
        "parent_slug": parent_slug,
        "parent_title": parent_title,
        "issn": issn,
        "source_url": source_url,
        "preview": prev,
    }

    return {
        "ok": True,
        "style_id": style_id,
        "slug": slug,
        "name": official_title,
        "parent_title": parent_title,
        "issn": issn,
        "category": cfg.category,
        "source_url": source_url,
        "config": cfg.model_dump(),
        "preview": prev,
        "endnote_guide": generate_endnote_style_guide(cfg),
    }


def integrate_imported_style_file(filename: str, content_bytes: bytes) -> Dict[str, Any]:
    """Import a user-supplied .csl (Zotero/Mendeley), .ens (EndNote), or .json style file as an active target format."""
    fname = (filename or "imported_style.csl").strip()
    low = fname.lower()
    if not content_bytes:
        return {"ok": False, "error": "Yüklenen stil dosyası boş."}

    base_stem = re.sub(r"\.(?:csl|ens|xml|json)$", "", fname, flags=re.IGNORECASE).strip()
    slug = _slugify_journal(base_stem)
    style_id = f"journal_imported_{slug.replace('-', '_')}"

    # 1. EndNote Output Style (.ens): match official CSL by journal name first, else infer from .ens template bytes
    if low.endswith(".ens"):
        clean_query = re.sub(r"[_\-]+", " ", base_stem).strip()
        fetched = fetch_and_integrate_journal_style(clean_query)
        if fetched.get("ok"):
            fetched["imported_from"] = fname
            return fetched
        # Fallback: inspect ASCII/UTF-8 template strings inside .ens binary
        raw_txt = content_bytes.decode("latin-1", errors="ignore")
        is_numeric = ("Bibliography Number" in raw_txt) or bool(re.search(r"\[\s*Bibliography Number\s*\]", raw_txt))
        num_wrap = "bracket" if "[Bibliography Number]" in raw_txt else ("paren" if "(Bibliography Number)" in raw_txt else "superscript")
        cfg = CustomStyleConfig(
            style_id=style_id,
            name=clean_query or base_stem,
            institution=f"EndNote Stil Dosyası ({fname})",
            language="en-US",
            category="numeric" if is_numeric else "author-date",
            author_format="surname_initials",
            bib_delimiter=", ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="end_plain" if is_numeric else "paren_dot",
            title_quotes="none",
            vol_issue_style="vancouver" if is_numeric else "vol_paren",
            numeric_wrapper=num_wrap,
            include_doi="DOI" in raw_txt,
        )
        from .csl_exporter import generate_csl_xml
        csl_xml = generate_csl_xml(cfg)
        official_title = cfg.name
        parent_title = f"EndNote (.ens): {fname}"
        prev = preview_custom_style(cfg)
        STYLE_CATALOG[style_id] = {
            "id": style_id,
            "name": official_title,
            "category": cfg.category,
            "description": f"İçe aktarılan EndNote stili ({fname}): {prev['article']}",
            "example_in_text": f"{prev['in_text_single']} / {prev['in_text_two']}",
            "dynamic": "true",
        }
        DYNAMIC_STYLES[style_id] = {
            "config": cfg,
            "csl_xml": csl_xml,
            "independent_csl_xml": csl_xml,
            "slug": slug,
            "parent_slug": "",
            "parent_title": parent_title,
            "issn": "",
            "source_url": f"uploaded:{fname}",
            "preview": prev,
        }
        return {
            "ok": True,
            "style_id": style_id,
            "slug": slug,
            "name": official_title,
            "parent_title": parent_title,
            "issn": "",
            "category": cfg.category,
            "config": cfg.model_dump(),
            "preview": prev,
            "endnote_guide": generate_endnote_style_guide(cfg),
        }

    try:
        text = content_bytes.decode("utf-8", errors="replace").strip()
    except Exception as exc:
        return {"ok": False, "error": f"Dosya okunamadı: {exc}"}

    if not text:
        return {"ok": False, "error": "Yüklenen stil dosyası boş."}

    if low.endswith(".json"):
        import json as _json
        try:
            raw = _json.loads(text)
            cfg = CustomStyleConfig(**raw)
            cfg.style_id = style_id
        except Exception as exc:
            return {"ok": False, "error": f"Geçersiz JSON stil profili: {exc}"}
        from .csl_exporter import generate_csl_xml
        csl_xml = generate_csl_xml(cfg)
        official_title = cfg.name or base_stem
        parent_title = cfg.institution or "İçe Aktarılan Profil"
    else:
        if "<style" not in text:
            return {"ok": False, "error": "Geçerli bir CSL (.csl / XML) stil dosyası değil."}
        try:
            ns = {"csl": "http://purl.org/net/xbiblio/csl"}
            root = ET.fromstring(text)
            title_el = root.find(".//csl:info/csl:title", ns)
            official_title = (title_el.text or base_stem).strip() if title_el is not None else base_stem
            independent_xml = text
            parent_title = "İçe Aktarılan CSL"
            for link in root.findall(".//csl:info/csl:link", ns):
                if link.attrib.get("rel") == "independent-parent":
                    p_slug = link.attrib.get("href", "").rstrip("/").split("/")[-1]
                    if p_slug:
                        p_xml = _fetch_text(f"{CSL_RAW_BASE}/{p_slug}.csl")
                        if p_xml:
                            independent_xml = p_xml
                            parent_title = p_slug
                    break
            cfg = _parse_csl_xml_to_config(style_id, official_title, independent_xml, parent_title)
            csl_xml = independent_xml
        except Exception as exc:
            return {"ok": False, "error": f"CSL dosyası ayrıştırılamadı: {exc}"}

    prev = preview_custom_style(cfg)
    STYLE_CATALOG[style_id] = {
        "id": style_id,
        "name": official_title,
        "category": cfg.category,
        "description": f"İçe aktarılan hedef stil ({fname}): {prev['article']}",
        "example_in_text": f"{prev['in_text_single']} / {prev['in_text_two']}",
        "dynamic": "true",
    }
    DYNAMIC_STYLES[style_id] = {
        "config": cfg,
        "csl_xml": csl_xml,
        "independent_csl_xml": csl_xml,
        "slug": slug,
        "parent_slug": "",
        "parent_title": parent_title,
        "issn": "",
        "source_url": f"uploaded:{fname}",
        "preview": prev,
    }

    return {
        "ok": True,
        "style_id": style_id,
        "slug": slug,
        "name": official_title,
        "parent_title": parent_title,
        "issn": "",
        "category": cfg.category,
        "config": cfg.model_dump(),
        "preview": prev,
        "endnote_guide": generate_endnote_style_guide(cfg),
    }


def format_dynamic_reference(ref: ReferenceItem, style_id: str, index: int = 1) -> str:
    """Format a ReferenceItem using a dynamically fetched journal style."""
    entry = DYNAMIC_STYLES.get(style_id)
    if not entry:
        return ref.raw_text
    cfg: CustomStyleConfig = entry["config"]

    clean_authors = [a for a in ref.authors if a and a.lower() not in ("et al", "et al.", "vd", "vd.")]
    formatted_a: List[str] = []
    for a in clean_authors:
        surname, initials, given = _parse_author_parts(a)
        if cfg.author_format == "surname_full":
            formatted_a.append(f"{surname}, {given}".strip(", "))
        elif cfg.author_format == "surname_compact":
            formatted_a.append(f"{surname} {''.join(initials)}".strip())
        elif cfg.author_format == "initials_surname":
            init_str = " ".join(f"{i}." for i in initials)
            formatted_a.append(f"{init_str} {surname}".strip())
        else:
            init_str = " ".join(f"{i}." for i in initials)
            formatted_a.append(f"{surname}, {init_str}".strip(", "))

    if not formatted_a:
        authors = "Anonim"
    elif len(formatted_a) == 1:
        authors = formatted_a[0]
    elif cfg.bib_delimiter in (" ve ", ", & ", " and ", ", and ", " & "):
        authors = ", ".join(formatted_a[:-1]) + cfg.bib_delimiter + formatted_a[-1]
    else:
        authors = cfg.bib_delimiter.join(formatted_a)

    year = ref.year or "n.d."
    title = (ref.title or "Başlıksız Çalışma").rstrip(".")
    journal = (ref.journal or "").rstrip(".")
    vol = ref.volume
    iss = ref.issue
    pages = ref.pages
    doi = ref.doi.strip() if ref.doi else ""

    prefix = f"[{index}] " if (cfg.category == "numeric" and cfg.numeric_wrapper == "bracket") else (f"{index}. " if cfg.category == "numeric" else "")

    # Royal Society of Chemistry / Analytical Methods style: 1. J. M. Adams and S. Cory, Oncogene, 2007, 26, 1324-1337.
    if "royal society of chemistry" in (entry.get("parent_title") or "").lower():
        parts = [f"{prefix}{authors},"]
        if journal:
            parts.append(f"{journal},")
        parts.append(f"{year},")
        if vol:
            parts.append(f"{vol}{',' if pages else '.'}")
        if pages:
            parts.append(f"{pages}.")
        elif not vol:
            parts[-1] = parts[-1].rstrip(",") + "."
        if doi and cfg.include_doi:
            parts.append(f"DOI: {doi}.")
        return " ".join(parts).replace("..", ".")

    # Generic dynamic style formatting based on parsed CSL config
    if cfg.title_quotes == "double_comma":
        t_str = f'"{title}",'
    elif cfg.title_quotes == "double_dot":
        t_str = f'"{title}".'
    elif cfg.title_quotes == "single":
        t_str = f"'{title}',"
    else:
        t_str = f"{title}."

    if cfg.vol_issue_style == "vancouver":
        j_str = f"{journal}. {year}" + (f";{vol}" if vol else "") + (f"({iss})" if iss else "") + (f":{pages}" if pages else "") + "."
    elif cfg.vol_issue_style == "ieee":
        segs = [s for s in [journal, f"vol. {vol}" if vol else "", f"no. {iss}" if iss else "", f"pp. {pages}" if pages else "", year] if s]
        j_str = ", ".join(segs) + "."
    elif cfg.vol_issue_style == "slash":
        j_str = f"{journal}" + (f" {vol}/{iss}" if (vol and iss) else (f" {vol}" if vol else "")) + f" ({year})" + (f", {pages}" if pages else "") + "."
    else:
        j_str = journal
        if vol:
            j_str += f", {vol}"
            if iss:
                j_str += f" ({iss})" if cfg.vol_issue_style == "vol_space_paren" else f"({iss})"
        if pages:
            j_str += f", {pages}"
        if j_str:
            j_str += "."

    a_end = authors if authors.endswith(".") else f"{authors}."
    if cfg.year_style == "paren_dot":
        res = f"{prefix}{authors} ({year}). {t_str} {j_str}".strip()
    elif cfg.year_style == "plain_dot":
        res = f"{prefix}{a_end} {year}. {t_str} {j_str}".strip()
    elif cfg.year_style == "end_paren":
        res = f"{prefix}{a_end} {t_str} {j_str.rstrip('.')} ({year}).".strip()
    else:
        res = f"{prefix}{a_end} {t_str} {j_str}".strip()

    if doi and cfg.include_doi:
        res += f" https://doi.org/{doi}"
    return res.replace("..", ".")


def format_dynamic_in_text(ref: ReferenceItem, index: int, style_id: str) -> str:
    """Format an in-text citation using a dynamically fetched journal style."""
    entry = DYNAMIC_STYLES.get(style_id)
    if not entry:
        return f"[{index}]"
    cfg: CustomStyleConfig = entry["config"]
    super_digits = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
    if cfg.category == "numeric":
        if cfg.numeric_wrapper == "superscript":
            return str(index).translate(super_digits)
        if cfg.numeric_wrapper == "paren":
            return f"({index})"
        return f"[{index}]"

    clean_authors = [a for a in ref.authors if a and a.lower() not in ("et al", "et al.", "vd", "vd.")]
    surnames = [_parse_author_parts(a)[0] for a in clean_authors] or ["Anonim"]
    year = ref.year or "n.d."
    if len(surnames) == 1:
        a_str = surnames[0]
    elif len(surnames) == 2:
        a_str = f"{surnames[0]} {cfg.in_text_connector} {surnames[1]}"
    else:
        a_str = f"{surnames[0]} {cfg.et_al_term}"
    return f"({a_str}, {year})"
