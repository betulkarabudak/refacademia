from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .models import PaperpalResult, PaperpalSuggestion, PreSubmissionCheck


# Turkish & English academic tone / wordiness / informal expression rules
EN_INFORMAL_PATTERNS: List[Tuple[str, str, str]] = [
    (r"\b(don't|doesn't|didn't|won't|can't|isn't|aren't|wasn't|weren't|it's|that's|they're)\b",
     "Kısaltma (contraction) kullanımı akademik İngilizce için uygun değildir.",
     "Kısaltmayı açık biçimde yazın (örn. 'do not', 'cannot', 'it is')."),
    (r"\b(a lot of|lots of|tons of|bunch of)\b",
     "Günlük konuşma dili ifadesi tespit edildi.",
     "'numerous', 'substantial', 'a considerable number of' gibi akademik ifadeler tercih edin."),
    (r"\b(very big|very small|very good|very bad|really important|super)\b",
     "Zayıf pekiştirici ifade kullanılmış.",
     "'substantial', 'minimal', 'effective', 'critical' gibi kesin akademik sıfatlar kullanın."),
    (r"\b(kind of|sort of|pretty much|basically|actually|stuff|things)\b",
     "Belirsiz / sohbet dili ifadesi.",
     "Daha kesin ve nesnel akademik terminoloji ile değiştirin."),
    (r"\b(in order to)\b",
     "Gereksiz sözcük (wordiness): 'in order to'.",
     "Doğrudan 'to' kullanarak cümleyi sadeleştirin."),
    (r"\b(due to the fact that|owing to the fact that)\b",
     "Gereksiz uzun bağlaç kullanımı.",
     "'because' veya 'since' ile kısaltın."),
    (r"\b(proves that|undeniably|obviously|clearly proves)\b",
     "Aşırı kesin iddia (hedging eksikliği).",
     "Akademik yazında 'suggests that', 'indicates that', 'provides evidence for' gibi ihtiyatlı ifadeler önerilir."),
]

TR_INFORMAL_PATTERNS: List[Tuple[str, str, str]] = [
    (r"\b(bence|bana göre|sanırım|galiba|herhalde|bayağı|baya|resmen|açıkçası|yani)\b",
     "Akademik olmayan öznel / günlük konuşma ifadesi.",
     "Nesnel akademik anlatım kullanın (örn. 'bu çalışma göstermektedir ki', 'bulgulara göre')."),
    (r"\b(çok büyük|çok önemli|çok iyi|çok kötü|bir sürü|birçok şey|şeyler|falan|filan)\b",
     "Belirsiz veya zayıf akademik ifade.",
     "'önemli ölçüde', 'belirgin', 'kapsamlı', 'etkenler/unsurlar' gibi kesin terimler kullanın."),
    (r"\b(kesinlikle kanıtlamaktadır|tartışmasızdır|şüphesiz ki)\b",
     "Aşırı kesin yargı (akademik ihtiyat / hedging eksikliği).",
     "'göstermektedir', 'işaret etmektedir', 'desteklemektedir' gibi akademik ifadeler tercih edin."),
    (r"\b(yapmak gerekmektedir|edilmesi gerekmektedir|olması gerekmektedir)\b",
     "Gereksiz uzatılmış yüklem yapısı.",
     "Doğrudan 'yapılmalıdır' / 'edilmelidir' biçiminde sadeleştirin."),
    (r"\b(bu bağlamda bakıldığında|söz konusu bu durum)\b",
     "Tekrarlayan dolgu ifadesi.",
     "Doğrudan 'bu bağlamda' veya 'bu durum' şeklinde kısaltın."),
]

TR_CHARS_RE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
TR_COMMON_WORDS = re.compile(r"\b(ve|bir|bu|için|ile|olarak|olan|ancak|çalışma|sonuç|bulgular|yöntem)\b", re.IGNORECASE)
EN_COMMON_WORDS = re.compile(r"\b(the|and|of|in|to|for|with|that|study|results|method|however)\b", re.IGNORECASE)


def _detect_language(text: str) -> str:
    tr_hits = len(TR_CHARS_RE.findall(text)) + len(TR_COMMON_WORDS.findall(text)) * 2
    en_hits = len(EN_COMMON_WORDS.findall(text)) * 2
    if tr_hits > 0 and en_hits > 0:
        ratio = tr_hits / (tr_hits + en_hits)
        if 0.25 <= ratio <= 0.75:
            return "mixed"
    return "tr" if tr_hits >= en_hits else "en"


