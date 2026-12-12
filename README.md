# CPNS SKD 2026 — AI Question Bank & Mini-CAT Portal

An automated, zero-cost ($0) question generation, cross-model blind verification, human-in-the-loop curation, and interactive practice platform aligned with **KepmenPANRB Nomor 674 Tahun 2026** (Indonesian Civil Service Selection — SKD CPNS 2026).

## Architecture Overview

```text
┌──────────────────────┐     ┌──────────────────────────────────────────────┐
│  GitHub Actions Cron │────▶│  Python Orchestrator (pipeline/)             │
│  (Daily Scheduled)   │     │  1. Least-populated subtype balancer         │
└──────────────────────┘     │  2. Context & BerAKHLAK seed injection       │
                             │  3. Structured generation (Gemini Flash)     │
                             │  4. pgvector cosine deduplication (768-dim)  │
                             │  5. Cross-Model Blind Jury (creator-excluded)│
                             │  6. Deterministic JSON → SVG figural engine  │
                             └──────────────────────┬───────────────────────┘
                                                    │ service_role
                                                    ▼
┌──────────────────────┐     ┌──────────────────────────────────────────────┐
│  Streamlit Admin App │◀───▶│  Supabase PostgreSQL + pgvector + RLS        │
│  (admin/review_app)  │     │  • 21 official 2026 subtypes (TWK/TIU/TKP)   │
└──────────────────────┘     │  • Audit trail (question_revisions)          │
                             └──────────────────────┬───────────────────────┘
                                                    │ anon / publishable key (RLS)
                                                    ▼
                             ┌──────────────────────────────────────────────┐
                             │  GitHub Pages Static Portal (docs/)          │
                             │  • Subtype coverage dashboard (Chart.js)     │
                             │  • Timed Mini-CAT simulator (5/0 & 1-5)      │
                             │  • Open question bank explorer + SVG viewer  │
                             └──────────────────────────────────────────────┘
```

## Key Engineering Highlights

* **Aligned with 2026 SKD Regulation (`KepmenPANRB 674/2026`):** Covers all 21 official subtypes across TWK (5), TIU (10), and TKP (6), including the 2026 updates—*Penalaran Induktif* (replacing *Analogi Kata*), 3-variable *Perbandingan Kuantitatif*, 3×3 *Penalaran Matriks* (replacing *Ketidaksamaan Gambar*), and *Adaptasi terhadap Perkembangan TIK*.
* **Dual Scoring Engines:** Supports standard binary scoring (`5` or `0` for TWK & TIU) and strict 5-tier behavioral permutations (`1` to `5` per option for TKP) validated via Pydantic schemas.
* **Cross-Model Blind Jury & Quota Resilience:** Separates question creation from blind solving/ranking across distinct Gemini checkpoints with automatic `429`/`503` exponential backoff and creator-exclusion routing so the reviewer prioritizes a different model from the generator.
* **Three-Layer Anti-Duplication:** Combines negative prompt context (recent stems per subtype), normalized `SHA-256` unique hashes, and 768-dimensional semantic similarity search (`gemini-embedding-001` + `pgvector`).
* **Deterministic TIU Figural SVG Renderer (`pipeline/figural_svg.py`):** Generates crisp geometric SVGs with unique pattern IDs from structured transformation rules (shapes, rotations, dot counts, diagonal hatch shading) rather than raw LLM SVG coordinates, preventing spatial hallucinations.
* **Row-Level Security (RLS) by Design:** Public GitHub Pages queries use the Supabase publishable/anon key restricted strictly to `status = 'approved'`.

## Repository Structure

```text
├── .github/workflows/daily_generate.yaml  # Scheduled & manual GitHub Actions pipeline
├── supabase/
│   ├── 001_init_schema.sql                # PostgreSQL tables, pgvector RPC & RLS policies
│   └── 002_seed_taxonomy_and_seeds.sql    # 2026 subtypes, BerAKHLAK rubrics & legal seeds
├── pipeline/
│   ├── models.py                          # Pydantic schemas & TKP permutation validators
│   ├── prompts.py                         # Grounded Indonesian bureaucracy & logic prompts
│   ├── figural_svg.py                     # Deterministic JSON-to-SVG geometric renderer
│   └── generate_batch.py                  # Main orchestrator with fallback & deduplication
├── admin/
│   └── review_app.py                      # Local Streamlit curation, bulk approval & CSV/MD export
└── docs/
    ├── index.html                         # GitHub Pages UI (Tailwind + Chart.js)
    └── app.js                             # Supabase client, Mini-CAT simulator & SVG renderer
```

## Local Setup

1. **Database:** Run `supabase/001_init_schema.sql` and `supabase/002_seed_taxonomy_and_seeds.sql` in your Supabase SQL Editor.
2. **Environment:**
   ```bash
   python -m venv .venv
   source .venv/Scripts/activate   # Windows Git Bash
   pip install -r requirements.txt
   cp .env.example .env            # Fill SUPABASE_URL, SUPABASE_SERVICE_KEY, GEMINI_API_KEY
   ```
3. **Generate a Batch:**
   ```bash
   python -m pipeline.generate_batch --batch-size 2
   ```
4. **Curate & Export Locally:**
   ```bash
   streamlit run admin/review_app.py
   ```
5. **Deploy Frontend:** Enable GitHub Pages from the `main` branch using the `/docs` folder, with your public Supabase URL and publishable key configured in `docs/app.js`.

## Roadmap

* [ ] **Stem Length / Style Switch (`short_ambiguous` vs `medium_narrative`):** Add a prompt-style toggle in `pipeline/prompts.py` and CLI args so the generator can produce both realistic medium-length BKN case studies and terse, tricky/ambiguous stems.
* [ ] **Full 110-Question Official Tryout Mode:** Add a 100-minute CAT simulation (30 TWK + 35 TIU + 45 TKP) with official KepmenPANRB 674/2026 passing-grade evaluation (`TWK ≥ 65`, `TIU ≥ 80`, `TKP ≥ 166`).


# Auth's Notes

1. For starter: `source .venv/Scripts/activate`
2. It's so crazy how AI could've just written a code in one go....

## Been there, done that
1. setting up the vs code, python, git, gemini ai, and supabase
2. copy-pasted and run the code from the ai 
3. generated the Qs! (that's it dude, in only for hours...)
4. `python -m pipeline.generate_batch --batch-size 2`

