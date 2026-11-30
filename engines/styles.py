from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .models import (
    PerReferenceStyleMatch,
    ReferenceItem,
    StyleDetectionResult,
    StyleScore,
)


STYLE_CATALOG: Dict[str, Dict[str, str]] = {
    "tubitak": {
        "id": "tubitak",
        "name": "TÜBİTAK",
        "category": "author-date",
        "description": "TÜBİTAK Proje Sonuç Raporu: YazarX, A. B. 2024. \"Başlık 123\", Dergi X, 12 (3), 45-60.",
        "example_in_text": "(YazarX vd., 2024; YazarY, 2023) veya YazarX ve YazarY (2024)",
    },
    "apa7": {
        "id": "apa7",
        "name": "APA 7th Edition",
        "category": "author-date",
        "description": "APA 7 standardı: AuthorX, A., & AuthorY, B. (2024). Title 123. Journal X, 12(3), 45-60. https://doi.org/10.1234/ex.123",
        "example_in_text": "(AuthorX & AuthorY, 2024)",
    },
    "apa6": {
        "id": "apa6",
        "name": "APA 6th Edition",
        "category": "author-date",
        "description": "APA 6 standardı: AuthorX, A., & AuthorY, B. (2024). Title 123. Journal X, 12(3), 45-60. doi:10.1234/ex.123",
        "example_in_text": "(AuthorX & AuthorY, 2024)",
    },
    "apa7_tr": {
        "id": "apa7_tr",
        "name": "APA 7 (Türkçe - ve/vd.)",
        "category": "author-date",
        "description": "Türkçe APA 7 uyarlaması: YazarX, A. ve YazarY, B. (2024). Başlık 123. Dergi X, 12(3), 45-60.",
        "example_in_text": "(YazarX ve YazarY, 2024) veya (YazarX vd., 2024)",
    },
    "vancouver": {
        "id": "vancouver",
        "name": "Vancouver (ICMJE)",
        "category": "numeric",
        "description": "Tıp ve sağlık bilimleri: 1. AuthorX A, AuthorY B. Title 123. Journal X. 2024;12(3):45-60.",
        "example_in_text": "(1) veya [1]",
    },
    "ieee": {
        "id": "ieee",
        "name": "IEEE",
        "category": "numeric",
        "description": "Mühendislik ve bilgisayar bilimleri: [1] A. AuthorX and B. AuthorY, \"Title 123,\" Journal X, vol. 12, no. 3, pp. 45-60, 2024.",
        "example_in_text": "[1], [2]",
    },
    "harvard": {
        "id": "harvard",
        "name": "Harvard",
        "category": "author-date",
        "description": "Harvard yazar-yıl standardı: AuthorX, A. and AuthorY, B. (2024) 'Title 123', Journal X, 12(3), pp. 45-60.",
        "example_in_text": "(AuthorX and AuthorY, 2024)",
    },
    "mla9": {
        "id": "mla9",
        "name": "MLA 9th Edition",
        "category": "author-date",
        "description": "Beşeri bilimler: AuthorX, NameX, and NameY AuthorY. \"Title 123.\" Journal X, vol. 12, no. 3, 2024, pp. 45-60.",
        "example_in_text": "(AuthorX 45)",
    },
    "chicago": {
        "id": "chicago",
        "name": "Chicago (Author-Date)",
        "category": "author-date",
        "description": "Tarih ve sosyal bilimler: AuthorX, NameX, and NameY AuthorY. 2024. \"Title 123.\" Journal X 12 (3): 45–60.",
        "example_in_text": "(AuthorX and AuthorY 2024)",
    },
    "ama": {
        "id": "ama",
        "name": "AMA 11th Edition",
        "category": "numeric",
        "description": "Tıp standardı: 1. AuthorX A, AuthorY B. Title 123. Journal X. 2024;12(3):45-60. doi:10.1234/ex.123",
        "example_in_text": "¹ veya [1]",
    },
    "nature": {
        "id": "nature",
        "name": "Nature",
        "category": "numeric",
        "description": "Nature standardı: 1. AuthorX, A. & AuthorY, B. Title 123. Journal X 12, 45–60 (2024).",
        "example_in_text": "¹ veya [1]",
    },
    "science": {
        "id": "science",
        "name": "Science",
        "category": "numeric",
        "description": "Science standardı: 1. A. AuthorX, B. AuthorY, Title 123. Journal X 12, 45–60 (2024).",
        "example_in_text": "(1) veya (1, 2)",
    },
    "cell": {
        "id": "cell",
        "name": "Cell",
        "category": "author-date",
        "description": "Cell Press standardı: AuthorX, A., and AuthorY, B. (2024). Title 123. Journal X 12, 45–60.",
        "example_in_text": "(AuthorX and AuthorY, 2024)",
    },
    "lancet": {
        "id": "lancet",
        "name": "The Lancet",
        "category": "numeric",
        "description": "The Lancet standardı: 1 AuthorX A, AuthorY B. Title 123. Journal X 2024; 12: 45–60.",
        "example_in_text": "¹ veya ¹˒²",
    },
    "plos": {
        "id": "plos",
        "name": "PLOS ONE",
        "category": "numeric",
        "description": "PLOS ONE standardı: 1. AuthorX A, AuthorY B. Title 123. Journal X. 2024;12(3): 45-60.",
        "example_in_text": "[1] veya [1, 2]",
    },
    "acs": {
        "id": "acs",
        "name": "ACS (Kimya)",
        "category": "numeric",
        "description": "American Chemical Society: (1) AuthorX, A.; AuthorY, B. Title 123. Journal X 2024, 12 (3), 45–60.",
        "example_in_text": "¹ veya (1)",
    },
    "rsc": {
        "id": "rsc",
        "name": "RSC (Analitik Kimya)",
        "category": "numeric",
        "description": "Royal Society of Chemistry: 1. A. AuthorX and B. AuthorY, Journal X, 2024, 12, 45–60.",
        "example_in_text": "¹ veya ¹˒²",
    },
    "springer_numeric": {
        "id": "springer_numeric",
        "name": "Springer (Sayısal)",
        "category": "numeric",
        "description": "Springer sayısal standardı: 1. AuthorX A, AuthorY B (2024) Title 123. Journal X 12:45–60.",
        "example_in_text": "[1] veya [1, 2]",
    },
    "elsevier_harvard": {
        "id": "elsevier_harvard",
        "name": "Elsevier (Harvard)",
        "category": "author-date",
        "description": "Elsevier Harvard standardı: AuthorX, A., AuthorY, B., 2024. Title 123. Journal X 12, 45–60.",
        "example_in_text": "(AuthorX and AuthorY, 2024)",
    },
    "isnad": {
        "id": "isnad",
        "name": "İSNAD 2. Edisyon",
        "category": "author-date",
        "description": "İSNAD standardı: YazarX, Adx. \"Başlık 123\". Dergi X 12/3 (2024), 45-60.",
        "example_in_text": "(YazarX, 2024, s. 45)",
    },
}


def list_styles() -> List[Dict[str, str]]:
    return list(STYLE_CATALOG.values())


# ---------------------------------------------------------------------------
# Per-style scoring functions (called one-by-one during auto-detection)
# ---------------------------------------------------------------------------

