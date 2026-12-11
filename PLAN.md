# CPNS SKD 2026 AI Question Bank & Practice Portal — Project Blueprint

## 1. Tujuan & Prinsip Sistem
Membangun sistem otomasi penyusunan bank soal latihan **SKD CPNS 2026** berbasis AI yang terstruktur, terverifikasi kualitasnya, berbiaya operasional **$0 (100% Free Tier)**, dan memiliki antarmuka latihan publik di **GitHub Pages**.

- **Kepatuhan & Etika:** Menghasilkan soal latihan baru berbasis kisi-kisi resmi dan regulasi publik (bukan menyalin bank soal berhak cipta atau bocoran ujian).
- **Kualitas di Atas Kuantitas:** Setiap soal melalui pemeriksaan silang antar-model (*Cross-Model Blind Jury*) dan tetap berstatus `draft`/`reviewed_ai` hingga disetujui manusia (`approved`).
- **Tahan Batas Kuota (`429` Resilient):** Tidak bergantung pada server/model lokal; eksekusi harian berjalan via GitHub Actions dan berhenti aman jika kuota harian tercapai.
- **Tanpa Ketergantungan Web Search API:** Karena Google Search Grounding pada Gemini 3.x memiliki kuota gratis `0` di API, landasan regulasi dan konteks Indonesia disuntikkan langsung dari tabel referensi di Supabase.

---

## 2. Landasan Regulasi & Taksonomi Soal (SKD 2026)

### Acuan Hukum & Pedoman
1. **KepmenPANRB No. 674 Tahun 2026** — *Mekanisme Seleksi Pengadaan PNS dan Nilai Ambang Batas SKD TA 2026* (acuan utama kisi-kisi dan subtipe SKD).
2. **UU No. 20 Tahun 2023 tentang ASN (Pasal 3 & 4)** & **SE MenPANRB No. 20 Tahun 2021** — *Core Values ASN "BerAKHLAK"* dan perwujudan perilakunya (acuan rubrik TKP & TWK).
3. **PP No. 94 Tahun 2021 tentang Disiplin PNS** — Batasan pelanggaran kode etik/disiplin (acuan opsi skor rendah pada TKP).
4. **SE Kepala BKN No. 8 Tahun 2023** — Pedoman teknis penyusunan soal (referensi lanjutan untuk SKB).

### Struktur Ujian & Master Subtipe (18 Subtipe Teks MVP + 3 Figural Fase Lanjutan)

| Tes | Kode | Jumlah Soal | Skor | Ambang Batas (Umum) | Daftar `subtype_code` Resmi 2026 |
|---|---|---|---|---|---|
| **TWK** | `TWK` | 30 | Benar = 5, Salah = 0 (`binary_5_0`) | 65 | `TWK_NASIONALISME`, `TWK_INTEGRITAS`, `TWK_BELA_NEGARA`, `TWK_KONSENSUS` *(Empat Konsensus Kebangsaan)*, `TWK_BAHASA` *(Bahasa Indonesia)* |
| **TIU** | `TIU` | 35 | Benar = 5, Salah = 0 (`binary_5_0`) | 80 | **Verbal:** `TIU_SILOGISME`, `TIU_INDUKTIF` *(baru 2026, menggantikan Analogi)*, `TIU_ANALITIS`<br>**Numerik:** `TIU_BERHITUNG`, `TIU_DERET`, `TIU_KUANTITATIF` *(perbandingan 2–3 data)*, `TIU_CERITA`<br>**Figural (Post-MVP):** `TIU_SERIAL`, `TIU_ANALOGI_FIGURAL`, `TIU_MATRIKS` *(baru 2026, menggantikan Ketidaksamaan)* |
| **TKP** | `TKP` | 45 | Bobot 1–5 per opsi (`weighted_1_5`) | 166 | `TKP_PELAYANAN`, `TKP_JEJARING`, `TKP_SOSBUD`, `TKP_ADAPTASI_TIK` *(diperluas 2026)*, `TKP_PROFESIONAL`, `TKP_ANTIRADIKAL` |

---

## 3. Strategi Kualitas, Anti-Subjektivitas & Konteks Indonesia

### A. Routing Model & Kuota Gratis Harian
| Peran dalam Pipeline | Model Gemini | Kuota RPD | Tugas Spesifik |
|---|---|---|---|
| **Generator Soal Objektif** | `gemini-3.5-flash-lite` | 500 RPD | Menghasilkan soal **TIU (Verbal & Numerik)** dan **`TWK_BAHASA`**. |
| **Generator Soal Kontekstual & TKP** | `gemini-3.8-flash` | 20 RPD | Menghasilkan soal **TKP (`weighted_1_5`)** dan **TWK Studi Kasus** dengan injeksi rubrik BKN. |
| **Blind Solver (Verifikator Objektif)** | `gemini-3.6-flash` | 20 RPD | Mengerjakan soal TIU/TWK Bahasa **tanpa melihat kunci jawaban**. Jika jawaban berbeda dengan generator, soal ditolak otomatis. |
| **Blind Ranker / Jury (Verifikator TKP)** | `gemini-4-hydrogen` | 20 RPD | Membaca 5 opsi TKP secara acak **tanpa melihat bobot**, lalu mengurutkan dari terbaik ke terburuk. Jika urutan #1 & #2 tidak cocok dengan kunci `5` & `4`, soal ditandai `needs_escalation` atau dibuang. |
| **Semantic Deduplicator** | `gemini-embedding-001` | Free Tier | Menghasilkan vektor `768` dimensi (`SEMANTIC_SIMILARITY`) untuk deteksi kemiripan soal di `pgvector`. |

