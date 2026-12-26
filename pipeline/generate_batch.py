import argparse
import os
import random
import time
import hashlib
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError
from supabase import Client, create_client


from pipeline.figural_svg import FiguralQuestionBatch, render_figural_svgs
from pipeline.models import (
    BinaryQuestionBatch,
    BlindRankOutput,
    BlindSolveOutput,
    WeightedTKPBatch,
)
from pipeline.prompts import (
    build_binary_generation_prompt,
    build_blind_rank_prompt,
    build_blind_solve_prompt,
    build_figural_generation_prompt,
    build_tkp_generation_prompt,
)

load_dotenv()

# Rantai model utama + fallback otomatis jika 503 (high demand) atau 429 (quota)
LITE_GEN_CHAIN = ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"]
HIGH_GEN_CHAIN = ["gemini-3.8-flash", "gemini-4-hydrogen", "gemini-3.6-flash", "gemini-helium", "gemini-3.5-flash-lite"]
SOLVER_CHAIN = ["gemini-4-hydrogen", "gemini-3.6-flash", "gemini-helium", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
RANKER_CHAIN = ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-helium", "gemini-3.6-flash"]
MODEL_EMBEDDING = "gemini-embedding-001"

TRANSIENT_CODES = {429, 500, 502, 503, 504}


class AllModelsUnavailableError(Exception):
    """Dilempar ketika seluruh model dalam rantai fallback sedang 503/429."""


def init_clients() -> tuple[Client, genai.Client]:
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    ai = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options={"timeout": 60_000},  # 60 detik maks per request, lalu retry/fallback
    )
    return sb, ai

def _is_retryable_exception(err: Exception) -> tuple[bool, bool, str]:
    """Returns (is_retryable, is_quota_429, label)."""
    if isinstance(err, errors.APIError):
        code = getattr(err, "code", None)
        if code in TRANSIENT_CODES:
            return True, (code == 429), f"Error {code}"
        return False, False, ""

    err_name = type(err).__name__
    if isinstance(err, (TimeoutError, ConnectionError)) or any(
        k in err_name for k in ("Timeout", "ConnectError", "NetworkError", "RemoteProtocolError")
    ):
        return True, False, err_name

    return False, False, ""

def generate_with_fallback(
    ai: genai.Client,
    model_chain: list[str],
    contents: str,
    config: dict[str, Any],
    max_retries_per_model: int = 2,
    exclude_models: set[str] | None = None,
) -> tuple[Any, str]:
    last_err: Exception | None = None
    if exclude_models:
        ordered_chain = [m for m in model_chain if m not in exclude_models] + [
            m for m in model_chain if m in exclude_models
        ]
    else:
        ordered_chain = model_chain

    for model_name in ordered_chain:
        for attempt in range(max_retries_per_model + 1):
            try:
                res = ai.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                return res, model_name
            
            except Exception as e:
                retryable, is_429, label = _is_retryable_exception(e)
                if not retryable:
                    raise

                last_err = e
                if is_429:
                    print(f"    ! [{model_name}] Kuota 429, pindah ke model cadangan...")
                    break

                if attempt < max_retries_per_model:
                    wait_s = (4 * (2**attempt)) + random.uniform(0.5, 1.5)
                    print(f"    ! [{model_name}] {label} (high demand), retry dalam {wait_s:.1f}s...")
                    time.sleep(wait_s)
                else:
                    print(f"    ! [{model_name}] Masih {label}, pindah ke model cadangan...")

    raise AllModelsUnavailableError(f"Semua model gagal ({model_chain}). Error terakhir: {last_err}")


