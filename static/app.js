let currentAnalysis = null;
let currentExportBibtex = "";
let currentExportRis = "";
let currentExportMode = "bibtex";
let samplesCache = {};

const $ = (id) => document.getElementById(id);

function showToast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 3000);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Navigation between Analyzer and EndNote Library
document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    $(`view-${btn.dataset.view}`).classList.add("active");
    if (btn.dataset.view === "library") loadLibrary();
  });
});

// Result tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $(btn.dataset.tab).classList.add("active");
  });
});

// Load built-in sample manuscripts
async function loadSamples() {
  try {
    const res = await fetch("/api/samples");
    const data = await res.json();
    samplesCache = data.samples || {};
  } catch (e) {
    console.error("Samples load error:", e);
  }
}

document.querySelectorAll(".chip[data-sample]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.dataset.sample;
    const s = samplesCache[key];
    if (!s) return;
    $("manuscript-input").value = s.manuscript;
    $("references-input").value = s.references;
    $("style-select").value = "auto";
    showToast(`Örnek yüklendi: ${s.title} (Otomatik Algılama modunda)`);
  });
});

$("btn-clear").addEventListener("click", () => {
  $("manuscript-input").value = "";
  $("references-input").value = "";
  $("results-section").classList.add("hidden");
});

// File upload (.docx, .txt, .bib, .ris)
$("file-upload").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Yükleme hatası");
    $("manuscript-input").value = data.manuscript_text || "";
    $("references-input").value = data.references_text || "";
    showToast(`Dosya yüklendi: ${data.filename}`);
  } catch (err) {
    showToast(`Hata: ${err.message}`);
  } finally {
    e.target.value = "";
  }
});

// Run full unified analysis
$("btn-analyze").addEventListener("click", async () => {
  const manuscript_text = $("manuscript-input").value.trim();
  const references_text = $("references-input").value.trim();
  if (!manuscript_text && !references_text) {
    showToast("Lütfen analiz için makale metni veya kaynakça girin.");
    return;
  }

  $("loading-box").classList.remove("hidden");
  $("results-section").classList.add("hidden");

  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        manuscript_text,
        references_text,
        citation_style: $("style-select").value,
        verify_crossref: $("chk-crossref").checked,
        run_paperpal: $("chk-paperpal").checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analiz başarısız");
    currentAnalysis = data;
    renderResults(data);
    await refreshConvertedOutput(data.formatted_style_id);
  } catch (err) {
    showToast(`Analiz hatası: ${err.message}`);
  } finally {
    $("loading-box").classList.add("hidden");
  }
});

function renderResults(data) {
  $("results-section").classList.remove("hidden");
  const sd = data.style_detection;
  const rc = data.refcheck;
  const cf = data.crossref || [];
  const pp = data.paperpal;

  // Mixed style warning banner
  const mb = $("mixed-banner");
  if (sd.is_mixed_styles && sd.mixed_warning) {
    mb.textContent = "⚠️ " + sd.mixed_warning;
    mb.classList.remove("hidden");
  } else {
    mb.classList.add("hidden");
  }

  // KPIs
  $("kpi-style").textContent = sd.selected_style_name;
  $("kpi-style-sub").textContent =
    sd.mode === "auto"
      ? `Otomatik algılandı (%${sd.confidence} eşleşme)`
      : `Manuel seçildi (%${sd.confidence} uyum)`;

  $("kpi-refcheck").textContent = `%${rc.compliance_score}`;
  $("kpi-refcheck-sub").textContent = `${rc.total_in_text} metin içi atıf · ${rc.total_references} kaynak · ${rc.issues.length} bulgu`;

  if (cf.length > 0) {
    const verified = cf.filter((x) => x.status === "verified").length;
    const offline = cf.filter((x) => x.status === "offline").length;
    $("kpi-crossref").textContent = offline === cf.length ? "Çevrimdışı" : `${verified} / ${cf.length}`;
    $("kpi-crossref-sub").textContent =
      offline === cf.length ? "Crossref API'ye erişilemedi" : "Crossref ile doğrulanan kaynak";
  } else {
    $("kpi-crossref").textContent = "Kapalı";
    $("kpi-crossref-sub").textContent = "Doğrulama devre dışı veya kaynak yok";
  }

  if (pp && pp.word_count > 0) {
    $("kpi-paperpal").textContent = `%${pp.academic_tone_score}`;
    $("kpi-paperpal-sub").textContent = `${pp.word_count} kelime · ${pp.readability_label}`;
  } else {
    $("kpi-paperpal").textContent = "—";
    $("kpi-paperpal-sub").textContent = "Makale metni girilmedi";
  }

  // TAB 1: Style Scores
  const scoresEl = $("style-scores-list");
  scoresEl.innerHTML = sd.all_style_scores
    .map((s) => {
      const isSelected = s.style_id === sd.selected_style_id;
      const signals = [
        ...s.matched_signals.map((m) => `<li class="signal-ok">✓ ${escapeHtml(m)}</li>`),
        ...s.mismatched_signals.slice(0, 2).map((m) => `<li class="signal-miss">✕ ${escapeHtml(m)}</li>`),
      ].join("");
      return `
        <div class="score-row ${isSelected ? "top-match" : ""}">
          <div class="score-row-head">
            <div>
              <strong>${escapeHtml(s.style_name)}</strong>
              ${isSelected ? '<span class="pill pill-info" style="margin-left:6px;">Seçili / En Uygun</span>' : ""}
            </div>
            <strong>%${s.score}</strong>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, s.score)}%"></div></div>
          <div class="muted" style="font-size:11.5px;">Metin içi: %${s.in_text_score} · Kaynakça: %${s.reference_score}</div>
          <ul class="signal-list">${signals}</ul>
        </div>
      `;
    })
    .join("");

  // Per-reference style breakdown
  const perRefEl = $("per-ref-styles");
  if (!sd.per_reference_styles.length) {
    perRefEl.innerHTML = `<p class="muted">Kaynakça kaydı bulunamadı.</p>`;
  } else {
    perRefEl.innerHTML = sd.per_reference_styles
      .map(
        (p) => `
      <div class="per-ref-item ${p.matches_dominant ? "" : "divergent"}">
        <div style="display:flex; justify-content:space-between; gap:8px; margin-bottom:4px;">
          <strong>Kaynak #${p.index}</strong>
          <span class="pill ${p.matches_dominant ? "pill-ok" : "pill-warn"}">
            ${escapeHtml(p.detected_style_name)} (%${p.confidence})
          </span>
        </div>
        <div class="muted">${escapeHtml(p.raw_text.slice(0, 180))}${p.raw_text.length > 180 ? "..." : ""}</div>
      </div>
    `
      )
      .join("");
  }

  // TAB 2: RefCheck
  $("refcheck-summary").innerHTML = `
    <div class="stat-pill"><strong>Metin İçi Atıf:</strong> ${rc.total_in_text}</div>
    <div class="stat-pill"><strong>Kaynakça Kaydı:</strong> ${rc.total_references}</div>
    <div class="stat-pill"><strong>Eşleşen Kaynak:</strong> ${rc.matched_count}</div>
    <div class="stat-pill"><strong>Kaynakçada Eksik:</strong> ${rc.missing_in_references.length}</div>
    <div class="stat-pill"><strong>Metinde Kullanılmayan:</strong> ${rc.uncited_references.length}</div>
    <div class="stat-pill"><strong>Mükerrer Çift:</strong> ${rc.duplicate_pairs.length}</div>
  `;

  const issuesEl = $("refcheck-issues");
  if (!rc.issues.length) {
    issuesEl.innerHTML = `<div class="issue-item"><strong style="color:var(--success);">Tebrikler!</strong> RefAcademia herhangi bir atıf veya kaynakça hatası bulmadı.</div>`;
  } else {
    issuesEl.innerHTML = rc.issues
      .map((iss) => {
        const pillCls = iss.severity === "error" ? "pill-err" : iss.severity === "warning" ? "pill-warn" : "pill-info";
        const sevTr = iss.severity === "error" ? "HATA" : iss.severity === "warning" ? "UYARI" : "BİLGİ";
        return `
          <div class="issue-item sev-${iss.severity}">
            <div class="issue-meta">
              <span class="pill ${pillCls}">${sevTr}</span>
              <span class="muted">${escapeHtml(iss.category)}</span>
            </div>
            <div>${escapeHtml(iss.message)}</div>
            ${iss.snippet ? `<div class="issue-snippet">"${escapeHtml(iss.snippet)}"</div>` : ""}
            ${iss.suggestion ? `<div class="issue-suggestion">💡 ${escapeHtml(iss.suggestion)}</div>` : ""}
          </div>
        `;
      })
      .join("");
  }

  // TAB 3: Crossref / OpenAlex / PubMed
  const cfEl = $("crossref-list");
  if (!cf.length) {
    cfEl.innerHTML = `<p class="muted">Doğrulama çalıştırılmadı veya kaynakça boş.</p>`;
  } else {
    cfEl.innerHTML = cf
      .map((item) => {
        const badgeMap = {
          verified: ["pill-ok", "DOĞRULANDI"],
          mismatch: ["pill-warn", "UYUŞMAZLIK"],
          not_found: ["pill-err", "BULUNAMADI"],
          offline: ["pill-info", "ÇEVRİMDIŞI"],
          error: ["pill-err", "HATA"],
        };
        const [pCls, pLabel] = badgeMap[item.status] || ["pill-info", item.status];
        const discHtml = (item.discrepancies || []).length
          ? `<ul class="signal-list">${item.discrepancies.map((d) => `<li class="signal-miss">${escapeHtml(d)}</li>`).join("")}</ul>`
          : "";
        const canFix = Boolean(item.crossref_title && (item.status === "verified" || item.status === "mismatch"));
        return `
          <div class="crossref-card st-${item.status}">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:6px;">
              <div>
                <strong>Kaynak #${item.index}</strong>
                <span class="pill pill-info" style="margin-left:6px;">${escapeHtml(item.source_db || "Crossref")}</span>
              </div>
              <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                ${item.is_retracted ? '<span class="pill pill-err">GERİ ÇEKİLMİŞ (RETRACTED)</span>' : ""}
                <span class="pill ${pCls}">${pLabel}${item.confidence ? ` (%${item.confidence})` : ""}</span>
                ${canFix ? `<button class="btn btn-outline" style="padding:4px 10px; font-size:12px;" onclick="autoFixReference(${item.index})">Veritabanı ile Düzelt (Auto-Fix)</button>` : ""}
              </div>
            </div>
            <div>${escapeHtml(item.message)}</div>
            <div class="muted" style="margin-top:4px;"><strong>Metindeki:</strong> ${escapeHtml(item.raw_text)}</div>
            ${
              item.crossref_title
                ? `<div style="margin-top:6px; font-size:12.5px;">
                    <strong>Resmi Kayıt (${escapeHtml(item.source_db || "Crossref")}):</strong> ${escapeHtml(item.crossref_title)}
                    ${item.crossref_journal ? ` — <em>${escapeHtml(item.crossref_journal)}</em>` : ""}
                    ${item.crossref_year ? ` (${escapeHtml(item.crossref_year)})` : ""}
                    ${item.matched_doi ? ` · <a href="https://doi.org/${encodeURI(item.matched_doi)}" target="_blank" rel="noopener">doi:${escapeHtml(item.matched_doi)}</a>` : ""}
                    ${item.pmid ? ` · <a href="https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(item.pmid)}/" target="_blank" rel="noopener">PMID:${escapeHtml(item.pmid)}</a>` : ""}
                  </div>`
                : ""
            }
            ${discHtml}
          </div>
        `;
      })
      .join("");
  }

  // TAB 4: Paperpal & Pre-submission
  const pmEl = $("paperpal-metrics");
  const psEl = $("paperpal-suggestions");
  const preEl = $("paperpal-presub");
  if (!pp || !pp.word_count) {
    pmEl.innerHTML = "";
    if (preEl) preEl.innerHTML = `<p class="muted">Gönderim öncesi kontrol için makale gövde metni girilmelidir.</p>`;
    psEl.innerHTML = `<p class="muted">Akademik yazım analizi için makale gövde metni girilmelidir.</p>`;
  } else {
    const langLabel = pp.language === "tr" ? "Türkçe" : pp.language === "en" ? "İngilizce" : "Türkçe / İngilizce Karma";
    pmEl.innerHTML = `
      <div class="stat-pill"><strong>Dil:</strong> ${langLabel}</div>
      <div class="stat-pill"><strong>Kelime:</strong> ${pp.word_count}</div>
      <div class="stat-pill"><strong>Cümle:</strong> ${pp.sentence_count}</div>
      <div class="stat-pill"><strong>Ort. Cümle Uzunluğu:</strong> ${pp.avg_sentence_length} kelime</div>
      <div class="stat-pill"><strong>Okunabilirlik:</strong> ${escapeHtml(pp.readability_label)}</div>
      <div class="stat-pill"><strong>Akademik Ton:</strong> %${pp.academic_tone_score}</div>
    `;
    if (preEl) {
      const checks = pp.presubmission_checks || [];
      preEl.innerHTML = checks.length
        ? checks
            .map((c) => {
              const cls = c.status === "pass" ? "pill-ok" : c.status === "warn" ? "pill-warn" : c.status === "fail" ? "pill-err" : "pill-info";
              const lbl = c.status === "pass" ? "UYGUN" : c.status === "warn" ? "KONTROL ET" : c.status === "fail" ? "EKSİK" : "BİLGİ";
              return `
                <div class="issue-item sev-${c.status === "warn" ? "warning" : "info"}">
                  <div class="issue-meta">
                    <span class="pill ${cls}">${lbl}</span>
                    <strong>${escapeHtml(c.item)}</strong>
                  </div>
                  <div>${escapeHtml(c.detail)}</div>
                </div>
              `;
            })
            .join("")
        : `<p class="muted">Kontrol maddesi bulunamadı.</p>`;
    }
    if (!pp.suggestions.length) {
      psEl.innerHTML = `<div class="issue-item"><strong style="color:var(--success);">Harika!</strong> Akademik dil ve ton açısından önemli bir sorun tespit edilmedi.</div>`;
    } else {
      psEl.innerHTML = pp.suggestions
        .map(
          (s) => `
        <div class="issue-item sev-${s.severity}">
          <div class="issue-meta">
            <span class="pill ${s.severity === "warning" ? "pill-warn" : "pill-info"}">${escapeHtml(s.category)}</span>
          </div>
          <div><strong>${escapeHtml(s.issue)}</strong></div>
          <div class="issue-snippet">"${escapeHtml(s.sentence)}"</div>
          <div class="issue-suggestion">💡 ${escapeHtml(s.suggestion)}</div>
        </div>
      `
        )
        .join("");
    }
  }

  // TAB 5: EndNote Converter setup
  $("convert-style-select").value = data.formatted_style_id || "apa7";
}

