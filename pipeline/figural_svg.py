import uuid
from typing import Literal
from pydantic import BaseModel, Field

ShapeType = Literal["circle", "triangle", "square", "pentagon", "hexagon", "diamond", "cross", "arrow"]
FillType = Literal["empty", "solid", "striped", "gray"]
OptionKey = Literal["A", "B", "C", "D", "E"]


class CellSpec(BaseModel):
    shape: ShapeType = Field(description="Bentuk bangun utama")
    sides_or_count: int = Field(default=1, ge=1, le=4, description="Jumlah pengulangan bentuk di dalam sel (1-4)")
    rotation: int = Field(default=0, description="Sudut rotasi dalam derajat: 0, 45, 90, 135, 180, 225, 270, 315")
    fill: FillType = Field(default="empty", description="Jenis arsiran/isian bangun")
    dots: int = Field(default=0, ge=0, le=5, description="Jumlah titik indikator di sudut sel (0-5)")

class FiguralOptionsMap(BaseModel):
    A: CellSpec
    B: CellSpec
    C: CellSpec
    D: CellSpec
    E: CellSpec


class FiguralQuestionItem(BaseModel):
    pattern_rule: str = Field(
        description="WAJIB DIISI PERTAMA: Jelaskan aturan transformasi (rotasi, jumlah titik, arsiran, atau pola baris/kolom matriks 3x3)."
    )
    stem_text: str = Field(description="Instruksi singkat soal, misal: 'Tentukan gambar yang tepat untuk melengkapi bagian bertanda tanya (?).'")
    mode: Literal["serial_4", "analogy_pair", "matrix_3x3"]
    cells: list[CellSpec] = Field(
        description="serial_4: 4 sel sebelum '?'; analogy_pair: 3 sel [A, B, C] untuk 'A : B = C : ?'; matrix_3x3: 8 sel urutan baris 1..3 (sel ke-9 adalah '?')."
    )
    options: FiguralOptionsMap = Field(description="5 kandidat gambar A-E untuk mengisi '?'")
    correct_option: OptionKey
    explanation: str = Field(description="Pembahasan pola tiap elemen (bentuk, rotasi, arsiran, titik) dan alasan opsi lain salah")
    difficulty: Literal["mudah", "sedang", "sulit"]

class FiguralQuestionBatch(BaseModel):
    questions: list[FiguralQuestionItem]


def _render_single_shape(shape: ShapeType, cx: float, cy: float, r: float, fill_attr: str) -> str:
    stroke = 'stroke="#0f172a" stroke-width="2.2"'
    if shape == "circle":
        return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill_attr}" {stroke}/>'
    if shape == "square":
        s = r * 1.65
        return f'<rect x="{cx - s/2:.1f}" y="{cy - s/2:.1f}" width="{s:.1f}" height="{s:.1f}" fill="{fill_attr}" {stroke}/>'
    if shape == "diamond":
        pts = f"{cx},{cy-r:.1f} {cx+r:.1f},{cy} {cx},{cy+r:.1f} {cx-r:.1f},{cy}"
        return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'
    if shape == "triangle":
        pts = f"{cx},{cy-r:.1f} {cx+r*0.9:.1f},{cy+r*0.75:.1f} {cx-r*0.9:.1f},{cy+r*0.75:.1f}"
        return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'
    if shape == "pentagon":
        pts = f"{cx},{cy-r:.1f} {cx+r*0.95:.1f},{cy-r*0.3:.1f} {cx+r*0.58:.1f},{cy+r*0.85:.1f} {cx-r*0.58:.1f},{cy+r*0.85:.1f} {cx-r*0.95:.1f},{cy-r*0.3:.1f}"
        return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'
    if shape == "hexagon":
        pts = (
            f"{cx},{cy-r:.1f} {cx+r*0.87:.1f},{cy-r*0.5:.1f} {cx+r*0.87:.1f},{cy+r*0.5:.1f} "
            f"{cx},{cy+r:.1f} {cx-r*0.87:.1f},{cy+r*0.5:.1f} {cx-r*0.87:.1f},{cy-r*0.5:.1f}"
        )
        return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'
    if shape == "cross":
        w = r * 0.45
        pts = (
            f"{cx-w},{cy-r} {cx+w},{cy-r} {cx+w},{cy-w} {cx+r},{cy-w} {cx+r},{cy+w} "
            f"{cx+w},{cy+w} {cx+w},{cy+r} {cx-w},{cy+r} {cx-w},{cy+w} {cx-r},{cy+w} {cx-r},{cy-w} {cx-w},{cy-w}"
        )
        return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'
    # arrow (default pointing up so rotation is visually unambiguous)
    pts = f"{cx},{cy-r:.1f} {cx+r*0.75:.1f},{cy-r*0.1:.1f} {cx+r*0.3:.1f},{cy-r*0.1:.1f} {cx+r*0.3:.1f},{cy+r:.1f} {cx-r*0.3:.1f},{cy+r:.1f} {cx-r*0.3:.1f},{cy-r*0.1:.1f} {cx-r*0.75:.1f},{cy-r*0.1:.1f}"
    return f'<polygon points="{pts}" fill="{fill_attr}" {stroke}/>'