def _score_single_ref_for_style(ref_text: str, style_id: str) -> Tuple[float, List[str], List[str]]:
    """Score a single reference string against one specific citation style (0-100)."""
    s = ref_text.strip()
    points = 0.0
    max_points = 0.0
    matched: List[str] = []
    mismatched: List[str] = []

    def check(cond: bool, weight: float, ok_msg: str, fail_msg: str) -> None:
        nonlocal points, max_points
        max_points += weight
        if cond:
            points += weight
            matched.append(ok_msg)
        else:
            mismatched.append(fail_msg)

    if style_id == "apa7":
        # Surname, A. B. (Year).
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+,\s*[A-Z]\.", s)),
            25,
            "Yazar 'Soyad, A. B.' formatında",
            "Yazar 'Soyad, A. B.' formatında değil",
        )
        check(
            bool(re.search(r"\(\d{4}[a-z]?\)\.", s)),
            25,
            "Yıl parantez içinde ve nokta ile '(YYYY).'",
            "Yazar sonrası '(YYYY).' bulunamadı",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            15,
            "Numaralandırmasız (alfabetik) yazar-yıl düzeni",
            "Başta sayısal indeks var (APA numara kullanmaz)",
        )
        check(
            bool(re.search(r",\s*\d+(?:\(\d+\))?,\s*[eE]?\d+(?:[-–]\d+)?", s)),
            15,
            "Cilt(Sayı), Sayfa formatı APA ile uyumlu",
            "Cilt(Sayı), Sayfa ayrımı APA formatında değil",
        )
        check(
            not bool(re.search(r'[“"][^”"]+[”"]', s)) and not bool(re.search(r"\bpp?\.\s*\d+", s)),
            10,
            "Makale başlığı tırnaksız ve 'pp.' kısaltması yok",
            "Tırnak içi başlık veya 'pp.' kullanımı APA 7 dışıdır",
        )
        if "doi" in s.lower():
            check(
                "https://doi.org/" in s.lower(),
                10,
                "DOI 'https://doi.org/...' tam URL biçiminde",
                "APA 7'de DOI 'https://doi.org/...' biçiminde olmalıdır",
            )
        if "&" in s:
            points += 5
            max_points += 5
            matched.append("Çoklu yazarda '&' bağlacı kullanılmış")

    elif style_id == "vancouver":
        check(
            bool(re.match(r"^\d+\.\s+", s)),
            20,
            "Satır başında '1.' numaralandırma mevcut",
            "Vancouver tarzı '1.' numaralandırma yok",
        )
        check(
            bool(re.search(r"^(?:\d+\.\s+)?[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+\s+[A-Z]{1,3}[,\.]", s)),
            25,
            "Yazar 'Soyad AB' (noktasız baş harf) formatında",
            "Yazar 'Soyad AB' formatında değil",
        )
        check(
            bool(re.search(r"(?:19|20)\d{2}(?:\s+[A-Za-z]{3,9}(?:\s+\d{1,2})?)?;\s*\d+(?:\([^)]+\))?:\s*[eE]?\d+", s)),
            35,
            "'Yıl;Cilt(Sayı):Sayfa' (Vancouver/ICMJE) kalıbı eşleşti",
            "'Yıl;Cilt(Sayı):Sayfa' kalıbı yok",
        )
        check(
            not bool(re.search(r"\(\d{4}\)", s)),
            10,
            "Yıl parantez içinde değil",
            "Parantez içinde yıl Vancouver'da kullanılmaz",
        )
        check(
            not bool(re.search(r'[“"][^”"]+[”"]', s)),
            10,
            "Başlık tırnaksız",
            "Başlıkta tırnak işareti var",
        )

    elif style_id == "ieee":
        check(
            bool(re.match(r"^\[\d+\]\s+", s)),
            25,
            "Köşeli parantez '[1]' numaralandırma mevcut",
            "IEEE '[1]' numaralandırması yok",
        )
        check(
            bool(re.search(r"^(?:\[\d+\]\s+)?(?:[A-Z]\.\s*){1,3}[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+", s)),
            20,
            "Yazar 'A. B. Soyad' (önce baş harf) formatında",
            "Yazar 'A. B. Soyad' formatında değil",
        )
        check(
            bool(re.search(r'[“"][^”"]+,[”"]', s)) or bool(re.search(r'[“"][^”"]+[”"],', s)),
            25,
            "Makale başlığı çift tırnak ve virgül içinde",
            "IEEE tırnak içi başlık kalıbı yok",
        )
        check(
            bool(re.search(r"\bvol\.\s*\d+", s, re.IGNORECASE)) or bool(re.search(r"\bpp?\.\s*\d+", s, re.IGNORECASE)),
            20,
            "'vol.', 'no.', 'pp.' kısaltmaları mevcut",
            "'vol.' / 'pp.' IEEE kısaltmaları bulunamadı",
        )
        check(
            bool(re.search(r",\s*(?:[A-Za-z]{3,4}\.?\s+)?(?:19|20)\d{2}[.,]", s)),
            10,
            "Yıl referans sonunda virgül sonrası yer alıyor",
            "Yıl konumu IEEE ile uyuşmuyor",
        )

    elif style_id == "harvard":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s*[A-Z]\.", s)),
            20,
            "Yazar 'Soyad, A.' formatında",
            "Yazar 'Soyad, A.' formatında değil",
        )
        check(
            bool(re.search(r"\(\d{4}[a-z]?\)(?!\.)", s)),
            25,
            "Yıl '(YYYY)' şeklinde (sonrasında nokta olmadan)",
            "Harvard '(YYYY)' (noktasız) kalıbı yok",
        )
        check(
            bool(re.search(r"[‘'][^’']+[’']", s)),
            25,
            "Makale başlığı tek tırnak içinde",
            "Harvard tek tırnaklı başlık kalıbı yok",
        )
        check(
            bool(re.search(r"\bpp?\.\s*\d+", s, re.IGNORECASE)),
            15,
            "Sayfa aralığında 'pp.' veya 'p.' kullanılmış",
            "'pp.' sayfa ön eki yok",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            15,
            "Numarasız yazar-yıl düzeni",
            "Başta sayısal indeks var",
        )

    elif style_id == "mla9":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,}", s)),
            25,
            "Yazar tam adıyla ('Soyad, Tam Ad') yazılmış",
            "MLA tam yazar adı formatı yok",
        )
        check(
            bool(re.search(r'[“"][^”"]+\.[”"]', s)),
            25,
            "Başlık çift tırnak içinde ve nokta ile bitiyor",
            "MLA tırnak içi başlık kalıbı yok",
        )
        check(
            bool(re.search(r"\bvol\.\s*\d+,\s*no\.\s*\d+", s, re.IGNORECASE)),
            25,
            "'vol. X, no. Y' MLA dergi formatı mevcut",
            "'vol. X, no. Y' formatı bulunamadı",
        )
        check(
            bool(re.search(r",\s*(?:19|20)\d{2},\s*pp?\.\s*\d+", s, re.IGNORECASE)),
            15,
            "', Yıl, pp. Sayfa' MLA sıralaması mevcut",
            "', Yıl, pp. Sayfa' kalıbı yok",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            10,
            "Numarasız alfabetik düzen",
            "Başta sayısal indeks var",
        )

    elif style_id == "chicago":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,}", s)),
            20,
            "Yazar tam adıyla ('Soyad, Tam Ad') yazılmış",
            "Chicago tam yazar adı formatı yok",
        )
        check(
            bool(re.search(r"\.\s*(?:19|20)\d{2}\.\s*[“\"]", s)),
            35,
            "Yazar sonrası parantezsiz '. Yıl. \"Başlık\"' kalıbı mevcut",
            "Chicago '. Yıl. \"Başlık\"' kalıbı yok",
        )
        check(
            bool(re.search(r"\d+\s*\(\d+\)\s*:\s*\d+", s)),
            25,
            "'Cilt (Sayı): Sayfa' Chicago kalıbı mevcut",
            "'Cilt (Sayı): Sayfa' kalıbı yok",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            20,
            "Numarasız yazar-yıl düzeni",
            "Başta sayısal indeks var",
        )

    elif style_id == "ama":
        check(
            bool(re.match(r"^\d+\.\s+", s)),
            20,
            "Satır başında '1.' numaralandırma mevcut",
            "AMA '1.' numaralandırması yok",
        )
        check(
            bool(re.search(r"^(?:\d+\.\s+)?[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+\s+[A-Z]{1,3}[,\.]", s)),
            25,
            "Yazar 'Soyad AB' formatında",
            "Yazar 'Soyad AB' formatında değil",
        )
        check(
            bool(re.search(r"\.\s*(?:19|20)\d{2};\d+(?:\([^)]+\))?:\d+", s)),
            30,
            "Dergi sonrası nokta ve 'Yıl;Cilt(Sayı):Sayfa' AMA kalıbı",
            "AMA 'Dergi. Yıl;Cilt(Sayı):Sayfa' kalıbı yok",
        )
        check(
            bool(re.search(r"\bdoi:10\.", s)),
            15,
            "AMA tarzı 'doi:10....' (boşluksuz) formatı",
            "AMA 'doi:10...' formatı yok",
        )
        check(
            not bool(re.search(r"\(\d{4}\)", s)),
            10,
            "Yıl parantez içinde değil",
            "Parantez içinde yıl var",
        )

    elif style_id == "nature":
        check(
            bool(re.match(r"^\d+\.\s+", s)),
            20,
            "Satır başında '1.' numaralandırma mevcut",
            "Nature '1.' numaralandırması yok",
        )
        check(
            bool(re.search(r"^(?:\d+\.\s+)?[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s*[A-Z]\.", s)),
            25,
            "Yazar 'Soyad, A. B.' formatında",
            "Nature 'Soyad, A. B.' formatı yok",
        )
        check(
            bool(re.search(r"\d+,\s*[eE]?\d+(?:[-–]\d+)?\s*\((?:19|20)\d{2}\)\.?$", s)),
            40,
            "Referans sonunda 'Cilt, Sayfa (Yıl).' Nature kalıbı mevcut",
            "Nature 'Cilt, Sayfa (Yıl).' sonlanışı yok",
        )
        check(
            not bool(re.search(r'[“"][^”"]+[”"]', s)),
            15,
            "Başlık tırnaksız",
            "Başlıkta tırnak var",
        )

    elif style_id == "isnad":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+,\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,}", s)),
            25,
            "Yazar tam adıyla ('Soyad, Ad') yazılmış",
            "İSNAD tam yazar adı ('Soyad, Ad') formatı yok",
        )
        check(
            bool(re.search(r'[“"][^”"]+[”"]\.', s)),
            25,
            "Başlık tırnak içinde ve sonrasında nokta ('\"Başlık\".')",
            "İSNAD '\"Başlık\".' tırnak kalıbı yok",
        )
        check(
            bool(re.search(r"\d+/\d+\s*\((?:19|20)\d{2}\)", s)),
            35,
            "'Cilt/Sayı (Yıl)' İSNAD dergi kalıbı eşleşti",
            "İSNAD 'Cilt/Sayı (Yıl)' kalıbı bulunamadı",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            15,
            "Numarasız alfabetik kaynakça düzeni",
            "Başta sayısal indeks var",
        )

    elif style_id == "apa7_tr":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+,\s*[A-ZÇĞİÖŞÜ]\.", s)),
            25,
            "Yazar 'Soyad, A. B.' formatında",
            "Yazar 'Soyad, A. B.' formatında değil",
        )
        check(
            bool(re.search(r"\(\d{4}[a-z]?\)\.", s)),
            25,
            "Yıl '(YYYY).' formatında",
            "Yazar sonrası '(YYYY).' bulunamadı",
        )
        check(
            bool(re.search(r"\b(?:ve|vd\.)\b", s)),
            25,
            "Türkçe 've' / 'vd.' bağlacı kullanılmış",
            "Türkçe APA 've' / 'vd.' bağlacı bulunamadı",
        )
        check(
            bool(re.search(r",\s*\d+(?:\(\d+\))?,\s*[eE]?\d+(?:[-–]\d+)?", s)),
            15,
            "Cilt(Sayı), Sayfa formatı APA ile uyumlu",
            "Cilt(Sayı), Sayfa ayrımı APA formatında değil",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            10,
            "Numarasız alfabetik düzen",
            "Başta sayısal indeks var",
        )

    elif style_id == "tubitak":
        check(
            bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+,\s*[A-ZÇĞİÖŞÜ]\.", s)),
            20,
            "Yazar 'Soyad, A.' (baş harf) formatında",
            "TÜBİTAK 'Soyad, A.' yazar formatı bulunamadı",
        )
        check(
            bool(re.search(r"(?:\.|[A-ZÇĞİÖŞÜ])\s+(?:19|20)\d{2}[a-z]?\.\s+", s)) and not bool(re.search(r"\(\d{4}[a-z]?\)\.", s)),
            30,
            "Yazar sonrası parantezsiz 'Yıl.' (TÜBİTAK) kalıbı mevcut",
            "TÜBİTAK parantezsiz 'Yıl.' formatı bulunamadı",
        )
        check(
            bool(re.search(r'[“"][^”"]+[”"],\s+', s)) or bool(re.search(r"Son erişim tarihi:", s, re.IGNORECASE)) or bool(re.search(r"\(\d+\.\s*Basım\)\.", s, re.IGNORECASE)),
            25,
            "TÜBİTAK tırnaklı başlık ve virgül ('\"Başlık\",') veya kitap/web kalıbı eşleşti",
            "TÜBİTAK '\"Başlık\",' kalıbı bulunamadı",
        )
        check(
            bool(re.search(r",\s*\d+(?:\s*\(\d+\))?,\s*[eE]?\d+(?:[-–]\d+)?", s)) or bool(re.search(r":\s*[A-ZÇĞİÖŞÜ][^\.]+\.?$", s)),
            15,
            "Dergi Cilt (Sayı), Sayfa veya Basım Yeri: Yayınevi formatı uyumlu",
            "TÜBİTAK 'Dergi, Cilt (Sayı), Sayfa' veya 'Şehir: Yayınevi' ayrımı bulunamadı",
        )
        check(
            not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)),
            10,
            "Numarasız alfabetik düzen (TÜBİTAK)",
            "Başta sayısal indeks var (TÜBİTAK alfabetik düzen kullanır)",
        )

    elif style_id == "apa6":
        check(bool(re.search(r"^[A-ZÇĞİÖŞÜ][a-zçğıöşüA-Z'\-]+,\s*[A-Z]\.", s)), 25, "Yazar 'Soyad, A.' formatında", "Yazar formatı APA 6 ile uyumlu değil")
        check(bool(re.search(r"\(\d{4}[a-z]?\)\.", s)), 25, "Yıl '(YYYY).' formatında", "Yazar sonrası '(YYYY).' bulunamadı")
        check(not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)), 15, "Numarasız yazar-yıl düzeni", "Başta sayısal indeks var")
        check(bool(re.search(r"\bdoi:\s*10\.", s, re.IGNORECASE)), 20, "APA 6 'doi:10....' biçimi kullanılmış", "APA 6 'doi:10....' ön eki bulunamadı")
        check(bool(re.search(r",\s*\d+(?:\(\d+\))?,\s*[eE]?\d+(?:[-–]\d+)?", s)), 15, "Cilt(Sayı), Sayfa formatı uyumlu", "Cilt(Sayı), Sayfa ayrımı bulunamadı")

    elif style_id in ("science", "cell", "lancet", "plos", "acs", "rsc", "springer_numeric", "elsevier_harvard"):
        is_num_s = STYLE_CATALOG[style_id]["category"] == "numeric"
        if is_num_s:
            check(bool(re.match(r"^(?:\[\d+\]|\(\d+\)|\d+\.?)\s+", s)), 25, "Sayısal kaynakça numaralandırması mevcut", "Sayısal indeks bulunamadı")
        else:
            check(not bool(re.match(r"^(?:\[\d+\]|\d+\.)", s)), 20, "Numarasız yazar-yıl düzeni", "Başta sayısal indeks var")
        if style_id == "acs":
            check(";" in s and bool(re.search(r"(?:19|20)\d{2},\s*\d+", s)), 40, "ACS '; ' yazar ayracı ve 'Yıl, Cilt' kalıbı mevcut", "ACS kalıbı eşleşmedi")
        elif style_id == "rsc":
            check(bool(re.search(r",\s*(?:19|20)\d{2},\s*\d+", s)), 40, "RSC ', Yıl, Cilt' kalıbı mevcut", "RSC kalıbı eşleşmedi")
        elif style_id == "springer_numeric":
            check(bool(re.search(r"\(\d{4}\)\s+[A-Z]", s)) and bool(re.search(r"\d+:\d+", s)), 40, "Springer '(Yıl) Başlık' ve 'Cilt:Sayfa' kalıbı", "Springer sayısal kalıbı yok")
        elif style_id == "elsevier_harvard":
            check(bool(re.search(r",\s*(?:19|20)\d{2}\.\s+", s)), 40, "Elsevier ', Yıl.' kalıbı mevcut", "Elsevier ', Yıl.' kalıbı yok")
        elif style_id == "cell":
            check(bool(re.search(r"\(\d{4}\)\.", s)) and bool(re.search(r"\s\d+,\s*\d+", s)), 40, "Cell '(Yıl).' ve 'Dergi Cilt, Sayfa' kalıbı", "Cell kalıbı yok")
        elif style_id == "science":
            check(bool(re.search(r"\(\d{4}\)\.?$", s)) and bool(re.search(r"^(?:\d+\.\s+)?[A-Z]\.\s+", s)), 40, "Science 'A. Soyad' ve sonda '(Yıl).' kalıbı", "Science kalıbı yok")
        else:
            check(bool(re.search(r"(?:19|20)\d{2};\s*\d+", s)), 40, "'Yıl; Cilt' tıbbi dergi kalıbı mevcut", "'Yıl; Cilt' kalıbı yok")

    score = round((points / max_points) * 100.0, 1) if max_points > 0 else 0.0
    return score, matched, mismatched