async function refreshConvertedOutput(targetStyle) {
  if (!currentAnalysis) return;
  try {
    const res = await fetch("/api/convert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        manuscript_text: $("manuscript-input").value.trim(),
        references: currentAnalysis.parsed_references,
        target_style: targetStyle,
      }),
    });
    const data = await res.json();
    $("formatted-style-label").textContent = data.style_name;
    if ($("converted-body-style-label")) {
      $("converted-body-style-label").textContent = data.style_name;
    }
    if ($("converted-body-output")) {
      $("converted-body-output").textContent = data.converted_manuscript || "Makale gövde metni girilmedi.";
    }
    $("formatted-output").textContent = (data.formatted || []).join("\n\n") || "Kaynak bulunamadı.";
    currentExportBibtex = data.bibtex || "";
    currentExportRis = data.ris || "";
    $("export-code-output").textContent = currentExportMode === "bibtex" ? currentExportBibtex : currentExportRis;
  } catch (e) {
    showToast("Dönüştürme hatası");
  }
}

function applyAutoFixItem(cfItem) {
  if (!currentAnalysis || !cfItem || !cfItem.crossref_title) return false;
  const ref = currentAnalysis.parsed_references[cfItem.index - 1];
  if (!ref) return false;
  if (cfItem.crossref_title) ref.title = cfItem.crossref_title;
  if (cfItem.crossref_authors && cfItem.crossref_authors.length) ref.authors = cfItem.crossref_authors;
  if (cfItem.crossref_year) ref.year = cfItem.crossref_year;
  if (cfItem.crossref_journal) ref.journal = cfItem.crossref_journal;
  if (cfItem.crossref_volume) ref.volume = cfItem.crossref_volume;
  if (cfItem.crossref_issue) ref.issue = cfItem.crossref_issue;
  if (cfItem.crossref_pages) ref.pages = cfItem.crossref_pages;
  if (cfItem.matched_doi) ref.doi = cfItem.matched_doi;
  return true;
}

window.autoFixReference = async (index) => {
  if (!currentAnalysis) return;
  const cfItem = (currentAnalysis.crossref || []).find((x) => x.index === index);
  if (applyAutoFixItem(cfItem)) {
    const targetStyle = $("convert-style-select").value || currentAnalysis.formatted_style_id || "apa7";
    await refreshConvertedOutput(targetStyle);
    $("references-input").value = $("formatted-output").textContent;
    showToast(`Kaynak #${index} ${cfItem.source_db || "Crossref"} resmi kaydıyla güncellendi!`);
  }
};

const autofixAllBtn = $("btn-autofix-all");
if (autofixAllBtn) {
  autofixAllBtn.addEventListener("click", async () => {
    if (!currentAnalysis || !currentAnalysis.crossref) return;
    let count = 0;
    for (const item of currentAnalysis.crossref) {
      if ((item.status === "verified" || item.status === "mismatch") && applyAutoFixItem(item)) {
        count++;
      }
    }
    if (!count) return showToast("Otomatik düzeltilecek doğrulanmış kayıt bulunamadı.");
    const targetStyle = $("convert-style-select").value || currentAnalysis.formatted_style_id || "apa7";
    await refreshConvertedOutput(targetStyle);
    $("references-input").value = $("formatted-output").textContent;
    showToast(`${count} kaynak resmi veritabanı kaydıyla otomatik düzeltildi!`);
  });
}

async function downloadBlobFromPost(url, payload, filename) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("Dosya oluşturulamadı");
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(a.href);
}

const dlDocxBtn = $("btn-download-docx");
if (dlDocxBtn) {
  dlDocxBtn.addEventListener("click", async () => {
    if (!currentAnalysis) return;
    const targetStyle = $("convert-style-select").value || "apa7";
    try {
      await downloadBlobFromPost(
        "/api/export/docx",
        {
          manuscript_text: $("manuscript-input").value.trim(),
          references: currentAnalysis.parsed_references,
          target_style: targetStyle,
        },
        `RefAcademia_${targetStyle}_Makale.docx`
      );
      showToast("Düzeltilmiş Word (.docx) makale indirildi!");
    } catch (e) {
      showToast("Word indirme hatası: " + e.message);
    }
  });
}

