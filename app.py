from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from engines.crossref import fetch_reference_by_doi, verify_references_batch
from engines.csl_exporter import (
    CustomStyleConfig,
    export_csl_json,
    export_endnote_enw,
    generate_csl_xml,
    generate_endnote_style_guide,
    preset_config_for_builtin,
    preview_custom_style,
)
from engines.journal_styles import DYNAMIC_STYLES, fetch_and_integrate_journal_style, integrate_imported_style_file
from engines.evidence import audit_manuscript_claims, evaluate_claim_support
from engines.exporter import build_audit_report_docx, build_converted_manuscript_docx
from engines.summarizer import summarize_article_imrad
from engines.library import ReferenceLibrary
from engines.models import FullAnalysisRequest, FullAnalysisResponse, ReferenceItem
from engines.writing_audit import analyze_academic_writing
from engines.parser import (
    export_bibtex,
    export_ris,
    extract_text_from_docx,
    extract_text_from_pdf,
    parse_bibtex,
    parse_ris,
    parse_single_reference,
    split_manuscript_and_references,
    split_reference_entries,
)
from engines.citation_audit import run_refcheck
from engines.styles import (
    STYLE_CATALOG,
    convert_manuscript_in_text,
    detect_citation_style,
    format_reference,
    list_styles,
)

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS)
    DATA_DIR = Path.home() / ".refacademia"
else:
    BASE_DIR = Path(__file__).resolve().parent
    DATA_DIR = BASE_DIR / "data"

STATIC_DIR = BASE_DIR / "static"
LIBRARY = ReferenceLibrary(DATA_DIR / "library.json")