def _score_in_text_for_style(body_text: str, style_id: str) -> Tuple[float, List[str], List[str]]:
    """Score manuscript body in-text citations against a specific style."""
    if not body_text or len(body_text.strip()) < 20:
        return 0.0, [], []

    # Count in-text citation families
    apa_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+(?:&|ve)\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+(?:et\s+al|vd)\.?)?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^)]+)?\)", body_text)
    harvard_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+and\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+et\s+al\.?)?,\s*(?:19|20)\d{2}[a-z]?\)", body_text)
    chicago_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+and\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+et\s+al\.?)?\s+(?:19|20)\d{2}[a-z]?\)", body_text)
    mla_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+and\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+)?\s+\d{1,4}(?:[-–]\d{1,4})?\)", body_text)
    narrative_tr = re.findall(r"\b[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+ve\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+vd\.?)?\s*\((?:19|20)\d{2}[a-z]?(?:,\s*(?:19|20)\d{2}[a-z]?)*\)", body_text)
    bracket_num = re.findall(r"\[\d+(?:\s*[-–,]\s*\d+)*\]", body_text)
    paren_num = re.findall(r"(?<!\w)\(\d+(?:\s*[-–,]\s*\d+)*\)", body_text)
    super_num = re.findall(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+", body_text)

    has_any = any([apa_paren, harvard_paren, chicago_paren, mla_paren, narrative_tr, bracket_num, paren_num, super_num])
    if not has_any:
        return 0.0, [], ["Metin içi atıf kalıbı tespit edilemedi"]

    matched: List[str] = []
    mismatched: List[str] = []
    score = 0.0

    if style_id == "apa7":
        if apa_paren:
            score = 85.0
            if any("&" in c for c in apa_paren):
                score = 98.0
                matched.append(f"Metin içinde APA '&' yazar-yıl atıfları bulundu ({len(apa_paren)} adet)")
            else:
                matched.append(f"Metin içinde virgüllü '(Yazar, Yıl)' atıfları bulundu ({len(apa_paren)} adet)")
        elif bracket_num or paren_num:
            score = 10.0
            mismatched.append("Metin içi atıflar sayısal; APA yazar-yıl formatı bekler")
    elif style_id == "harvard":
        if harvard_paren:
            score = 92.0 if any(" and " in c for c in harvard_paren) else 80.0
            matched.append(f"Metin içinde Harvard '(Yazar, Yıl)' atıfları bulundu ({len(harvard_paren)} adet)")
        elif apa_paren:
            score = 65.0
            matched.append("Virgüllü yazar-yıl atıfı mevcut ancak '&' kullanımı Harvard'dan ziyade APA'ya yakın")
        else:
            score = 10.0
            mismatched.append("Harvard metin içi '(Yazar, Yıl)' atıfı bulunamadı")
    elif style_id == "chicago":
        if chicago_paren:
            score = 95.0
            matched.append(f"Metin içinde virgülsüz Chicago '(Yazar Yıl)' atıfı bulundu ({len(chicago_paren)} adet)")
        elif apa_paren:
            score = 45.0
            mismatched.append("Metin içi atıflarda yıl öncesi virgül var (Chicago Author-Date virgül kullanmaz)")
        else:
            score = 10.0
            mismatched.append("Chicago '(Yazar Yıl)' atıfı bulunamadı")
    elif style_id == "mla9":
        if mla_paren:
            score = 95.0
            matched.append(f"Metin içinde MLA '(Yazar Sayfa)' atıfı bulundu ({len(mla_paren)} adet)")
        else:
            score = 15.0
            mismatched.append("MLA '(Yazar Sayfa)' atıfı bulunamadı")
    elif style_id == "ieee":
        if bracket_num:
            score = 95.0
            matched.append(f"Metin içinde IEEE köşeli parantez '[1]' atıfları bulundu ({len(bracket_num)} adet)")
        else:
            score = 10.0
            mismatched.append("IEEE '[1]' köşeli parantez atıfı bulunamadı")
    elif style_id == "vancouver":
        if paren_num or bracket_num or super_num:
            cnt = len(paren_num) + len(bracket_num) + len(super_num)
            score = 92.0 if (paren_num or super_num) else 82.0
            matched.append(f"Metin içinde sayısal Vancouver atıfları bulundu ({cnt} adet)")
        else:
            score = 10.0
            mismatched.append("Sayısal metin içi atıf bulunamadı")
    elif style_id in ("ama", "nature"):
        if super_num:
            score = 96.0
            matched.append(f"Metin içinde üs simge (superscript) atıflar bulundu ({len(super_num)} adet)")
        elif bracket_num or paren_num:
            score = 72.0
            matched.append("Metin içinde sayısal atıf bulundu")
        else:
            score = 10.0
            mismatched.append("Sayısal / üs simge metin içi atıf bulunamadı")
    elif style_id == "isnad":
        isnad_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+ve\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+|\s+vd\.?)?,\s*(?:19|20)\d{2}(?:,\s*s\.\s*\d+(?:[-–]\d+)?)?\)", body_text)
        if isnad_paren:
            score = 95.0 if any("s." in c for c in isnad_paren) else 80.0
            matched.append(f"Metin içinde İSNAD '(Yazar, Yıl, s. X)' atıfları bulundu ({len(isnad_paren)} adet)")
        elif apa_paren:
            score = 55.0
            matched.append("Yazar-yıl atıfı mevcut")
        else:
            score = 10.0
            mismatched.append("İSNAD metin içi atıf kalıbı bulunamadı")
    elif style_id == "apa7_tr":
        tr_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+ve\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü'\-]+|\s+vd\.?),\s*(?:19|20)\d{2}[a-z]?\)", body_text)
        if tr_paren:
            score = 98.0
            matched.append(f"Metin içinde Türkçe APA 've / vd.' atıfları bulundu ({len(tr_paren)} adet)")
        elif apa_paren:
            score = 75.0
            matched.append("Virgüllü '(Yazar, Yıl)' atıfları bulundu")
        else:
            score = 10.0
            mismatched.append("Türkçe APA metin içi atıfı bulunamadı")
    elif style_id == "apa6":
        if apa_paren:
            score = 88.0 if any("&" in c for c in apa_paren) else 78.0
            matched.append(f"Metin içinde APA 6 yazar-yıl atıfları bulundu ({len(apa_paren)} adet)")
        else:
            score = 10.0
            mismatched.append("APA 6 metin içi '(Yazar, Yıl)' atıfı bulunamadı")
    elif style_id in ("cell", "elsevier_harvard"):
        if harvard_paren or apa_paren:
            score = 82.0 if harvard_paren else 65.0
            matched.append("Metin içinde yazar-yıl atıfları bulundu")
        else:
            score = 10.0
            mismatched.append("Yazar-yıl metin içi atıf bulunamadı")
    elif style_id in ("science", "lancet", "plos", "acs", "rsc", "springer_numeric"):
        if bracket_num or paren_num or super_num:
            score = 86.0 if (super_num and style_id in ("lancet", "acs", "rsc")) or (bracket_num and style_id in ("plos", "springer_numeric")) or (paren_num and style_id == "science") else 72.0
            matched.append("Metin içinde sayısal atıf bulundu")
        else:
            score = 10.0
            mismatched.append("Sayısal metin içi atıf bulunamadı")
    elif style_id == "tubitak":
        tub_paren = re.findall(r"\([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+ve\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+vd\.?)?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^)]+)?\)", body_text)
        has_tr_marker = any((" ve " in c or "vd." in c or ";" in c) for c in (tub_paren + narrative_tr))
        if tub_paren or narrative_tr:
            cnt = len(tub_paren) + len(narrative_tr)
            score = 96.0 if has_tr_marker else 80.0
            matched.append(f"Metin içinde TÜBİTAK soyadı-yıl ('ve / vd.') atıfları bulundu ({cnt} adet)")
        elif apa_paren:
            score = 65.0
            matched.append("Yazar-yıl atıfları mevcut")
        else:
            score = 10.0
            mismatched.append("TÜBİTAK soyadı-yıl metin içi atıfı bulunamadı")

    return score, matched, mismatched


