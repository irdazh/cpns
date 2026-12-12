// ============================================================================
// KONFIGURASI SUPABASE PUBLIK (Aman diekspos karena dibatasi RLS)
// ============================================================================
const SUPABASE_URL = "https://acwvhpnnzmmzacswywgm.supabase.co";
const SUPABASE_ANON_KEY = "sb_publishable_rZY-FhUnrYYtjWF-GW5W0w_tckxNJTd";

const sb = window.supabase?.createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
  global: {
    fetch: (url, options = {}) => fetch(url, { ...options, cache: "no-store" }),
  },
});

// State Aplikasi
let allSubtypes = [];
let subtypeById = {};
let approvedQuestions = [];
let coverageStats = [];
let chartInstance = null;

// State Simulasi CAT
let quizState = {
  items: [],
  answers: {},
  currentIndex: 0,
  timerId: null,
  secondsLeft: 0,
  totalSeconds: 0,
};

// ============================================================================
// INISIALISASI & FETCH DATA
// ============================================================================
async function initApp() {
  if (SUPABASE_URL.includes("YOUR-PROJECT-ID")) {
    showBanner(
      "Konfigurasi diperlukan: isi SUPABASE_URL dan SUPABASE_ANON_KEY pada file docs/app.js.",
      "warning"
    );
    return;
  }

  try {
    const [subRes, statRes, qRes] = await Promise.all([
      sb.from("question_subtypes").select("*").order("id"),
      sb.from("subtype_coverage_stats").select("*").order("subtype_id"),
      sb
        .from("questions")
        .select("id, subtype_id, stem, stem_svg, options, option_svgs, answer_key, explanation, difficulty, source_reference, created_at")
        .eq("status", "approved")
        .order("created_at", { ascending: false }),
    ]);

    if (subRes.error) throw subRes.error;
    if (statRes.error) throw statRes.error;
    if (qRes.error) throw qRes.error;

    allSubtypes = subRes.data || [];
    subtypeById = Object.fromEntries(allSubtypes.map((s) => [s.id, s]));
    coverageStats = statRes.data || [];
    approvedQuestions = qRes.data || [];

    populateSubtypeDropdowns();
    renderDashboard();
    renderExplorer();

    if (approvedQuestions.length === 0) {
      showBanner(
        "Belum ada soal berstatus 'approved' di Supabase. Gunakan Streamlit (admin/review_app.py) untuk menyetujui soal terlebih dahulu.",
        "info"
      );
    }
  } catch (err) {
    console.error(err);
    showBanner(`Gagal memuat data dari Supabase: ${err.message}`, "error");
  }
}

function showBanner(msg, type = "info") {
  const el = document.getElementById("status-banner");
  const styles = {
    info: "bg-blue-50 border-blue-200 text-blue-800",
    warning: "bg-amber-50 border-amber-200 text-amber-900",
    error: "bg-rose-50 border-rose-200 text-rose-800",
  };
  el.className = `mb-4 p-4 rounded-xl border text-sm ${styles[type] || styles.info}`;
  el.textContent = msg;
  el.classList.remove("hidden");
}

// ============================================================================
// NAVIGASI TAB
// ============================================================================
function switchTab(target) {
  ["dashboard", "quiz", "explorer"].forEach((name) => {
    document.getElementById(`view-${name}`).classList.toggle("hidden", name !== target);
    const btn = document.getElementById(`tab-${name}`);
    if (name === target) {
      btn.className = "tab-btn px-3 py-1.5 rounded-lg text-sm font-medium bg-emerald-600 text-white";
    } else {
      btn.className = "tab-btn px-3 py-1.5 rounded-lg text-sm font-medium bg-slate-800 text-slate-300 hover:bg-slate-700";
    }
  });
}

document.getElementById("tab-dashboard").addEventListener("click", () => switchTab("dashboard"));
document.getElementById("tab-quiz").addEventListener("click", () => switchTab("quiz"));
document.getElementById("tab-explorer").addEventListener("click", () => switchTab("explorer"));
document.getElementById("btn-quick-start").addEventListener("click", () => switchTab("quiz"));

document.getElementById("btn-refresh-data")?.addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.textContent = "↻ Memuat...";
  btn.disabled = true;
  await initApp();
  btn.textContent = "↻ Refresh";
  btn.disabled = false;
});