app = FastAPI(
    title="RefAcademia — Akademik Atıf, Doğrulama ve Yazım Denetim Platformu",
    description="Açık kaynaklı akademik atıf stili otomatik algılama, format dönüştürme, kurumsal stil dışa aktarım (CSL/EndNote/Zotero/Mendeley), DOI doğrulama ve yazım denetim platformu.",
    version="1.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


SAMPLES: Dict[str, Dict[str, str]] = {
    "apa_sample": {
        "title": "APA 7 Örnek Makale (Genel Akademik)",
        "description": "APA 7th Edition ile yazılmış anonim (X, Y, Z) metin içi atıf ve kaynakça örneği.",
        "manuscript": (
            "Recent advances in computational models have reshaped data analysis "
            "and clinical decision support systems (AuthorX et al., 2021). Furthermore, automated pipelines "
            "demonstrate strong generalization capabilities across diverse research tasks (AuthorY et al., 2022). "
            "However, researchers emphasize that careful evaluation of citation accuracy is essential in order to "
            "prevent reference errors in academic manuscripts (YazarX & YazarY, 2023)."
        ),
        "references": (
            "AuthorX, A. B., AuthorY, C. D., & AuthorZ, E. F. (2021). "
            "Automated citation modeling in scholarly workflows. Journal of Example Studies, 30(1), 10-24.\n"
            "AuthorY, C. D., AuthorZ, E. F., & AuthorW, G. H. (2022). "
            "Generalizable language pipelines for biomedical tasks. Advances in Example Research, 33, 187-201.\n"
            "YazarX, A., & YazarY, B. (2023). Akademik makalelerde otomatik atıf doğrulama yöntemleri. "
            "Örnek Akademik Dergi, 37(2), 112-128. https://doi.org/10.0000/ornek.2023.001"
        ),
    },
    "vancouver_sample": {
        "title": "Vancouver Örnek Makale (Tıp / Sağlık Bilimleri)",
        "description": "Vancouver (ICMJE) sayısal atıf formatında anonim (X, Y, Z) makale örneği.",
        "manuscript": (
            "Kardiyovasküler hastalıklar dünya genelinde mortalitenin önde gelen nedenlerinden biridir (1). "
            "Erken tanı biyobelirteçlerinin kullanımı hasta sağkalım oranlarını anlamlı düzeyde artırmaktadır (2). "
            "Bununla birlikte, çok merkezli çalışmalarda standart protokollerin izlenmesi gerekmektedir (1, 2)."
        ),
        "references": (
            "1. AuthorX AB, AuthorY CD, AuthorZ EF. Global burden of cardiovascular diseases and risk factors. J Example Cardiol. 2020;76(25):298-321. doi:10.0000/ex.2020.001\n"
            "2. AuthorY CD, AuthorZ EF, AuthorW GH. Universal clinical criteria for early biomarker screening. Example Med J. 2021;38(12):118-135. doi:10.0000/ex.2021.002"
        ),
    },
    "ieee_sample": {
        "title": "IEEE Örnek Makale (Mühendislik / Bilgisayar)",
        "description": "IEEE köşeli parantez [1] ve tırnaklı başlık formatında anonim örnek.",
        "manuscript": (
            "Deep residual networks significantly mitigate the vanishing gradient problem in very deep architectures [1]. "
            "In addition, attention mechanisms allow sequence models to capture long-range dependencies without recurrence [2]. "
            "We don't observe degradation when residual connections are properly normalized [1], [2]."
        ),
        "references": (
            "[1] A. AuthorX, B. AuthorY, and C. AuthorZ, \"Deep residual learning for signal recognition,\" Proc. Example Conf. Eng., vol. 1, no. 1, pp. 77-85, 2021, doi: 10.0000/ex.2021.101.\n"
            "[2] B. AuthorY, C. AuthorZ, and D. AuthorW, \"Attention mechanisms for sequence analysis,\" Example Trans. Comput., vol. 30, no. 2, pp. 59-68, 2022."
        ),
    },
    "mixed_errors_sample": {
        "title": "Karışık Stilli ve Hatalı Makale (Otomatik Tespit Testi)",
        "description": "APA, Vancouver ve IEEE kaynaklarının karıştığı, eksik atıf ve yazım hataları içeren anonim test metni.",
        "manuscript": (
            "Bence yapay zeka destekli tarama araçları literatür incelemesini çok iyi hızlandırmaktadır (AuthorX & AuthorY, 2021). "
            "Önceki çalışmalarda da benzer sonuçlar bildirilmiştir (YazarX, 2022). "
            "Ancak bazı yazarlar farklı formatlar kullanmaktadır [3]. "
            "Bu durum kesinlikle kanıtlamaktadır ki otomatik stil denetimi şarttır (OlmayanYazar, 2024)."
        ),
        "references": (
            "AuthorX, A. B., & AuthorY, C. D. (2021). Automated citation verification in scholarly publishing. Journal of Example Metrics, 15(2), 101-115. https://doi.org/10.0000/ex.2021.115\n"
            "2. YazarX A, YazarY B. Akademik yayıncılıkta kaynakça hataları. Örnek Bilgi Dergisi. 2022;23(1):45-62.\n"
            "[3] C. AuthorZ and D. AuthorW, \"Hybrid reference parsing using neural networks,\" Example Access, vol. 11, no. 4, pp. 120-132, 2023.\n"
            "YazarZ, C. (2019). Metinde hiç atıf almamış örnek çalışma. Örnek İncelemeler Dergisi, 14(1), 10-25."
        ),
    },
    "isnad_sample": {
        "title": "İSNAD 2. Edisyon Örnek Makale (Türkiye Akademik)",
        "description": "DergiPark ve TR Dizin dergileri için anonim İSNAD 2. Edisyon örneği.",
        "manuscript": (
            "Özet\nBu çalışma, sosyal bilimler dergilerinde kullanılan atıf sistemlerinin tutarlılığını incelemektedir.\n\n"
            "1. Giriş\nAkademik yayıncılıkta standartlaşma çalışmaları son yıllarda hız kazanmıştır (YazarX, 2021, s. 45). "
            "Özellikle İSNAD atıf sistemi sosyal bilimler alanlarında yaygın olarak benimsenmiştir (YazarY ve YazarZ, 2022, s. 112).\n\n"
            "2. Yöntem\nÇalışmada Tablo 1'de özetlenen 120 makale içerik analizi ile incelenmiştir. Etik kurul onayı gerekmemektedir ve çıkar çatışması bulunmamaktadır."
        ),
        "references": (
            "YazarX, Adx. \"Akademik Atıf Standartları ve İSNAD Sistemi\". Örnek Sosyal Bilimler Dergisi 22/1 (2021), 40-58.\n"
            "YazarY, Ady - YazarZ, Adz. \"Sosyal Bilimlerde Kaynakça Tutarlılığı Üzerine Bir İnceleme\". Örnek Kütüphanecilik Dergisi 36/2 (2022), 105-124."
        ),
    },
    "tubitak_sample": {
        "title": "TÜBİTAK Proje Sonuç Raporu Örneği (ARDEB)",
        "description": "TÜBİTAK ARDEB Proje Sonuç Raporu Yazım Kurallarına uygun anonim (X, Y, Z) örnek.",
        "manuscript": (
            "1. Giriş\n"
            "Akademik yayınlarda yazarlık ilkelerinin standartlaştırılması bilimsel güvenilirlik açısından büyük önem taşımaktadır (YazarA, 2020). "
            "YazarB ve YazarC (2021) tarafından bildirilen bulgular, standart değerlendirme kriterlerini netleştirmiştir. "
            "Benzer şekilde, sonraki çok yazarlı proje raporlarında da benzer metodolojik yaklaşımlar önerilmiştir (YazarX vd., 2022; YazarZ, 2023)."
        ),
        "references": (
            "YazarA, A. B. 2020. \"Bilimsel yayınlarda yazarlık ve atıf standartları\", Örnek Tıp Dergisi, 104, 269-274.\n"
            "YazarB, C., YazarC, D. 2021. \"Klinik araştırmalarda standart değerlendirme yöntemleri\", Örnek Sağlık Dergisi, 16, 304-309.\n"
            "YazarX, E., YazarY, F., YazarZ, G. 2022. \"Proje raporlarında kaynak gösterme standartları\", Örnek Bilim Dergisi, 12 (2), 45-58.\n"
            "YazarZ, H. 2023. Bilimsel Araştırma Yöntemleri (2. Basım). Ankara: Örnek Akademik Yayınları."
        ),
    },
}


class ConvertRequest(BaseModel):
    manuscript_text: str = ""
    references_text: str = ""
    references: Optional[List[ReferenceItem]] = None
    source_style: str = "auto"
    target_style: str = "apa7"


class ExportDocxRequest(BaseModel):
    manuscript_text: str = ""
    references: List[ReferenceItem] = []
    target_style: str = "apa7"


class ExportReportRequest(BaseModel):
    analysis: Dict[str, Any]


class EvidenceCheckRequest(BaseModel):
    claim_text: str
    source_doi: str = ""
    source_citation: str = ""
    source_text: str = ""


class EvidenceManuscriptRequest(BaseModel):
    manuscript_text: str
    references_text: str = ""


class SummarizeRequest(BaseModel):
    text: str = ""
    doi: str = ""
    citation: str = ""
    max_sentences: int = 3


class LibraryImportRequest(BaseModel):
    raw_text: str = ""
    format: str = "auto"  # auto | bibtex | ris | text
    tags: List[str] = []


class DoiImportRequest(BaseModel):
    doi: str
    tags: List[str] = []


@app.get("/")
def serve_home() -> FileResponse:
    return FileResponse(
        str(STATIC_DIR / "index.html"),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "app": "RefAcademia"}


@app.post("/api/shutdown")
def shutdown_server(request: Request) -> Dict[str, Any]:
    client_host = request.client.host if request.client else ""
    if (
        client_host not in ("127.0.0.1", "::1")
        or request.headers.get("x-forwarded-for")
        or request.headers.get("cf-connecting-ip")
    ):
        raise HTTPException(status_code=403, detail="Uzaktan kapatma devre dışı.")

    import os
    import signal
    import threading

    def _stop() -> None:
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Timer(0.4, _stop).start()
    return {"status": "shutting_down"}


@app.get("/api/styles")
def get_styles() -> Dict[str, Any]:
    return {"styles": list_styles()}


@app.get("/api/samples")
def get_samples() -> Dict[str, Any]:
    return {"samples": SAMPLES}


@app.post("/api/analyze", response_model=FullAnalysisResponse)
def analyze_manuscript(req: FullAnalysisRequest) -> FullAnalysisResponse:
    body, refs_text = split_manuscript_and_references(req.manuscript_text, req.references_text)
    raw_entries = split_reference_entries(refs_text)
    parsed_refs = [parse_single_reference(raw, idx) for idx, raw in enumerate(raw_entries, 1)]

    # 1. Style Detection (manual or one-by-one auto-scan across all 8 styles)
    style_detection = detect_citation_style(
        body_text=body,
        raw_references=raw_entries,
        requested_style=req.citation_style or "auto",
    )

    # 2. RefCheck Audit
    refcheck = run_refcheck(body, parsed_refs, style_detection)

    # 3. Crossref Verification
    crossref_results = verify_references_batch(parsed_refs) if (req.verify_crossref and parsed_refs) else []

    # 4. Paperpal Academic Writing Analysis
    paperpal_res = analyze_academic_writing(body) if (req.run_paperpal and body) else None

    # 5. EndNote Style Formatting
    target_sid = (
        req.target_convert_style
        if req.target_convert_style in STYLE_CATALOG
        else style_detection.selected_style_id
    )
    formatted = [format_reference(r, target_sid, i) for i, r in enumerate(parsed_refs, 1)]

    return FullAnalysisResponse(
        style_detection=style_detection,
        parsed_references=parsed_refs,
        refcheck=refcheck,
        crossref=crossref_results,
        paperpal=paperpal_res,
        formatted_references=formatted,
        formatted_style_id=target_sid,
        formatted_style_name=STYLE_CATALOG[target_sid]["name"],
    )


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)) -> Dict[str, Any]:
    filename = (file.filename or "").lower()
    content = await file.read()

    if filename.endswith(".pdf"):
        try:
            text = extract_text_from_pdf(content)
            body, refs = split_manuscript_and_references(text)
            return {"filename": file.filename, "kind": "pdf", "manuscript_text": body, "references_text": refs}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"PDF okunamadı: {exc}")

    if filename.endswith(".docx"):
        try:
            text = extract_text_from_docx(content)
            body, refs = split_manuscript_and_references(text)
            return {"filename": file.filename, "kind": "manuscript", "manuscript_text": body, "references_text": refs}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"DOCX okunamadı: {exc}")

    try:
        decoded = content.decode("utf-8", errors="replace")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Dosya okunamadı: {exc}")

    if filename.endswith(".bib"):
        refs = parse_bibtex(decoded)
        formatted = "\n".join(format_reference(r, "apa7", i) for i, r in enumerate(refs, 1))
        return {"filename": file.filename, "kind": "bibtex", "manuscript_text": "", "references_text": formatted, "parsed_count": len(refs)}

    if filename.endswith(".ris"):
        refs = parse_ris(decoded)
        formatted = "\n".join(format_reference(r, "apa7", i) for i, r in enumerate(refs, 1))
        return {"filename": file.filename, "kind": "ris", "manuscript_text": "", "references_text": formatted, "parsed_count": len(refs)}

    body, refs = split_manuscript_and_references(decoded)
    return {"filename": file.filename, "kind": "text", "manuscript_text": body, "references_text": refs}