const dlReportBtn = $("btn-download-report");
if (dlReportBtn) {
  dlReportBtn.addEventListener("click", async () => {
    if (!currentAnalysis) return;
    try {
      await downloadBlobFromPost(
        "/api/export/report",
        { analysis: currentAnalysis },
        "RefAcademia_Denetim_Raporu.docx"
      );
      showToast("Denetim Raporu (.docx) indirildi!");
    } catch (e) {
      showToast("Rapor indirme hatası: " + e.message);
    }
  });
}

$("convert-style-select").addEventListener("change", (e) => {
  refreshConvertedOutput(e.target.value);
});

document.querySelectorAll(".mini-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".mini-tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentExportMode = btn.dataset.exportView;
    $("export-code-output").textContent = currentExportMode === "bibtex" ? currentExportBibtex : currentExportRis;
  });
});

$("btn-copy-formatted").addEventListener("click", async () => {
  const txt = $("formatted-output").textContent;
  if (!txt) return;
  await navigator.clipboard.writeText(txt);
  showToast("Biçimlendirilmiş kaynakça panoya kopyalandı!");
});

$("btn-save-to-library").addEventListener("click", async () => {
  if (!currentAnalysis || !currentAnalysis.parsed_references.length) return;
  const raw_text = currentAnalysis.parsed_references.map((r) => r.raw_text).join("\n");
  const res = await fetch("/api/library", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ raw_text, format: "text" }),
  });
  if (res.ok) {
    const d = await res.json();
    showToast(`${d.added_count} kaynak kütüphaneye kaydedildi!`);
    loadLibrary();
  }
});

// ---------------------------------------------------------------------------
// EndNote Library Management
// ---------------------------------------------------------------------------
async function loadLibrary(query = "") {
  try {
    const url = query ? `/api/library?q=${encodeURIComponent(query)}` : "/api/library";
    const res = await fetch(url);
    const data = await res.json();
    $("lib-count-badge").textContent = data.count || 0;
    const listEl = $("library-list");
    if (!data.items || !data.items.length) {
      listEl.innerHTML = `<p class="muted" style="margin-top:12px;">Kütüphane henüz boş. Yukarıdan DOI ekleyebilir veya analiz ettiğiniz kaynakları kaydedebilirsiniz.</p>`;
      return;
    }
    listEl.innerHTML = data.items
      .map(
        (item) => `
      <div class="lib-item">
        <div>
          <strong>${escapeHtml(item.title || "Başlıksız")}</strong>
          <div class="muted">
            ${escapeHtml((item.authors || []).join(", "))}
            ${item.year ? ` (${escapeHtml(item.year)})` : ""}
            ${item.journal ? ` · <em>${escapeHtml(item.journal)}</em>` : ""}
            ${item.doi ? ` · DOI: ${escapeHtml(item.doi)}` : ""}
          </div>
        </div>
        <button class="btn-danger-sm" onclick="deleteLibraryItem('${escapeHtml(item.id)}')">Sil</button>
      </div>
    `
      )
      .join("");
  } catch (e) {
    console.error(e);
  }
}

