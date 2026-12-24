import csv
import html
import io
import os
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

st.set_page_config(page_title="CPNS SKD 2026 — Admin Kurasi", layout="wide")


@st.cache_resource
def get_supabase() -> Client:
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])


def inject_study_css() -> None:
    st.markdown(
        """
        <style>
        .study-card {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Arial, sans-serif;
            font-size: 13.5px;
            line-height: 1.45;
            color: #1f2937;
        }
        .study-meta {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 6px;
            margin-bottom: 6px;
        }
        .study-meta-left {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }
        .study-badge-dark {
            background: #0f172a;
            color: #ffffff;
            font-weight: 700;
            font-size: 11px;
            padding: 2px 8px;
            border-radius: 5px;
            letter-spacing: 0.02em;
        }
        .study-subtype {
            font-weight: 600;
            font-size: 13px;
            color: #111827;
        }
        .study-badge-soft {
            background: #f1f5f9;
            color: #475569;
            font-size: 11px;
            font-weight: 500;
            padding: 2px 8px;
            border-radius: 5px;
            border: 1px solid #e2e8f0;
        }
        .study-badge-reviewed {
            background: #ecfdf5;
            color: #047857;
            border: 1px solid #a7f3d0;
            font-size: 11px;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 5px;
        }
        .study-stem {
            margin: 4px 0 8px 0;
            font-size: 13.5px;
            line-height: 1.45;
            color: #111827;
        }
        .study-options {
            margin: 0 0 8px 14px;
            padding: 0;
        }
        .study-opt {
            margin: 2px 0;
            font-size: 13px;
            line-height: 1.4;
            color: #1f2937;
        }
        .study-opt b {
            color: #0f172a;
        }
        .study-details {
            border-top: 1px solid #e5e7eb;
            padding-top: 6px;
            margin-top: 6px;
        }
        .study-details summary {
            cursor: pointer;
            font-size: 12.5px;
            font-weight: 600;
            color: #047857;
            list-style: none;
            user-select: none;
        }
        .study-details summary::-webkit-details-marker {
            display: none;
        }
        .study-details summary::before {
            content: "▸ ";
            display: inline-block;
            margin-right: 2px;
        }
        .study-details[open] summary::before {
            content: "▾ ";
        }
        .study-ans-box {
            margin-top: 6px;
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 8px 11px;
            font-size: 12.5px;
            line-height: 1.45;
            color: #1e293b;
        }
        .study-ans-key {
            font-weight: 700;
            color: #0f172a;
            margin-bottom: 4px;
        }
        .study-ans-ref {
            margin-top: 5px;
            font-size: 11.5px;
            font-style: italic;
            color: #64748b;
        }
        .study-ans-note {
            margin-top: 5px;
            padding: 5px 8px;
            background: #eff6ff;
            border-left: 3px solid #3b82f6;
            border-radius: 3px;
            font-size: 11.5px;
            color: #1e3a8a;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            padding: 10px 14px !important;
            margin-bottom: 8px !important;
            border-radius: 8px !important;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] div[data-testid="stMarkdownContainer"] p {
            margin-bottom: 0 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def fetch_subtypes(sb: Client) -> dict[int, dict[str, Any]]:
    rows = sb.table("question_subtypes").select("*").order("id").execute().data
    return {r["id"]: r for r in rows}


def fetch_questions(
    sb: Client,
    status_filter: str,
    test_type: str,
    subtype_id: int | None,
    score_filter: str,
) -> list[dict[str, Any]]:
    query = sb.table("questions").select("*").order("created_at", desc=True)
    if status_filter != "ALL":
        query = query.eq("status", status_filter)
    if subtype_id is not None:
        query = query.eq("subtype_id", subtype_id)

    if score_filter == "Tepat 1.0 (TWK/TIU sempurna)":
        query = query.eq("quality_score", 1.0)
    elif score_filter == "Skor Maksimal (TWK/TIU = 1.0 & TKP = 0.99)":
        query = query.gte("quality_score", 0.99)
    elif score_filter == ">= 0.95":
        query = query.gte("quality_score", 0.95)
    elif score_filter == ">= 0.85":
        query = query.gte("quality_score", 0.85)

    rows = query.limit(200).execute().data

    if test_type != "ALL" and subtype_id is None:
        subtypes = fetch_subtypes(sb)
        rows = [r for r in rows if subtypes.get(r["subtype_id"], {}).get("test_type") == test_type]
    return rows


def fetch_approved_questions(sb: Client) -> list[dict[str, Any]]:
    return (
        sb.table("questions")
        .select("*")
        .eq("status", "approved")
        .order("subtype_id")
        .order("created_at")
        .execute()
        .data
    )


def toggle_is_reviewed(sb: Client, question_id: str, new_value: bool) -> None:
    sb.table("questions").update({"is_reviewed": new_value}).eq("id", question_id).execute()


def build_exports(sb: Client, subtypes: dict[int, dict[str, Any]]) -> tuple[str, str]:
    approved = fetch_approved_questions(sb)

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow([
        "id", "test_type", "subtype_code", "subtype_name", "difficulty", "is_reviewed",
        "stem", "opt_A", "opt_B", "opt_C", "opt_D", "opt_E",
        "answer_key", "explanation", "source_reference",
    ])
    for q in approved:
        sub = subtypes.get(q["subtype_id"], {})
        opts = q["options"]
        writer.writerow([
            q["id"], sub.get("test_type"), sub.get("subtype_code"), sub.get("subtype_name"),
            q["difficulty"], bool(q.get("is_reviewed", False)), q["stem"],
            opts.get("A"), opts.get("B"), opts.get("C"), opts.get("D"), opts.get("E"),
            str(q["answer_key"]), q["explanation"], q.get("source_reference", ""),
        ])

    md_lines = ["# Bank Soal Terkurasi — SKD CPNS 2026\n"]
    for idx, q in enumerate(approved, start=1):
        sub = subtypes.get(q["subtype_id"], {})
        opts = q["options"]
        md_lines.append(f"## {idx}. [{sub.get('subtype_code')}] ({q['difficulty'].capitalize()})")
        md_lines.append(f"{q['stem']}\n")
        for k in ["A", "B", "C", "D", "E"]:
            md_lines.append(f"- **{k}.** {opts.get(k, '')}")
        md_lines.append(f"\n**Kunci / Bobot:** `{q['answer_key']}`")
        md_lines.append(f"**Pembahasan:** {q['explanation']}")
        if q.get("source_reference"):
            md_lines.append(f"*Referensi: {q['source_reference']}*")
        md_lines.append("\n---\n")

    return csv_buf.getvalue(), "\n".join(md_lines)


def save_and_transition(
    sb: Client,
    question: dict[str, Any],
    updated_fields: dict[str, Any],
    new_status: str,
    note: str,
) -> None:
    prev_status = question["status"]
    payload = {**updated_fields, "status": new_status}
    sb.table("questions").update(payload).eq("id", question["id"]).execute()
    sb.table("question_revisions").insert({
        "question_id": question["id"],
        "changed_by": "human_admin",
        "previous_status": prev_status,
        "new_status": new_status,
        "diff_notes": note,
    }).execute()


def bulk_approve_questions(sb: Client, questions: list[dict[str, Any]], score_label: str) -> int:
    targets = [q for q in questions if q["status"] != "approved"]
    if not targets:
        return 0

    target_ids = [q["id"] for q in targets]
    sb.table("questions").update({"status": "approved"}).in_("id", target_ids).execute()

    revision_rows = [
        {
            "question_id": q["id"],
            "changed_by": "human_admin",
            "previous_status": q["status"],
            "new_status": "approved",
            "diff_notes": f"Bulk approved via Streamlit (filter: {score_label}, score={q.get('quality_score')})",
        }
        for q in targets
    ]
    sb.table("question_revisions").insert(revision_rows).execute()
    return len(targets)


def render_curation_tab(
    sb: Client,
    subtypes: dict[int, dict[str, Any]],
    status_filter: str,
    test_type: str,
    chosen_sub_id: int | None,
    score_filter: str,
) -> None:
    questions = fetch_questions(sb, status_filter, test_type, chosen_sub_id, score_filter)
    if not questions:
        st.info("Tidak ada soal pada filter ini. Ubah filter status atau skor di sidebar.")
        return

    unapproved_count = sum(1 for q in questions if q["status"] != "approved")
    c_info, c_bulk = st.columns([3, 2])
    c_info.caption(
        f"Menampilkan **{len(questions)}** soal (status: `{status_filter}`, skor: `{score_filter}`)."
    )
    if unapproved_count > 0:
        if c_bulk.button(
            f"⚡ Bulk Approve Semua ({unapproved_count} soal)",
            type="primary",
            use_container_width=True,
        ):
            approved_now = bulk_approve_questions(sb, questions, score_filter)
            st.success(f"{approved_now} soal berhasil langsung di-approve!")
            st.rerun()

    idx = st.number_input(
        "Nomor Urut Soal",
        min_value=1,
        max_value=len(questions),
        value=1,
        step=1,
    ) - 1
    q = questions[idx]
    sub = subtypes[q["subtype_id"]]
    is_weighted = sub["scoring_mode"] == "weighted_1_5"

    col1, col2, col3, col4 = st.columns(4)
    col1.markdown(f"**Subtipe:** `{sub['subtype_code']}`")
    col2.markdown(f"**Status:** `{q['status']}`")
    col3.markdown(f"**Skor AI:** `{q.get('quality_score')}`")
    col4.markdown(f"**Model:** `{q['generator_model']}` → `{q.get('reviewer_model')}`")

    if q.get("review_notes"):
        if q["status"] == "needs_escalation":
            st.warning(f"**Catatan Juri AI:** {q['review_notes']}")
        else:
            st.info(f"**Catatan Juri AI:** {q['review_notes']}")

    with st.form(key=f"edit_form_{q['id']}"):
        stem_val = st.text_area("Pokok Soal (Stem)", value=q["stem"], height=130)
        if q.get("stem_svg"):
            stem_svg_sized = q["stem_svg"].replace(
                'class="max-w-full h-auto"',
                'style="max-width:340px;height:auto;"',
            )
            st.markdown(stem_svg_sized, unsafe_allow_html=True)

        st.subheader("Pilihan Jawaban")
        opts_val: dict[str, str] = {}
        weights_val: dict[str, int] = {}
        current_key = q["answer_key"]
        option_svgs = q.get("option_svgs") or {}

        if option_svgs:
            svg_cols = st.columns(5)
            for idx_opt, opt_letter in enumerate(["A", "B", "C", "D", "E"]):
                with svg_cols[idx_opt]:
                    st.markdown(f"**Opsi {opt_letter}**")
                    svg_code = option_svgs.get(opt_letter, "").replace(
                        'class="max-w-full h-auto"',
                        'width="96" height="96"',
                    )
                    st.markdown(svg_code, unsafe_allow_html=True)
                opts_val[opt_letter] = q["options"].get(opt_letter, f"Gambar {opt_letter}")
        else:
            for opt_letter in ["A", "B", "C", "D", "E"]:
                if is_weighted:
                    c_opt, c_w = st.columns([5, 1])
                    opts_val[opt_letter] = c_opt.text_input(
                        f"Opsi {opt_letter}",
                        value=q["options"].get(opt_letter, ""),
                    )
                    weights_val[opt_letter] = int(
                        c_w.number_input(
                            f"Bobot {opt_letter}",
                            min_value=1,
                            max_value=5,
                            value=int(current_key.get(opt_letter, 1)),
                            step=1,
                        )
                    )
                else:
                    opts_val[opt_letter] = st.text_input(
                        f"Opsi {opt_letter}",
                        value=q["options"].get(opt_letter, ""),
                    )

        if not is_weighted:
            choices = ["A", "B", "C", "D", "E"]
            default_idx = choices.index(current_key.get("correct", "A"))
            correct_letter = st.selectbox("Kunci Jawaban Benar (5 Poin)", choices, index=default_idx)

        c_diff, c_ref = st.columns([1, 3])
        diffs = ["mudah", "sedang", "sulit"]
        diff_val = c_diff.selectbox(
            "Tingkat Kesulitan",
            diffs,
            index=diffs.index(q.get("difficulty", "sedang")),
        )
        ref_val = c_ref.text_input("Referensi Regulasi / Indikator", value=q.get("source_reference") or "")
        exp_val = st.text_area("Pembahasan", value=q["explanation"], height=130)
        admin_note = st.text_input("Catatan Revisi Admin (opsional)", placeholder="Misal: Perjelas opsi skor 4 vs 5")

        btn_approve, btn_save, btn_reject = st.columns(3)
        submitted_approve = btn_approve.form_submit_button("✅ Approve (Publikasikan)", use_container_width=True)
        submitted_save = btn_save.form_submit_button("💾 Simpan Edit Saja", use_container_width=True)
        submitted_reject = btn_reject.form_submit_button("🗑️ Reject (Tolak Soal)", use_container_width=True)

        if submitted_approve or submitted_save or submitted_reject:
            if is_weighted and sorted(weights_val.values()) != [1, 2, 3, 4, 5]:
                st.error(f"Bobot TKP harus unik 1 sampai 5 (tidak boleh kembar). Saat ini: {weights_val}")
            else:
                new_answer_key = weights_val if is_weighted else {"correct": correct_letter}
                updated = {
                    "stem": stem_val.strip(),
                    "options": {k: v.strip() for k, v in opts_val.items()},
                    "answer_key": new_answer_key,
                    "explanation": exp_val.strip(),
                    "difficulty": diff_val,
                    "source_reference": ref_val.strip(),
                }
                target_status = (
                    "approved" if submitted_approve
                    else "rejected" if submitted_reject
                    else q["status"]
                )
                save_and_transition(
                    sb,
                    q,
                    updated,
                    new_status=target_status,
                    note=admin_note or f"Status diubah ke {target_status} via Streamlit",
                )
                st.success(f"Tersimpan dengan status `{target_status}`.")
                st.rerun()


def render_approved_study_tab(sb: Client, subtypes: dict[int, dict[str, Any]]) -> None:
    inject_study_css()

    all_approved = fetch_approved_questions(sb)
    if not all_approved:
        st.info("Belum ada soal berstatus `approved`.")
        return

    # Progress bar belajar
    total_count = len(all_approved)
    reviewed_count = sum(1 for q in all_approved if bool(q.get("is_reviewed", False)))
    st.markdown(
        f"**Progres Belajar & Review:** `{reviewed_count} / {total_count}` soal selesai "
        f"(`{reviewed_count / total_count * 100:.1f}%`)"
    )
    st.progress(reviewed_count / total_count)

    # Filter bar khusus tab Approved
    f1, f2, f3, f4, f5 = st.columns([1.2, 1.8, 1.1, 1.3, 1.6])
    study_test_type = f1.selectbox("Kategori", ["ALL", "TWK", "TIU", "TKP"], key="study_cat")

    study_filtered_subs = [
        s for s in subtypes.values()
        if study_test_type == "ALL" or s["test_type"] == study_test_type
    ]
    study_sub_options = {"Semua Subtipe": None} | {
        f"{s['subtype_code']} — {s['subtype_name']}": s["id"] for s in study_filtered_subs
    }
    study_sub_label = f2.selectbox("Subtipe", list(study_sub_options.keys()), key="study_sub")
    study_sub_id = study_sub_options[study_sub_label]

    study_diff = f3.selectbox("Kesulitan", ["ALL", "mudah", "sedang", "sulit"], key="study_diff")
    study_rev = f4.selectbox(
        "Status Review",
        ["Semua", "Belum Direview (FALSE)", "Sudah Direview (TRUE)"],
        key="study_rev",
    )
    study_search = (
        f5.text_input("Cari kata kunci", placeholder="Misal: Pancasila, silogisme...", key="study_search")
        .strip()
        .lower()
    )

    # Terapkan filter
    filtered: list[dict[str, Any]] = []
    for q in all_approved:
        sub = subtypes.get(q["subtype_id"], {})
        is_rev = bool(q.get("is_reviewed", False))
        if study_test_type != "ALL" and sub.get("test_type") != study_test_type:
            continue
        if study_sub_id is not None and q["subtype_id"] != study_sub_id:
            continue
        if study_diff != "ALL" and q.get("difficulty") != study_diff:
            continue
        if study_rev == "Belum Direview (FALSE)" and is_rev:
            continue
        if study_rev == "Sudah Direview (TRUE)" and not is_rev:
            continue
        if study_search:
            haystack = f"{q.get('stem', '')} {q.get('explanation', '')} {q.get('source_reference', '')}".lower()
            if study_search not in haystack:
                continue
        filtered.append(q)

    if not filtered:
        st.warning("Tidak ada soal approved yang cocok dengan filter.")
        return

    # Pagination sederhana
    page_size = 20
    total_pages = (len(filtered) - 1) // page_size + 1
    p_info, p_ctrl = st.columns([3, 1])
    p_info.caption(f"Menampilkan **{len(filtered)}** soal approved (halaman per {page_size} soal).")
    page = int(
        p_ctrl.number_input("Halaman", min_value=1, max_value=total_pages, value=1, step=1, key="study_page")
    )
    start_idx = (page - 1) * page_size
    page_items = filtered[start_idx : start_idx + page_size]

    st.divider()

    for num, q in enumerate(page_items, start=start_idx + 1):
        sub = subtypes.get(q["subtype_id"], {})
        is_weighted = sub.get("scoring_mode") == "weighted_1_5"
        is_rev = bool(q.get("is_reviewed", False))
        difficulty = (q.get("difficulty") or "sedang").capitalize()
        score = q.get("quality_score")
        test_code = html.escape(str(sub.get("test_type", "-")))
        subtype_name = html.escape(str(sub.get("subtype_name", "")))
        stem_html = html.escape(str(q.get("stem", ""))).replace("\n", "<br>")

        opts = q.get("options") or {}
        option_svgs = q.get("option_svgs") or {}
        answer_key = q.get("answer_key") or {}

        with st.container(border=True):
            # Compact header row + clickable is_reviewed button
            h_left, h_right = st.columns([5.2, 1.3], vertical_alignment="center")

            rev_badge = (
                '<span class="study-badge-reviewed">✓ Reviewed</span>'
                if is_rev
                else '<span class="study-badge-soft">Belum direview</span>'
            )
            h_left.markdown(
                f"""
                <div class="study-card">
                  <div class="study-meta">
                    <div class="study-meta-left">
                      <span class="study-badge-dark">{test_code}</span>
                      <span class="study-subtype">{subtype_name}</span>
                      <span class="study-badge-soft">{html.escape(difficulty)}</span>
                      <span class="study-badge-soft">AI: {score}</span>
                      {rev_badge}
                    </div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            btn_label = "✅ Reviewed" if is_rev else "⬜ Mark Done"
            if h_right.button(
                btn_label,
                key=f"toggle_rev_{q['id']}",
                type="secondary" if is_rev else "primary",
                use_container_width=True,
            ):
                toggle_is_reviewed(sb, q["id"], not is_rev)
                st.rerun()

            # Stem
            st.markdown(
                f'<div class="study-card"><div class="study-stem"><b>{num}.</b> {stem_html}</div></div>',
                unsafe_allow_html=True,
            )
            if q.get("stem_svg"):
                stem_svg_sized = q["stem_svg"].replace(
                    'class="max-w-full h-auto"',
                    'style="max-width:320px;height:auto;margin:4px 0 8px 0;"',
                )
                st.markdown(stem_svg_sized, unsafe_allow_html=True)

            # Options (compact, no bullets)
            if option_svgs:
                svg_cols = st.columns(5)
                for idx_opt, opt_letter in enumerate(["A", "B", "C", "D", "E"]):
                    with svg_cols[idx_opt]:
                        st.markdown(
                            f"<span style='font-size:12.5px;font-weight:700;'>{opt_letter}.</span>",
                            unsafe_allow_html=True,
                        )
                        svg_code = option_svgs.get(opt_letter, "").replace(
                            'class="max-w-full h-auto"',
                            'width="88" height="88"',
                        )
                        st.markdown(svg_code, unsafe_allow_html=True)
            else:
                opt_lines = "".join(
                    f'<div class="study-opt"><b>{k}.</b> {html.escape(str(opts.get(k, "")))}</div>'
                    for k in ["A", "B", "C", "D", "E"]
                )
                st.markdown(
                    f'<div class="study-card"><div class="study-options">{opt_lines}</div></div>',
                    unsafe_allow_html=True,
                )

            # Clickable pembahasan (GitHub Pages <details> style)
            if is_weighted:
                ordered = sorted(answer_key.items(), key=lambda x: int(x[1]), reverse=True)
                key_line = " > ".join(f"{k}({v})" for k, v in ordered)
            else:
                correct = answer_key.get("correct", "-")
                key_line = f"Kunci: {html.escape(str(correct))}"

            exp_html = html.escape(str(q.get("explanation", "-"))).replace("\n", "<br>")
            ref_html = (
                f'<div class="study-ans-ref">Referensi: {html.escape(str(q["source_reference"]))}</div>'
                if q.get("source_reference")
                else ""
            )
            note_html = (
                f'<div class="study-ans-note"><b>Catatan Juri AI '
                f'({html.escape(str(q.get("reviewer_model") or "AI"))}):</b> '
                f'{html.escape(str(q["review_notes"]))}</div>'
                if q.get("review_notes")
                else ""
            )

            st.markdown(
                f"""
                <div class="study-card">
                  <details class="study-details">
                    <summary>Lihat Kunci & Pembahasan</summary>
                    <div class="study-ans-box">
                      <div class="study-ans-key">{key_line}</div>
                      <div>{exp_html}</div>
                      {ref_html}
                      {note_html}
                    </div>
                  </details>
                </div>
                """,
                unsafe_allow_html=True,
            )


def main() -> None:
    sb = get_supabase()
    subtypes = fetch_subtypes(sb)

    st.title("Kurasi Bank Soal CPNS SKD 2026")

    with st.sidebar:
        st.header("Filter Antrean Kurasi")
        status_filter = st.selectbox(
            "Status Soal",
            ["reviewed_ai", "needs_escalation", "approved", "draft", "rejected", "ALL"],
            index=0,
        )
        score_filter = st.selectbox(
            "Filter Skor AI",
            [
                "Semua Skor",
                "Skor Maksimal (TWK/TIU = 1.0 & TKP = 0.99)",
                "Tepat 1.0 (TWK/TIU sempurna)",
                ">= 0.95",
                ">= 0.85",
            ],
            index=0,
        )
        test_type = st.selectbox("Kategori Tes", ["ALL", "TWK", "TIU", "TKP"])

        filtered_subs = [
            s for s in subtypes.values()
            if test_type == "ALL" or s["test_type"] == test_type
        ]
        sub_options = {"Semua Subtipe": None} | {
            f"{s['subtype_code']} — {s['subtype_name']}": s["id"] for s in filtered_subs
        }
        chosen_sub_label = st.selectbox("Subtipe", list(sub_options.keys()))
        chosen_sub_id = sub_options[chosen_sub_label]

        st.divider()
        st.header("Ringkasan Bank Soal")
        stats = sb.table("subtype_coverage_stats").select("*").execute().data
        total_approved = sum(r["approved_count"] for r in stats)
        total_visible = sum(r["total_visible"] for r in stats)
        st.metric("Soal Approved (Publik)", total_approved)
        st.metric("Total Soal Aktif", total_visible)

        st.divider()
        st.header("Ekspor Soal Approved")
        if total_approved > 0:
            csv_data, md_data = build_exports(sb, subtypes)
            st.download_button(
                "Unduh CSV",
                data=csv_data,
                file_name="cpns_skd_2026_approved.csv",
                mime="text/csv",
                use_container_width=True,
            )
            st.download_button(
                "Unduh Markdown",
                data=md_data,
                file_name="cpns_skd_2026_approved.md",
                mime="text/markdown",
                use_container_width=True,
            )
        else:
            st.caption("Belum ada soal berstatus `approved` untuk diekspor.")

    tab_kurasi, tab_approved = st.tabs([
        "🛠️ Kurasi Antrean",
        "📖 Belajar & Review (Approved)",
    ])

    with tab_kurasi:
        render_curation_tab(sb, subtypes, status_filter, test_type, chosen_sub_id, score_filter)

    with tab_approved:
        render_approved_study_tab(sb, subtypes)


if __name__ == "__main__":
    main()