@app.post("/api/convert")
def convert_references(req: ConvertRequest) -> Dict[str, Any]:
    target = req.target_style if req.target_style in STYLE_CATALOG else "apa7"
    body_text = req.manuscript_text or ""
    refs_text = req.references_text or ""
    raw_entries: List[str] = []

    if req.references:
        items = req.references
        raw_entries = [r.raw_text for r in items if r.raw_text]
    else:
        body_text, refs_text = split_manuscript_and_references(body_text, refs_text)
        raw_entries = split_reference_entries(refs_text)
        items = [parse_single_reference(r, i) for i, r in enumerate(raw_entries, 1)]

    source_det = detect_citation_style(
        body_text=body_text,
        raw_references=raw_entries,
        requested_style=req.source_style or "auto",
    )

    formatted = [format_reference(r, target, i) for i, r in enumerate(items, 1)]
    converted_body = convert_manuscript_in_text(body_text, items, target) if body_text else ""
    return {
        "source_style_id": source_det.selected_style_id,
        "source_style_name": source_det.selected_style_name,
        "source_confidence": source_det.confidence,
        "style_id": target,
        "style_name": STYLE_CATALOG[target]["name"],
        "reference_count": len(items),
        "parsed_references": [r.model_dump() for r in items],
        "converted_manuscript": converted_body,
        "formatted": formatted,
        "bibtex": export_bibtex(items),
        "ris": export_ris(items),
        "enw": export_endnote_enw(items),
        "csl_json": export_csl_json(items),
    }