window.deleteLibraryItem = async (id) => {
  const res = await fetch(`/api/library/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (res.ok) {
    showToast("Kaynak silindi.");
    loadLibrary($("lib-search").value.trim());
  }
};

$("btn-add-doi").addEventListener("click", async () => {
  const doi = $("doi-input").value.trim();
  if (!doi) return showToast("Lütfen geçerli bir DOI girin.");
  try {
    const res = await fetch("/api/library/doi", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ doi }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "DOI eklenemedi");
    $("doi-input").value = "";
    showToast("Crossref'ten DOI çekildi ve kütüphaneye eklendi!");
    loadLibrary();
  } catch (err) {
    showToast(`Hata: ${err.message}`);
  }
});

$("btn-lib-import").addEventListener("click", async () => {
  const raw_text = $("lib-import-text").value.trim();
  if (!raw_text) return;
  const res = await fetch("/api/library", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ raw_text, format: "auto" }),
  });
  if (res.ok) {
    const d = await res.json();
    $("lib-import-text").value = "";
    showToast(`${d.added_count} kaynak içe aktarıldı.`);
    loadLibrary();
  }
});

$("lib-search").addEventListener("input", (e) => {
  loadLibrary(e.target.value.trim());
});

function downloadExport(fmt) {
  const style = $("lib-export-style").value;
  window.open(`/api/library/export?format=${fmt}&style=${encodeURIComponent(style)}`, "_blank");
}
$("btn-lib-export-fmt").addEventListener("click", () => downloadExport("formatted"));
$("btn-lib-export-bib").addEventListener("click", () => downloadExport("bibtex"));
$("btn-lib-export-ris").addEventListener("click", () => downloadExport("ris"));

// ---------------------------------------------------------------------------
// Citation Evidence & Claim Support Checker
// ---------------------------------------------------------------------------

function renderEvidenceCard(data, headerTitle = "Atıf Kanıt ve Destek Sonucu") {
  const verdictStyles = {
    supported: ["pill-ok", "var(--success)"],
    partial: ["pill-warn", "var(--warning)"],
    contradicts: ["pill-err", "var(--danger)"],
    unsupported: ["pill-err", "var(--danger)"],
    no_source_text: ["pill-info", "var(--primary)"],
  };
  const [pillCls, borderColor] = verdictStyles[data.verdict] || ["pill-info", "var(--primary)"];
  const meta = data.source_meta || {};
  const passages = data.matched_passages || [];
  const kws = data.matched_keywords || [];
  const numNotes = data.numeric_notes || [];

  const passagesHtml = passages.length
    ? passages
        .map(
          (p, i) => `
        <div class="issue-item" style="border-left-color:${borderColor}; margin-top:8px;">
          <div class="issue-meta">
            <span class="pill pill-info">Kaynak Kanıt #${i + 1} · %${p.score} örtüşme</span>
            ${p.matched_terms && p.matched_terms.length ? `<span class="muted">Eşleşen: ${escapeHtml(p.matched_terms.join(", "))}</span>` : ""}
          </div>
          <div style="font-size:13.5px;">"${escapeHtml(p.sentence)}"</div>
        </div>
      `
        )
        .join("")
    : `<p class="muted" style="margin-top:8px;">Kaynak metinde doğrudan eşleşen belirgin bir pasaj bulunamadı.</p>`;

  const numHtml = numNotes.length
    ? `<div style="margin-top:10px;">${numNotes.map((n) => `<div class="stat-pill" style="margin-bottom:6px;">🔢 ${escapeHtml(n)}</div>`).join("")}</div>`
    : "";

  return `
    <div style="border-left:4px solid ${borderColor}; padding-left:14px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
        <h3 style="margin:0;">${escapeHtml(headerTitle)}</h3>
        <div style="display:flex; gap:8px; align-items:center;">
          <span class="pill ${pillCls}" style="font-size:12.5px; padding:4px 10px;">${escapeHtml(data.verdict_label)}</span>
          <strong style="font-size:15px;">Destek Skoru: %${data.support_score}</strong>
        </div>
      </div>
      <p style="margin:6px 0 10px;">${escapeHtml(data.explanation)}</p>
      ${
        meta.title || meta.source_db
          ? `<div class="muted" style="font-size:12.5px; margin-bottom:8px;">
              <strong>Taranan Kaynak (${escapeHtml(meta.source_db || "-")}):</strong>
              ${escapeHtml(meta.title || "")}
              ${meta.journal ? ` — <em>${escapeHtml(meta.journal)}</em>` : ""}
              ${meta.year ? ` (${escapeHtml(meta.year)})` : ""}
              ${meta.doi ? ` · <a href="https://doi.org/${encodeURI(meta.doi)}" target="_blank" rel="noopener">doi:${escapeHtml(meta.doi)}</a>` : ""}
            </div>`
          : ""
      }
      ${kws.length ? `<div class="muted" style="font-size:12.5px; margin-bottom:8px;"><strong>Eşleşen Kavramlar:</strong> ${kws.map((k) => `<span class="pill pill-info" style="margin-right:4px;">${escapeHtml(k)}</span>`).join("")}</div>` : ""}
      ${numHtml}
      <h4 style="margin:12px 0 4px;">Atıfı Nereden Aldınız? (Kaynaktaki En Yakın Cümleler)</h4>
      ${passagesHtml}
    </div>
  `;
}

if ($("btn-ev-sample-support")) {
  $("btn-ev-sample-support").addEventListener("click", () => {
    $("ev-claim-input").value =
      "Erken tanı biyobelirteçleri ve kardiyak troponin ölçümü miyokard enfarktüsü tanısında temel kriter olarak kullanılmaktadır (Thygesen et al., 2018).";
    $("ev-doi-input").value = "10.1161/CIR.0000000000000617";
    $("ev-source-text").value = "";
    showToast("Destekleyen DOI örneği yüklendi — 'Kontrol Et' butonuna basın.");
  });
}

if ($("btn-ev-sample-contra")) {
  $("btn-ev-sample-contra").addEventListener("click", () => {
    $("ev-claim-input").value =
      "Yeni tedavi protokolü hastalarda mortalite oranını anlamlı düzeyde artırmaktadır (Örnek, 2023).";
    $("ev-doi-input").value = "";
    $("ev-source-text").value =
      "In this randomized controlled trial of 450 patients, the new treatment protocol significantly reduced mortality rates by 28% and did not increase adverse events compared to standard care.";
    showToast("Çelişen atıf örneği yüklendi — 'Kontrol Et' butonuna basın.");
  });
}

if ($("evidence-source-upload")) {
  $("evidence-source-upload").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/evidence/upload-source", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Yükleme hatası");
      $("ev-source-text").value = data.source_text || "";
      showToast(`Kaynak dosya yüklendi: ${data.filename} (${data.char_count} karakter)`);
    } catch (err) {
      showToast("Hata: " + err.message);
    } finally {
      e.target.value = "";
    }
  });
}

if ($("btn-ev-check")) {
  $("btn-ev-check").addEventListener("click", async () => {
    const claim_text = $("ev-claim-input").value.trim();
    const doiOrCit = $("ev-doi-input").value.trim();
    const source_text = $("ev-source-text").value.trim();
    if (!claim_text) return showToast("Lütfen kontrol edilecek iddia cümlesini girin.");

    const isDoi = /^((https?:\/\/)?(dx\.)?doi\.org\/|doi:\s*)?10\.\d{4,9}\//i.test(doiOrCit);
    $("ev-loading").classList.remove("hidden");
    $("ev-single-result").classList.add("hidden");
    $("ev-batch-result").classList.add("hidden");

    try {
      const res = await fetch("/api/evidence/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          claim_text,
          source_doi: isDoi ? doiOrCit : "",
          source_citation: isDoi ? "" : doiOrCit,
          source_text,
        }),
      });
      const data = await res.json();
      $("ev-single-result").innerHTML = renderEvidenceCard(data);
      $("ev-single-result").classList.remove("hidden");
    } catch (err) {
      showToast("Kontrol hatası: " + err.message);
    } finally {
      $("ev-loading").classList.add("hidden");
    }
  });
}

if ($("btn-ev-batch-manuscript")) {
  $("btn-ev-batch-manuscript").addEventListener("click", async () => {
    const manuscript_text = $("manuscript-input").value.trim();
    const references_text = $("references-input").value.trim();
    if (!manuscript_text) {
      return showToast("Önce 'Makale Analizi' sekmesine makale metni ve kaynakça girin.");
    }

    $("ev-loading").classList.remove("hidden");
    $("ev-single-result").classList.add("hidden");
    $("ev-batch-result").classList.add("hidden");

    try {
      const res = await fetch("/api/evidence/check-manuscript", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ manuscript_text, references_text }),
      });
      const data = await res.json();
      const items = data.items || [];
      if (!items.length) {
        $("ev-batch-result").innerHTML = `<p class="muted">Makalede kaynakçayla eşleşen metin içi atıf cümlesi bulunamadı.</p>`;
      } else {
        $("ev-batch-result").innerHTML =
          `<h3>Makaledeki Tüm Atıfların Kaynak Destek Raporu (${items.length} Atıf)</h3>` +
          items
            .map(
              (it) => `
            <div style="border:1px solid var(--border); border-radius:10px; padding:14px; margin-top:12px;">
              <div class="muted" style="font-size:12.5px; margin-bottom:6px;">
                <strong>Atıf #${it.claim_index}</strong> · İşaret: <code>${escapeHtml(it.citation_marker)}</code> → Kaynak #${it.reference_index}
              </div>
              <div style="margin-bottom:10px; font-weight:500;">"${escapeHtml(it.claim_sentence)}"</div>
              ${renderEvidenceCard(it, `Kaynak #${it.reference_index} Destek Değerlendirmesi`)}
            </div>
          `
            )
            .join("");
      }
      $("ev-batch-result").classList.remove("hidden");
    } catch (err) {
      showToast("Toplu tarama hatası: " + err.message);
    } finally {
      $("ev-loading").classList.add("hidden");
    }
  });
}

// ---------------------------------------------------------------------------
// Künye & All Article Outputs + IMRaD Article Summarizer
// ---------------------------------------------------------------------------
let lastSummaryPlainText = "";
let lastSummaryData = null;

window.copyStyleOutput = async (idx, kind) => {
  if (!lastSummaryData || !lastSummaryData.citations_all_styles) return;
  const item = lastSummaryData.citations_all_styles[idx];
  if (!item) return;
  const txt = kind === "in_text" ? item.in_text : item.bibliography;
  await navigator.clipboard.writeText(txt);
  showToast(`${item.style_name} ${kind === "in_text" ? "metin içi atıf" : "kaynakça"} kopyalandı!`);
};

window.copySummaryRawText = async (field) => {
  if (!lastSummaryData || !lastSummaryData[field]) return;
  await navigator.clipboard.writeText(lastSummaryData[field]);
  showToast(`${field.toUpperCase()} panoya kopyalandı!`);
};

window.saveSummaryToLibrary = async () => {
  if (!lastSummaryData) return;
  const payloadText = lastSummaryData.bibtex || (lastSummaryData.citations_all_styles && lastSummaryData.citations_all_styles[0] && lastSummaryData.citations_all_styles[0].bibliography) || "";
  if (!payloadText) return showToast("Kaydedilecek künye bilgisi bulunamadı.");
  try {
    const res = await fetch("/api/library", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_text: payloadText, format: lastSummaryData.bibtex ? "bibtex" : "text" }),
    });
    if (res.ok) {
      const d = await res.json();
      showToast(`${d.added_count} makale kütüphaneye kaydedildi!`);
      loadLibrary();
    } else {
      showToast("Kütüphaneye kaydedilemedi.");
    }
  } catch (e) {
    showToast("Kayıt hatası: " + e.message);
  }
};

function renderImradSummary(data) {
  lastSummaryData = data;
  const box = $("sum-result");
  if (!data || !data.ok) {
    box.innerHTML = `<div class="card"><p class="muted">${escapeHtml((data && data.message) || "Çıktı oluşturulamadı.")}</p></div>`;
    box.classList.remove("hidden");
    $("btn-sum-copy").classList.add("hidden");
    return;
  }

  const meta = data.source_meta || {};
  const secs = data.sections || {};
  const order = ["ozet", "giris", "yontem", "bulgular", "tartisma"];
  const colors = {
    ozet: "#2563eb",
    giris: "#4f46e5",
    yontem: "#0891b2",
    bulgular: "#059669",
    tartisma: "#d97706",
  };

  let plainLines = [];
  if (meta.title) plainLines.push(`MAKALE: ${meta.title} (${meta.year || ""})`);
  if (meta.authors && meta.authors.length) plainLines.push(`YAZARLAR: ${meta.authors.join(", ")}`);
  if (meta.journal) plainLines.push(`DERGİ: ${meta.journal}${meta.volume ? ` ${meta.volume}` : ""}${meta.issue ? `(${meta.issue})` : ""}${meta.pages ? `, ${meta.pages}` : ""}`);
  if (meta.doi) plainLines.push(`DOI: https://doi.org/${meta.doi}`);
  plainLines.push("");

  // 1. Official Metadata, Metrics & Access Card
  const authorsStr = (meta.authors || []).join(", ");
  const volInfo = [
    meta.volume ? `Cilt ${meta.volume}` : "",
    meta.issue ? `Sayı ${meta.issue}` : "",
    meta.pages ? `s. ${meta.pages}` : "",
  ].filter(Boolean).join(" · ");

  const badges = [
    meta.source_db ? `<span class="pill pill-ok">Kaynak: ${escapeHtml(meta.source_db)}</span>` : "",
    data.word_count ? `<span class="pill pill-info">${data.word_count} kelime tarandı</span>` : "",
    meta.cited_by_count !== null && meta.cited_by_count !== undefined ? `<span class="pill pill-info">Atıf Sayısı: ${meta.cited_by_count}</span>` : "",
    meta.is_retracted ? `<span class="pill pill-err">DİKKAT: GERİ ÇEKİLMİŞ YAYIN (RETRACTED)</span>` : "",
  ].filter(Boolean).join(" ");

  const linksRow = [
    meta.doi ? `<a class="btn btn-outline" style="padding:5px 11px; font-size:12px; text-decoration:none;" href="https://doi.org/${encodeURI(meta.doi)}" target="_blank" rel="noopener">DOI: ${escapeHtml(meta.doi)}</a>` : "",
    meta.open_access_url ? `<a class="btn btn-primary" style="padding:5px 11px; font-size:12px; text-decoration:none;" href="${escapeHtml(meta.open_access_url)}" target="_blank" rel="noopener">Açık Erişim / Tam Metin</a>` : "",
    meta.pmid ? `<a class="btn btn-outline" style="padding:5px 11px; font-size:12px; text-decoration:none;" href="https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(meta.pmid)}/" target="_blank" rel="noopener">PubMed: ${escapeHtml(meta.pmid)}</a>` : "",
    meta.pmcid ? `<a class="btn btn-outline" style="padding:5px 11px; font-size:12px; text-decoration:none;" href="https://europepmc.org/article/PMC/${encodeURIComponent(meta.pmcid)}" target="_blank" rel="noopener">PMC: ${escapeHtml(meta.pmcid)}</a>` : "",
    data.reference_item ? `<button class="btn btn-outline" style="padding:5px 11px; font-size:12px;" onclick="saveSummaryToLibrary()">Kütüphaneye Kaydet</button>` : "",
  ].filter(Boolean).join(" ");

  const conceptsHtml = (meta.concepts || []).length
    ? `<div style="margin-top:10px; display:flex; flex-wrap:wrap; gap:6px;">${meta.concepts.map((c) => `<span class="chip" style="cursor:default;">${escapeHtml(c)}</span>`).join("")}</div>`
    : "";

  const retractionAlert = meta.is_retracted
    ? `<div class="alert alert-warning" style="margin-top:10px; margin-bottom:0;">⚠️ UYARI: Bu yayın akademik veritabanlarında geri çekilmiş (retracted) olarak işaretlenmiştir!</div>`
    : "";

  const headerHtml = `
    <div class="card" style="border-top:4px solid var(--primary); margin-bottom:14px;">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:10px;">
        <div style="flex:1; min-width:260px;">
          <h3 style="margin:0 0 6px; font-size:17px;">${escapeHtml(meta.title || data.filename || "Makale Çıktıları")}</h3>
          ${authorsStr ? `<div style="font-size:13.5px; margin-bottom:4px;"><strong>Yazarlar:</strong> ${escapeHtml(authorsStr)}</div>` : ""}
          <div class="muted">
            ${meta.journal ? `<em>${escapeHtml(meta.journal)}</em>` : ""}
            ${meta.year ? ` (${escapeHtml(meta.year)})` : ""}
            ${volInfo ? ` · ${escapeHtml(volInfo)}` : ""}
            ${meta.publisher ? ` · ${escapeHtml(meta.publisher)}` : ""}
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">${badges}</div>
      </div>
      ${retractionAlert}
      ${conceptsHtml}
      ${linksRow ? `<div style="margin-top:12px; display:flex; flex-wrap:wrap; gap:8px;">${linksRow}</div>` : ""}
      ${data.message ? `<div class="muted" style="margin-top:8px; font-size:12px;">${escapeHtml(data.message)}</div>` : ""}
    </div>
  `;

  // 2. 5 IMRaD Short Summary Cards
  const cardsHtml = order
    .map((key) => {
      const s = secs[key];
      if (!s) return "";
      const bullets = s.bullets || [];
      plainLines.push(`### ${s.title}`);
      bullets.forEach((b) => plainLines.push(`- ${b}`));
      plainLines.push("");

      const listHtml = bullets.length
        ? `<ul style="margin:8px 0 0; padding-left:18px; font-size:13.5px;">${bullets.map((b) => `<li style="margin-bottom:6px;">${escapeHtml(b)}</li>`).join("")}</ul>`
        : `<p class="muted" style="margin-top:6px;">${escapeHtml(s.note || "Bu bölüm için metinde belirgin cümle bulunamadı.")}</p>`;

      return `
        <div class="card" style="border-left:4px solid ${colors[key]}; margin-bottom:14px; padding:16px 20px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
            <h3 style="margin:0; font-size:16px;">${escapeHtml(s.title)}</h3>
            <span class="pill pill-info">${escapeHtml(s.note || "")}</span>
          </div>
          ${listHtml}
        </div>
      `;
    })
    .join("");

  // 3. Statistical & Numeric Highlights
  const hl = data.highlights || [];
  const hlHtml = hl.length
    ? `<div class="card" style="background:#f8fafc; padding:16px 20px; margin-bottom:14px;">
        <h3 style="margin:0 0 8px; font-size:15px;">📊 Öne Çıkan Sayısal &amp; İstatistiksel Bulgular</h3>
        <ul style="margin:0; padding-left:18px; font-size:13px;">${hl.map((h) => `<li style="margin-bottom:4px;">${escapeHtml(h)}</li>`).join("")}</ul>
      </div>`
    : "";

  // 4. Raw Abstract Card
  const rawAbsHtml = data.raw_abstract
    ? `<div class="card" style="margin-bottom:14px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <h3 style="margin:0; font-size:15px;">📄 Orijinal Özet (Abstract)</h3>
          <button class="btn btn-outline" style="padding:4px 10px; font-size:12px;" onclick="copySummaryRawText('raw_abstract')">Özeti Kopyala</button>
        </div>
        <p style="margin:0; font-size:13.5px; line-height:1.6;">${escapeHtml(data.raw_abstract)}</p>
      </div>`
    : "";

  // 5. All 10 Citation Styles + BibTeX / RIS Card
  const allStyles = data.citations_all_styles || [];
  const stylesCardHtml = allStyles.length
    ? `<div class="card">
        <h3 style="margin:0 0 6px; font-size:16px;">📚 Tüm Atıf Stillerinde Hazır Çıktılar (20 Stil + BibTeX / RIS)</h3>
        <p class="muted" style="margin-bottom:12px;">Bu makaleye kendi yazınızda hemen atıf yapmak için dilediğiniz stildeki metin içi atfı veya kaynakça satırını kopyalayın.</p>
        <div style="display:flex; flex-direction:column; gap:8px;">
          ${allStyles
            .map(
              (st, idx) => `
            <div style="border:1px solid var(--border); border-radius:8px; padding:10px 12px; background:#fafcff;">
              <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:4px;">
                <strong>${escapeHtml(st.style_name)}</strong>
                <div style="display:flex; gap:6px; align-items:center;">
                  <code style="background:#eff6ff; color:#1d4ed8; padding:2px 8px; border-radius:6px; font-size:12px;">${escapeHtml(st.in_text)}</code>
                  <button class="btn btn-outline" style="padding:3px 9px; font-size:11.5px;" onclick="copyStyleOutput(${idx}, 'in_text')">Metin İçi Kopyala</button>
                  <button class="btn btn-outline" style="padding:3px 9px; font-size:11.5px;" onclick="copyStyleOutput(${idx}, 'bibliography')">Kaynakça Kopyala</button>
                </div>
              </div>
              <div style="font-size:13px;">${escapeHtml(st.bibliography)}</div>
            </div>
          `
            )
            .join("")}
        </div>
        <div class="converter-output-grid" style="margin-top:14px;">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <h4 style="margin:0;">BibTeX (.bib)</h4>
              <button class="btn btn-outline" style="padding:3px 9px; font-size:11.5px;" onclick="copySummaryRawText('bibtex')">BibTeX Kopyala</button>
            </div>
            <pre class="code-box" style="max-height:220px;">${escapeHtml(data.bibtex || "")}</pre>
          </div>
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <h4 style="margin:0;">RIS (.ris)</h4>
              <button class="btn btn-outline" style="padding:3px 9px; font-size:11.5px;" onclick="copySummaryRawText('ris')">RIS Kopyala</button>
            </div>
            <pre class="code-box" style="max-height:220px;">${escapeHtml(data.ris || "")}</pre>
          </div>
        </div>
      </div>`
    : "";

  lastSummaryPlainText = plainLines.join("\n").trim();
  box.innerHTML = headerHtml + cardsHtml + hlHtml + rawAbsHtml + stylesCardHtml;
  box.classList.remove("hidden");
  $("btn-sum-copy").classList.remove("hidden");
}

if ($("btn-sum-from-analyzer")) {
  $("btn-sum-from-analyzer").addEventListener("click", () => {
    const txt = $("manuscript-input").value.trim();
    if (!txt) return showToast("Makale Analizi sekmesinde henüz metin yok.");
    $("sum-text-input").value = txt;
    $("sum-doi-input").value = "";
    showToast("Makale metni aktarıldı — 'Tüm Çıktıları Getir' butonuna basın.");
  });
}

if ($("btn-sum-sample-tr")) {
  $("btn-sum-sample-tr").addEventListener("click", () => {
    $("sum-doi-input").value = "";
    $("sum-text-input").value =
      "Özet\nBu çalışma, yapay zeka destekli atıf doğrulama sistemlerinin akademik makalelerdeki kaynakça hata oranlarına etkisini incelemektedir. Toplam 180 makale analiz edilmiş ve otomatik denetim kullanan çalışmalarda hata oranının %64 azaldığı tespit edilmiştir.\n\n" +
      "1. Giriş\nSon yıllarda akademik yayın sayısındaki hızlı artışla birlikte kaynakça biçimlendirme ve hatalı atıf sorunları ciddi bir kalite problemi hâline gelmiştir. Araştırmacıların farklı dergi stillerine uyum sağlama sürecinde zaman kaybettiği bilinmektedir. Bu çalışmanın amacı, birleşik doğrulama araçlarının yazım kalitesine etkisini ortaya koymaktır.\n\n" +
      "2. Yöntem\nAraştırmada 2022-2025 yılları arasında yayımlanan 180 açık erişimli makale retrospektif olarak incelenmiştir. Makaleler iki gruba ayrılarak Crossref API ve kural tabanlı stil motorları ile değerlendirilmiştir. İstatistiksel karşılaştırmalarda Mann-Whitney U testi kullanılmıştır.\n\n" +
      "3. Bulgular\nOtomatik atıf denetimi uygulanan grupta biçimsel kaynakça hatası %8.2 iken kontrol grubunda %22.8 olarak ölçülmüştür (p < 0.001). Eksik DOI oranı %71 oranında azalmış ve metin içi-kaynakça uyum skoru ortalama %96.4'e yükselmiştir.\n\n" +
      "4. Tartışma ve Sonuç\nSonuç olarak, yazım aşamasında entegre atıf doğrulama araçlarının kullanılması hakem değerlendirme sürecini hızlandırmakta ve dergi red oranlarını düşürmektedir. Çalışmanın temel sınırlılığı yalnızca açık erişimli makalelerin incelenmiş olmasıdır; gelecek çalışmalarda çok dilli veri setleri değerlendirilmelidir.";
    showToast("Türkçe örnek makale yüklendi!");
  });
}

if ($("btn-sum-sample-doi")) {
  $("btn-sum-sample-doi").addEventListener("click", () => {
    $("sum-text-input").value = "";
    $("sum-doi-input").value =
      "YazarX, A., YazarY, B., & YazarZ, C. (2024). Akademik metinlerde otomatik atıf doğrulama ve kaynak analizi. Örnek Akademik Dergi, 12(3), 123-145.";
    showToast("Örnek künye yüklendi (YazarX vd., 2024) — 'Tüm Çıktıları Getir' butonuna basın.");
  });
}

if ($("sum-file-upload")) {
  $("sum-file-upload").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    $("sum-loading").classList.remove("hidden");
    $("sum-result").classList.add("hidden");
    try {
      const res = await fetch("/api/summarize/upload", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Yükleme hatası");
      if (data.extracted_text) $("sum-text-input").value = data.extracted_text;
      renderImradSummary(data);
      showToast(`Dosya yüklendi ve tüm çıktılar hazırlandı: ${data.filename}`);
    } catch (err) {
      showToast("Hata: " + err.message);
    } finally {
      $("sum-loading").classList.add("hidden");
      e.target.value = "";
    }
  });
}

