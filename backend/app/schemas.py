from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class StyleMetrics(BaseModel):
    slant_deg: float = -6.0
    stroke_width: float = 2.4
    x_height: float = 34.0
    ascender_ratio: float = 1.45
    descender_ratio: float = 0.42
    letter_spacing: float = 1.0
    word_spacing: float = 1.0
    baseline_jitter: float = 1.6
    size_variation: float = 0.07
    pressure_variation: float = 0.18
    sample_count: int = 0
    glyph_count: int = 0
    unique_chars: int = 0


class ProfileCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str = ""


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    style_metrics: Optional[StyleMetrics] = None


class SampleInfo(BaseModel):
    id: str
    filename: str
    image_url: str
    detected_lines: int
    extracted_glyphs_count: int
    created_at: str


class GlyphInfo(BaseModel):
    id: str
    char: str
    image_url: str
    width: int
    height: int
    baseline_offset: float
    advance_width: float
    confidence: float
    source: str


class ProfileSummary(BaseModel):
    id: str
    name: str
    description: str
    style_metrics: StyleMetrics
    created_at: str
    updated_at: str


class ProfileDetail(ProfileSummary):
    samples: List[SampleInfo] = []
    glyph_coverage: dict[str, int] = {}


class GlyphUpdateRequest(BaseModel):
    char: Optional[str] = Field(None, min_length=1, max_length=2)
    baseline_offset: Optional[float] = None
    advance_width: Optional[float] = None


class DrawnGlyphRequest(BaseModel):
    char: str = Field(..., min_length=1, max_length=2)
    image_data_url: str
    baseline_offset: float = 0.0


class PenStyle(BaseModel):
    id: str
    label: str
    role: str
    color: str
    mode: Literal["ink", "highlight"] = "ink"
    thickness_mult: float = 1.0


class TextSpan(BaseModel):
    text: str
    pen_id: str = "blue"
    bold: bool = False
    underline: bool = False
    highlight: bool = False
    highlight_color: str = "#FEF08A"


class ContentBlock(BaseModel):
    id: str
    type: Literal["heading", "subheading", "paragraph", "bullet", "quote", "important", "spacer"] = "paragraph"
    spans: List[TextSpan]
    indent_level: int = 0


class RenderSettings(BaseModel):
    page_style: Literal["ruled", "college_ruled", "grid", "dotted", "blank", "vintage"] = "ruled"
    page_size: Literal["a4", "letter"] = "a4"
    handwriting_size: float = 1.0
    line_spacing: float = 1.0
    snap_to_lines: bool = True
    margin_top: float = 22.0
    margin_bottom: float = 18.0
    margin_left: float = 24.0
    margin_right: float = 14.0
    letter_spacing: float = 0.0
    word_spacing: float = 1.0
    natural_variation: float = 0.85
    ink_realism: float = 0.78
    show_header: bool = True
    header_title: str = ""
    header_date: str = ""
    show_page_numbers: bool = True
    pen_palette: List[PenStyle] = Field(
        default_factory=lambda: [
            PenStyle(id="black", label="Black Pen", role="Headings & Questions", color="#18181B", mode="ink", thickness_mult=1.12),
            PenStyle(id="blue", label="Blue Pen", role="Normal Body Text", color="#163F94", mode="ink", thickness_mult=1.0),
            PenStyle(id="red", label="Red Pen", role="Important Points", color="#B91C1C", mode="ink", thickness_mult=1.05),
            PenStyle(id="green", label="Green Pen", role="Highlights & Notes", color="#15803D", mode="ink", thickness_mult=1.02),
        ]
    )
    seed: int = 42


class AssignmentCreate(BaseModel):
    title: str = "Untitled Assignment"
    profile_id: Optional[str] = None
    source_type: Literal["paste", "pdf", "docx", "image"] = "paste"
    source_filename: str = ""
    raw_text: str = ""
    blocks: List[ContentBlock] = []
    settings: RenderSettings = Field(default_factory=RenderSettings)


class AssignmentUpdate(BaseModel):
    title: Optional[str] = None
    profile_id: Optional[str] = None
    raw_text: Optional[str] = None
    blocks: Optional[List[ContentBlock]] = None
    settings: Optional[RenderSettings] = None


class RenderedPageInfo(BaseModel):
    page_number: int
    image_url: str
    width: int
    height: int
    blocks: List[ContentBlock] = []


class AssignmentDetail(BaseModel):
    id: str
    title: str
    profile_id: Optional[str]
    source_type: str
    source_filename: str
    raw_text: str
    blocks: List[ContentBlock]
    settings: RenderSettings
    pages: List[RenderedPageInfo]
    page_count: int
    created_at: str
    updated_at: str


class GenerateRequest(BaseModel):
    profile_id: Optional[str] = None
    blocks: Optional[List[ContentBlock]] = None
    settings: Optional[RenderSettings] = None
    preview_dpi: int = 150


class PageUpdateRequest(BaseModel):
    blocks: List[ContentBlock]
    preview_dpi: int = 150


class VisionConfigUpdate(BaseModel):
    mode: Optional[Literal["auto", "local_hf", "ollama", "api", "paddle_only"]] = None
    hf_model_id: Optional[str] = None
    ollama_url: Optional[str] = None
    ollama_model: Optional[str] = None
    api_base_url: Optional[str] = None
    api_key: Optional[str] = None
    api_model: Optional[str] = None
    enable_qwen_for_samples: Optional[bool] = None
    enable_qwen_for_assignments: Optional[bool] = None
