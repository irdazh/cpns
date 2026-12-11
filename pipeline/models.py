from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

OptionKey = Literal["A", "B", "C", "D", "E"]


class OptionsMap(BaseModel):
    A: str = Field(min_length=1)
    B: str = Field(min_length=1)
    C: str = Field(min_length=1)
    D: str = Field(min_length=1)
    E: str = Field(min_length=1)

    def as_dict(self) -> dict[str, str]:
        return {"A": self.A, "B": self.B, "C": self.C, "D": self.D, "E": self.E}


class BinaryQuestionItem(BaseModel):
    solution_blueprint: str = Field(
        description="WAJIB DIISI PERTAMA: Susun dulu solusi/urutan/hitungan yang sah dan bebas kontradiksi sebelum menulis teks soal."
    )
    stem: str = Field(description="Teks soal lengkap, jelas, dan sesuai kaidah EYD V")
    options: OptionsMap
    correct_option: OptionKey = Field(description="Satu huruf kunci jawaban benar: A, B, C, D, atau E")
    explanation: str = Field(description="Pembahasan langkah demi langkah dan alasan opsi pengecoh salah")
    difficulty: Literal["mudah", "sedang", "sulit"]
    source_reference: str = Field(description="Dasar pasal regulasi, kaidah bahasa, atau prinsip logika")

class BinaryQuestionBatch(BaseModel):
    questions: list[BinaryQuestionItem]


class TKPWeightsMap(BaseModel):
    A: int = Field(ge=1, le=5)
    B: int = Field(ge=1, le=5)
    C: int = Field(ge=1, le=5)
    D: int = Field(ge=1, le=5)
    E: int = Field(ge=1, le=5)

    @model_validator(mode="after")
    def check_strict_permutation(self) -> "TKPWeightsMap":
        vals = [self.A, self.B, self.C, self.D, self.E]
        if sorted(vals) != [1, 2, 3, 4, 5]:
            raise ValueError(f"Bobot TKP harus permutasi unik 1..5, didapat: {vals}")
        return self

    def as_dict(self) -> dict[str, int]:
        return {"A": self.A, "B": self.B, "C": self.C, "D": self.D, "E": self.E}


class WeightedTKPQuestionItem(BaseModel):
    stem: str = Field(description="Studi kasus birokrasi/pelayanan ASN Indonesia yang realistis dan manusiawi")
    options: OptionsMap
    weights: TKPWeightsMap = Field(description="Skor unik 1 sampai 5 untuk masing-masing opsi A-E")
    explanation: str = Field(description="Analisis gradasi skor 5 hingga 1 berdasarkan BerAKHLAK dan tupoksi ASN")
    difficulty: Literal["mudah", "sedang", "sulit"]
    source_reference: str = Field(description="Rujukan nilai BerAKHLAK / UU ASN / SE MenPANRB")


class WeightedTKPBatch(BaseModel):
    questions: list[WeightedTKPQuestionItem]


class BlindSolveOutput(BaseModel):
    reasoning: str = Field(description="Langkah penyelesaian singkat dan objektif")
    chosen_option: OptionKey = Field(description="Jawaban paling tepat berdasarkan penalaran mandiri")
    confidence: float = Field(ge=0.0, le=1.0)
    is_ambiguous: bool = Field(description="True jika soal cacat logika atau punya lebih dari satu jawaban benar")


class BlindRankOutput(BaseModel):
    ranked_options: list[OptionKey] = Field(
        min_length=5,
        max_length=5,
        description="Urutan 5 opsi dari skor tertinggi (5) ke terendah (1)",
    )
    rationale: str = Field(description="Alasan singkat mengapa opsi pertama paling solutif sesuai koridor ASN")
    is_clear_gradation: bool = Field(description="True jika jarak antara opsi terbaik ke-1 dan ke-2 terasa jelas dan adil")

    @field_validator("ranked_options")
    @classmethod
    def check_all_five_present(cls, v: list[OptionKey]) -> list[OptionKey]:
        if set(v) != {"A", "B", "C", "D", "E"}:
            raise ValueError("ranked_options harus memuat tepat A, B, C, D, E tanpa duplikat")
        return v