def detect_citation_style(
    body_text: str,
    raw_references: List[str],
    requested_style: str = "auto",
) -> StyleDetectionResult:
    """
    Evaluate ALL supported citation styles one-by-one.
    - If requested_style == "auto" (or empty/unknown), picks the highest-scoring style automatically.
    - If requested_style is a valid style_id, selects that style while STILL returning the full
      one-by-one comparison scores and per-reference style breakdown so the user sees any mismatches.
    """
    has_body = bool(body_text and len(body_text.strip()) >= 20)
    has_refs = bool(raw_references)

    all_scores: List[StyleScore] = []

    for style_id, meta in STYLE_CATALOG.items():
        in_text_score, it_matched, it_mismatched = _score_in_text_for_style(body_text, style_id)

        if has_refs:
            ref_scores = []
            agg_matched: Dict[str, int] = {}
            agg_mismatched: Dict[str, int] = {}
            for raw in raw_references:
                rs, m_list, mm_list = _score_single_ref_for_style(raw, style_id)
                ref_scores.append(rs)
                for m in m_list:
                    agg_matched[m] = agg_matched.get(m, 0) + 1
                for mm in mm_list:
                    agg_mismatched[mm] = agg_mismatched.get(mm, 0) + 1
            ref_avg = round(sum(ref_scores) / len(ref_scores), 1)
            top_matched = [k for k, _ in sorted(agg_matched.items(), key=lambda x: -x[1])[:4]]
            top_mismatched = [k for k, _ in sorted(agg_mismatched.items(), key=lambda x: -x[1])[:3]]
        else:
            ref_avg = 0.0
            top_matched = []
            top_mismatched = []

        if has_body and has_refs and (in_text_score > 0 or it_mismatched):
            combined = round(0.35 * in_text_score + 0.65 * ref_avg, 1)
        elif has_refs:
            combined = ref_avg
        elif has_body:
            combined = in_text_score
        else:
            combined = 0.0

        all_scores.append(
            StyleScore(
                style_id=style_id,
                style_name=meta["name"],
                category=meta["category"],
                score=combined,
                in_text_score=round(in_text_score, 1),
                reference_score=ref_avg,
                matched_signals=(it_matched + top_matched)[:5],
                mismatched_signals=(it_mismatched + top_mismatched)[:4],
            )
        )

    all_scores.sort(key=lambda x: x.score, reverse=True)

    is_manual = requested_style in STYLE_CATALOG
    if is_manual:
        chosen = next(s for s in all_scores if s.style_id == requested_style)
        mode = "manual"
    else:
        chosen = all_scores[0] if all_scores else StyleScore(
            style_id="apa7", style_name="APA 7th Edition", category="author-date",
            score=0.0, in_text_score=0.0, reference_score=0.0,
        )
        mode = "auto"

    # Per-reference style classification (detects mixed styles across references!)
    per_ref_matches: List[PerReferenceStyleMatch] = []
    distinct_detected = set()
    for idx, raw in enumerate(raw_references, 1):
        best_sid = "apa7"
        best_score = -1.0
        for style_id in STYLE_CATALOG:
            sc, _, _ = _score_single_ref_for_style(raw, style_id)
            if sc > best_score:
                best_score = sc
                best_sid = style_id
        # Treat Vancouver & AMA as compatible siblings unless strongly distinct
        compatible = (best_sid == chosen.style_id) or (
            {best_sid, chosen.style_id} == {"vancouver", "ama"} and best_score - _score_single_ref_for_style(raw, chosen.style_id)[0] < 12
        )
        if compatible:
            best_sid = chosen.style_id
        distinct_detected.add(best_sid)
        per_ref_matches.append(
            PerReferenceStyleMatch(
                index=idx,
                raw_text=raw,
                detected_style_id=best_sid,
                detected_style_name=STYLE_CATALOG[best_sid]["name"],
                confidence=round(best_score, 1),
                matches_dominant=compatible,
            )
        )

    divergent = [p for p in per_ref_matches if not p.matches_dominant]
    is_mixed = len(divergent) > 0 and len(raw_references) >= 2
    mixed_warning = None
    if is_mixed:
        div_desc = ", ".join(f"#{p.index} ({p.detected_style_name})" for p in divergent[:5])
        mixed_warning = (
            f"Karışık atıf stili tespit edildi! Baskın/seçili stil {chosen.style_name}, "
            f"ancak şu kaynaklar farklı stillerde yazılmış görünüyor: {div_desc}."
        )

    return StyleDetectionResult(
        mode=mode,
        selected_style_id=chosen.style_id,
        selected_style_name=chosen.style_name,
        confidence=chosen.score,
        is_mixed_styles=is_mixed,
        mixed_warning=mixed_warning,
        all_style_scores=all_scores,
        per_reference_styles=per_ref_matches,
    )


