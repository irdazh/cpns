from typing import Any
import random

INDONESIAN_PUBLIC_DOMAINS = [
    "Pelayanan kesehatan tingkat pertama (Puskesmas / RSUD daerah)",
    "Administrasi kependudukan dan pencatatan sipil (Dukcapil / kecamatan)",
    "Perizinan berusaha terintegrasi elektronik (DPMPTSP / OSS)",
    "Pengelolaan keuangan, anggaran, dan aset daerah (BPKAD / Inspektorat)",
    "Pelayanan pendidikan dan tata kelola sekolah/perguruan tinggi negeri",
    "Transportasi publik, perhubungan, dan rekayasa lalu lintas kota",
    "Pelayanan perpajakan dan retribusi daerah",
    "Pengelolaan lingkungan hidup, kehutanan, dan penanggulangan bencana (BPBD)",
    "Kearsipan digital, persuratan dinas (SRIKANDI), dan keamanan siber instansi",
    "Pemberdayaan UMKM, koperasi, dan ketahanan pangan daerah",
]

NARRATION_STYLE_GUIDES: dict[str, str] = {
    "medium": (
        "GAYA NARASI (MEDIUM — STANDAR):\n"
        "- Tulis pokok soal (stem) sepanjang 3–5 kalimat berbentuk studi kasus kontekstual yang jelas, "
        "runtut, dan memuat latar peran/situasi secara utuh sebelum pertanyaan inti."
    ),
    "short": (
        "GAYA NARASI (SHORT & SUBTLY AMBIGUOUS — HOTS JEBAKAN BKN):\n"
        "- Tulis pokok soal (stem) SANGAT RINGKAS (1–2 kalimat padat, maksimal ~35 kata) langsung ke inti situasi tanpa pengantar bertele-tele.\n"
        "- Buat narasi sedikit tersirat/ambigu secara halus: hindari kata kunci yang langsung membocorkan jawaban benar, "
        "dan buat 2–3 opsi pengecoh tampak sama-sama benar secara sekilas sehingga peserta harus jeli menangkap nuansa regulasi, batas wewenang, atau logika tersembunyi.\n"
        "- Untuk TKP: hindari kata sifat klise yang terlalu jelas positif/negatif; buat seluruh opsi A–E terdengar profesional dan sopan sehingga perbedaannya hanya terlihat pada prioritas nilai BerAKHLAK."
    ),
}


def _format_seed(seed: dict[str, Any] | None) -> str:
    if not seed:
        return "Gunakan konteks tata kelola pemerintahan dan pelayanan publik Indonesia yang realistis."
    citation = f" ({seed['source_citation']})" if seed.get("source_citation") else ""
    return f"[{seed['title']}{citation}]: {seed['content']}"


def _format_negative_stems(recent_stems: list[str]) -> str:
    if not recent_stems:
        return "- (Belum ada soal terdahulu pada subtipe ini)"
    return "\n".join(f"- {s[:220]}..." if len(s) > 220 else f"- {s}" for s in recent_stems)