if ($("btn-sum-run")) {
  $("btn-sum-run").addEventListener("click", async () => {
    const text = $("sum-text-input").value.trim();
    const kunye = $("sum-doi-input").value.trim();
    const max_sentences = parseInt($("sum-max-sentences").value, 10) || 3;
    if (!text && !kunye) return showToast("Lütfen künye, DOI, makale metni girin veya dosya yükleyin.");

    $("sum-loading").classList.remove("hidden");
    $("sum-result").classList.add("hidden");
    try {
      const res = await fetch("/api/summarize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, citation: kunye, doi: kunye, max_sentences }),
      });
      const data = await res.json();
      renderImradSummary(data);
    } catch (err) {
      showToast("Çıktı hazırlama hatası: " + err.message);
    } finally {
      $("sum-loading").classList.add("hidden");
    }
  });
}

if ($("btn-sum-copy")) {
  $("btn-sum-copy").addEventListener("click", async () => {
    if (!lastSummaryPlainText) return;
    await navigator.clipboard.writeText(lastSummaryPlainText);
    showToast("IMRaD özeti panoya kopyalandı!");
  });
}

// ---------------------------------------------------------------------------
// Paperpal Word (.docx) Preflight Check
// ---------------------------------------------------------------------------
let ppwSelectedFile = null;
let ppwLastResult = null;
let ppwFallbackText = "";