# ---------------------------------------------------------------------------
# EndNote-like Citation Formatter (Convert any ReferenceItem to any Style)
# ---------------------------------------------------------------------------

def _parse_author_parts(author: str) -> Tuple[str, List[str], str]:
    """Return (surname, initials_list, full_given_name) from various author formats."""
    a = author.strip()
    if not a or a.lower() in ("et al", "et al."):
        return "et al.", [], ""

    if "," in a:
        parts = [p.strip() for p in a.split(",", 1)]
        surname = parts[0]
        given = parts[1]
        tokens = [t.strip(".") for t in re.split(r"[\s\.]+", given) if t.strip(".")]
        initials = [t[0].upper() for t in tokens if t]
        return surname, initials, given

    tokens = a.split()
    if len(tokens) == 1:
        return tokens[0], [], ""

    # Check if Vancouver format "Smith JA" (last token is 1-3 uppercase letters)
    if re.match(r"^[A-Z]{1,3}$", tokens[-1]):
        surname = " ".join(tokens[:-1])
        initials = list(tokens[-1])
        return surname, initials, " ".join(f"{c}." for c in initials)

    # Otherwise "John A. Smith" or "J. A. Smith"
    surname = tokens[-1]
    given_tokens = [t.strip(".") for t in tokens[:-1] if t.strip(".")]
    initials = [t[0].upper() for t in given_tokens if t]
    return surname, initials, " ".join(tokens[:-1])


