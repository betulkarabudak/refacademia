# RefAcademia — Akademik Atıf, Kaynakça, Doğrulama ve Yazım Denetim Platformu

RefAcademia, akademik makale, tez ve proje raporları (`.pdf`, `.docx`, `.txt`, `.bib`, `.ris`) için atıf stili otomatik algılama, format dönüştürme, internetten dergi/kurum stili bulma ve içe aktarma, DOI doğrulama ve yazım denetimini tek bir arayüzde birleştirir.

## Özellikler

- **Otomatik Atıf Stili Algılama (20 Yerleşik Stil):** TÜBİTAK, APA 7, APA 6, APA 7 (Türkçe), Vancouver, IEEE, Harvard, MLA 9, Chicago, AMA, Nature, Science, Cell, The Lancet, PLOS ONE, ACS, Royal Society of Chemistry (RSC), Springer (Sayısal), Elsevier Harvard ve İSNAD 2 stillerini tek tek tarar, yüzde uyum skoru üretir ve karışık stil kullanan satırları işaretler.
- **Format Dönüştürücü:** Herhangi bir formattaki makale metni ve kaynakçayı tek tıkla hedef atıf stiline çevirir; Word (`.docx`), BibTeX (`.bib`), RIS (`.ris`), `.enw` ve CSL-JSON (`.json`) çıktısı verir.
- **Dergi / Kurum Stili Otomatik Entegrasyonu & İçe Aktarma:** Dergi veya kurum adını yazarak resmi CSL deposundan stili otomatik bulup hedef formata entegre eder; ayrıca `.csl`, `.ens`, `.xml` ve `.json` hedef stil dosyalarını sisteme doğrudan içe aktarır.
- **Atıf & Kaynakça Denetimi:** Metin içi atıflar ile kaynakça arasında tam çapraz kontrol (eksik kaynak, atıf almayan kaynak, mükerrer kayıt, Türkçe alfabetik sıralama ve stil uyumu); çok sayfalı akademik PDF dosyaları için akıllı başlık, üstbilgi ve satır birleştirme desteği.
- **DOI & Bibliyografik Doğrulama:** Crossref, OpenAlex ve PubMed üzerinden canlı kaynak doğrulama.
- **Akademik Yazım & Makale Denetimi (`.docx` / `.pdf`):** Türkçe ve İngilizce akademik ton, okunabilirlik, atıf–içerik destek analizi, gönderim öncesi kontrol ve Word raporu.

## Kurulum ve Çalıştırma (macOS · Windows · Linux)

```bash
pip install -r requirements.txt
```

- **macOS:** `RefAcademia_Mac.command` dosyasına çift tıklayın (veya `python3 launcher.py`).
- **Windows:** `RefAcademia_Windows.bat` dosyasına çift tıklayın (veya `python launcher.py`).
- **Linux:** `./RefAcademia_Linux.sh` çalıştırın (veya `python3 launcher.py`).
- **Doğrudan Sunucu:**
  ```bash
  python3 -m uvicorn app:app --host 127.0.0.1 --port 8080
  ```