class JournalStyleQuery(BaseModel):
    query: str = ""


@app.post("/api/journal-style/fetch")
def api_fetch_journal_style(req: JournalStyleQuery) -> Dict[str, Any]:
    return fetch_and_integrate_journal_style(req.query)


@app.post("/api/journal-style/import")
async def api_import_journal_style(file: UploadFile = File(...)) -> Dict[str, Any]:
    content = await file.read()
    return integrate_imported_style_file(file.filename or "imported.csl", content)


@app.get("/api/styles/{style_id}/preset")
def get_style_preset(style_id: str) -> Dict[str, Any]:
    if style_id in DYNAMIC_STYLES:
        entry = DYNAMIC_STYLES[style_id]
        return {"config": entry["config"].model_dump(), "preview": entry["preview"]}
    cfg = preset_config_for_builtin(style_id)
    return {"config": cfg.model_dump(), "preview": preview_custom_style(cfg)}


@app.get("/api/styles/{style_id}/csl")
def download_builtin_csl(style_id: str) -> Response:
    if style_id in DYNAMIC_STYLES:
        entry = DYNAMIC_STYLES[style_id]
        xml_str = entry.get("independent_csl_xml") or entry.get("csl_xml") or ""
        fname = f"{entry.get('slug', style_id)}.csl"
        return Response(
            content=xml_str.encode("utf-8"),
            media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    cfg = preset_config_for_builtin(style_id)
    xml_str = generate_csl_xml(cfg)
    fname = f"RefAcademia_{style_id}.csl"
    return Response(
        content=xml_str.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/styles/{style_id}/endnote")
def download_style_endnote(style_id: str) -> Response:
    if style_id in DYNAMIC_STYLES:
        cfg = DYNAMIC_STYLES[style_id]["config"]
    else:
        cfg = preset_config_for_builtin(style_id)
    guide = generate_endnote_style_guide(cfg)
    return Response(
        content=guide.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="RefAcademia_{style_id}_EndNote.txt"'},
    )


@app.post("/api/custom-style/preview")
def preview_institutional_style(cfg: CustomStyleConfig) -> Dict[str, Any]:
    return {
        "preview": preview_custom_style(cfg),
        "csl_xml": generate_csl_xml(cfg),
        "endnote_guide": generate_endnote_style_guide(cfg),
    }


@app.post("/api/custom-style/export-csl")
def export_institutional_csl(cfg: CustomStyleConfig) -> Response:
    xml_str = generate_csl_xml(cfg)
    safe_id = "".join(c if c.isalnum() or c in "-_" else "-" for c in (cfg.style_id or "kurumsal-stil")).strip("-") or "kurumsal-stil"
    return Response(
        content=xml_str.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_id}.csl"'},
    )


@app.post("/api/custom-style/export-endnote")
def export_institutional_endnote(cfg: CustomStyleConfig) -> Response:
    guide = generate_endnote_style_guide(cfg)
    safe_id = "".join(c if c.isalnum() or c in "-_" else "-" for c in (cfg.style_id or "kurumsal-stil")).strip("-") or "kurumsal-stil"
    return Response(
        content=guide.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_id}_EndNote_Style.txt"'},
    )