const ppwFileInput = $("ppw-file-input");
const ppwDropzone = $("ppw-dropzone");

function setPpwFile(file) {
  ppwSelectedFile = file;
  ppwFallbackText = "";
  if ($("ppw-selected-file")) {
    $("ppw-selected-file").textContent = file ? `Seçilen dosya: ${file.name} (${Math.round(file.size / 1024)} KB)` : "";
  }
}

if (ppwFileInput) {
  ppwFileInput.addEventListener("change", (e) => {
    if (e.target.files[0]) {
      setPpwFile(e.target.files[0]);
      showToast(`Word dosyası seçildi: ${e.target.files[0].name}`);
    }
  });
}

if (ppwDropzone) {
  ["dragenter", "dragover"].forEach((ev) =>
    ppwDropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      ppwDropzone.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    ppwDropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      ppwDropzone.classList.remove("dragover");
    })
  );
  ppwDropzone.addEventListener("drop", (e) => {
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) {
      setPpwFile(f);
      showToast(`Dosya bırakıldı: ${f.name}`);
    }
  });
}

if ($("btn-ppw-sample")) {
  $("btn-ppw-sample").addEventListener("click", () => {
    ppwSelectedFile = null;
    ppwFallbackText =
      "Özet\nBu çalışma, akademik metinlerde otomatik atıf doğrulama ve kaynakça tutarlılığının değerlendirilmesini incelemektedir.\n\n" +
      "1. Giriş\nOtomatik atıf doğrulama sistemleri akademik makalelerdeki kaynakça tutarsızlıklarını azaltmaktadır (YazarX vd., 2024). " +
      "Ayrıca standart değerlendirme kriterlerinin kullanımı raporlama kalitesini artırmaktadır (YazarY vd., 2023). " +
      "Bununla birlikte kaynakçada yer almayan atıfların tespiti önem taşımaktadır (OlmayanYazar, 2025).\n\n" +
      "2. Yöntem\nTablo 1'de özetlenen veriler sistematik olarak incelenmiştir. Etik kurul onayı gerekmemekte olup çıkar çatışması bulunmamaktadır.\n\n" +
      "Kaynakça\n" +
      "YazarX, A., YazarY, B., & YazarZ, C. (2024). Akademik metinlerde otomatik atıf doğrulama yöntemleri. Örnek Bilim Dergisi, 12(3), 123-145. https://doi.org/10.1234/ornek.123\n" +
      "YazarY, B., YazarZ, C., & YazarW, D. (2023). Çok merkezli çalışmalarda standart raporlama kriterleri. Örnek Akademik Dergi, 18(2), 45-62. https://doi.org/10.1234/ornek.456\n" +
      "YazarZ, C. (2022). Metinde hiç atıf yapılmamış örnek kaynak 123. Örnek İncelemeler Dergisi, 9(1), 15-30.";
    $("ppw-selected-file").textContent = "Hazır Örnek Makale yüklendi (YazarX 2024 + YazarY 2023 + 1 eksik atıf + 1 kullanılmamış kaynak)";
    showToast("Örnek makale yüklendi — 'Word Makalesini Denetle' butonuna basın.");
  });
}