// ============================================================================
// VIEW 1: DASHBOARD & CHART.JS
// ============================================================================
function renderDashboard() {
  const sumByType = (t) =>
    coverageStats
      .filter((r) => r.test_type === t)
      .reduce((acc, r) => acc + Number(r.approved_count || 0), 0);

  const twk = sumByType("TWK");
  const tiu = sumByType("TIU");
  const tkp = sumByType("TKP");

  document.getElementById("kpi-total").textContent = twk + tiu + tkp;
  document.getElementById("kpi-twk").textContent = twk;
  document.getElementById("kpi-tiu").textContent = tiu;
  document.getElementById("kpi-tkp").textContent = tkp;

  const labels = coverageStats.map((r) => `${r.subtype_code}`);
  const counts = coverageStats.map((r) => Number(r.approved_count || 0));
  const colors = coverageStats.map((r) =>
    r.test_type === "TWK" ? "#2563eb" : r.test_type === "TIU" ? "#4f46e5" : "#d97706"
  );

  const ctx = document.getElementById("coverageChart").getContext("2d");
  if (chartInstance) chartInstance.destroy();

  chartInstance = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Soal Approved",
          data: counts,
          backgroundColor: colors,
          borderRadius: 6,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title: (items) => {
              const row = coverageStats[items[0].dataIndex];
              return `${row.test_type} — ${row.subtype_name}`;
            },
          },
        },
      },
      scales: {
        x: {
          beginAtZero: true,
          ticks: { precision: 0 },
          grid: { color: "#f1f5f9" },
        },
        y: {
          ticks: { font: { size: 11 } },
          grid: { display: false },
        },
      },
    },
  });
}

// ============================================================================
// DROPDOWN SUBTIPE DINAMIS
// ============================================================================
function populateSubtypeDropdowns() {
  const syncSelect = (typeSelectId, subSelectId) => {
    const selectedType = document.getElementById(typeSelectId).value;
    const subEl = document.getElementById(subSelectId);
    const filtered = allSubtypes.filter((s) => selectedType === "ALL" || s.test_type === selectedType);
    subEl.innerHTML =
      `<option value="ALL">Semua Subtipe (${filtered.length})</option>` +
      filtered.map((s) => `<option value="${s.id}">${s.subtype_code} — ${s.subtype_name}</option>`).join("");
  };

  syncSelect("quiz-type", "quiz-subtype");
  syncSelect("exp-type", "exp-subtype");

  document.getElementById("quiz-type").addEventListener("change", () => syncSelect("quiz-type", "quiz-subtype"));
  document.getElementById("exp-type").addEventListener("change", () => {
    syncSelect("exp-type", "exp-subtype");
    renderExplorer();
  });
  document.getElementById("exp-subtype").addEventListener("change", renderExplorer);
  document.getElementById("exp-diff").addEventListener("change", renderExplorer);
}

// ============================================================================
// VIEW 2: SIMULASI MINI-CAT BKN
// ============================================================================
document.getElementById("btn-start-quiz").addEventListener("click", () => {
  const typeVal = document.getElementById("quiz-type").value;
  const subVal = document.getElementById("quiz-subtype").value;
  const countVal = Number(document.getElementById("quiz-count").value);

  let pool = approvedQuestions.filter((q) => {
    const sub = subtypeById[q.subtype_id];
    if (!sub) return false;
    if (typeVal !== "ALL" && sub.test_type !== typeVal) return false;
    if (subVal !== "ALL" && String(q.subtype_id) !== subVal) return false;
    return true;
  });

  if (pool.length === 0) {
    alert("Belum ada soal approved pada kategori/subtipe yang dipilih.");
    return;
  }

  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }

  const chosen = pool.slice(0, Math.min(countVal, pool.length));
  const totalSec = chosen.length * 54;

  quizState = {
    items: chosen,
    answers: {},
    currentIndex: 0,
    timerId: null,
    secondsLeft: totalSec,
    totalSeconds: totalSec,
  };

  document.getElementById("quiz-setup").classList.add("hidden");
  document.getElementById("quiz-result").classList.add("hidden");
  document.getElementById("quiz-runner").classList.remove("hidden");

  renderQuestionCard();
  startQuizTimer();
});

function startQuizTimer() {
  if (quizState.timerId) clearInterval(quizState.timerId);
  updateTimerDisplay();
  quizState.timerId = setInterval(() => {
    quizState.secondsLeft -= 1;
    updateTimerDisplay();
    if (quizState.secondsLeft <= 0) {
      finishQuiz();
    }
  }, 1000);
}