@app.post("/api/export/docx")
def export_converted_docx(req: ExportDocxRequest) -> Response:
    target = req.target_style if req.target_style in STYLE_CATALOG else "apa7"
    formatted = [format_reference(r, target, i) for i, r in enumerate(req.references, 1)]
    converted_body = convert_manuscript_in_text(req.manuscript_text, req.references, target) if req.manuscript_text else ""
    docx_bytes = build_converted_manuscript_docx(converted_body, formatted, STYLE_CATALOG[target]["name"])
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="RefAcademia_{target}_Makale.docx"'},
    )


@app.post("/api/export/report")
def export_audit_report(req: ExportReportRequest) -> Response:
    docx_bytes = build_audit_report_docx(req.analysis)
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": 'attachment; filename="RefAcademia_Denetim_Raporu.docx"'},
    )


# ---------------------------------------------------------------------------
# Citation Evidence & Claim Support Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/evidence/check")
def check_claim_evidence(req: EvidenceCheckRequest) -> Dict[str, Any]:
    return evaluate_claim_support(
        claim_text=req.claim_text,
        source_text=req.source_text,
        source_citation=req.source_citation,
        source_doi=req.source_doi,
    )


@app.post("/api/evidence/check-manuscript")
def check_manuscript_evidence(req: EvidenceManuscriptRequest) -> Dict[str, Any]:
    items = audit_manuscript_claims(req.manuscript_text, req.references_text)
    return {"items": items, "count": len(items)}