def _format_authors(authors: List[str], style_id: str) -> str:
    clean_authors = [a for a in authors if a and a.lower() not in ("et al", "et al.")]
    has_et_al = any(a.lower() in ("et al", "et al.") for a in authors)
    if not clean_authors:
        return "Anonim"

    formatted: List[str] = []
    for a in clean_authors:
        surname, initials, given = _parse_author_parts(a)
        if style_id in ("apa7", "apa6", "apa7_tr", "nature", "tubitak", "cell", "acs", "elsevier_harvard"):
            init_str = " ".join(f"{i}." for i in initials)
            formatted.append(f"{surname}, {init_str}".strip(", "))
        elif style_id == "harvard":
            init_str = "".join(f"{i}." for i in initials)
            formatted.append(f"{surname}, {init_str}".strip(", "))
        elif style_id in ("vancouver", "ama", "lancet", "plos", "springer_numeric"):
            init_str = "".join(initials)
            formatted.append(f"{surname} {init_str}".strip())
        elif style_id in ("ieee", "science", "rsc"):
            init_str = " ".join(f"{i}." for i in initials)
            formatted.append(f"{init_str} {surname}".strip())
        elif style_id in ("mla9", "chicago", "isnad"):
            if len(formatted) == 0:
                formatted.append(f"{surname}, {given}".strip(", "))
            else:
                formatted.append(f"{given} {surname}".strip())

    if style_id in ("apa7", "apa6"):
        if len(formatted) == 1:
            res = formatted[0]
        elif len(formatted) <= (20 if style_id == "apa7" else 7):
            res = ", ".join(formatted[:-1]) + ", & " + formatted[-1]
        else:
            keep = 19 if style_id == "apa7" else 6
            res = ", ".join(formatted[:keep]) + ", ... " + formatted[-1]
    elif style_id == "acs":
        res = "; ".join(formatted)
    elif style_id in ("cell", "rsc"):
        res = formatted[0] if len(formatted) == 1 else (", ".join(formatted[:-1]) + " and " + formatted[-1])
    elif style_id in ("science", "elsevier_harvard", "lancet", "plos", "springer_numeric"):
        res = ", ".join(formatted[:6]) + (", et al." if len(formatted) > 6 else "")
    elif style_id == "apa7_tr":
        if len(formatted) == 1:
            res = formatted[0]
        elif len(formatted) <= 20:
            res = ", ".join(formatted[:-1]) + " ve " + formatted[-1]
        else:
            res = ", ".join(formatted[:19]) + ", ... " + formatted[-1]
    elif style_id == "tubitak":
        res = ", ".join(formatted)
    elif style_id == "isnad":
        if len(formatted) == 1:
            res = formatted[0]
        else:
            res = " - ".join(formatted)
    elif style_id == "nature":
        if len(formatted) > 5 or has_et_al:
            res = f"{formatted[0]} et al."
        elif len(formatted) == 1:
            res = formatted[0]
        else:
            res = ", ".join(formatted[:-1]) + " & " + formatted[-1]
    elif style_id in ("vancouver", "ama"):
        if len(formatted) > 6:
            res = ", ".join(formatted[:6]) + ", et al."
        else:
            res = ", ".join(formatted)
    elif style_id == "ieee":
        if len(formatted) == 1:
            res = formatted[0]
        elif len(formatted) == 2:
            res = f"{formatted[0]} and {formatted[1]}"
        elif len(formatted) <= 6:
            res = ", ".join(formatted[:-1]) + ", and " + formatted[-1]
        else:
            res = f"{formatted[0]} et al."
    elif style_id == "harvard":
        if len(formatted) == 1:
            res = formatted[0]
        else:
            res = ", ".join(formatted[:-1]) + " and " + formatted[-1]
    elif style_id in ("mla9", "chicago"):
        if len(formatted) == 1:
            res = formatted[0]
        elif len(formatted) == 2:
            res = f"{formatted[0]}, and {formatted[1]}"
        else:
            res = f"{formatted[0]}, et al." if style_id == "mla9" else ", ".join(formatted[:-1]) + ", and " + formatted[-1]
    else:
        res = ", ".join(formatted)

    if has_et_al and "et al" not in res.lower():
        res = f"{res}, et al."
    return res