def render_cell_group(cell: CellSpec | None, x: float, y: float, size: float = 84) -> str:
    box = f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="6" fill="#ffffff" stroke="#94a3b8" stroke-width="1.8"/>'
    if cell is None:
        return (
            f"{box}"
            f'<text x="{x + size/2}" y="{y + size/2 + 9}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="28" font-weight="bold" fill="#2563eb">?</text>'
        )

    fill_map = {
        "empty": "#ffffff",
        "solid": "#0f172a",
        "gray": "#94a3b8",
        "striped": "url(#diagHatch)",
    }
    fill_attr = fill_map[cell.fill]
    cx, cy = x + size / 2, y + size / 2

    offsets = {
        1: [(0, 0)],
        2: [(-14, 0), (14, 0)],
        3: [(0, -13), (-14, 12), (14, 12)],
        4: [(-13, -13), (13, -13), (-13, 13), (13, 13)],
    }[cell.sides_or_count]
    r = 22 if cell.sides_or_count == 1 else 10.5

    shapes_svg = "".join(
        _render_single_shape(cell.shape, cx + dx, cy + dy, r, fill_attr) for dx, dy in offsets
    )
    rotated = f'<g transform="rotate({cell.rotation} {cx} {cy})">{shapes_svg}</g>'

    # Titik indikator di bagian bawah sel
    dots_svg = ""
    if cell.dots > 0:
        start_x = cx - ((cell.dots - 1) * 9) / 2
        dots_svg = "".join(
            f'<circle cx="{start_x + i * 9:.1f}" cy="{y + size - 9:.1f}" r="2.6" fill="#dc2626"/>'
            for i in range(cell.dots)
        )

    return f"{box}{rotated}{dots_svg}"


def _wrap_svg(body: str, width: int, height: int) -> str:
    pat_id = f"diagHatch_{uuid.uuid4().hex[:6]}"
    defs = (
        f'<defs><pattern id="{pat_id}" width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">'
        f'<line x1="0" y1="0" x2="0" y2="6" stroke="#0f172a" stroke-width="2"/></pattern></defs>'
    )
    body_unique = body.replace("diagHatch", pat_id)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="max-width:100%;height:auto;">{defs}{body_unique}</svg>'
    )

def render_figural_svgs(item: FiguralQuestionItem) -> tuple[str, dict[str, str]]:
    size, gap, pad = 84, 12, 10

    if item.mode == "matrix_3x3":
        cells_9 = (item.cells[:8] + [None] * 8)[:8] + [None]
        parts = []
        for idx, c in enumerate(cells_9):
            row, col = divmod(idx, 3)
            parts.append(render_cell_group(c, pad + col * (size + gap), pad + row * (size + gap), size))
        w = pad * 2 + 3 * size + 2 * gap
        stem_svg = _wrap_svg("".join(parts), w, w)

    elif item.mode == "analogy_pair":
        c = (item.cells[:3] + [None] * 3)[:3]
        parts = [
            render_cell_group(c[0], pad, pad, size),
            f'<text x="{pad + size + 10}" y="{pad + 50}" font-size="22" font-weight="bold" fill="#475569">:</text>',
            render_cell_group(c[1], pad + size + 26, pad, size),
            f'<text x="{pad + 2*size + 42}" y="{pad + 50}" font-size="22" font-weight="bold" fill="#0f172a">::</text>',
            render_cell_group(c[2], pad + 2*size + 64, pad, size),
            f'<text x="{pad + 3*size + 74}" y="{pad + 50}" font-size="22" font-weight="bold" fill="#475569">:</text>',
            render_cell_group(None, pad + 3*size + 90, pad, size),
        ]
        stem_svg = _wrap_svg("".join(parts), pad * 2 + 4 * size + 90, pad * 2 + size)

    else:  # serial_4
        seq = (item.cells[:4] + [None] * 4)[:4] + [None]
        parts = [render_cell_group(c, pad + i * (size + gap), pad, size) for i, c in enumerate(seq)]
        stem_svg = _wrap_svg("".join(parts), pad * 2 + 5 * size + 4 * gap, pad * 2 + size)

    option_svgs = {
        k: _wrap_svg(render_cell_group(getattr(item.options, k), 6, 6, 84), 96, 96)
        for k in ["A", "B", "C", "D", "E"]
    }
    return stem_svg, option_svgs