@app.post("/api/evidence/upload-source")
async def upload_evidence_source(file: UploadFile = File(...)) -> Dict[str, Any]:
    filename = (file.filename or "").lower()
    content = await file.read()
    if filename.endswith(".pdf"):
        text = extract_text_from_pdf(content)
    elif filename.endswith(".docx"):
        text = extract_text_from_docx(content)
    else:
        text = content.decode("utf-8", errors="replace")
    return {"filename": file.filename, "source_text": text[:60000], "char_count": len(text)}


# ---------------------------------------------------------------------------
# IMRaD Article Summarizer Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/summarize")
def summarize_article(req: SummarizeRequest) -> Dict[str, Any]:
    return summarize_article_imrad(
        text=req.text,
        doi=req.doi,
        citation=req.citation,
        max_sentences=max(1, min(req.max_sentences, 6)),
    )


@app.post("/api/summarize/upload")
async def summarize_uploaded_file(file: UploadFile = File(...)) -> Dict[str, Any]:
    filename = (file.filename or "").lower()
    content = await file.read()
    if filename.endswith(".pdf"):
        text = extract_text_from_pdf(content)
    elif filename.endswith(".docx"):
        text = extract_text_from_docx(content)
    else:
        text = content.decode("utf-8", errors="replace")
    res = summarize_article_imrad(text=text, max_sentences=3)
    res["filename"] = file.filename
    res["extracted_text"] = text[:20000]
    return res


# ---------------------------------------------------------------------------
# Paperpal Word (.docx) Full Preflight Check Endpoint
# ---------------------------------------------------------------------------