def format_reference(ref: ReferenceItem, style_id: str, index: int = 1) -> str:
    """Format a structured ReferenceItem into any supported or dynamically fetched citation style."""
    if style_id.startswith("journal_"):
        from .journal_styles import DYNAMIC_STYLES, format_dynamic_reference
        if style_id in DYNAMIC_STYLES:
            return format_dynamic_reference(ref, style_id, index)

    if style_id not in STYLE_CATALOG:
        style_id = "apa7"

    authors = _format_authors(ref.authors, style_id)
    year = ref.year or "n.d."
    title = (ref.title or "Başlıksız Çalışma").rstrip(".")
    journal = (ref.journal or "").rstrip(".")
    vol = ref.volume
    iss = ref.issue
    pages = ref.pages
    doi = ref.doi.strip() if ref.doi else ""

    if style_id == "apa7":
        parts = [f"{authors} ({year}). {title}."]
        j_part = ""
        if journal:
            j_part = journal
            if vol:
                j_part += f", {vol}"
                if iss:
                    j_part += f"({iss})"
            if pages:
                j_part += f", {pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"https://doi.org/{doi}")
        return " ".join(parts)

    if style_id == "vancouver":
        parts = [f"{index}. {authors}. {title}."]
        if journal:
            j_part = f"{journal}. {year}"
            if vol:
                j_part += f";{vol}"
                if iss:
                    j_part += f"({iss})"
                if pages:
                    j_part += f":{pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"doi:{doi}")
        return " ".join(parts)

    if style_id == "ama":
        parts = [f"{index}. {authors}. {title}."]
        if journal:
            j_part = f"{journal}. {year}"
            if vol:
                j_part += f";{vol}"
                if iss:
                    j_part += f"({iss})"
                if pages:
                    j_part += f":{pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"doi:{doi}")
        return " ".join(parts)

    if style_id == "ieee":
        segments = [f"[{index}] {authors}, \"{title},\""]
        if journal:
            segments.append(journal + ",")
        if vol:
            segments.append(f"vol. {vol},")
        if iss:
            segments.append(f"no. {iss},")
        if pages:
            segments.append(f"pp. {pages},")
        segments.append(f"{year}.")
        if doi:
            segments.append(f"doi: {doi}.")
        return " ".join(segments)

    if style_id == "harvard":
        parts = [f"{authors} ({year}) '{title}',"]
        if journal:
            j_part = journal
            if vol:
                j_part += f", {vol}"
                if iss:
                    j_part += f"({iss})"
            if pages:
                j_part += f", pp. {pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"doi:{doi}.")
        return " ".join(parts)

    if style_id == "mla9":
        parts = [f"{authors}. \"{title}.\""]
        if journal:
            j_segs = [journal]
            if vol:
                j_segs.append(f"vol. {vol}")
            if iss:
                j_segs.append(f"no. {iss}")
            j_segs.append(year)
            if pages:
                j_segs.append(f"pp. {pages}")
            parts.append(", ".join(j_segs) + ".")
        if doi:
            parts.append(f"https://doi.org/{doi}.")
        return " ".join(parts)

    if style_id == "chicago":
        parts = [f"{authors}. {year}. \"{title}.\""]
        if journal:
            j_part = journal
            if vol:
                j_part += f" {vol}"
                if iss:
                    j_part += f" ({iss})"
            if pages:
                j_part += f": {pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"https://doi.org/{doi}.")
        return " ".join(parts)

    if style_id == "nature":
        parts = [f"{index}. {authors} {title}."]
        if journal:
            j_part = journal
            if vol:
                j_part += f" {vol},"
            if pages:
                j_part += f" {pages}"
            j_part += f" ({year})."
            parts.append(j_part)
        return " ".join(parts)

    if style_id == "isnad":
        parts = [f"{authors}. \"{title}\"."]
        if journal:
            j_part = journal
            if vol and iss:
                j_part += f" {vol}/{iss}"
            elif vol:
                j_part += f" {vol}"
            j_part += f" ({year})"
            if pages:
                j_part += f", {pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"https://doi.org/{doi}")
        return " ".join(parts)

    if style_id == "apa7_tr":
        parts = [f"{authors} ({year}). {title}."]
        if journal:
            j_part = journal
            if vol:
                j_part += f", {vol}"
                if iss:
                    j_part += f"({iss})"
            if pages:
                j_part += f", {pages}"
            j_part += "."
            parts.append(j_part)
        if doi:
            parts.append(f"https://doi.org/{doi}")
        return " ".join(parts)

    if style_id == "tubitak":
        # TÜBİTAK Proje Sonuç Raporu Kuralları:
        # Periyodik: Soyadı, A. B. Yıl. "Makale Başlığı", Dergi Adı, Cilt (Sayı), Sayfa.
        # Kitap: Soyadı, A. B. Yıl. Kitabın adı. Basım Yeri: Yayınevi.
        # İnternet: Soyadı, A. B. "Metin başlığı". Site/Yayıncı. URL Son erişim tarihi: ...
        a_str = authors if authors.endswith(".") else f"{authors}."
        entry_type = (ref.entry_type or "article").lower()
        if entry_type == "book" or (ref.publisher and not journal):
            parts = [f"{a_str} {year}. {title}."]
            if ref.publisher:
                parts.append(f"{ref.publisher.rstrip('.')}.")
            return " ".join(parts)
        if entry_type == "website" or (ref.url and not journal):
            parts = [f"{a_str} \"{title}\"."]
            if ref.publisher:
                parts.append(f"{ref.publisher.rstrip('.')}.")
            if ref.url:
                parts.append(ref.url.strip())
            return " ".join(parts)
        if journal:
            j_part = journal
            if vol:
                j_part += f", {vol}"
                if iss:
                    j_part += f" ({iss})"
            if pages:
                j_part += f", {pages}"
            j_part += "."
            return f"{a_str} {year}. \"{title}\", {j_part}"
        return f"{a_str} {year}. \"{title}\"."

    if style_id == "apa6":
        parts = [f"{authors} ({year}). {title}."]
        if journal:
            j_part = journal + (f", {vol}" if vol else "") + (f"({iss})" if (vol and iss) else "") + (f", {pages}" if pages else "") + "."
            parts.append(j_part)
        if doi:
            parts.append(f"doi:{doi}")
        return " ".join(parts)

    if style_id == "science":
        j_part = f"{journal} {vol}" if (journal and vol) else journal
        if pages:
            j_part += f", {pages}"
        return f"{index}. {authors}, {title}. {j_part} ({year}).".replace("  ", " ")

    if style_id == "cell":
        j_part = f"{journal} {vol}" if (journal and vol) else journal
        if pages:
            j_part += f", {pages}"
        return f"{authors} ({year}). {title}. {j_part}.".replace("..", ".")

    if style_id == "lancet":
        j_part = f"{journal} {year}" + (f"; {vol}" if vol else "") + (f": {pages}" if pages else "") + "."
        return f"{index} {authors}. {title}. {j_part}".replace("..", ".")

    if style_id == "plos":
        j_part = f"{journal}. {year}" + (f";{vol}" if vol else "") + (f"({iss})" if (vol and iss) else "") + (f": {pages}" if pages else "") + "."
        res = f"{index}. {authors}. {title}. {j_part}"
        return f"{res} https://doi.org/{doi}" if doi else res

    if style_id == "acs":
        j_part = f"{journal} {year}" + (f", {vol}" if vol else "") + (f" ({iss})" if (vol and iss) else "") + (f", {pages}" if pages else "") + "."
        res = f"({index}) {authors}. {title}. {j_part}"
        return f"{res} DOI: {doi}." if doi else res

    if style_id == "rsc":
        parts = [f"{index}. {authors},"]
        if journal:
            parts.append(f"{journal},")
        parts.append(f"{year},")
        if vol:
            parts.append(f"{vol}{',' if pages else '.'}")
        if pages:
            parts.append(f"{pages}.")
        return " ".join(parts).replace("..", ".")

    if style_id == "springer_numeric":
        j_part = f"{journal} {vol}" + (f":{pages}" if pages else "") + "."
        res = f"{index}. {authors} ({year}) {title}. {j_part}"
        return f"{res} https://doi.org/{doi}" if doi else res

    if style_id == "elsevier_harvard":
        j_part = f"{journal} {vol}" + (f", {pages}" if pages else "") + "."
        res = f"{authors}, {year}. {title}. {j_part}"
        return f"{res} https://doi.org/{doi}" if doi else res

    return ref.raw_text