def extract_json_str(raw_text: str) -> str:
    text = (raw_text or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def generate_structured_with_fallback(
    ai: genai.Client,
    model_chain: list[str],
    contents: str,
    schema_cls: type[BaseModel],
    temperature: float = 0.2,
    exclude_models: set[str] | None = None,
) -> tuple[Any, str]:
    remaining = list(model_chain)
    last_err: Exception | None = None

    while remaining:
        res, used_model = generate_with_fallback(
            ai,
            remaining,
            contents=contents,
            config={
                "response_mime_type": "application/json",
                "response_schema": schema_cls,
                "temperature": temperature,
            },
            exclude_models=exclude_models,
        )
        try:
            cleaned = extract_json_str(res.text)
            parsed = schema_cls.model_validate_json(cleaned)
            return parsed, used_model
        except ValidationError as ve:
            last_err = ve
            print(f"    ! [{used_model}] Output JSON tidak valid, pindah ke model cadangan...")
            remaining = [m for m in remaining if m != used_model]

    raise AllModelsUnavailableError(f"Semua model gagal menghasilkan JSON valid ({model_chain}): {last_err}")


def get_embedding(ai: genai.Client, text: str, max_retries: int = 2) -> list[float]:
    for attempt in range(max_retries + 1):
        try:
            res = ai.models.embed_content(
                model=MODEL_EMBEDDING,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type="SEMANTIC_SIMILARITY",
                    output_dimensionality=768,
                ),
            )
            return res.embeddings[0].values
        except errors.APIError as e:
            if getattr(e, "code", None) in TRANSIENT_CODES and attempt < max_retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise
    raise AllModelsUnavailableError("Embedding model tidak tersedia sementara.")


def is_semantic_duplicate(
    sb: Client, embedding: list[float], subtype_id: int, threshold: float
) -> tuple[bool, float]:
    matches = (
        sb.rpc(
            "find_similar_questions",
            {
                "query_embedding": embedding,
                "target_subtype_id": subtype_id,
                "similarity_threshold": threshold,
            },
        )
        .execute()
        .data
    )
    if matches:
        return True, float(matches[0]["similarity"])
    return False, 0.0


def pick_least_populated_subtype(sb: Client, test_type: str) -> dict[str, Any] | None:
    subtypes = (
        sb.table("question_subtypes")
        .select("*")
        .eq("test_type", test_type)
        .execute()
        .data
    )
    if not subtypes:
        return None

    counts: dict[int, int] = {s["id"]: 0 for s in subtypes}
    existing = (
        sb.table("questions")
        .select("subtype_id")
        .in_("subtype_id", list(counts.keys()))
        .neq("status", "rejected")
        .execute()
        .data
    )
    for row in existing:
        counts[row["subtype_id"]] = counts.get(row["subtype_id"], 0) + 1

    random.shuffle(subtypes)
    subtypes.sort(key=lambda s: counts[s["id"]])
    return subtypes[0]

def allocate_batches_by_deficit(
    sb: Client,
    test_types: list[str],
    total_target: int,
    count_status: str | None = "approved",  # None = semua selain "rejected"
) -> dict[str, int]:
    target_ratios = {"TWK": 30, "TIU": 35, "TKP": 45}

    subtypes = sb.table("question_subtypes").select("id, test_type").execute().data
    id_to_type = {s["id"]: s["test_type"] for s in subtypes if s["test_type"] in test_types}

    query = sb.table("questions").select("subtype_id").in_("subtype_id", list(id_to_type.keys()))
    if count_status:
        query = query.eq("status", count_status)
    else:
        query = query.neq("status", "rejected")
    rows = query.execute().data

    counts: dict[str, int] = {t: 0 for t in test_types}
    for r in rows:
        t = id_to_type.get(r["subtype_id"])
        if t:
            counts[t] += 1

    print(f"[Bank Status ({count_status or 'non-rejected'})] {counts}")

    # Alokasikan 1 slot per iterasi ke kategori yang persentasenya paling tertinggal
    allocations: dict[str, int] = {t: 0 for t in test_types}
    weight_sum = sum(target_ratios[t] for t in test_types)
    projected = dict(counts)

    for _ in range(total_target):
        projected_total = sum(projected.values()) + 1
        most_behind = max(
            test_types,
            key=lambda t: (target_ratios[t] / weight_sum) - (projected[t] / projected_total),
        )
        allocations[most_behind] += 1
        projected[most_behind] += 1

    return allocations