def analyze_academic_writing(body_text: str) -> PaperpalResult:
    """Paperpal-inspired academic writing, tone, readability, and citation integration audit."""
    text = (body_text or "").strip()
    if not text:
        return PaperpalResult(
            language="tr",
            word_count=0,
            sentence_count=0,
            avg_sentence_length=0.0,
            academic_tone_score=100.0,
            readability_label="Metin girilmedi",
            suggestions=[],
            metrics={},
        )

    lang = _detect_language(text)
    words = re.findall(r"\b[\wçğıöşüÇĞİÖŞÜ'-]+\b", text)
    word_count = len(words)

    # Split into sentences (avoid splitting on 'et al.' or 'e.g.' or 'Fig.')
    protected = re.sub(r"\b(et al|e\.g|i\.e|Fig|Dr|Prof|vol|no|pp|vs|bkz|vd)\.", r"\1<DOT>", text, flags=re.IGNORECASE)
    raw_sentences = [s.replace("<DOT>", ".").strip() for s in re.split(r"(?<=[.!?])\s+", protected) if s.strip()]
    sentence_count = max(len(raw_sentences), 1)
    avg_len = round(word_count / sentence_count, 1)

    suggestions: List[PaperpalSuggestion] = []
    patterns = (
        TR_INFORMAL_PATTERNS + EN_INFORMAL_PATTERNS
        if lang == "mixed"
        else (TR_INFORMAL_PATTERNS if lang == "tr" else EN_INFORMAL_PATTERNS)
    )

    long_sentence_count = 0
    for sent in raw_sentences:
        sent_words = re.findall(r"\b[\wçğıöşüÇĞİÖŞÜ'-]+\b", sent)
        if len(sent_words) > 38:
            long_sentence_count += 1
            suggestions.append(
                PaperpalSuggestion(
                    severity="suggestion",
                    category="readability",
                    sentence=sent[:180] + ("..." if len(sent) > 180 else ""),
                    issue=f"Cümle oldukça uzun ({len(sent_words)} kelime). Akademik okunabilirliği düşürebilir.",
                    suggestion="Cümleyi iki kısa, net akademik cümleye bölmeyi düşünün.",
                )
            )

        for pat, issue_msg, sug_msg in patterns:
            m = re.search(pat, sent, re.IGNORECASE)
            if m:
                suggestions.append(
                    PaperpalSuggestion(
                        severity="warning",
                        category="tone" if "sözcük" not in issue_msg and "uzatılmış" not in issue_msg else "wordiness",
                        sentence=sent[:180] + ("..." if len(sent) > 180 else ""),
                        issue=f"'{m.group(0)}' — {issue_msg}",
                        suggestion=sug_msg,
                    )
                )

        # Citation placement check: period before citation like ". (Smith, 2020)" or ". [1]"
        if re.search(r"\.\s*(?:\([A-ZÇĞİÖŞÜ][^)]+\d{4}\)|\[\d+\])", sent):
            suggestions.append(
                PaperpalSuggestion(
                    severity="warning",
                    category="citation_integration",
                    sentence=sent[:180],
                    issue="Metin içi atıf cümle sonu noktasından sonra yerleştirilmiş görünüyor.",
                    suggestion="Atıfı cümle sonu noktasından önceye alın: '...bulgular (Smith, 2020).' veya '...bulgular [1].'",
                )
            )

    # Check repetitive sentence starters
    starters: Dict[str, int] = {}
    for sent in raw_sentences:
        toks = re.findall(r"\b[\wçğıöşüÇĞİÖŞÜ]+\b", sent)
        if len(toks) >= 2:
            key = f"{toks[0].lower()} {toks[1].lower()}"
            starters[key] = starters.get(key, 0) + 1
    for starter, cnt in starters.items():
        if cnt >= 3:
            suggestions.append(
                PaperpalSuggestion(
                    severity="info",
                    category="repetition",
                    sentence=f"'{starter.title()}...' ile başlayan {cnt} cümle",
                    issue="Aynı cümle başlangıcı art arda/sık tekrarlanmış.",
                    suggestion="Akademik akıcılık için geçiş ifadelerini çeşitlendirin ('Bununla birlikte', 'Öte yandan', 'Furthermore', 'In contrast').",
                )
            )

    # Readability label
    if avg_len < 12:
        readability = "Kısa / Parçalı Cümle Yapısı"
    elif avg_len <= 24:
        readability = "İdeal Akademik Akıcılık"
    elif avg_len <= 32:
        readability = "Yoğun Akademik Metin"
    else:
        readability = "Çok Uzun / Karmaşık Cümleler"

    # Tone score (normalized by document length for long manuscripts / book chapters)
    warning_cnt = sum(1 for s in suggestions if s.severity == "warning")
    sug_cnt = sum(1 for s in suggestions if s.severity == "suggestion")
    len_scale = max(1.0, sentence_count / 25.0)
    tone_score = max(30.0, round(100.0 - (warning_cnt * 7.5 + sug_cnt * 3.0) / len_scale, 1))

    # Pre-submission readiness checks (Paperpal Pre-submission)
    presub: List[PreSubmissionCheck] = []

    # 1. IMRaD sections check
    section_patterns = {
        "Özet / Abstract": r"(?:^|\n)\s*(?:özet|abstract)\b",
        "Giriş / Introduction": r"(?:^|\n)\s*(?:1\.?\s*)?(?:giriş|introduction)\b",
        "Yöntem / Methods": r"(?:^|\n)\s*(?:2\.?\s*)?(?:yöntem|gereç ve yöntem|materyal ve metot|methods?|methodology|materials and methods)\b",
        "Bulgular / Results": r"(?:^|\n)\s*(?:3\.?\s*)?(?:bulgular|results?)\b",
        "Tartışma / Discussion": r"(?:^|\n)\s*(?:4\.?\s*)?(?:tartışma|discussion)\b",
        "Sonuç / Conclusion": r"(?:^|\n)\s*(?:5\.?\s*)?(?:sonuç|conclusion|conclusions)\b",
    }
    found_sections = [name for name, pat in section_patterns.items() if re.search(pat, text, re.IGNORECASE)]
    missing_sections = [name for name in section_patterns if name not in found_sections]
    if len(found_sections) >= 4:
        presub.append(PreSubmissionCheck(
            item="IMRaD Makale Yapısı",
            status="pass",
            detail=f"Temel akademik bölümler tespit edildi ({', '.join(found_sections)}).",
        ))
    elif found_sections:
        presub.append(PreSubmissionCheck(
            item="IMRaD Makale Yapısı",
            status="warn",
            detail=f"Bulunanlar: {', '.join(found_sections)}. Eksik görünenler: {', '.join(missing_sections)}.",
        ))
    else:
        presub.append(PreSubmissionCheck(
            item="IMRaD Makale Yapısı",
            status="info",
            detail="Kısa paragraf/taslak analizi yapılıyor (tam makale bölüm başlıkları bulunmadı).",
        ))

    # 2. Abstract word count check
    abs_m = re.search(r"(?:^|\n)\s*(?:özet|abstract)\s*:?\s*\n?(.*?)(?:\n\s*(?:anahtar\s+kelimeler|keywords|1\.?\s*giriş|1\.?\s*introduction)\b|\Z)", text, re.IGNORECASE | re.DOTALL)
    if abs_m and abs_m.group(1).strip():
        abs_words = len(re.findall(r"\b[\wçğıöşüÇĞİÖŞÜ'-]+\b", abs_m.group(1)))
        if 120 <= abs_words <= 300:
            presub.append(PreSubmissionCheck(
                item="Özet (Abstract) Uzunluğu",
                status="pass",
                detail=f"Özet uzunluğu {abs_words} kelime (dergi standartları olan 150-300 kelime aralığına uygun).",
            ))
        else:
            presub.append(PreSubmissionCheck(
                item="Özet (Abstract) Uzunluğu",
                status="warn",
                detail=f"Özet uzunluğu {abs_words} kelime. Çoğu dergi 150-300 kelime aralığı ister.",
            ))

    # 3. Table & Figure mentions
    tables = set(re.findall(r"\b(?:Tablo|Table)\s+(\d+)\b", text, re.IGNORECASE))
    figs = set(re.findall(r"\b(?:Şekil|Figure|Fig\.?)\s+(\d+)\b", text, re.IGNORECASE))
    if tables or figs:
        presub.append(PreSubmissionCheck(
            item="Tablo ve Şekil Atıfları",
            status="pass",
            detail=f"Metinde {len(tables)} tablo ve {len(figs)} şekil atfı tespit edildi.",
        ))
    else:
        presub.append(PreSubmissionCheck(
            item="Tablo ve Şekil Atıfları",
            status="info",
            detail="Metinde Tablo/Şekil atfı bulunmadı.",
        ))

    # 4. Ethics / Conflict of Interest / Funding check
    has_ethics = bool(re.search(r"\b(etik kurul|ethics committee|irb|informed consent|onam|çıkar çatışması|conflict of interest|competing interests|funding|destekleyen kurum)\b", text, re.IGNORECASE))
    if has_ethics:
        presub.append(PreSubmissionCheck(
            item="Etik & Çıkar Çatışması Beyanı",
            status="pass",
            detail="Etik onay / çıkar çatışması / fon beyanı ifadeleri metinde mevcut.",
        ))
    elif word_count >= 250:
        presub.append(PreSubmissionCheck(
            item="Etik & Çıkar Çatışması Beyanı",
            status="warn",
            detail="Gönderim öncesi etik kurul onayı ve çıkar çatışması beyanı eklemeniz önerilir.",
        ))
    else:
        presub.append(PreSubmissionCheck(
            item="Etik & Çıkar Çatışması Beyanı",
            status="info",
            detail="Kısa metin — tam makale gönderiminde etik ve çıkar çatışması beyanı eklemeyi unutmayın.",
        ))

    return PaperpalResult(
        language=lang,
        word_count=word_count,
        sentence_count=sentence_count,
        avg_sentence_length=avg_len,
        academic_tone_score=tone_score,
        readability_label=readability,
        suggestions=suggestions[:30],
        presubmission_checks=presub,
        metrics={
            "long_sentences": long_sentence_count,
            "tone_warnings": warning_cnt,
            "unique_word_ratio": round(len(set(w.lower() for w in words)) / max(word_count, 1), 2),
        },
    )