function updateTimerDisplay() {
  const s = Math.max(0, quizState.secondsLeft);
  const mins = String(Math.floor(s / 60)).padStart(2, "0");
  const secs = String(s % 60).padStart(2, "0");
  document.getElementById("quiz-timer").textContent = `${mins}:${secs}`;
}

function renderQuestionCard() {
  const idx = quizState.currentIndex;
  const q = quizState.items[idx];
  const sub = subtypeById[q.subtype_id] || {};
  const hasOptionSvgs = Boolean(q.option_svgs && Object.keys(q.option_svgs).length > 0);

  document.getElementById("q-badge-type").textContent = sub.test_type || "SKD";
  document.getElementById("q-badge-sub").textContent = `${sub.subtype_name || ""} (${sub.subtype_code || ""})`;
  document.getElementById("q-current-num").textContent = idx + 1;
  document.getElementById("q-total-num").textContent = quizState.items.length;

  const stemEl = document.getElementById("q-stem");
  stemEl.innerHTML =
    escapeHtml(q.stem) +
    (q.stem_svg
      ? `<div class="mt-4 p-3 bg-slate-50 rounded-xl border border-slate-200 flex justify-center">${formatSvg(q.stem_svg, "stem")}</div>`
      : "");

  const optsContainer = document.getElementById("q-options");
  const chosenLetter = quizState.answers[q.id];

  optsContainer.className = hasOptionSvgs
    ? "grid grid-cols-2 sm:grid-cols-5 gap-3"
    : "space-y-2.5";

  optsContainer.innerHTML = ["A", "B", "C", "D", "E"]
    .map((letter) => {
      const selected = chosenLetter === letter;
      const cls = selected
        ? "border-emerald-600 bg-emerald-50 ring-1 ring-emerald-600"
        : "border-slate-200 hover:bg-slate-50";

      if (hasOptionSvgs) {
        return `
          <button data-opt="${letter}" class="opt-choice p-3 rounded-xl border ${cls} flex flex-col items-center gap-2 transition">
            <span class="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold ${
              selected ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-700"
            }">${letter}</span>
            <div class="w-24 h-24 flex items-center justify-center">${formatSvg(q.option_svgs[letter], "option") || ""}</div>
          </button>
        `;
      }

      return `
        <button data-opt="${letter}" class="opt-choice w-full text-left p-3.5 rounded-xl border ${cls} flex items-start gap-3 transition">
          <span class="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
            selected ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-700"
          }">${letter}</span>
          <span class="text-sm text-slate-800 pt-0.5">${escapeHtml(q.options[letter] || "")}</span>
        </button>
      `;
    })
    .join("");

  optsContainer.querySelectorAll(".opt-choice").forEach((btn) => {
    btn.addEventListener("click", () => {
      quizState.answers[q.id] = btn.getAttribute("data-opt");
      renderQuestionCard();
    });
  });

  const navGrid = document.getElementById("q-nav-grid");
  navGrid.innerHTML = quizState.items
    .map((item, i) => {
      const isCurr = i === idx;
      const isAns = Boolean(quizState.answers[item.id]);
      let style = "bg-slate-100 text-slate-600 border-slate-200";
      if (isAns) style = "bg-emerald-600 text-white border-emerald-600";
      if (isCurr) style += " ring-2 ring-slate-900";
      return `<button data-nav="${i}" class="nav-dot h-9 rounded-lg border text-xs font-bold ${style}">${i + 1}</button>`;
    })
    .join("");

  navGrid.querySelectorAll(".nav-dot").forEach((btn) => {
    btn.addEventListener("click", () => {
      quizState.currentIndex = Number(btn.getAttribute("data-nav"));
      renderQuestionCard();
    });
  });

  document.getElementById("btn-prev-q").disabled = idx === 0;
  document.getElementById("btn-next-q").textContent =
    idx === quizState.items.length - 1 ? "Selesai →" : "Selanjutnya →";
}

document.getElementById("btn-prev-q").addEventListener("click", () => {
  if (quizState.currentIndex > 0) {
    quizState.currentIndex -= 1;
    renderQuestionCard();
  }
});

document.getElementById("btn-next-q").addEventListener("click", () => {
  if (quizState.currentIndex < quizState.items.length - 1) {
    quizState.currentIndex += 1;
    renderQuestionCard();
  } else {
    finishQuiz();
  }
});

document.getElementById("btn-finish-quiz").addEventListener("click", finishQuiz);

