from __future__ import annotations

import io
from typing import Any, Dict, List

import docx
from docx.shared import Pt, RGBColor


def build_converted_manuscript_docx(
    converted_body: str,
    formatted_references: List[str],
    style_name: str,
) -> bytes:
    """Create a clean Word (.docx) document with converted in-text citations and bibliography."""
    doc = docx.Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)

    title_p = doc.add_heading(f"Dönüştürülmüş Makale ({style_name})", level=1)
    title_p.runs[0].font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    if converted_body.strip():
        for para in converted_body.split("\n"):
            if para.strip():
                p = doc.add_paragraph(para.strip())
                p.paragraph_format.space_after = Pt(6)

    if formatted_references:
        doc.add_heading("Kaynakça / References", level=2)
        for ref_line in formatted_references:
            p = doc.add_paragraph(ref_line)
            p.paragraph_format.space_after = Pt(4)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_audit_report_docx(analysis: Dict[str, Any]) -> bytes:
    """Generate a comprehensive RefAcademia Audit Report as a Word (.docx) document."""
    doc = docx.Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    h = doc.add_heading("RefAcademia — Akademik Atıf, Doğrulama ve Yazım Denetim Raporu", level=1)
    h.runs[0].font.color.rgb = RGBColor(0x1E, 0x40, 0xAF)

    sd = analysis.get("style_detection") or {}
    rc = analysis.get("refcheck") or {}
    cf = analysis.get("crossref") or []
    pp = analysis.get("paperpal") or {}

    # 1. Summary Table
    doc.add_heading("1. Yönetici Özeti", level=2)
    table = doc.add_table(rows=5, cols=2)
    table.style = "Table Grid"
    summary_rows = [
        ("Algılanan / Seçili Stil", f"{sd.get('selected_style_name', '-')} (%{sd.get('confidence', 0)} uyum, mod: {sd.get('mode', '-')})"),
        ("Karışık Stil Durumu", sd.get("mixed_warning") or "Tüm kaynaklar baskın stille uyumlu."),
        ("Atıf Uyum Puanı", f"%{rc.get('compliance_score', 0)} ({rc.get('total_in_text', 0)} metin içi atıf, {rc.get('total_references', 0)} kaynak)"),
        ("Veritabanı Doğrulama", f"{sum(1 for x in cf if x.get('status') == 'verified')} / {len(cf)} doğrulandı (Crossref / OpenAlex / PubMed)"),
        ("Akademik Yazım & Ton", f"%{pp.get('academic_tone_score', '-')} ({pp.get('word_count', 0)} kelime — {pp.get('readability_label', '-')})"),
    ]
    for i, (k, v) in enumerate(summary_rows):
        table.cell(i, 0).text = k
        table.cell(i, 1).text = str(v)

    # 2. Style Scores
    doc.add_heading("2. Stil Tarama Sonuçları", level=2)
    for s in (sd.get("all_style_scores") or [])[:6]:
        doc.add_paragraph(
            f"• {s.get('style_name')}: %{s.get('score')} (Metin içi: %{s.get('in_text_score')}, Kaynakça: %{s.get('reference_score')})"
        )

    # 3. Citation & Reference Issues
    doc.add_heading("3. Atıf & Kaynakça Bulguları", level=2)
    issues = rc.get("issues") or []
    if not issues:
        doc.add_paragraph("Herhangi bir atıf veya kaynakça hatası tespit edilmedi.")
    else:
        for iss in issues:
            sev = str(iss.get("severity", "info")).upper()
            p = doc.add_paragraph(f"[{sev}] {iss.get('message', '')}")
            if iss.get("suggestion"):
                p.add_run(f"\n   Öneri: {iss.get('suggestion')}")

    # 4. Crossref / OpenAlex / PubMed Verification
    doc.add_heading("4. Crossref / OpenAlex / PubMed Doğrulama Sonuçları", level=2)
    if not cf:
        doc.add_paragraph("Veritabanı doğrulaması çalıştırılmadı veya kaynakça boş.")
    else:
        for item in cf:
            st = str(item.get("status", "")).upper()
            src = item.get("source_db", "Crossref")
            doi_str = f" | DOI: {item.get('matched_doi')}" if item.get("matched_doi") else ""
            pmid_str = f" | PMID: {item.get('pmid')}" if item.get("pmid") else ""
            p = doc.add_paragraph(f"Kaynak #{item.get('index')}: [{st} — {src}]{doi_str}{pmid_str}")
            p.add_run(f"\n   Durum: {item.get('message', '')}")
            if item.get("crossref_title"):
                p.add_run(f"\n   Resmi Başlık: {item.get('crossref_title')} ({item.get('crossref_year') or '-'})")
            for d in item.get("discrepancies") or []:
                p.add_run(f"\n   ! {d}")

    # 5. Paperpal & Pre-Submission Checks
    if pp and pp.get("word_count"):
        doc.add_heading("5. Akademik Yazım & Gönderim Öncesi Kontrol", level=2)
        for chk in pp.get("presubmission_checks") or []:
            doc.add_paragraph(f"• [{str(chk.get('status', '')).upper()}] {chk.get('item')}: {chk.get('detail')}")
        for sug in (pp.get("suggestions") or [])[:15]:
            doc.add_paragraph(f"• {sug.get('issue')} → {sug.get('suggestion')}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
