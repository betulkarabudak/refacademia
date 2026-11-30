import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from app import app, SAMPLES
from engines.parser import export_bibtex, export_ris, parse_bibtex, parse_ris, parse_single_reference
from engines.styles import detect_citation_style, format_reference
from engines.writing_audit import analyze_academic_writing


client = TestClient(app)


def test_auto_detect_apa():
    s = SAMPLES["apa_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["mode"] == "auto"
    assert data["style_detection"]["selected_style_id"] == "apa7"
    assert len(data["style_detection"]["all_style_scores"]) == 20
    assert data["refcheck"]["total_references"] == 3
    assert data["refcheck"]["matched_count"] == 3


def test_auto_detect_vancouver():
    s = SAMPLES["vancouver_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["selected_style_id"] in ("vancouver", "ama")
    assert data["refcheck"]["matched_count"] == 2
    assert data["paperpal"]["language"] == "tr"


def test_auto_detect_ieee():
    s = SAMPLES["ieee_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["selected_style_id"] == "ieee"
    assert data["paperpal"]["language"] == "en"
    assert any("don't" in sug["issue"].lower() for sug in data["paperpal"]["suggestions"])


def test_mixed_styles_and_refcheck_errors():
    s = SAMPLES["mixed_errors_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["is_mixed_styles"] is True
    assert data["style_detection"]["mixed_warning"] is not None
    # Missing ref (OlmayanYazar, 2024) and uncited ref (#4 Demir)
    assert any("OlmayanYazar" in m for m in data["refcheck"]["missing_in_references"])
    assert 4 in data["refcheck"]["uncited_references"]


def test_manual_style_selection():
    s = SAMPLES["apa_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "vancouver",
            "verify_crossref": False,
            "run_paperpal": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["mode"] == "manual"
    assert data["style_detection"]["selected_style_id"] == "vancouver"
    # Should flag style violations because APA text was checked against Vancouver
    assert any(i["category"] == "style_violation" for i in data["refcheck"]["issues"])


def test_endnote_conversion_and_bibtex_ris_roundtrip():
    raw = "Smith, J. A., & Jones, B. C. (2021). Automated citation verification. Journal of Informetrics, 15(2), 101-115. https://doi.org/10.1016/j.joi.2021.101115"
    ref = parse_single_reference(raw, 1)
    assert ref.year == "2021"
    assert ref.doi == "10.1016/j.joi.2021.101115"

    vanc = format_reference(ref, "vancouver", 1)
    ieee = format_reference(ref, "ieee", 1)
    harvard = format_reference(ref, "harvard", 1)
    assert "2021;15(2):101-115" in vanc
    assert "[1]" in ieee and "vol. 15" in ieee
    assert "'Automated citation verification'" in harvard

    bib = export_bibtex([ref])
    parsed_bib = parse_bibtex(bib)
    assert len(parsed_bib) == 1
    assert parsed_bib[0].year == "2021"

    ris = export_ris([ref])
    parsed_ris = parse_ris(ris)
    assert len(parsed_ris) == 1
    assert parsed_ris[0].doi == "10.1016/j.joi.2021.101115"


def test_isnad_and_presubmission_and_intext_conversion_and_exports():
    s = SAMPLES["isnad_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["selected_style_id"] == "isnad"
    assert len(data["paperpal"]["presubmission_checks"]) >= 3

    # Convert İSNAD in-text citations -> IEEE [1], [2]
    conv = client.post(
        "/api/convert",
        json={
            "manuscript_text": s["manuscript"],
            "references": data["parsed_references"],
            "target_style": "ieee",
        },
    )
    assert conv.status_code == 200
    conv_data = conv.json()
    assert "[1]" in conv_data["converted_manuscript"]
    assert "[2]" in conv_data["converted_manuscript"]

    # Word .docx manuscript export
    docx_res = client.post(
        "/api/export/docx",
        json={
            "manuscript_text": s["manuscript"],
            "references": data["parsed_references"],
            "target_style": "vancouver",
        },
    )
    assert docx_res.status_code == 200
    assert docx_res.content[:2] == b"PK"  # valid zip/docx

    # Audit report .docx export
    rep_res = client.post("/api/export/report", json={"analysis": data})
    assert rep_res.status_code == 200
    assert rep_res.content[:2] == b"PK"


def test_citation_evidence_support_and_contradiction():
    # 1. Supported Turkish claim against English source text
    r1 = client.post(
        "/api/evidence/check",
        json={
            "claim_text": "Kardiyovasküler hastalıklar dünya genelinde mortalitenin önde gelen nedenlerinden biridir.",
            "source_text": "Cardiovascular diseases remain the leading cause of global mortality and disability worldwide. Early prevention strategies are essential.",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["verdict"] == "supported"
    assert len(d1["matched_passages"]) >= 1

    # 2. Contradiction detection (claim says increases, source says reduced & did not increase)
    r2 = client.post(
        "/api/evidence/check",
        json={
            "claim_text": "Yeni tedavi protokolü hastalarda mortalite oranını anlamlı düzeyde artırmaktadır.",
            "source_text": "The new treatment protocol significantly reduced mortality rates by 28% and did not increase adverse events.",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["verdict"] == "contradicts"

    # 3. Unsupported claim
    r3 = client.post(
        "/api/evidence/check",
        json={
            "claim_text": "Kuantum bilgisayarlar güneş enerjisi panellerinin verimliliğini üç katına çıkarmaktadır.",
            "source_text": "This clinical guideline defines myocardial infarction based on cardiac troponin biomarker thresholds.",
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["verdict"] == "unsupported"

    # 4. Garami et al. (2025) Turkish ML/glycan claim vs English abstract
    r4 = client.post(
        "/api/evidence/check",
        json={
            "claim_text": "Karar ağaçları gibi yorumlanabilir modeller sınıflandırmanın hangi glikanlara dayandığını doğrudan göstermektedir (Garami vd., 2025).",
            "source_text": (
                "In this study, we developed interpretable decision tree models to differentiate between healthy controls, "
                "SAH patients, and SAH patients with vasospasm using serum N-glycomic data. "
                "Models achieved high accuracy (up to 0.91) and stable F1-scores across configurations."
            ),
        },
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["verdict"] == "supported", f"Expected supported, got {d4}"
    assert "karar" in d4["matched_keywords"]
    assert "yorumlanabilir" in d4["matched_keywords"]
    assert "glikanlara" in d4["matched_keywords"]


def test_imrad_summarizer():
    article = (
        "Özet\nBu çalışma otomatik atıf doğrulamanın etkisini incelemektedir.\n\n"
        "1. Giriş\nSon yıllarda akademik yayınlarda kaynakça hataları artmıştır. Bu çalışmanın amacı hataları azaltmaktır.\n\n"
        "2. Yöntem\nToplam 180 makale retrospektif olarak incelenmiş ve Mann-Whitney U testi uygulanmıştır.\n\n"
        "3. Bulgular\nHata oranı %22.8'den %8.2'ye düşmüştür (p < 0.001).\n\n"
        "4. Tartışma ve Sonuç\nSonuç olarak otomatik doğrulama hakem sürecini hızlandırmaktadır. Gelecek çalışmalarda daha geniş örneklemler incelenmelidir."
    )
    res = client.post("/api/summarize", json={"text": article, "max_sentences": 2})
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    for k in ("ozet", "giris", "yontem", "bulgular", "tartisma"):
        assert len(data["sections"][k]["bullets"]) >= 1, f"Missing bullets for {k}"
    assert len(data["highlights"]) >= 1


def test_paperpal_word_preflight_docx_upload():
    import io
    import docx

    doc = docx.Document()
    doc.add_paragraph("Özet")
    doc.add_paragraph("Bu çalışma akademik atıf tutarlılığını incelemektedir.")
    doc.add_paragraph("1. Giriş")
    doc.add_paragraph("Önceki araştırmalar bu yöntemin etkili olduğunu bildirmektedir (Smith & Jones, 2021). Bence çok iyi sonuçlar alınmıştır (EksikYazar, 2024).")
    doc.add_paragraph("Kaynakça")
    doc.add_paragraph("Smith, J. A., & Jones, B. C. (2021). Automated citation verification. Journal of Informetrics, 15(2), 101-115.")
    doc.add_paragraph("Demir, K. (2019). Kullanılmamış örnek kaynak. Bilgi Dünyası, 20(1), 10-22.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    res = client.post(
        "/api/paperpal-preflight",
        files={"file": ("test_makale.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"citation_style": "auto", "verify_online": "false", "check_claim_support": "false"},
    )
    assert res.status_code == 200
    d = res.json()
    assert d["filename"] == "test_makale.docx"
    assert "citations_correct" in d["pillars"]
    assert "citations_used" in d["pillars"]
    assert "article_compatible" in d["pillars"]
    assert any("EksikYazar" in m for m in d["refcheck"]["missing_in_references"])
    assert 2 in d["refcheck"]["uncited_references"]


def test_kunye_all_outputs():
    from engines.summarizer import _looks_like_citation_input

    kunye = (
        "Garami, A., Czabajszki, M., Viskolcz, B., Oláh, C., & Váradi, C. (2025). "
        "Transparent Machine Learning Reveals Diagnostic Glycan Biomarkers in Subarachnoid Hemorrhage and Vasospasm. "
        "International Journal of Molecular Sciences, 26(16), 7727."
    )
    assert _looks_like_citation_input(kunye) is True

    # 1. Citation + text (offline-safe verification of all outputs)
    article_body = (
        "Abstract\nIn this study, we developed interpretable decision tree models using serum N-glycomic data.\n\n"
        "Methods\nFeature selection and cross-validation were applied across 120 serum samples.\n\n"
        "Results\nModels achieved accuracy up to 91% (p < 0.001).\n\n"
        "Discussion\nThese findings demonstrate transparent glycan biomarkers for vasospasm diagnosis."
    )
    res = client.post("/api/summarize", json={"citation": kunye, "text": article_body, "max_sentences": 2})
    assert res.status_code == 200
    d = res.json()
    assert d["ok"] is True
    assert d["source_meta"]["year"] == "2025"
    assert len(d["citations_all_styles"]) == 20
    assert "@article{" in d["bibtex"]
    assert "TY  - JOUR" in d["ris"]
    assert d["reference_item"] is not None
    assert len(d["sections"]["ozet"]["bullets"]) >= 1
    assert len(d["highlights"]) >= 1

    # 2. Citation only (even when offline in sandbox, bibliographic outputs still return ok=True)
    res2 = client.post("/api/summarize", json={"citation": kunye})
    assert res2.status_code == 200
    d2 = res2.json()
    assert d2["ok"] is True
    assert len(d2["citations_all_styles"]) == 20
    assert "Garami" in d2["bibtex"]


def test_tubitak_style_detection_formatting_and_conversion():
    s = SAMPLES["tubitak_sample"]
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": s["manuscript"],
            "references_text": s["references"],
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["style_detection"]["selected_style_id"] == "tubitak", f"Got {data['style_detection']['selected_style_id']}"
    assert data["refcheck"]["total_references"] == 4
    assert data["refcheck"]["matched_count"] == 4
    assert data["refcheck"]["uncited_references"] == []
    # Turkish alphabetical ordering: Huth -> Özsoylu -> Öztürk -> Sertöz must NOT raise an ordering warning
    assert not any(i["category"] == "ordering" for i in data["refcheck"]["issues"]), data["refcheck"]["issues"]

    # TÜBİTAK book reference must parse as 1 author (Sertöz, S.), title != "2008", entry_type == "book"
    book_ref = parse_single_reference("Sertöz, S. 2008. Matematiğin Aydınlık Dünyası (28. Basım). Ankara: TÜBİTAK Yayınları.", 4)
    assert len(book_ref.authors) == 1, book_ref.authors
    assert book_ref.year == "2008"
    assert "Matematiğin Aydınlık Dünyası" in book_ref.title
    assert book_ref.entry_type == "book"
    assert "TÜBİTAK" in book_ref.publisher

    # Format APA reference into TÜBİTAK format
    raw_apa = "Kaya, A., & Demir, B. (2023). Akademik atıf doğrulama. Türk Kütüphaneciliği, 37(2), 112-128."
    ref = parse_single_reference(raw_apa, 1)
    tub_formatted = format_reference(ref, "tubitak", 1)
    assert tub_formatted == 'Kaya, A., Demir, B. 2023. "Akademik atıf doğrulama", Türk Kütüphaneciliği, 37 (2), 112-128.', tub_formatted

    # Convert APA manuscript + references -> TÜBİTAK
    apa_s = SAMPLES["apa_sample"]
    conv = client.post(
        "/api/convert",
        json={
            "manuscript_text": apa_s["manuscript"],
            "references_text": apa_s["references"],
            "target_style": "tubitak",
        },
    )
    assert conv.status_code == 200
    cd = conv.json()
    assert cd["style_id"] == "tubitak"
    assert "(AuthorX vd., 2021)" in cd["converted_manuscript"]
    assert "(YazarX ve YazarY, 2023)" in cd["converted_manuscript"]
    assert any('2023. "Akademik makalelerde otomatik atıf doğrulama yöntemleri", Örnek Akademik Dergi, 37 (2), 112-128.' in r for r in cd["formatted"])
    # Verify EndNote (.enw) and Zotero/Mendeley (CSL-JSON) exports in /api/convert
    assert "%0 Journal Article" in cd["enw"]
    assert '"container-title"' in cd["csl_json"]

    # Verify importing a .csl target style file into the system
    csl_bytes = client.get("/api/styles/tubitak/csl").content
    imp_res = client.post(
        "/api/journal-style/import",
        files={"file": ("kurum_ornek.csl", csl_bytes, "application/xml")},
    )
    assert imp_res.status_code == 200
    imp_d = imp_res.json()
    assert imp_d["ok"] is True
    assert imp_d["style_id"].startswith("journal_imported_")


def test_isnad_last_and_institutional_csl_endnote_export():
    import xml.etree.ElementTree as ET
    from engines.styles import STYLE_CATALOG

    # İSNAD must be the last built-in style in STYLE_CATALOG
    builtin_keys = [k for k, v in STYLE_CATALOG.items() if not v.get("dynamic")]
    assert builtin_keys[-1] == "isnad"

    # Built-in TÜBİTAK .csl download must return valid CSL XML
    csl_res = client.get("/api/styles/tubitak/csl")
    assert csl_res.status_code == 200
    root = ET.fromstring(csl_res.text)
    assert root.tag.endswith("style")
    assert "vd." in csl_res.text

    # Institutional custom style preview + CSL + EndNote export
    payload = {
        "style_id": "ankara-uni-fen",
        "name": "Ankara Üniversitesi Fen Bilimleri Stili",
        "institution": "Ankara Üniversitesi",
        "language": "tr-TR",
        "category": "author-date",
        "author_format": "surname_initials",
        "bib_delimiter": ", ",
        "in_text_connector": "ve",
        "et_al_term": "vd.",
        "year_style": "plain_dot",
        "title_quotes": "double_comma",
        "vol_issue_style": "vol_space_paren",
        "include_doi": True,
    }
    prev_res = client.post("/api/custom-style/preview", json=payload)
    assert prev_res.status_code == 200
    pd = prev_res.json()
    assert "vd." in pd["preview"]["in_text_multi"]
    assert "https://doi.org/" in pd["preview"]["article"]

    csl_custom = client.post("/api/custom-style/export-csl", json=payload)
    assert csl_custom.status_code == 200
    ET.fromstring(csl_custom.text)

    en_res = client.post("/api/custom-style/export-endnote", json=payload)
    assert en_res.status_code == 200
    assert "EndNote Output Style" in en_res.text
    assert "Ankara Üniversitesi" in en_res.text


def test_bilingual_pdf_heading_and_initial_accented_citations():
    doc_text = (
        "1. Giriş\n"
        "fosfatidilinositol (3, 4, 5) trifosfatı önemlidir. "
        "Çoklu ilaç direnci artar (K. Bukowski vd., 2020; R. M. Bukowski, 2012). "
        "Ayrıca farklılaşma kaybı önemlidir (Tomás vd., 2012; F. Wang vd., 2021).\n\n"
        "Kaynakça / References\n"
        "Bukowski, K., Kciuk, M., & Kontek, R. (2020). Mechanisms of multidrug resistance. IJMS, 21(9).\n"
        "532\n"
        "Bukowski, R. M. (2012). Temsirolimus review. Expert Opinion, 11(5).\n"
        "Tomás, G., Tarabichi, M., & Detours, V. (2012). Thyroid cancer diagnostic. Oncogene, 31(41).\n"
        "Wang, F., Huang, J., & Guo, Y. (2021). Homoharringtonine synergizes. Biochem Pharmacol, 188.\n"
    )
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": doc_text,
            "references_text": "",
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": False,
        },
    )
    assert res.status_code == 200
    d = res.json()
    assert d["refcheck"]["total_references"] == 4, d["refcheck"]
    assert d["refcheck"]["matched_count"] == 4, d["refcheck"]
    assert d["refcheck"]["missing_in_references"] == [], d["refcheck"]
    assert d["refcheck"]["uncited_references"] == [], d["refcheck"]


def test_pdf_page_number_glued_heading_kerning_and_short_surnames():
    from engines.parser import _clean_pdf_kerning

    raw_doc = _clean_pdf_kerning(
        "1. Giriş\n"
        "Örnek bulgu (Ho vd., 2021; Wu vd., 2016) ve diğer çalışma (Prior vd., 2 012).\n\n"
        "531 Kaynakça / References\n"
        "Alpha, A. (2021). Phospho-homeostasis signaling in cells. Journal X, 10(1).\n"
        "Ho, A. L., & Brana, I. (2021). Short surname study. Journal Y, 12(2).\n"
        "https://doi.org/10.1016/B978 -0-12-801238 -3.03957 -X\n\n"
        "Prior, I. A., & Mattos, C. (2 012). Ras survey. Cancer Res, 72(10).\n"
        "Wu, H., & Liu, Q. (201 6). Kinase inhibitor study. Nature, 530(1).\n\n"
        "Dr. Öğr. Üyesi YazarX | Örnek Üniversitesi | yazarx[at]ornek.edu.tr |\n"
        "ORCID : 0000 -0000 -0000 -0001\n"
    )
    res = client.post(
        "/api/analyze",
        json={
            "manuscript_text": raw_doc,
            "references_text": "",
            "citation_style": "auto",
            "verify_crossref": False,
            "run_paperpal": False,
        },
    )
    assert res.status_code == 200
    d = res.json()
    assert d["refcheck"]["total_references"] == 4, d["refcheck"]
    assert d["refcheck"]["missing_in_references"] == [], d["refcheck"]
    # Only Alpha (index 1) is uncited; Ho (2), Prior (3), Wu (4) must all match!
    assert d["refcheck"]["uncited_references"] == [1], d["refcheck"]


if __name__ == "__main__":
    test_auto_detect_apa()
    test_auto_detect_vancouver()
    test_auto_detect_ieee()
    test_mixed_styles_and_refcheck_errors()
    test_manual_style_selection()
    test_endnote_conversion_and_bibtex_ris_roundtrip()
    test_isnad_and_presubmission_and_intext_conversion_and_exports()
    test_citation_evidence_support_and_contradiction()
    test_imrad_summarizer()
    test_paperpal_word_preflight_docx_upload()
    test_kunye_all_outputs()
    test_tubitak_style_detection_formatting_and_conversion()
    test_isnad_last_and_institutional_csl_endnote_export()
    test_bilingual_pdf_heading_and_initial_accented_citations()
    test_pdf_page_number_glued_heading_kerning_and_short_surnames()
    print("ALL TESTS PASSED SUCCESSFULLY!")