def fetch_seed_and_recent_stems(
    sb: Client, subtype: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    seeds = (
        sb.table("context_seeds")
        .select("*")
        .eq("subtype_code", subtype["subtype_code"])
        .execute()
        .data
    )
    if not seeds:
        seeds = (
            sb.table("context_seeds")
            .select("*")
            .eq("test_type", subtype["test_type"])
            .execute()
            .data
        )
    chosen_seed = random.choice(seeds) if seeds else None

    recent = (
        sb.table("questions")
        .select("stem")
        .eq("subtype_id", subtype["id"])
        .neq("status", "rejected")
        .order("created_at", desc=True)
        .limit(12)
        .execute()
        .data
    )
    return chosen_seed, [r["stem"] for r in recent]


def verify_binary_with_blind_solver(
    ai: genai.Client,
    stem: str,
    options: dict[str, str],
    expected_key: str,
    subtype_name: str,
    exclude_models: set[str] | None = None,
) -> tuple[str, float, str, str]:
    prompt = build_blind_solve_prompt(stem, options, subtype_name)
    verdict, used_model = generate_structured_with_fallback(
        ai,
        SOLVER_CHAIN,
        contents=prompt,
        schema_cls=BlindSolveOutput,
        temperature=0.1,
        exclude_models=exclude_models,
    )

    if verdict.is_ambiguous:
        return "rejected", 0.30, f"[BlindSolver Ambigu] {verdict.reasoning}", used_model
    if verdict.chosen_option != expected_key:
        return (
            "needs_escalation",
            0.50,
            f"[Kunci Beda: Gen={expected_key} vs Solver={verdict.chosen_option}] {verdict.reasoning}",
            used_model,
        )
    return "reviewed_ai", round(verdict.confidence, 2), f"[Verified] {verdict.reasoning}", used_model


def verify_tkp_with_blind_ranker(
    ai: genai.Client,
    stem: str,
    options: dict[str, str],
    weights: dict[str, int],
    subtype_name: str,
    exclude_models: set[str] | None = None,
) -> tuple[str, float, str, str]:
    keys = ["A", "B", "C", "D", "E"]
    shuffled_keys = keys[:]
    random.shuffle(shuffled_keys)

    display_to_orig = {disp: orig for disp, orig in zip(keys, shuffled_keys)}
    shuffled_options = {disp: options[orig] for disp, orig in display_to_orig.items()}

    prompt = build_blind_rank_prompt(stem, shuffled_options, subtype_name)
    verdict, used_model = generate_structured_with_fallback(
        ai,
        RANKER_CHAIN,
        contents=prompt,
        schema_cls=BlindRankOutput,
        temperature=0.1,
        exclude_models=exclude_models,
    )

    jury_orig_order = [display_to_orig[k] for k in verdict.ranked_options]
    expected_order = sorted(keys, key=lambda k: weights[k], reverse=True)

    exact_matches = sum(1 for a, b in zip(jury_orig_order, expected_order) if a == b)
    top2_match = jury_orig_order[:2] == expected_order[:2]

    note = (
        f"[Jury Order: {' > '.join(jury_orig_order)} | Expected: {' > '.join(expected_order)}] "
        f"{verdict.rationale}"
    )

    if top2_match and verdict.is_clear_gradation:
        score = round(0.85 + 0.03 * exact_matches, 2)
        return "reviewed_ai", min(score, 0.99), note, used_model
    if jury_orig_order[0] == expected_order[0]:
        return "needs_escalation", 0.72, f"[Peringkat #2-5 bergeser] {note}", used_model
    return "needs_escalation", 0.50, f"[Peringkat #1 tidak sepakat] {note}", used_model


def process_test_type(
    sb: Client,
    ai: genai.Client,
    test_type: str,
    batch_size: int = 2,
    narration_style: str = "medium",
) -> int:
    
    subtype = pick_least_populated_subtype(sb, test_type)
    if not subtype:
        print(f"[{test_type}] Tidak ada subtipe aktif.")
        return 0

    if subtype["is_figural"]:
        print(f"\n[{test_type}] Target figural: {subtype['subtype_code']}")
        prompt = build_figural_generation_prompt(subtype, count=batch_size)
        fig_batch, actual_gen_model = generate_structured_with_fallback(
            ai,
            HIGH_GEN_CHAIN,
            contents=prompt,
            schema_cls=FiguralQuestionBatch,
            temperature=0.5,
        )
        fig_items = fig_batch.questions
        saved_count = 0
        for f_item in fig_items:
            stem_svg, option_svgs = render_figural_svgs(f_item)
            row = {
                "subtype_id": subtype["id"],
                "stem": f_item.stem_text,
                "options": {k: f"Gambar {k}" for k in ["A", "B", "C", "D", "E"]},
                "answer_key": {"correct": f_item.correct_option},
                "explanation": f_item.explanation,
                "difficulty": f_item.difficulty,
                "stem_svg": stem_svg,
                "option_svgs": option_svgs,
                "status": "reviewed_ai",
                "quality_score": 0.95,
                "source_reference": "KepmenPANRB 674/2026 — TIU Figural",
                "generator_model": actual_gen_model,
                "reviewer_model": "deterministic_svg_renderer",
                "review_notes": f"[Rule] {f_item.pattern_rule}",
            }
            try:
                sb.table("questions").insert(row).execute()
                saved_count += 1
                print(f"  + Tersimpan Figural [{subtype['subtype_code']}] (gen={actual_gen_model})")
            except Exception as db_err:
                print(f"  - Lewati Figural duplikat: {db_err}")
        
        return saved_count

    active_style = (
        random.choice(["short", "medium"])
        if narration_style == "mixed"
        else narration_style
    )

    seed, recent_stems = fetch_seed_and_recent_stems(sb, subtype)
    is_weighted = subtype["scoring_mode"] == "weighted_1_5"
    use_high_gen = is_weighted or (subtype["test_type"] == "TWK" and subtype["subtype_code"] != "TWK_BAHASA")
    gen_chain = HIGH_GEN_CHAIN if use_high_gen else LITE_GEN_CHAIN
    
    if test_type == "TKP":
        sim_threshold = 0.96
    elif test_type == "TIU":
        sim_threshold = 0.92
    else:
        sim_threshold = 0.89
    
    print(f"\n[{test_type}] Target subtipe: {subtype['subtype_code']} | Style: {active_style} | Chain Gen: {gen_chain[0]}")

    if is_weighted:
        prompt = build_tkp_generation_prompt(
            subtype, seed, recent_stems, count=batch_size, narration_style=active_style
        )
        tkp_batch, actual_gen_model = generate_structured_with_fallback(
            ai,
            gen_chain,
            contents=prompt,
            schema_cls=WeightedTKPBatch,
            temperature=0.85,
        )
        items = tkp_batch.questions
    else:
        prompt = build_binary_generation_prompt(
            subtype, seed, recent_stems, count=batch_size, narration_style=active_style
        )
        bin_batch, actual_gen_model = generate_structured_with_fallback(
            ai,
            gen_chain,
            contents=prompt,
            schema_cls=BinaryQuestionBatch,
            temperature=0.65,
        )
        items = bin_batch.questions

    saved_count = 0
    for item in items:
        opts_dict = item.options.as_dict()
        emb = get_embedding(ai, item.stem)
        dup, sim_score = is_semantic_duplicate(sb, emb, subtype["id"], threshold=sim_threshold)
        if dup:
            print(f"  - Skip duplikat semantik (similarity={sim_score:.3f})")
            continue

        time.sleep(1.5)

        if is_weighted:
            weights_dict = item.weights.as_dict()
            status, q_score, notes, reviewer = verify_tkp_with_blind_ranker(
                ai, item.stem, opts_dict, weights_dict, subtype["subtype_name"], exclude_models={actual_gen_model}
            )
            answer_key: dict[str, Any] = weights_dict
        else:
            status, q_score, notes, reviewer = verify_binary_with_blind_solver(
                ai, item.stem, opts_dict, item.correct_option, subtype["subtype_name"], exclude_models={actual_gen_model}
            )
            answer_key = {"correct": item.correct_option}

        if status == "rejected":
            print(f"  - Ditolak juri: {notes[:110]}...")
            continue

        tagged_notes = f"[{active_style.upper()}] {notes}"

        row = {
            "subtype_id": subtype["id"],
            "seed_id": seed["id"] if seed else None,
            "stem": item.stem,
            "options": opts_dict,
            "answer_key": answer_key,
            "explanation": item.explanation,
            "difficulty": item.difficulty,
            "status": status,
            "quality_score": q_score,
            "source_reference": item.source_reference,
            "generator_model": actual_gen_model,
            "reviewer_model": reviewer,
            "review_notes": tagged_notes,
            "embedding": emb,
        }

        try:
            inserted = sb.table("questions").insert(row).execute().data
            if inserted:
                sb.table("question_revisions").insert(
                    {
                        "question_id": inserted[0]["id"],
                        "changed_by": "ai_jury",
                        "previous_status": None,
                        "new_status": status,
                        "diff_notes": f"Generated by {actual_gen_model}, verified by {reviewer} (score={q_score}, style={active_style})",
                    }
                ).execute()
                saved_count += 1
                print(
                    f"  + Tersimpan [{status}] (style={active_style}, gen={actual_gen_model}, rev={reviewer}, score={q_score}) "
                    f"-> {item.stem[:60]}..."
                )
        except Exception as db_err:
            print(f"  - Lewati insert DB (kemungkinan exact hash duplicate): {db_err}")

    return saved_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch generator bank soal CPNS SKD 2026")
    parser.add_argument("--batch-size", type=int, default=2, help="Jumlah soal per kategori per run")
    parser.add_argument(
        "--types",
        nargs="+",
        default=["TWK", "TIU", "TKP"],
        choices=["TWK", "TIU", "TKP"],
        help="Kategori tes yang ingin dijalankan",
    )
    parser.add_argument(
        "--narration",
        choices=["medium", "short", "mixed"],
        default="medium",
        help="Gaya panjang narasi soal: medium (default), short (ringkas & ambigu), atau mixed (acak keduanya)",
    )
    args = parser.parse_args()

    sb, ai = init_clients()
    total_saved = 0

    total_target = args.batch_size * len(args.types)
    if len(args.types) > 1:
        # Pakai count_status="approved" agar fokus menyeimbangkan bank publik
        # (ganti ke None jika ingin menghitung semua soal selain "rejected")
        allocations = allocate_batches_by_deficit(sb, args.types, total_target, count_status="approved")
    else:
        allocations = {args.types[0]: args.batch_size}

    print(f"[Alokasi Run Ini] {allocations}")
    chunk_size = 2  # Ganti ke 1 jika ingin setiap soal selalu pindah ke subtipe paling sedikit

    try:
        for t, per_type_batch in allocations.items():
            remaining = per_type_batch
            while remaining > 0:
                current_chunk = min(chunk_size, remaining)
                print(f"\n=== Target batch {t}: {current_chunk} soal (sisa {remaining}) ===")
                total_saved += process_test_type(
                    sb, ai, t, batch_size=current_chunk, narration_style=args.narration
                )
                remaining -= current_chunk
                time.sleep(2.0)
    except AllModelsUnavailableError as e:
        print(
            f"\n[SERVICE/QUOTA LIMIT] {e}\n"
            f"{total_saved} soal tetap tersimpan aman. Pipeline berhenti normal."
        )
        return

    print(f"\nSelesai. Total soal baru tersimpan: {total_saved}")


if __name__ == "__main__":
    main()