function finishQuiz() {
  if (quizState.timerId) clearInterval(quizState.timerId);

  let earnedPoints = 0;
  const maxPoints = quizState.items.length * 5;
  const elapsed = quizState.totalSeconds - Math.max(0, quizState.secondsLeft);

  const cardsHtml = quizState.items
    .map((q, idx) => {
      const sub = subtypeById[q.subtype_id] || {};
      const isWeighted = sub.scoring_mode === "weighted_1_5";
      const hasOptionSvgs = Boolean(q.option_svgs && Object.keys(q.option_svgs).length > 0);
      const userOpt = quizState.answers[q.id] || null;
      let itemScore = 0;

      if (isWeighted) {
        itemScore = userOpt ? Number(q.answer_key[userOpt] || 0) : 0;
      } else {
        itemScore = userOpt && userOpt === q.answer_key.correct ? 5 : 0;
      }
      earnedPoints += itemScore;

      const optionsHtml = ["A", "B", "C", "D", "E"]
        .map((letter) => {
          const isUser = userOpt === letter;
          let badge = "";
          let rowCls = "border-slate-200 bg-white";

          if (isWeighted) {
            const w = Number(q.answer_key[letter] || 0);
            badge = `<span class="text-xs font-bold px-2 py-0.5 rounded ${
              w === 5 ? "bg-emerald-100 text-emerald-800" : w >= 4 ? "bg-blue-100 text-blue-800" : "bg-slate-100 text-slate-600"
            }">Bobot ${w}</span>`;
            if (isUser) rowCls = "border-amber-400 bg-amber-50";
          } else {
            const isCorrect = q.answer_key.correct === letter;
            if (isCorrect) {
              rowCls = "border-emerald-500 bg-emerald-50";
              badge = `<span class="text-xs font-bold px-2 py-0.5 rounded bg-emerald-600 text-white">Kunci (+5)</span>`;
            } else if (isUser) {
              rowCls = "border-rose-400 bg-rose-50";
              badge = `<span class="text-xs font-bold px-2 py-0.5 rounded bg-rose-600 text-white">Jawabanmu (0)</span>`;
            }
          }

          const contentHtml = hasOptionSvgs
            ? `<div class="inline-block align-middle ml-2">${formatSvg(q.option_svgs[letter], "option")}</div>`
            : escapeHtml(q.options[letter] || "");

          return `
            <div class="p-2.5 rounded-lg border ${rowCls} flex items-center justify-between gap-2 text-xs">
              <div><strong>${letter}.</strong> ${contentHtml} ${isUser ? "<em>(Pilihanmu)</em>" : ""}</div>
              <div class="shrink-0">${badge}</div>
            </div>
          `;
        })
        .join("");

      return `
        <div class="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-xs font-bold text-slate-700">#${idx + 1} • ${sub.subtype_code || ""}</span>
            <span class="text-xs font-bold px-2.5 py-0.5 rounded-full ${
              itemScore === 5 ? "bg-emerald-100 text-emerald-800" : itemScore > 0 ? "bg-amber-100 text-amber-800" : "bg-rose-100 text-rose-800"
            }">Skor: +${itemScore} / 5</span>
          </div>
          <p class="text-sm text-slate-900 whitespace-pre-line">${escapeHtml(q.stem)}</p>
          ${q.stem_svg ? `<div class="my-2 flex justify-center">${formatSvg(q.stem_svg, "stem")}</div>` : ""}
          <div class="space-y-1.5">${optionsHtml}</div>
          <div class="p-3 rounded-lg bg-white border border-slate-200 text-xs text-slate-700 space-y-1">
            <p><strong>Pembahasan:</strong> ${escapeHtml(q.explanation)}</p>
            ${q.source_reference ? `<p class="text-slate-500"><em>Referensi: ${escapeHtml(q.source_reference)}</em></p>` : ""}
          </div>
        </div>
      `;
    })
    .join("");

  document.getElementById("result-score").textContent = `${earnedPoints} / ${maxPoints}`;
  document.getElementById("result-subtitle").textContent = `Selesai dalam ${Math.floor(elapsed / 60)}m ${
    elapsed % 60
  }d • Rata-rata ${(elapsed / quizState.items.length).toFixed(1)} detik/soal`;
  document.getElementById("result-breakdown").innerHTML = cardsHtml;

  document.getElementById("quiz-runner").classList.add("hidden");
  document.getElementById("quiz-result").classList.remove("hidden");
}