def _run_paperpal_preflight_pipeline(
    full_text: str,
    filename: str = "makale.docx",
    citation_style: str = "auto",
    verify_online: bool = True,
    check_claim_support: bool = True,
) -> Dict[str, Any]:
    body, refs_text = split_manuscript_and_references(full_text, "")
    raw_entries = split_reference_entries(refs_text)
    parsed_refs = [parse_single_reference(raw, idx) for idx, raw in enumerate(raw_entries, 1)]

    # Pillar 1: Are citations formatted & real?
    style_detection = detect_citation_style(body, raw_entries, citation_style or "auto")
    crossref_results = verify_references_batch(parsed_refs) if (verify_online and parsed_refs) else []

    # Pillar 2: Are citations used inside the manuscript? (In-text <-> Bibliography)
    refcheck = run_refcheck(body, parsed_refs, style_detection)

    # Pillar 3: Compatible with the article? (Claim support + Paperpal tone + IMRaD readiness)
    paperpal_res = analyze_academic_writing(body)
    claim_audit = audit_manuscript_claims(body, refs_text) if (check_claim_support and body and parsed_refs) else []

    # Compute 3-Pillar Verdict Cards
    verified_cnt = sum(1 for x in crossref_results if x.status == "verified")
    mismatch_cnt = sum(1 for x in crossref_results if x.status == "mismatch")
    not_found_cnt = sum(1 for x in crossref_results if x.status == "not_found")
    retracted_cnt = sum(1 for x in crossref_results if x.is_retracted)

    p1_ok = (not style_detection.is_mixed_styles) and (retracted_cnt == 0) and (not_found_cnt == 0)
    p1_status = "pass" if (parsed_refs and p1_ok and style_detection.confidence >= 65) else ("warn" if parsed_refs else "fail")

    p2_ok = (
        refcheck.total_references > 0
        and len(refcheck.missing_in_references) == 0
        and len(refcheck.uncited_references) == 0
        and len(refcheck.duplicate_pairs) == 0
    )
    p2_status = "pass" if p2_ok else ("warn" if refcheck.total_references > 0 else "fail")

    supported_claims = sum(1 for c in claim_audit if c.get("verdict") in ("supported", "partial"))
    contra_claims = sum(1 for c in claim_audit if c.get("verdict") == "contradicts")
    unsup_claims = sum(1 for c in claim_audit if c.get("verdict") == "unsupported")
    p3_ok = (contra_claims == 0) and (unsup_claims == 0) and (paperpal_res.academic_tone_score >= 75)
    p3_status = "pass" if p3_ok else ("fail" if contra_claims > 0 else "warn")

    overall_score = round(
        0.35 * refcheck.compliance_score
        + 0.35 * paperpal_res.academic_tone_score
        + 0.30 * style_detection.confidence,
        1,
    )

    return {
        "filename": filename,
        "overall_score": overall_score,
        "readiness_label": "Gönderime Hazır" if overall_score >= 82 and contra_claims == 0 and len(refcheck.missing_in_references) == 0 else "Revizyon Önerilir",
        "pillars": {
            "citations_correct": {
                "status": p1_status,
                "title": "1. Atıflar Doğru mu?",
                "summary": (
                    f"Algılanan stil: {style_detection.selected_style_name} (%{style_detection.confidence}). "
                    + (
                        f"Veritabanı doğrulaması: {verified_cnt}/{len(crossref_results)} doğrulandı"
                        if crossref_results
                        else ("Çevrimiçi DOI doğrulaması kapalı" if not verify_online else "Doğrulanacak kaynak bulunamadı")
                    )
                    + (f", {mismatch_cnt} uyuşmazlık" if mismatch_cnt else "")
                    + (f", {not_found_cnt} bulunamadı" if not_found_cnt else "")
                    + (f", {retracted_cnt} GERİ ÇEKİLMİŞ!" if retracted_cnt else "")
                    + (" · Karışık stil tespit edildi!" if style_detection.is_mixed_styles else ".")
                ),
            },
            "citations_used": {
                "status": p2_status,
                "title": "2. İçinde Kullanılmış mı?",
                "summary": (
                    f"{refcheck.total_in_text} metin içi atıf, {refcheck.total_references} kaynakça kaydı. "
                    f"Eşleşen benzersiz kaynak: {refcheck.matched_count}/{refcheck.total_references} · "
                    f"Kaynakçada eksik: {len(refcheck.missing_in_references)} · "
                    f"Metinde hiç kullanılmayan: {len(refcheck.uncited_references)} · Mükerrer: {len(refcheck.duplicate_pairs)}."
                ),
            },
            "article_compatible": {
                "status": p3_status,
                "title": "3. Makale ile Uyumlu mu?",
                "summary": (
                    f"Akademik dil ve ton puanı: %{paperpal_res.academic_tone_score} ({paperpal_res.readability_label}). "
                    + (
                        f"İçerik desteği: {supported_claims}/{len(claim_audit)} atıf kaynakla uyumlu"
                        + (f", {contra_claims} ÇELİŞKİ" if contra_claims else "")
                        + (f", {unsup_claims} destek zayıf" if unsup_claims else "")
                        if claim_audit
                        else ("İçerik desteği kontrolü kapalı." if not check_claim_support else "İçerik desteği taraması tamamlandı.")
                    )
                ),
            },
        },
        "style_detection": style_detection.model_dump(),
        "refcheck": refcheck.model_dump(),
        "crossref": [c.model_dump() for c in crossref_results],
        "paperpal": paperpal_res.model_dump(),
        "claim_audit": claim_audit,
        "parsed_references": [r.model_dump() for r in parsed_refs],
    }