### B. Injeksi Konteks Birokrasi Indonesia & Tangga Skor TKP (5 → 1)
Untuk mencegah soal TKP terasa terlalu "Barat" atau ambigu:
1. **Aturan Kewenangan (*Tupoksi*):** Dalam logika BKN, melangkahi wewenang atau melanggar SOP demi menyenangkan pemohon justru menurunkan skor (bukan skor 5).
2. **Tangga Skor Wajib (`weighted_1_5`):**
   - **Skor 5:** Proaktif, solutif menyentuh akar masalah, empatik, tetap dalam koridor SOP/kewenangan.
   - **Skor 4:** Responsif dan kooperatif, sopan, sesuai aturan, namun berhenti pada bantuan standar atau eskalasi normatif.
   - **Skor 3:** Pasif-normatif (sekadar menggugurkan kewajiban/kaku pada aturan tanpa empati).
   - **Skor 2:** Menghindar, defensif, menyalahkan sistem/rekan, atau terburu-buru melempar masalah.
   - **Skor 1:** Melanggar disiplin ASN (PP 94/2021), diskriminatif, membocorkan data, atau menolak pelayanan.
3. **Seed Latar Kerja Nyata:** Tabel `context_seeds` di Supabase menyimpan skenario khas ASN (pelayanan loket PTSP/Dukcapil/Puskesmas, migrasi *e-office*/TTE pada pegawai senior, konflik kepentingan pengadaan barang, koordinasi lintas bidang, hoaks di grup kerja).

### C. Pertahanan Anti-Duplikat 3 Lapis
1. **Prompt Negative Context:** Mengambil 10–15 `stem` terakhir dari subtipe yang sama sebagai larangan pola/skenario berulang.
2. **Exact & Lexical Guard (PostgreSQL):** Kolom `stem_hash` (`SHA-256` normalized text dengan `UNIQUE INDEX`) + ekstensi `pg_trgm`.
3. **Semantic Guard (`pgvector`):** Fungsi RPC `find_similar_questions` menolak soal baru dengan *cosine similarity* `>= 0.85` (TWK/TKP) atau `>= 0.90` (TIU).

---

## 4. Arsitektur Database (Supabase PostgreSQL + RLS)

### Tabel Utama
1. **`regulations`:** Master dasar hukum (`KEPMENPANRB_674_2026`, `UU_20_2023_ASN`, `PP_94_2021`).
2. **`question_subtypes`:** 18 subtipe teks (MVP) + 3 subtipe figural (Post-MVP), lengkap dengan `scoring_mode` (`binary_5_0` vs `weighted_1_5`) dan `indicator_prompt`.
3. **`context_seeds`:** Potongan pasal regulasi, indikator *BerAKHLAK*, dan skenario kerja ASN Indonesia untuk injeksi prompt.
4. **`questions`:**
   - Konten: `stem`, `options` (`JSONB`), `answer_key` (`{"correct": "B"}` atau `{"A":3,"B":5,"C":1,"D":4,"E":2}`), `explanation`, `difficulty`.
   - Lineage & Audit: `status` (`draft`, `needs_escalation`, `reviewed_ai`, `approved`, `rejected`), `quality_score`, `source_reference`, `generator_model`, `reviewer_model`, `review_notes`.
   - Anti-Duplikat: `stem_hash`, `embedding vector(768)`.
   - Siap Fase 2: `stem_svg TEXT`, `option_svgs JSONB` (nullable).
5. **`question_revisions`:** Log riwayat perubahan status dan penyuntingan oleh AI maupun reviewer manusia.

### Keamanan Publik (Row Level Security)
- `RLS` aktif pada semua tabel.
- Role publik (`anon` key yang dipakai di GitHub Pages) **hanya diizinkan `SELECT`** pada `questions` dengan syarat `status = 'approved'`, serta `SELECT` pada `question_subtypes` dan `regulations`.
- Operasi `INSERT`/`UPDATE` hanya berjalan menggunakan `SUPABASE_SERVICE_KEY` di lingkungan lokal atau GitHub Secrets.

---

## 5. Struktur Repositori & Roadmap Implementasi

```text
cpns-skd-bank/
├── PLAN.md                               # Dokumen blueprint ini
├── .env.example                          # Template SUPABASE_URL, SUPABASE_SERVICE_KEY, GEMINI_API_KEY
├── requirements.txt                      # google-genai, pydantic, supabase, streamlit, python-dotenv
├── .github/
│   └── workflows/
│       └── daily_generate.yml            # Cron harian GitHub Actions (quota-safe)
├── supabase/
│   ├── 001_init_schema.sql               # Ekstensi, tabel, indeks pgvector, RPC, dan kebijakan RLS
│   └── 002_seed_taxonomy_and_seeds.sql   # Regulasi, 18 subtipe 2026, rubrik TKP, dan context_seeds
├── pipeline/
│   ├── models.py                         # Skema Pydantic (BinaryQuestion, WeightedTKPQuestion, AuditResult)
│   ├── prompts.py                        # Template prompt Generator + Blind Solver + Blind Ranker
│   ├── generate_batch.py                 # Orkestrator harian + routing kuota + deduplikasi
│   └── export_bank.py                    # Ekspor soal approved ke CSV & Markdown
├── admin/
│   └── review_app.py                     # Streamlit lokal untuk kurasi, edit bobot TKP, dan approval
└── docs/                                 # Root publikasi GitHub Pages
    ├── index.html                        # Dashboard distribusi bank soal + Mini-CAT Quiz interaktif
    └── app.js                            # Koneksi Supabase JS CDN (anon key) + Chart.js