def build_binary_generation_prompt(
    subtype: dict[str, Any],
    seed: dict[str, Any] | None,
    recent_stems: list[str],
    count: int = 2,
    narration_style: str = "medium",
) -> str:
    domain = random.choice(INDONESIAN_PUBLIC_DOMAINS)
    style_guide = NARRATION_STYLE_GUIDES.get(narration_style, NARRATION_STYLE_GUIDES["medium"])
    return f"""Anda adalah penyusun soal seleksi CPNS SKD Tahun Anggaran 2026 yang mengacu pada KepmenPANRB Nomor 674 Tahun 2026.
Buat {count} soal latihan BARU dan ORISINAL (bukan salinan buku/bimbel mana pun).

DETAIL SUBTIPE:
- Tes & Subtipe: {subtype['test_type']} — {subtype['subtype_name']} ({subtype['subtype_code']})
- Indikator Resmi 2026: {subtype['indicator_prompt']}
- Kriteria Penilaian: {subtype.get('scoring_rubric') or 'Satu jawaban pasti benar (5 poin), empat pengecoh salah (0 poin).'}
- Sektor / Latar Instansi Spesifik: {domain}

{style_guide}

LANDASAN KONTEKS / REFERENSI:
{_format_seed(seed)}

ATURAN KUALITAS WAJIB:
1. Pastikan hanya ada TEPAT SATU jawaban benar secara mutlak. Pengecoh harus masuk akal tetapi dapat dibuktikan salah.
2. Untuk TIU_INDUKTIF: gunakan 3-4 fakta empiris spesifik lalu tarik generalisasi dengan kata kualifikasi proporsional (cenderung, sebagian besar, pada unit yang diamati)—hindari klaim mutlak ("semua", "pasti").
3. Untuk TIU_KUANTITATIF: sertakan perbandingan 2 atau 3 kuantitas (P, Q, dan/atau R) dengan syarat domain variabel yang jelas.
4. Untuk TWK: hindari hafalan tanggal/nama tokoh yang dangkal; gunakan studi kasus penerapan konstitusi, integritas, atau literasi EYD V.
5. Acak posisi kunci jawaban (jangan selalu B atau C).
6. Jika membuat lebih dari 1 soal dalam satu batch, setiap soal WAJIB memakai latar cerita, tokoh, dan sudut pandang masalah yang sepenuhnya berbeda satu sama lain.

LARANGAN DUPLIKASI (Hindari skenario, tokoh, atau pola angka yang mirip dengan soal berikut):
{_format_negative_stems(recent_stems)}
"""


def build_tkp_generation_prompt(
    subtype: dict[str, Any],
    seed: dict[str, Any] | None,
    recent_stems: list[str],
    count: int = 2,
    narration_style: str = "medium",
) -> str:
    domain = random.choice(INDONESIAN_PUBLIC_DOMAINS)
    style_guide = NARRATION_STYLE_GUIDES.get(narration_style, NARRATION_STYLE_GUIDES["medium"])
    return f"""Anda adalah asesor psikometri BKN penyusun soal Tes Karakteristik Pribadi (TKP) SKD CPNS 2026 berdasarkan KepmenPANRB 674/2026 dan Core Values ASN BerAKHLAK (UU No. 20 Tahun 2023).
Buat {count} soal studi kasus kerja ASN Indonesia yang realistis, membumi, dan manusiawi.

DETAIL SUBTIPE:
- Subtipe: {subtype['subtype_name']} ({subtype['subtype_code']})
- Indikator Resmi: {subtype['indicator_prompt']}
- Rubrik Subtipe: {subtype.get('scoring_rubric') or ''}
- Sektor / Latar Instansi Spesifik: {domain}

{style_guide}

SITUASI LATAR KERJA INDONESIA:
{_format_seed(seed)}

TANGGA SKOR WAJIB BKN (Bobot unik 5, 4, 3, 2, 1 untuk opsi A-E):
- Skor 5: Proaktif, solutif menyentuh akar masalah, empatik, dan TETAP sesuai SOP serta batas kewenangan (tupoksi).
- Skor 4: Responsif, sopan, kooperatif, namun berhenti pada bantuan standar atau eskalasi normatif ke atasan/unit terkait.
- Skor 3: Pasif-normatif (sekadar menggugurkan kewajiban atau kaku pada prosedur tanpa empati).
- Skor 2: Menghindar, defensif, menyalahkan sistem/rekan, atau terburu-buru melempar tanggung jawab.
- Skor 1: Melanggar disiplin ASN (PP 94/2021), diskriminatif, membocorkan akun/data rahasia, atau menolak pelayanan.

PENTING AGAR TIDAK AMBIGU:
1. Dalam logika BKN, melanggar SOP atau melangkahi wewenang demi menyenangkan warga BUKAN skor 5.
2. Buat perbedaan kualitas tindakan antara Skor 5 dan Skor 4 cukup jelas agar tidak membingungkan peserta.
3. Acak posisi opsi skor 5, 4, 3, 2, 1 di antara huruf A, B, C, D, E.
4. Jika membuat lebih dari 1 soal dalam satu batch, setiap soal WAJIB memakai latar cerita, tokoh, dan sudut pandang masalah yang sepenuhnya berbeda satu sama lain.

LARANGAN DUPLIKASI (Hindari konflik atau latar yang mirip dengan soal berikut):
{_format_negative_stems(recent_stems)}
"""