# ---------------------------------------------------------------------------
# Full Manuscript In-Text Citation Converter
# ---------------------------------------------------------------------------

SUPER_DIGITS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
SUPER_TO_ASCII = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def format_in_text_citation(ref: ReferenceItem, index: int, style_id: str) -> str:
    """Render a single in-text citation for a ReferenceItem in the target style."""
    if style_id.startswith("journal_"):
        from .journal_styles import DYNAMIC_STYLES, format_dynamic_in_text
        if style_id in DYNAMIC_STYLES:
            return format_dynamic_in_text(ref, index, style_id)

    if style_id in ("ieee", "plos", "springer_numeric"):
        return f"[{index}]"
    if style_id in ("vancouver", "science"):
        return f"({index})"
    if style_id in ("ama", "nature", "lancet", "acs", "rsc"):
        return str(index).translate(SUPER_DIGITS)

    # Author-date styles
    clean_authors = [a for a in ref.authors if a and a.lower() not in ("et al", "et al.", "vd", "vd.")]
    surnames = [_parse_author_parts(a)[0] for a in clean_authors] or ["Anonim"]
    year = ref.year or "n.d."

    if style_id in ("apa7", "apa6"):
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} & {surnames[1]}"
        else:
            a_str = f"{surnames[0]} et al."
        return f"({a_str}, {year})"

    if style_id in ("cell", "elsevier_harvard"):
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} and {surnames[1]}"
        else:
            a_str = f"{surnames[0]} et al."
        return f"({a_str}, {year})"

    if style_id in ("apa7_tr", "tubitak"):
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} ve {surnames[1]}"
        else:
            a_str = f"{surnames[0]} vd."
        return f"({a_str}, {year})"

    if style_id == "isnad":
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} ve {surnames[1]}"
        else:
            a_str = f"{surnames[0]} vd."
        return f"({a_str}, {year})"

    if style_id == "harvard":
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} and {surnames[1]}"
        else:
            a_str = f"{surnames[0]} et al."
        return f"({a_str}, {year})"

    if style_id == "chicago":
        if len(surnames) == 1:
            a_str = surnames[0]
        elif len(surnames) == 2:
            a_str = f"{surnames[0]} and {surnames[1]}"
        else:
            a_str = f"{surnames[0]} et al."
        return f"({a_str} {year})"

    if style_id == "mla9":
        page = ref.pages.split("-")[0].strip() if ref.pages else ""
        a_str = surnames[0] if len(surnames) == 1 else (f"{surnames[0]} and {surnames[1]}" if len(surnames) == 2 else f"{surnames[0]} et al.")
        return f"({a_str} {page})".replace(" )", ")")

    return f"({surnames[0]}, {year})"


def convert_manuscript_in_text(body_text: str, refs: List[ReferenceItem], target_style: str) -> str:
    """Convert all recognized in-text citations in body_text to target_style."""
    if not body_text or not refs:
        return body_text
    if target_style not in STYLE_CATALOG:
        target_style = "apa7"

    result = body_text

    def _find_ref_by_author_year(author: str, year: str):
        a_low = author.lower()
        for idx, r in enumerate(refs, 1):
            r_sur = _parse_author_parts(r.authors[0])[0].lower() if r.authors else ""
            if (r_sur and a_low == r_sur) or a_low in r.raw_text.lower():
                if (r.year == year) or (year in r.raw_text):
                    return idx, r
        return None, None

    # 1. Replace parenthetical author-year: (Smith & Jones, 2021), (Yılmaz vd., 2022), (Smith 2021)
    def repl_author_year(m: re.Match) -> str:
        inner = m.group(1)
        parts = [p.strip() for p in inner.split(";")]
        converted_parts: List[str] = []
        matched_any = False
        for p in parts:
            ym = re.search(r"((?:19|20)\d{2})[a-z]?", p)
            am = re.match(r"^([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+)", p)
            if ym and am:
                idx, ref = _find_ref_by_author_year(am.group(1), ym.group(1))
                if ref is not None:
                    converted_parts.append(format_in_text_citation(ref, idx, target_style))
                    matched_any = True
                    continue
            converted_parts.append(f"({p})")
        if not matched_any:
            return m.group(0)
        if target_style in ("ieee", "vancouver", "ama", "nature"):
            return " ".join(converted_parts)
        # Merge multiple parenthetical author-date citations with '; '
        stripped = [cp.strip("()") for cp in converted_parts]
        return "(" + "; ".join(stripped) + ")"

    result = re.sub(
        r"\(([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+(?:\s+(?:&|and|ve)\s+[A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ'\-]+|\s+(?:et\s+al|vd)\.?)?(?:,?\s*(?:19|20)\d{2}[a-z]?)(?:,\s*s\.\s*\d+(?:[-–]\d+)?)?(?:\s*;\s*[A-ZÇĞİÖŞÜ][^)]+)*)\)",
        repl_author_year,
        result,
    )

    # 2. Replace numeric bracket [1], [1, 2], [1-3] and paren (1), (1, 2)
    def repl_numeric(m: re.Match) -> str:
        grp = m.group(1)
        nums: List[int] = []
        for token in re.split(r"\s*,\s*", grp.strip()):
            rng = re.match(r"^(\d+)\s*[-–]\s*(\d+)$", token)
            if rng:
                a, b = int(rng.group(1)), int(rng.group(2))
                if 0 < a <= b <= len(refs):
                    nums.extend(range(a, b + 1))
            elif token.isdigit() and 1 <= int(token) <= len(refs):
                nums.append(int(token))
        if not nums:
            return m.group(0)
        if target_style == "ieee":
            return ", ".join(f"[{n}]" for n in nums)
        if target_style == "vancouver":
            return "(" + ", ".join(str(n) for n in nums) + ")"
        if target_style in ("ama", "nature"):
            return ",".join(str(n) for n in nums).translate(SUPER_DIGITS)
        # Convert numeric -> author-date!
        converted = [format_in_text_citation(refs[n - 1], n, target_style).strip("()") for n in nums]
        return "(" + "; ".join(converted) + ")"

    result = re.sub(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]", repl_numeric, result)
    result = re.sub(r"(?<!\w)\((\d{1,3}(?:\s*[-–,]\s*\d{1,3})*)\)", repl_numeric, result)

    # 3. Replace superscript numbers ¹²
    def repl_super(m: re.Match) -> str:
        val = int(m.group(1).translate(SUPER_TO_ASCII))
        if 1 <= val <= len(refs):
            return format_in_text_citation(refs[val - 1], val, target_style)
        return m.group(0)

    result = re.sub(r"([¹²³⁴⁵⁶⁷⁸⁹⁰]+)", repl_super, result)

    return result