document.getElementById("btn-reset-quiz").addEventListener("click", () => {
  document.getElementById("quiz-result").classList.add("hidden");
  document.getElementById("quiz-setup").classList.remove("hidden");
});

// ============================================================================
// VIEW 3: OPEN BANK EXPLORER
// ============================================================================
function renderExplorer() {
  const typeVal = document.getElementById("exp-type").value;
  const subVal = document.getElementById("exp-subtype").value;
  const diffVal = document.getElementById("exp-diff").value;

  const filtered = approvedQuestions.filter((q) => {
    const sub = subtypeById[q.subtype_id];
    if (!sub) return false;
    if (typeVal !== "ALL" && sub.test_type !== typeVal) return false;
    if (subVal !== "ALL" && String(q.subtype_id) !== subVal) return false;
    if (diffVal !== "ALL" && q.difficulty !== diffVal) return false;
    return true;
  });

  document.getElementById("exp-count").textContent = `${filtered.length} soal terkurasi`;

  const container = document.getElementById("explorer-list");
  if (filtered.length === 0) {
    container.innerHTML = `<div class="bg-white p-6 rounded-xl border text-center text-sm text-slate-500">Tidak ada soal pada filter ini.</div>`;
    return;
  }

  container.innerHTML = filtered
    .map((q, idx) => {
      const sub = subtypeById[q.subtype_id] || {};
      const isWeighted = sub.scoring_mode === "weighted_1_5";
      const hasOptionSvgs = Boolean(q.option_svgs && Object.keys(q.option_svgs).length > 0);
      const keySummary = isWeighted
        ? Object.entries(q.answer_key)
            .sort((a, b) => b[1] - a[1])
            .map(([k, v]) => `${k}(${v})`)
            .join(" > ")
        : `Jawaban Benar: ${q.answer_key.correct}`;

      const optionsBlock = hasOptionSvgs
        ? `<div class="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-1">
            ${["A", "B", "C", "D", "E"]
              .map(
                (k) => `
              <div class="p-2 border border-slate-200 rounded-lg flex flex-col items-center gap-1">
                <span class="text-xs font-bold text-slate-600">${k}</span>
                <div class="w-24 h-24 flex items-center justify-center">${formatSvg(q.option_svgs[k], "option")}</div>
              </div>`
              )
              .join("")}
          </div>`
        : `<ul class="space-y-1 text-sm text-slate-700 pl-2">
            ${["A", "B", "C", "D", "E"].map((k) => `<li><strong>${k}.</strong> ${escapeHtml(q.options[k] || "")}</li>`).join("")}
          </ul>`;

      return `
        <article class="bg-white p-5 rounded-xl border border-slate-200 shadow-sm space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">${sub.test_type}</span>
              <span class="text-xs font-semibold text-slate-700">${sub.subtype_name}</span>
            </div>
            <span class="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600 capitalize">${q.difficulty}</span>
          </div>
          <p class="text-sm text-slate-900 leading-relaxed whitespace-pre-line">${idx + 1}. ${escapeHtml(q.stem)}</p>
          ${q.stem_svg ? `<div class="my-2 p-3 bg-slate-50 rounded-xl border border-slate-200 flex justify-center">${formatSvg(q.stem_svg, "stem")}</div>` : ""}
          ${optionsBlock}
          <details class="pt-2 border-t text-xs text-slate-700">
            <summary class="cursor-pointer font-semibold text-emerald-700 select-none">Lihat Kunci & Pembahasan</summary>
            <div class="mt-2 p-3 rounded-lg bg-slate-50 space-y-1.5">
              <p class="font-bold text-slate-900">${keySummary}</p>
              <p>${escapeHtml(q.explanation)}</p>
              ${q.source_reference ? `<p class="text-slate-500"><em>Referensi: ${escapeHtml(q.source_reference)}</em></p>` : ""}
            </div>
          </details>
        </article>
      `;
    })
    .join("");
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = String(str ?? "");
  return div.innerHTML;
}

let svgUidCounter = 0;
function formatSvg(svgStr, mode = "stem") {
  if (!svgStr) return "";
  svgUidCounter += 1;
  const uid = `diagHatch_${svgUidCounter}`;
  const style =
    mode === "option"
      ? 'style="width:84px;height:84px;display:block;"'
      : 'style="width:100%;max-width:520px;max-height:260px;height:auto;display:block;"';
  return svgStr
    .replaceAll("diagHatch", uid)
    .replace('class="max-w-full h-auto"', style);
}


initApp();