def build_blind_solve_prompt(stem: str, options: dict[str, str], subtype_name: str) -> str:
    opts_text = "\n".join(f"{k}. {v}" for k, v in options.items())
    return f"""Selesaikan soal SKD CPNS ({subtype_name}) berikut secara mandiri dan teliti.
Tentukan satu jawaban paling tepat. Tandai `is_ambiguous = true` jika soal memiliki perhitungan salah, premis kurang, atau dua jawaban benar.

SOAL:
{stem}

PILIHAN:
{opts_text}
"""


def build_blind_rank_prompt(stem: str, shuffled_options: dict[str, str], subtype_name: str) -> str:
    opts_text = "\n".join(f"{k}. {v}" for k, v in shuffled_options.items())
    return f"""Anda adalah asesor TKP BKN (Core Values ASN BerAKHLAK & PP 94/2021).
Baca studi kasus TKP ({subtype_name}) di bawah ini dan urutkan kelima pilihan tindakan (A, B, C, D, E) dari yang PALING TEPAT (skor 5) hingga PALING BURUK (skor 1).
Ingat: tindakan terbaik harus solutif sekaligus mematuhi SOP dan batas kewenangan ASN.

KASUS:
{stem}

PILIHAN TINDAKAN:
{opts_text}
"""


def build_figural_generation_prompt(subtype: dict[str, Any], count: int = 2) -> str:
    mode_map = {
        "TIU_SERIAL": ("serial_4", "4 gambar berurutan diikuti '?' (isi tepat 4 elemen di `cells`)"),
        "TIU_ANALOGI_FIGURAL": ("analogy_pair", "Pasangan 'A : B :: C : ?' (isi tepat 3 elemen [A, B, C] di `cells`)"),
        "TIU_MATRIKS": ("matrix_3x3", "Matriks 3x3 dengan 8 sel terisi dan sel pojok kanan bawah '?' (isi tepat 8 elemen di `cells` urutan baris-per-baris)"),
    }
    mode, mode_desc = mode_map.get(subtype["subtype_code"], ("serial_4", "4 gambar berurutan"))

    return f"""Anda adalah penyusun soal TIU Figural SKD CPNS 2026 (KepmenPANRB 674/2026).
Buat {count} soal figural dalam bentuk SPESIFIKASI GEOMETRI JSON (bukan kode SVG mentah).

SUBTIPE: {subtype['subtype_name']} ({subtype['subtype_code']})
MODE WAJIB: `{mode}` — {mode_desc}

ATURAN DESAIN VISUAL AGAR JELAS & TIDAK AMBIGU:
1. Gunakan maksimal 2–3 variabel yang berubah konsisten (misal: rotasi 90° searah jarum jam + jumlah titik bertambah 1 + siklus arsiran empty -> striped -> solid).
2. Untuk `matrix_3x3`: pastikan pola berlaku konsisten baik dibaca per baris (kiri ke kanan) MAUPUN per kolom (atas ke bawah).
3. Pastikan 4 opsi pengecoh berbeda secara visual (misal salah arah rotasi, salah jumlah titik, atau salah arsiran) sehingga hanya ada 1 opsi yang memenuhi seluruh aturan.
4. Untuk `arrow`, rotasi 0° menghadap atas, 90° kanan, 180° bawah, 270° kiri.
"""