from __future__ import annotations

import json
import re
from typing import Dict, List
from xml.sax.saxutils import escape as xml_escape

from pydantic import BaseModel

from .models import ReferenceItem
from .styles import _parse_author_parts


class CustomStyleConfig(BaseModel):
    style_id: str = "kurumsal-stil"
    name: str = "Kurumsal Atıf Stili"
    institution: str = "Üniversite / Kurum Adı"
    language: str = "tr-TR"  # tr-TR | en-US
    category: str = "author-date"  # author-date | numeric
    author_format: str = "surname_initials"  # surname_initials | surname_full | surname_compact | initials_surname
    bib_delimiter: str = ", "  # ", " | " ve " | ", & " | " - "
    in_text_connector: str = "ve"  # ve | & | and
    et_al_term: str = "vd."  # vd. | et al.
    year_style: str = "plain_dot"  # plain_dot | paren_dot | end_paren | end_plain
    title_quotes: str = "double_comma"  # none | double_comma | double_dot | single
    vol_issue_style: str = "vol_space_paren"  # vol_space_paren | vol_paren | vancouver | slash | ieee
    numeric_wrapper: str = "bracket"  # bracket | paren | superscript
    include_doi: bool = False


def _slugify(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = (text or "kurumsal-stil").translate(tr_map).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "kurumsal-stil"


def preset_config_for_builtin(style_id: str) -> CustomStyleConfig:
    """Return a CustomStyleConfig matching one of RefSuite's built-in styles."""
    presets: Dict[str, CustomStyleConfig] = {
        "tubitak": CustomStyleConfig(
            style_id="tubitak-ardeb",
            name="TÜBİTAK (ARDEB Proje Sonuç Raporu)",
            institution="TÜBİTAK",
            language="tr-TR",
            category="author-date",
            author_format="surname_initials",
            bib_delimiter=", ",
            in_text_connector="ve",
            et_al_term="vd.",
            year_style="plain_dot",
            title_quotes="double_comma",
            vol_issue_style="vol_space_paren",
            include_doi=False,
        ),
        "apa7": CustomStyleConfig(
            style_id="apa-7th-edition",
            name="APA 7th Edition",
            institution="American Psychological Association",
            language="en-US",
            category="author-date",
            author_format="surname_initials",
            bib_delimiter=", & ",
            in_text_connector="&",
            et_al_term="et al.",
            year_style="paren_dot",
            title_quotes="none",
            vol_issue_style="vol_paren",
            include_doi=True,
        ),
        "apa7_tr": CustomStyleConfig(
            style_id="apa-7-turkce",
            name="APA 7 (Türkçe - ve/vd.)",
            institution="Türkçe Akademik Standart",
            language="tr-TR",
            category="author-date",
            author_format="surname_initials",
            bib_delimiter=" ve ",
            in_text_connector="ve",
            et_al_term="vd.",
            year_style="paren_dot",
            title_quotes="none",
            vol_issue_style="vol_paren",
            include_doi=True,
        ),
        "vancouver": CustomStyleConfig(
            style_id="vancouver-icmje",
            name="Vancouver (ICMJE)",
            institution="ICMJE",
            language="en-US",
            category="numeric",
            author_format="surname_compact",
            bib_delimiter=", ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="end_plain",
            title_quotes="none",
            vol_issue_style="vancouver",
            numeric_wrapper="paren",
            include_doi=True,
        ),
        "ieee": CustomStyleConfig(
            style_id="ieee",
            name="IEEE",
            institution="IEEE",
            language="en-US",
            category="numeric",
            author_format="initials_surname",
            bib_delimiter=", and ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="end_plain",
            title_quotes="double_comma",
            vol_issue_style="ieee",
            numeric_wrapper="bracket",
            include_doi=True,
        ),
        "harvard": CustomStyleConfig(
            style_id="harvard",
            name="Harvard",
            institution="Harvard Author-Date",
            language="en-US",
            category="author-date",
            author_format="surname_initials",
            bib_delimiter=" and ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="paren_dot",
            title_quotes="single",
            vol_issue_style="vol_paren",
            include_doi=True,
        ),
        "mla9": CustomStyleConfig(
            style_id="mla-9",
            name="MLA 9th Edition",
            institution="Modern Language Association",
            language="en-US",
            category="author-date",
            author_format="surname_full",
            bib_delimiter=", and ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="end_plain",
            title_quotes="double_dot",
            vol_issue_style="ieee",
            include_doi=True,
        ),
        "chicago": CustomStyleConfig(
            style_id="chicago-author-date",
            name="Chicago (Author-Date)",
            institution="University of Chicago Press",
            language="en-US",
            category="author-date",
            author_format="surname_full",
            bib_delimiter=", and ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="plain_dot",
            title_quotes="double_dot",
            vol_issue_style="vol_space_paren",
            include_doi=True,
        ),
        "ama": CustomStyleConfig(
            style_id="ama-11",
            name="AMA 11th Edition",
            institution="American Medical Association",
            language="en-US",
            category="numeric",
            author_format="surname_compact",
            bib_delimiter=", ",
            in_text_connector="and",
            et_al_term="et al.",
            year_style="end_plain",
            title_quotes="none",
            vol_issue_style="vancouver",
            numeric_wrapper="superscript",
            include_doi=True,
        ),
        "nature": CustomStyleConfig(
            style_id="nature",
            name="Nature",
            institution="Nature Portfolio",
            language="en-US",
            category="numeric",
            author_format="surname_initials",
            bib_delimiter=" & ",
            in_text_connector="&",
            et_al_term="et al.",
            year_style="end_paren",
            title_quotes="none",
            vol_issue_style="vol_paren",
            numeric_wrapper="superscript",
            include_doi=False,
        ),
        "isnad": CustomStyleConfig(
            style_id="isnad-2",
            name="İSNAD 2. Edisyon",
            institution="İSNAD Atıf Sistemi",
            language="tr-TR",
            category="author-date",
            author_format="surname_full",
            bib_delimiter=" - ",
            in_text_connector="ve",
            et_al_term="vd.",
            year_style="end_paren",
            title_quotes="double_dot",
            vol_issue_style="slash",
            include_doi=True,
        ),
    }
    return presets.get(style_id, presets["tubitak"])


def preview_custom_style(cfg: CustomStyleConfig) -> Dict[str, str]:
    """Generate live preview strings (in-text, article, book) for any CustomStyleConfig."""

    def fmt_author(surname: str, given: str, initials: List[str]) -> str:
        if cfg.author_format == "surname_full":
            return f"{surname}, {given}"
        if cfg.author_format == "surname_compact":
            return f"{surname} {''.join(initials)}"
        if cfg.author_format == "initials_surname":
            return f"{' '.join(i + '.' for i in initials)} {surname}"
        return f"{surname}, {' '.join(i + '.' for i in initials)}"

    def join_authors(items: List[str]) -> str:
        if len(items) == 1:
            return items[0]
        if cfg.bib_delimiter in (" ve ", ", & ", " and ", ", and ", " & "):
            return ", ".join(items[:-1]) + cfg.bib_delimiter + items[-1]
        return cfg.bib_delimiter.join(items)

    # In-text preview
    if cfg.category == "numeric":
        if cfg.numeric_wrapper == "paren":
            in_text_1, in_text_2, in_text_3 = "(1)", "(2)", "(1, 2)"
        elif cfg.numeric_wrapper == "superscript":
            in_text_1, in_text_2, in_text_3 = "¹", "²", "¹˒²"
        else:
            in_text_1, in_text_2, in_text_3 = "[1]", "[2]", "[1], [2]"
    else:
        in_text_1 = "(YazarX, 2023)"
        in_text_2 = f"(YazarX {cfg.in_text_connector} YazarY, 2024)"
        in_text_3 = f"(YazarZ {cfg.et_al_term}, 2025)"

    # Article preview
    a_list = [
        fmt_author("YazarX", "AdX", ["A"]),
        fmt_author("YazarY", "AdY", ["B"]),
    ]
    a_str = join_authors(a_list)
    title_raw = "Akademik makalelerde otomatik atıf doğrulama yöntemleri"
    if cfg.title_quotes == "double_comma":
        t_str = f'"{title_raw}",'
    elif cfg.title_quotes == "double_dot":
        t_str = f'"{title_raw}".'
    elif cfg.title_quotes == "single":
        t_str = f"'{title_raw}',"
    else:
        t_str = f"{title_raw}."

    journal = "Örnek Akademik Dergi"
    if cfg.vol_issue_style == "vol_space_paren":
        j_str = f"{journal}, 12 (3), 45-60."
    elif cfg.vol_issue_style == "vol_paren":
        j_str = f"{journal}, 12(3), 45-60."
    elif cfg.vol_issue_style == "vancouver":
        j_str = f"{journal}. 2024;12(3):45-60."
    elif cfg.vol_issue_style == "slash":
        j_str = f"{journal} 12/3 (2024), 45-60."
    else:
        j_str = f"{journal}, vol. 12, no. 3, pp. 45-60, 2024."

    prefix = "1. " if (cfg.category == "numeric" and cfg.numeric_wrapper != "bracket") else ("[1] " if cfg.category == "numeric" else "")
    a_end = a_str if a_str.endswith(".") else f"{a_str}."

    if cfg.year_style == "paren_dot":
        article = f"{prefix}{a_str} (2024). {t_str} {j_str}"
        book = f"{prefix}{fmt_author('YazarZ', 'AdZ', ['C'])} (2022). Örnek Akademik Kitap (2. Basım). Şehir: Örnek Yayınevi."
    elif cfg.year_style == "plain_dot":
        article = f"{prefix}{a_end} 2024. {t_str} {j_str}"
        book = f"{prefix}{fmt_author('YazarZ', 'AdZ', ['C'])}. 2022. Örnek Akademik Kitap (2. Basım). Şehir: Örnek Yayınevi."
    elif cfg.year_style == "end_paren":
        if cfg.vol_issue_style == "slash":
            article = f"{prefix}{a_end} {t_str} {j_str}"
        else:
            article = f"{prefix}{a_end} {t_str} {journal}, 12, 45-60 (2024)."
        book = f"{prefix}{fmt_author('YazarZ', 'AdZ', ['C'])}. Örnek Akademik Kitap. Şehir: Örnek Yayınevi (2022)."
    else:
        article = f"{prefix}{a_end} {t_str} {j_str}"
        book = f"{prefix}{fmt_author('YazarZ', 'AdZ', ['C'])}. Örnek Akademik Kitap. Şehir: Örnek Yayınevi, 2022."

    if cfg.include_doi:
        article += " https://doi.org/10.0000/ornek.2024.001"

    return {
        "in_text_single": in_text_1,
        "in_text_two": in_text_2,
        "in_text_multi": in_text_3,
        "article": article.replace("..", "."),
        "book": book.replace("..", "."),
    }


def generate_csl_xml(cfg: CustomStyleConfig) -> str:
    """Generate a valid CSL 1.0.2 XML file compatible with Zotero, Mendeley, and Pandoc."""
    slug = _slugify(cfg.style_id or cfg.name)
    title_xml = xml_escape(cfg.name or "Kurumsal Atıf Stili")
    inst_xml = xml_escape(cfg.institution or "RefSuite")
    lang = cfg.language if cfg.language in ("tr-TR", "en-US") else "tr-TR"
    csl_class = "in-text"
    cat_format = "numeric" if cfg.category == "numeric" else "author-date"

    # Author name attributes
    if cfg.author_format == "surname_full":
        name_attrs = 'name-as-sort-order="first" sort-separator=", "'
    elif cfg.author_format == "surname_compact":
        name_attrs = 'name-as-sort-order="all" sort-separator=" " initialize-with=""'
    elif cfg.author_format == "initials_surname":
        name_attrs = 'initialize-with=". "'
    else:
        name_attrs = 'name-as-sort-order="all" sort-separator=", " initialize-with=". "'

    # Delimiter / and attribute
    and_attr = ""
    delim_attr = 'delimiter=", "'
    if cfg.bib_delimiter == " - ":
        delim_attr = 'delimiter=" - "'
    elif "&" in cfg.bib_delimiter:
        and_attr = ' and="symbol"'
    elif "ve" in cfg.bib_delimiter or "and" in cfg.bib_delimiter:
        and_attr = ' and="text"'

    in_text_and = 'and="symbol"' if cfg.in_text_connector == "&" else 'and="text"'
    et_al_xml = xml_escape(cfg.et_al_term or ("vd." if lang == "tr-TR" else "et al."))
    and_term = xml_escape(cfg.in_text_connector if cfg.in_text_connector != "&" else ("ve" if lang == "tr-TR" else "and"))

    # Citation layout
    if cfg.category == "numeric":
        if cfg.numeric_wrapper == "paren":
            cit_layout = '<layout prefix="(" suffix=")" delimiter=", "><text variable="citation-number"/></layout>'
        elif cfg.numeric_wrapper == "superscript":
            cit_layout = '<layout vertical-align="sup" delimiter=","><text variable="citation-number"/></layout>'
        else:
            cit_layout = '<layout prefix="[" suffix="]" delimiter=", "><text variable="citation-number"/></layout>'
        cit_block = f"""  <citation collapse="citation-number">
    <sort>
      <key variable="citation-number"/>
    </sort>
    {cit_layout}
  </citation>"""
    else:
        cit_block = f"""  <citation et-al-min="3" et-al-use-first="1" disambiguate-add-year-suffix="true" collapse="year">
    <layout prefix="(" suffix=")" delimiter="; ">
      <group delimiter=", ">
        <names variable="author">
          <name form="short" {in_text_and} delimiter=", "/>
          <substitute>
            <names variable="editor"/>
            <text variable="title"/>
          </substitute>
        </names>
        <date variable="issued">
          <date-part name="year"/>
        </date>
      </group>
    </layout>
  </citation>"""

    # Title formatting in bibliography
    if cfg.title_quotes == "double_comma":
        title_node = '<text variable="title" quotes="true" suffix=", "/>'
    elif cfg.title_quotes == "double_dot":
        title_node = '<text variable="title" quotes="true" suffix=". "/>'
    elif cfg.title_quotes == "single":
        title_node = '<text variable="title" prefix="&#8216;" suffix="&#8217;, "/>'
    else:
        title_node = '<text variable="title" suffix=". "/>'

    # Year & Journal formatting
    if cfg.year_style == "paren_dot":
        year_before_title = '<date variable="issued" prefix=" (" suffix="). "><date-part name="year"/></date>'
        year_after_journal = ""
    elif cfg.year_style == "plain_dot":
        year_before_title = '<date variable="issued" prefix=" " suffix=". "><date-part name="year"/></date>'
        year_after_journal = ""
    elif cfg.year_style == "end_paren":
        year_before_title = ""
        year_after_journal = '<date variable="issued" prefix=" (" suffix=")"><date-part name="year"/></date>'
    else:
        year_before_title = ""
        year_after_journal = '<date variable="issued" prefix=", "><date-part name="year"/></date>'

    if cfg.vol_issue_style == "vol_space_paren":
        vol_block = """<text variable="container-title"/>
          <group prefix=", ">
            <text variable="volume"/>
            <text variable="issue" prefix=" (" suffix=")"/>
          </group>
          <text variable="page" prefix=", "/>"""
    elif cfg.vol_issue_style == "vol_paren":
        vol_block = """<text variable="container-title" font-style="italic"/>
          <group prefix=", ">
            <text variable="volume" font-style="italic"/>
            <text variable="issue" prefix="(" suffix=")"/>
          </group>
          <text variable="page" prefix=", "/>"""
    elif cfg.vol_issue_style == "vancouver":
        vol_block = """<text variable="container-title" suffix=". "/>
          <date variable="issued"><date-part name="year"/></date>
          <group prefix=";">
            <text variable="volume"/>
            <text variable="issue" prefix="(" suffix=")"/>
          </group>
          <text variable="page" prefix=":"/>"""
        year_after_journal = ""
    elif cfg.vol_issue_style == "slash":
        vol_block = """<text variable="container-title" font-style="italic" suffix=" "/>
          <text variable="volume"/>
          <text variable="issue" prefix="/"/>
          <date variable="issued" prefix=" (" suffix=")">
            <date-part name="year"/>
          </date>
          <text variable="page" prefix=", "/>"""
        year_after_journal = ""
    else:
        vol_block = """<text variable="container-title" font-style="italic"/>
          <text variable="volume" prefix=", vol. "/>
          <text variable="issue" prefix=", no. "/>
          <text variable="page" prefix=", pp. "/>"""

    doi_node = '<text variable="DOI" prefix=" https://doi.org/"/>' if cfg.include_doi else ""
    num_prefix = (
        '<text variable="citation-number" prefix="[" suffix="] "/>'
        if (cfg.category == "numeric" and cfg.numeric_wrapper == "bracket")
        else ('<text variable="citation-number" suffix=". "/>' if cfg.category == "numeric" else "")
    )
    bib_sort = (
        ""
        if cfg.category == "numeric"
        else """    <sort>
      <key macro="author"/>
      <key variable="issued"/>
    </sort>"""
    )

    return f"""<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" class="{csl_class}" version="1.0" default-locale="{lang}">
  <info>
    <title>{title_xml}</title>
    <id>http://refacademia.local/styles/{slug}</id>
    <link href="http://refacademia.local/styles/{slug}" rel="self"/>
    <author>
      <name>{inst_xml}</name>
    </author>
    <category citation-format="{cat_format}"/>
    <summary>{title_xml} — RefAcademia Kurumsal Stil Oluşturucu ile Zotero ve Mendeley için dışa aktarıldı.</summary>
    <updated>2026-11-30T12:00:00+00:00</updated>
  </info>
  <locale xml:lang="{lang}">
    <terms>
      <term name="et-al">{et_al_xml}</term>
      <term name="and">{and_term}</term>
    </terms>
  </locale>
  <macro name="author">
    <names variable="author">
      <name {name_attrs} {delim_attr}{and_attr}/>
      <substitute>
        <names variable="editor"/>
        <text variable="title"/>
      </substitute>
    </names>
  </macro>
{cit_block}
  <bibliography hanging-indent="true" entry-spacing="0" line-spacing="1">
{bib_sort}
    <layout suffix=".">
      {num_prefix}<text macro="author" suffix="."/>{year_before_title}
      <choose>
        <if type="book">
          <text variable="title" font-style="italic" suffix=". "/>
          <group delimiter=": ">
            <text variable="publisher-place"/>
            <text variable="publisher"/>
          </group>{year_after_journal}
        </if>
        <else>
          {title_node}{vol_block}{year_after_journal}
        </else>
      </choose>{doi_node}
    </layout>
  </bibliography>
</style>
"""


def generate_endnote_style_guide(cfg: CustomStyleConfig) -> str:
    """Generate an EndNote Output Style blueprint ready for EndNote Style Manager."""
    prev = preview_custom_style(cfg)
    cit_tpl = (
        "[Bibliography Number]"
        if (cfg.category == "numeric" and cfg.numeric_wrapper == "bracket")
        else ("(Bibliography Number)" if cfg.category == "numeric" else "(Author, Year)")
    )
    sort_order = "Order of appearance" if cfg.category == "numeric" else "Author + Year + Title"

    if cfg.year_style == "paren_dot":
        yr_pos = "(Year)."
    elif cfg.year_style == "plain_dot":
        yr_pos = "Year."
    else:
        yr_pos = ""

    if cfg.title_quotes == "double_comma":
        t_tpl = '"Title",'
    elif cfg.title_quotes == "double_dot":
        t_tpl = '"Title".'
    elif cfg.title_quotes == "single":
        t_tpl = "'Title',"
    else:
        t_tpl = "Title."

    if cfg.vol_issue_style == "vol_space_paren":
        j_tpl = "Journal, Volume |(Issue)|, Pages."
    elif cfg.vol_issue_style == "vol_paren":
        j_tpl = "Journal, Volume|(Issue)|, Pages."
    elif cfg.vol_issue_style == "vancouver":
        j_tpl = "Journal. Year;Volume|(Issue)|:Pages."
    elif cfg.vol_issue_style == "slash":
        j_tpl = "Journal Volume|/Issue| (Year), Pages."
    else:
        j_tpl = "Journal, vol. Volume, no. Issue, pp. Pages, Year."

    doi_tpl = " https://doi.org/DOI" if cfg.include_doi else ""
    journal_line = f"Author {yr_pos} {t_tpl} {j_tpl}{doi_tpl}".replace("  ", " ").strip()
    book_line = f"Author {yr_pos} Title. City: Publisher.".replace("  ", " ").strip()

    return f"""====================================================================
EndNote Output Style Şablonu — {cfg.name}
Kurum: {cfg.institution}
====================================================================

EndNote'ta Kurulum (Tools -> Output Styles -> New Style):

1. Citations -> Templates:
   Citation: {cit_tpl}
   Multiple citation separator: ; 

2. Citations -> Author Lists:
   1-2 authors: {cfg.in_text_connector}
   3 or more authors: list first 1 author(s) and abbreviate with: {cfg.et_al_term}

3. Bibliography -> Sort Order:
   {sort_order}

4. Bibliography -> Author Lists:
   Between authors: {cfg.bib_delimiter}

5. Bibliography -> Templates:
   Journal Article:
     {journal_line}

   Book:
     {book_line}

   Web Page:
     Author. "Title". Publisher. URL. Son erişim tarihi: Access Date.

--------------------------------------------------------------------
Canlı Örnek Çıktılar:
  Metin içi (1 yazar):   {prev['in_text_single']}
  Metin içi (2 yazar):   {prev['in_text_two']}
  Metin içi (3+ yazar):  {prev['in_text_multi']}
  Makale Kaynakça:       {prev['article']}
  Kitap Kaynakça:        {prev['book']}
====================================================================
"""


def export_endnote_enw(refs: List[ReferenceItem]) -> str:
    """Export references in EndNote Tagged (.enw) format (direct import into EndNote)."""
    blocks: List[str] = []
    for r in refs:
        etype = (r.entry_type or "article").lower()
        ref_type = "Book" if etype == "book" else ("Web Page" if etype == "website" else "Journal Article")
        lines = [f"%0 {ref_type}"]
        for a in r.authors:
            if a and a.lower() not in ("et al", "et al.", "vd", "vd."):
                lines.append(f"%A {a}")
        if r.year:
            lines.append(f"%D {r.year}")
        if r.title:
            lines.append(f"%T {r.title}")
        if r.journal:
            lines.append(f"%J {r.journal}")
        if r.volume:
            lines.append(f"%V {r.volume}")
        if r.issue:
            lines.append(f"%N {r.issue}")
        if r.pages:
            lines.append(f"%P {r.pages}")
        if r.publisher:
            lines.append(f"%I {r.publisher}")
        if r.doi:
            lines.append(f"%R {r.doi}")
        if r.url:
            lines.append(f"%U {r.url}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def export_csl_json(refs: List[ReferenceItem]) -> str:
    """Export references in CSL-JSON format (native import for Zotero & Mendeley)."""
    out = []
    for idx, r in enumerate(refs, 1):
        etype = (r.entry_type or "article").lower()
        csl_type = "book" if etype == "book" else ("webpage" if etype == "website" else "article-journal")
        authors_csl = []
        for a in r.authors:
            if not a or a.lower() in ("et al", "et al.", "vd", "vd."):
                continue
            surname, initials, given = _parse_author_parts(a)
            authors_csl.append({
                "family": surname,
                "given": given or " ".join(f"{i}." for i in initials),
            })
        item = {
            "id": f"ref-{idx}",
            "type": csl_type,
            "title": r.title or "",
            "author": authors_csl,
        }
        if r.year and r.year.isdigit():
            item["issued"] = {"date-parts": [[int(r.year)]]}
        if r.journal:
            item["container-title"] = r.journal
        if r.volume:
            item["volume"] = r.volume
        if r.issue:
            item["issue"] = r.issue
        if r.pages:
            item["page"] = r.pages
        if r.publisher:
            item["publisher"] = r.publisher
        if r.doi:
            item["DOI"] = r.doi
        if r.url:
            item["URL"] = r.url
        out.append(item)
    return json.dumps(out, ensure_ascii=False, indent=2)