function renderPpwResults(data) {
  ppwLastResult = data;
  const box = $("ppw-results");
  const p = data.pillars || {};
  const rc = data.refcheck || {};
  const cf = data.crossref || [];
  const pp = data.paperpal || {};
  const claims = data.claim_audit || [];
  const sd = data.style_detection || {};

  const statusBadge = (st) =>
    st === "pass"
      ? '<span class="pill pill-ok">UYGUN</span>'
      : st === "warn"
      ? '<span class="pill pill-warn">DİKKAT / REVİZYON</span>'
      : '<span class="pill pill-err">KRİTİK SORUN</span>';

  const pillarsHtml = ["citations_correct", "citations_used", "article_compatible"]
    .map((k) => {
      const item = p[k];
      if (!item) return "";
      return `
        <div class="pillar-card st-${item.status}">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
            <strong style="font-size:15px;">${escapeHtml(item.title)}</strong>
            ${statusBadge(item.status)}
          </div>
          <p class="muted" style="font-size:13px; color:var(--text);">${escapeHtml(item.summary)}</p>
        </div>
      `;
    })
    .join("");

  // Pillar 1 details: Style + Crossref/OpenAlex/PubMed
  const p1Details = cf.length
    ? cf
        .map((c) => {
          const cls = c.status === "verified" ? "pill-ok" : c.status === "mismatch" ? "pill-warn" : "pill-err";
          return `<div class="issue-item" style="margin-bottom:8px;">
            <div class="issue-meta">
              <strong>Kaynak #${c.index}</strong>
              <span class="pill ${cls}">${escapeHtml(c.status.toUpperCase())}</span>
              <span class="pill pill-info">${escapeHtml(c.source_db || "Crossref")}</span>
            </div>
            <div>${escapeHtml(c.message)}</div>
            <div class="muted" style="font-size:12px;">${escapeHtml(c.raw_text.slice(0, 180))}</div>
          </div>`;
        })
        .join("")
    : `<p class="muted">Doğrulanacak kaynak bulunamadı.</p>`;

  // Pillar 2 details: Missing / Uncited / Duplicates
  const missingHtml = (rc.missing_in_references || []).length
    ? `<div class="issue-item sev-error" style="margin-bottom:8px;"><strong>Metinde var, kaynakçada YOK:</strong> ${rc.missing_in_references.map((x) => `<code>${escapeHtml(x)}</code>`).join(", ")}</div>`
    : `<div class="issue-item" style="border-left-color:var(--success); margin-bottom:8px;">✓ Metin içi tüm atıfların kaynakçada karşılığı var.</div>`;

  const uncitedHtml = (rc.uncited_references || []).length
    ? `<div class="issue-item sev-warning" style="margin-bottom:8px;"><strong>Kaynakçada var, metinde HİÇ KULLANILMAMIŞ:</strong> ${rc.uncited_references.map((n) => `Kaynak #${n}`).join(", ")}</div>`
    : `<div class="issue-item" style="border-left-color:var(--success); margin-bottom:8px;">✓ Kaynakçadaki tüm eserler metin içinde kullanılmış.</div>`;

  // Pillar 3 details: Claim Support + Paperpal Pre-submission & Tone
  const claimsHtml = claims.length
    ? claims
        .map((c) => {
          const cls = c.verdict === "supported" ? "pill-ok" : c.verdict === "partial" ? "pill-warn" : "pill-err";
          const topP = (c.matched_passages && c.matched_passages[0]) ? c.matched_passages[0].sentence : "";
          return `<div class="issue-item" style="margin-bottom:8px;">
            <div class="issue-meta">
              <strong>Atıf ${escapeHtml(c.citation_marker)} → Kaynak #${c.reference_index}</strong>
              <span class="pill ${cls}">${escapeHtml(c.verdict_label)} (%${c.support_score})</span>
            </div>
            <div style="font-size:13px;"><strong>Makaledeki Cümle:</strong> "${escapeHtml(c.claim_sentence)}"</div>
            ${topP ? `<div class="issue-snippet"><strong>Kaynaktaki Kanıt:</strong> "${escapeHtml(topP)}"</div>` : ""}
          </div>`;
        })
        .join("")
    : `<p class="muted">Metin içi atıf-kaynak içerik eşleşmesi bulunamadı veya kapalı.</p>`;

  const ppIssuesHtml = (pp.suggestions || []).length
    ? pp.suggestions
        .slice(0, 10)
        .map(
          (s) => `<div class="issue-item sev-${s.severity}" style="margin-bottom:8px;">
            <strong>${escapeHtml(s.issue)}</strong>
            <div class="issue-snippet">"${escapeHtml(s.sentence)}"</div>
            <div class="issue-suggestion">💡 ${escapeHtml(s.suggestion)}</div>
          </div>`
        )
        .join("")
    : `<div class="issue-item" style="border-left-color:var(--success);">✓ Akademik dil ve ton açısından kritik bir sorun bulunmadı.</div>`;

  const presubHtml = (pp.presubmission_checks || [])
    .map((c) => `<span class="stat-pill" style="font-size:12.5px;"><strong>${escapeHtml(c.item)}:</strong> ${escapeHtml(c.detail)}</span>`)
    .join("");

  box.innerHTML = `
    <div class="card" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
      <div>
        <h3 style="margin:0;">${escapeHtml(data.filename)} — Tam Makale Denetim Sonucu</h3>
        <div class="muted">Algılanan Stil: <strong>${escapeHtml(sd.selected_style_name || "-")}</strong> · ${pp.word_count || 0} kelime · ${rc.total_references || 0} kaynak</div>
      </div>
      <div style="display:flex; align-items:center; gap:12px;">
        <div style="text-align:right;">
          <div style="font-size:22px; font-weight:800; color:var(--primary);">%${data.overall_score}</div>
          <span class="pill ${data.readiness_label === "Gönderime Hazır" ? "pill-ok" : "pill-warn"}">${escapeHtml(data.readiness_label)}</span>
        </div>
        <button id="btn-ppw-report" class="btn btn-outline">Denetim Raporu İndir (.docx)</button>
      </div>
    </div>

    <div class="pillar-grid">${pillarsHtml}</div>

    <div class="card">
      <h3 style="margin-top:0;">1. Atıflar Doğru mu? (Biçim ve Veritabanı Gerçeklik Kontrolü)</h3>
      ${sd.is_mixed_styles ? `<div class="alert alert-warning">⚠️ ${escapeHtml(sd.mixed_warning)}</div>` : ""}
      ${p1Details}
    </div>

    <div class="card">
      <h3 style="margin-top:0;">2. İçinde Kullanılmış mı? (Metin İçi ↔ Kaynakça Eşleşmesi)</h3>
      ${missingHtml}
      ${uncitedHtml}
    </div>

    <div class="card">
      <h3 style="margin-top:0;">3. Makale ile Uyumlu mu? (Atıf İçerik Desteği &amp; Akademik Dil/Yapı Denetimi)</h3>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px;">${presubHtml}</div>
      <h4>Atıfların Kaynak İçeriğiyle Uyumu</h4>
      ${claimsHtml}
      <h4 style="margin-top:16px;">Akademik Dil &amp; Ton Önerileri</h4>
      ${ppIssuesHtml}
    </div>
  `;

  box.classList.remove("hidden");
  const repBtn = $("btn-ppw-report");
  if (repBtn) {
    repBtn.addEventListener("click", async () => {
      try {
        await downloadBlobFromPost("/api/export/report", { analysis: ppwLastResult }, "RefAcademia_Word_Denetim_Raporu.docx");
        showToast("Word Denetim Raporu (.docx) indirildi!");
      } catch (e) {
        showToast("Rapor indirme hatası: " + e.message);
      }
    });
  }
}

if ($("btn-ppw-run")) {
  $("btn-ppw-run").addEventListener("click", async () => {
    if (!ppwSelectedFile && !ppwFallbackText) {
      return showToast("Lütfen önce bir Word (.docx) dosyası yükleyin veya 'Örnek Makale ile Test Et' butonuna basın.");
    }
    const fd = new FormData();
    if (ppwSelectedFile) {
      fd.append("file", ppwSelectedFile);
    } else {
      fd.append("text", ppwFallbackText);
    }
    fd.append("citation_style", $("ppw-style-select").value);
    fd.append("verify_online", $("ppw-chk-online").checked ? "true" : "false");
    fd.append("check_claim_support", $("ppw-chk-claims").checked ? "true" : "false");

    $("ppw-loading").classList.remove("hidden");
    $("ppw-results").classList.add("hidden");
    try {
      const res = await fetch("/api/paperpal-preflight", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Denetim başarısız");
      renderPpwResults(data);
    } catch (err) {
      showToast("Denetim hatası: " + err.message);
    } finally {
      $("ppw-loading").classList.add("hidden");
    }
  });
}

// Shutdown button
const shutdownBtn = $("btn-shutdown");
if (shutdownBtn) {
  shutdownBtn.addEventListener("click", async () => {
    if (!confirm("RefAcademia uygulamasını kapatmak istiyor musunuz?")) return;
    try {
      await fetch("/api/shutdown", { method: "POST" });
      showToast("RefAcademia kapatılıyor...");
      setTimeout(() => {
        document.body.innerHTML = `<div style="max-width:480px;margin:120px auto;text-align:center;font-family:sans-serif;padding:24px;"><h2>RefAcademia Kapatıldı</h2><p style="color:#64748b;">Bu sekmeyi kapatabilirsiniz. Tekrar açmak için <strong>RefAcademia</strong> başlatıcısını çalıştırmanız yeterli.</p></div>`;
      }, 400);
    } catch (e) {
      showToast("Kapatma sinyali gönderildi.");
    }
  });
}

// ===========================================================================
// STANDALONE FORMAT CONVERTER MODULE (view-converter)
// ===========================================================================
let lastStandaloneConv = null;
let convExportMode = "bibtex";

if ($("conv-file-upload")) {
  $("conv-file-upload").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Yükleme hatası");
      $("conv-manuscript-input").value = data.manuscript_text || "";
      $("conv-references-input").value = data.references_text || "";
      showToast(`Dosya yüklendi: ${data.filename}`);
    } catch (err) {
      showToast(`Hata: ${err.message}`);
    } finally {
      e.target.value = "";
    }
  });
}

document.querySelectorAll(".chip[data-conv-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const preset = btn.dataset.convPreset;
    const map = {
      apa_to_tubitak: { sample: "apa_sample", src: "apa7", dst: "tubitak" },
      tubitak_to_apa: { sample: "tubitak_sample", src: "tubitak", dst: "apa7" },
      vancouver_to_tubitak: { sample: "vancouver_sample", src: "vancouver", dst: "tubitak" },
      ieee_to_apa: { sample: "ieee_sample", src: "ieee", dst: "apa7" },
    };
    const cfg = map[preset];
    if (!cfg || !samplesCache[cfg.sample]) return;
    const s = samplesCache[cfg.sample];
    $("conv-manuscript-input").value = s.manuscript;
    $("conv-references-input").value = s.references;
    $("conv-source-style").value = cfg.src;
    $("conv-target-style").value = cfg.dst;
    showToast(`Örnek yüklendi: ${btn.textContent}`);
  });
});

if ($("btn-conv-clear")) {
  $("btn-conv-clear").addEventListener("click", () => {
    $("conv-manuscript-input").value = "";
    $("conv-references-input").value = "";
    $("conv-results").classList.add("hidden");
    lastStandaloneConv = null;
  });
}

