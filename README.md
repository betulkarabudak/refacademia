# RefAcademia — Akademik Atıf, Kaynakça, Doğrulama ve Yazım Denetim Platformu

> **Web'den Kurulumsuz Hemen Kullanın:** https://refacademia.onrender.com/

---

## İndirme Bağlantıları (v1.0.0)

Her işletim sistemi ve geliştirme ortamı için aşağıdan tek tıkla indirebilirsiniz:

| Platform / Ortam | İndirme Dosyası | Kurulum |
| :--- | :--- | :--- |
| **Web (Tarayıcı)** | [refacademia.onrender.com](https://refacademia.onrender.com/) | Kurulum gerekmez — doğrudan açılır |
| **macOS** | [RefAcademia-macOS.zip](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia-macOS.zip) · [.dmg](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia-macOS.dmg) | Python gerekmez — `.zip` açıp `RefAcademia.app` uygulamasına çift tıklayın |
| **Windows** | [RefAcademia-Windows.exe](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia-Windows.exe) | Python gerekmez — çift tıklayarak çalıştırın |
| **Linux** | [RefAcademia-Linux](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia-Linux) | Python gerekmez — `chmod +x RefAcademia-Linux && ./RefAcademia-Linux` |
| **Python · Anaconda · Spyder · Jupyter** | [RefAcademia-Python-Anaconda-Spyder-Jupyter.zip](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia-Python-Anaconda-Spyder-Jupyter.zip) | Klasöre açıp `RefAcademia_Spyder.py` veya `RefAcademia_Jupyter.ipynb` çalıştırın |

**Ayrı geliştirici dosyaları:** [Jupyter (.ipynb)](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia_Jupyter.ipynb) · [Spyder (.py)](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia_Spyder.py) · [Anaconda (environment.yml)](https://github.com/betulkarabudak/refacademia/releases/download/v1.0.0/RefAcademia_Anaconda_environment.yml) · [Tüm Sürümler (Releases)](https://github.com/betulkarabudak/refacademia/releases)

---

## Özellikler

- **Otomatik Atıf Stili Algılama (20 Yerleşik Stil):** TÜBİTAK, APA 7, APA 6, APA 7 (Türkçe), Vancouver, IEEE, Harvard, MLA 9, Chicago, AMA, Nature, Science, Cell, The Lancet, PLOS ONE, ACS, Royal Society of Chemistry (RSC), Springer (Sayısal), Elsevier Harvard ve İSNAD 2 stillerini tek tek tarar, yüzde uyum skoru üretir ve karışık stil kullanan satırları işaretler.
- **Format Dönüştürücü:** Herhangi bir formattaki makale metni ve kaynakçayı tek tıkla hedef atıf stiline çevirir; Word (`.docx`), BibTeX (`.bib`), RIS (`.ris`), `.enw` ve CSL-JSON (`.json`) çıktısı verir.
- **Dergi / Kurum Stili Otomatik Entegrasyonu & İçe Aktarma:** Dergi veya kurum adını yazarak resmi CSL deposundan stili otomatik bulup hedef formata entegre eder; ayrıca `.csl`, `.ens`, `.xml` ve `.json` hedef stil dosyalarını sisteme doğrudan içe aktarır.
- **Atıf & Kaynakça Denetimi:** Metin içi atıflar ile kaynakça arasında tam çapraz kontrol (eksik kaynak, atıf almayan kaynak, mükerrer kayıt, Türkçe alfabetik sıralama ve stil uyumu); çok sayfalı akademik PDF dosyaları için akıllı başlık, üstbilgi ve satır birleştirme desteği.
- **DOI & Bibliyografik Doğrulama:** Crossref, OpenAlex ve PubMed üzerinden canlı kaynak doğrulama.
- **Akademik Yazım & Makale Denetimi (`.docx` / `.pdf`):** Türkçe ve İngilizce akademik ton, okunabilirlik, atıf–içerik destek analizi, gönderim öncesi kontrol ve Word raporu.

---

## Python · Anaconda · Spyder · Jupyter ile Çalıştırma

```bash
# Anaconda ile ortam kurulumu
conda env create -f environment.yml
conda activate refacademia

# veya standart pip ile
pip install -r requirements.txt
```

- **Spyder:** `RefAcademia_Spyder.py` dosyasını açıp **F5 (Run)** tuşuna basın.
- **Jupyter Notebook / JupyterLab:** `RefAcademia_Jupyter.ipynb` dosyasını açıp hücreleri çalıştırın.
- **Terminal / Komut Satırı:** `python launcher.py` veya `python -m uvicorn app:app --host 127.0.0.1 --port 8080`
