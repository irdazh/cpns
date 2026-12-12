import csv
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


def build_exports(sb: Client, subtypes: dict[int, dict[str, Any]]) -> tuple[str, str]:
    approved = (
        sb.table("questions")
        .select("*")
        .eq("status", "approved")
        .order("subtype_id")
        .order("created_at")
        .execute()
        .data
    )

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow([
        "id", "test_type", "subtype_code", "subtype_name", "difficulty",
        "stem", "opt_A", "opt_B", "opt_C", "opt_D", "opt_E",
        "answer_key", "explanation", "source_reference",
    ])
    for q in approved:
        sub = subtypes.get(q["subtype_id"], {})
        opts = q["options"]
        writer.writerow([
            q["id"], sub.get("test_type"), sub.get("subtype_code"), sub.get("subtype_name"),
            q["difficulty"], q["stem"],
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


def main() -> None:
    sb = get_supabase()
    subtypes = fetch_subtypes(sb)

    st.title("Kurasi Bank Soal CPNS SKD 2026")

    with st.sidebar:
        st.header("Filter Antrean")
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


if __name__ == "__main__":
    main()