async function runStandaloneConversion() {
  const manuscript_text = $("conv-manuscript-input").value.trim();
  const references_text = $("conv-references-input").value.trim();
  const source_style = $("conv-source-style").value;
  const target_style = $("conv-target-style").value;

  if (!manuscript_text && !references_text) {
    showToast("Lütfen dönüştürmek için kaynakça veya makale metni yapıştırın.");
    return;
  }

  const btn = $("btn-run-convert");
  const oldLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Dönüştürülüyor...";

  try {
    const res = await fetch("/api/convert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ manuscript_text, references_text, source_style, target_style }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Dönüştürme başarısız");

    lastStandaloneConv = {
      ...data,
      original_manuscript: manuscript_text,
    };

    $("conv-summary-text").textContent =
      `Kaynak Stil: ${data.source_style_name} → Hedef Stil: ${data.style_name} (${data.reference_count} kaynak dönüştürüldü)`;
    $("conv-refs-style-label").textContent = data.style_name;
    $("conv-body-style-label").textContent = data.style_name;
    $("conv-refs-output").textContent = (data.formatted || []).join("\n\n") || "(Kaynakça bulunamadı)";

    if (data.converted_manuscript && data.converted_manuscript.trim()) {
      $("conv-body-wrap").classList.remove("hidden");
      $("btn-conv-copy-body").classList.remove("hidden");
      $("conv-body-output").textContent = data.converted_manuscript;
    } else {
      $("conv-body-wrap").classList.add("hidden");
      $("btn-conv-copy-body").classList.add("hidden");
    }

    renderConvExportBox();
    $("conv-results").classList.remove("hidden");
    $("conv-results").scrollIntoView({ behavior: "smooth", block: "nearest" });
    showToast(`${data.style_name} formatına dönüştürüldü!`);
  } catch (err) {
    showToast(`Dönüştürme hatası: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = oldLabel;
  }
}

if ($("btn-run-convert")) {
  $("btn-run-convert").addEventListener("click", runStandaloneConversion);
}

function renderConvExportBox() {
  if (!lastStandaloneConv) return;
  const map = {
    bibtex: lastStandaloneConv.bibtex || "",
    ris: lastStandaloneConv.ris || "",
    enw: lastStandaloneConv.enw || "",
    csl_json: lastStandaloneConv.csl_json || "",
  };
  $("conv-export-output").textContent = map[convExportMode] || "";
}

document.querySelectorAll(".mini-tab[data-conv-export]").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".mini-tab[data-conv-export]").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    convExportMode = tab.dataset.convExport;
    renderConvExportBox();
  });
});

if ($("btn-conv-download-csl")) {
  $("btn-conv-download-csl").addEventListener("click", () => {
    const sid = (lastStandaloneConv && lastStandaloneConv.style_id) || $("conv-target-style").value || "tubitak";
    window.location.href = `/api/styles/${encodeURIComponent(sid)}/csl`;
    showToast(`${sid.toUpperCase()} .csl dosyası (Zotero / Mendeley) indiriliyor...`);
  });
}

if ($("btn-conv-copy-refs")) {
  $("btn-conv-copy-refs").addEventListener("click", async () => {
    const txt = $("conv-refs-output").textContent;
    if (!txt) return;
    await navigator.clipboard.writeText(txt);
    showToast("Dönüştürülmüş kaynakça panoya kopyalandı!");
  });
}

if ($("btn-conv-copy-body")) {
  $("btn-conv-copy-body").addEventListener("click", async () => {
    const txt = $("conv-body-output").textContent;
    if (!txt) return;
    await navigator.clipboard.writeText(txt);
    showToast("Dönüştürülmüş makale metni panoya kopyalandı!");
  });
}

if ($("btn-conv-download-docx")) {
  $("btn-conv-download-docx").addEventListener("click", async () => {
    if (!lastStandaloneConv) return;
    try {
      const res = await fetch("/api/export/docx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          manuscript_text: lastStandaloneConv.original_manuscript || "",
          references: lastStandaloneConv.parsed_references || [],
          target_style: lastStandaloneConv.style_id || "tubitak",
        }),
      });
      if (!res.ok) throw new Error("Word oluşturulamadı");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `RefAcademia_${lastStandaloneConv.style_id || "converted"}_Makale.docx`;
      a.click();
      URL.revokeObjectURL(url);
      showToast("Dönüştürülmüş Word (.docx) indirildi!");
    } catch (err) {
      showToast(`Hata: ${err.message}`);
    }
  });
}

// ===========================================================================
// AUTOMATIC ONLINE JOURNAL STYLE FINDER & INTEGRATOR (CSL / ZOTERO REPO)
// ===========================================================================
let lastFetchedJournal = null;

function registerDynamicStyleInDropdowns(styleId, styleName) {
  const selectIds = [
    "conv-target-style",
    "conv-source-style",
    "style-select",
    "convert-style-select",
    "ppw-style-select",
    "lib-export-style",
  ];
  selectIds.forEach((sid) => {
    const sel = $(sid);
    if (!sel) return;
    const existsByVal = [...sel.options].some((o) => o.value === styleId);
    const existsByName = [...sel.options].some((o) => o.textContent.trim().toLowerCase() === styleName.trim().toLowerCase());
    if (!existsByVal && !existsByName) {
      const opt = document.createElement("option");
      opt.value = styleId;
      opt.textContent = styleName;
      sel.appendChild(opt);
    }
  });
}

async function fetchAndIntegrateJournalStyle(queryText) {
  const q = (queryText || ($("journal-query-input") ? $("journal-query-input").value : "")).trim();
  if (!q) {
    showToast("Lütfen bir dergi veya kurum adı yazın (örn. Analytical Methods).");
    return;
  }
  const btn = $("btn-journal-fetch");
  const oldTxt = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "İnternetten Aranıyor...";
  }
  try {
    const res = await fetch("/api/journal-style/fetch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q }),
    });
    const data = await res.json();
    if (!data.ok) {
      showToast(data.error || "Stil bulunamadı.");
      return;
    }
    lastFetchedJournal = data;
    registerDynamicStyleInDropdowns(data.style_id, data.name);
    if ($("conv-target-style")) {
      $("conv-target-style").value = data.style_id;
    }

    const catLabel = data.category === "numeric" ? "Sayısal (Numeric)" : "Yazar-Yıl (Author-Date)";
    const parentInfo = data.parent_title ? ` · Temel Stil: <strong>${escapeHtml(data.parent_title)}</strong>` : "";
    const issnInfo = data.issn ? ` · ISSN: <code>${escapeHtml(data.issn)}</code>` : "";
    $("journal-result-meta").innerHTML = `
      <span class="pill pill-ok">Entegre Edildi</span>
      <strong style="margin-left:6px; font-size:15px;">${escapeHtml(data.name)}</strong>
      <div class="muted" style="margin-top:4px;">Kategori: <strong>${catLabel}</strong>${parentInfo}${issnInfo}</div>
    `;
    const p = data.preview || {};
    $("journal-result-preview").innerHTML = `
      <div><strong>Metin İçi:</strong> ${escapeHtml(p.in_text_single)} · ${escapeHtml(p.in_text_two)} · ${escapeHtml(p.in_text_multi)}</div>
      <div style="margin-top:5px;"><strong>Makale Kaynakça Örneği:</strong> ${escapeHtml(p.article)}</div>
    `;
    $("journal-result-box").classList.remove("hidden");
    showToast(`"${data.name}" stili internetten bulundu ve RefAcademia'ya entegre edildi!`);
  } catch (err) {
    showToast(`Arama hatası: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = oldTxt;
    }
  }
}

if ($("btn-journal-fetch")) {
  $("btn-journal-fetch").addEventListener("click", () => fetchAndIntegrateJournalStyle());
}
if ($("journal-query-input")) {
  $("journal-query-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      fetchAndIntegrateJournalStyle();
    }
  });
}
document.querySelectorAll(".chip[data-journal-example]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.dataset.journalExample;
    if ($("journal-query-input")) $("journal-query-input").value = q;
    fetchAndIntegrateJournalStyle(q);
  });
});

if ($("btn-journal-use-convert")) {
  $("btn-journal-use-convert").addEventListener("click", () => {
    if (!lastFetchedJournal) return;
    $("conv-target-style").value = lastFetchedJournal.style_id;
    const hasInput = ($("conv-manuscript-input").value.trim() || $("conv-references-input").value.trim());
    if (hasInput) {
      runStandaloneConversion();
    } else {
      showToast(`Hedef format "${lastFetchedJournal.name}" olarak seçildi. Kaynakçanızı yukarı yapıştırıp Formata Çevir'e basın.`);
      $("conv-references-input").focus();
    }
  });
}

if ($("btn-journal-dl-csl")) {
  $("btn-journal-dl-csl").addEventListener("click", () => {
    if (!lastFetchedJournal) return;
    window.location.href = `/api/styles/${encodeURIComponent(lastFetchedJournal.style_id)}/csl`;
    showToast(`${lastFetchedJournal.name} resmi .csl dosyası (Zotero / Mendeley) indiriliyor...`);
  });
}

if ($("btn-journal-dl-endnote")) {
  $("btn-journal-dl-endnote").addEventListener("click", () => {
    if (!lastFetchedJournal) return;
    window.location.href = `/api/styles/${encodeURIComponent(lastFetchedJournal.style_id)}/endnote`;
    showToast(`${lastFetchedJournal.name} stil şablonu (.txt) indiriliyor...`);
  });
}

if ($("journal-import-file")) {
  $("journal-import-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/journal-style/import", { method: "POST", body: fd });
      const data = await res.json();
      if (!data.ok) {
        showToast(data.error || "Stil dosyası içe aktarılamadı.");
        return;
      }
      lastFetchedJournal = data;
      registerDynamicStyleInDropdowns(data.style_id, data.name);
      if ($("conv-target-style")) {
        $("conv-target-style").value = data.style_id;
      }
      const catLabel = data.category === "numeric" ? "Sayısal (Numeric)" : "Yazar-Yıl (Author-Date)";
      $("journal-result-meta").innerHTML = `
        <span class="pill pill-ok">İçe Aktarıldı</span>
        <strong style="margin-left:6px; font-size:15px;">${escapeHtml(data.name)}</strong>
        <div class="muted" style="margin-top:4px;">Kaynak: <code>${escapeHtml(file.name)}</code> · Kategori: <strong>${catLabel}</strong></div>
      `;
      const p = data.preview || {};
      $("journal-result-preview").innerHTML = `
        <div><strong>Metin İçi:</strong> ${escapeHtml(p.in_text_single)} · ${escapeHtml(p.in_text_two)} · ${escapeHtml(p.in_text_multi)}</div>
        <div style="margin-top:5px;"><strong>Makale Kaynakça Örneği:</strong> ${escapeHtml(p.article)}</div>
      `;
      $("journal-result-box").classList.remove("hidden");
      showToast(`"${data.name}" hedef stil olarak sisteme içe aktarıldı!`);
    } catch (err) {
      showToast(`İçe aktarma hatası: ${err.message}`);
    } finally {
      e.target.value = "";
    }
  });
}

// Init
loadSamples();
loadLibrary();