@app.post("/api/paperpal-preflight")
async def paperpal_word_preflight(
    file: Optional[UploadFile] = File(None),
    text: str = Form(""),
    citation_style: str = Form("auto"),
    verify_online: bool = Form(True),
    check_claim_support: bool = Form(True),
) -> Dict[str, Any]:
    filename = "Yapistirilan_Metin.docx"
    full_text = (text or "").strip()

    if file is not None:
        filename = file.filename or "makale.docx"
        content = await file.read()
        low = filename.lower()
        if low.endswith(".docx"):
            try:
                full_text = extract_text_from_docx(content)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Word (.docx) dosyası okunamadı: {exc}")
        elif low.endswith(".pdf"):
            try:
                full_text = extract_text_from_pdf(content)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"PDF dosyası okunamadı: {exc}")
        else:
            full_text = content.decode("utf-8", errors="replace")

    if not full_text.strip():
        raise HTTPException(status_code=400, detail="Lütfen bir Word (.docx) dosyası yükleyin veya makale metni girin.")

    return _run_paperpal_preflight_pipeline(
        full_text=full_text,
        filename=filename,
        citation_style=citation_style,
        verify_online=verify_online,
        check_claim_support=check_claim_support,
    )


# ---------------------------------------------------------------------------
# EndNote Library Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/library")
def list_library(q: str = "", tag: str = "") -> Dict[str, Any]:
    items = LIBRARY.list_all(query=q, tag=tag)
    return {"items": [i.model_dump() for i in items], "count": len(items)}


@app.post("/api/library")
def import_to_library(req: LibraryImportRequest) -> Dict[str, Any]:
    text = (req.raw_text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="İçe aktarılacak kaynak metni boş olamaz.")

    fmt = req.format.lower()
    if fmt == "auto":
        if "@" in text and "{" in text and "=" in text:
            fmt = "bibtex"
        elif "TY  -" in text and "ER  -" in text:
            fmt = "ris"
        else:
            fmt = "text"

    if fmt == "bibtex":
        parsed = parse_bibtex(text)
    elif fmt == "ris":
        parsed = parse_ris(text)
    else:
        entries = split_reference_entries(text)
        parsed = [parse_single_reference(e, i) for i, e in enumerate(entries, 1)]

    for item in parsed:
        item.tags = list(set(item.tags + req.tags))

    added = LIBRARY.add_many(parsed)
    return {"added_count": len(added), "items": [a.model_dump() for a in added]}


@app.post("/api/library/doi")
def import_by_doi(req: DoiImportRequest) -> Dict[str, Any]:
    try:
        ref = fetch_reference_by_doi(req.doi)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Crossref DOI sorgusu başarısız oldu: {exc}")
    if not ref:
        raise HTTPException(status_code=404, detail="Geçerli bir DOI bulunamadı.")
    ref.tags = req.tags
    saved = LIBRARY.add(ref)
    return {"item": saved.model_dump()}


@app.delete("/api/library/{ref_id}")
def delete_from_library(ref_id: str) -> Dict[str, Any]:
    ok = LIBRARY.delete(ref_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Kaynak bulunamadı.")
    return {"deleted": True, "id": ref_id}


@app.get("/api/library/export")
def export_library(
    format: str = Query("formatted", pattern="^(formatted|bibtex|ris)$"),
    style: str = Query("apa7"),
) -> PlainTextResponse:
    items = LIBRARY.list_all()
    if format == "bibtex":
        return PlainTextResponse(export_bibtex(items), media_type="text/plain; charset=utf-8")
    if format == "ris":
        return PlainTextResponse(export_ris(items), media_type="text/plain; charset=utf-8")
    sid = style if style in STYLE_CATALOG else "apa7"
    lines = [format_reference(r, sid, i) for i, r in enumerate(items, 1)]
    return PlainTextResponse("\n".join(lines), media_type="text/plain; charset=utf-8")


if __name__ == "__main__":
    import os
    import uvicorn

    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
