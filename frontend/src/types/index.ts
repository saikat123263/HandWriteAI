export interface StyleMetrics {
  slant_deg: number;
  stroke_width: number;
  x_height: number;
  ascender_ratio: number;
  descender_ratio: number;
  letter_spacing: number;
  word_spacing: number;
  baseline_jitter: number;
  size_variation: number;
  pressure_variation: number;
  sample_count: number;
  glyph_count: number;
  unique_chars: number;
}

export interface SampleInfo {
  id: string;
  filename: string;
  image_url: string;
  detected_lines: number;
  extracted_glyphs_count: number;
  created_at: string;
}

export interface GlyphInfo {
  id: string;
  char: string;
  image_url: string;
  width: number;
  height: number;
  baseline_offset: number;
  advance_width: number;
  confidence: number;
  source: string;
}

export interface ProfileSummary {
  id: string;
  name: string;
  description: string;
  style_metrics: StyleMetrics;
  created_at: string;
  updated_at: string;
}

export interface ProfileDetail extends ProfileSummary {
  samples: SampleInfo[];
  glyph_coverage: Record<string, number>;
}

export interface PenStyle {
  id: string;
  label: string;
  role: string;
  color: string;
  mode: "ink" | "highlight";
  thickness_mult: number;
}

export interface TextSpan {
  text: string;
  pen_id: string;
  bold?: boolean;
  underline?: boolean;
  highlight?: boolean;
  highlight_color?: string;
}

export type BlockType =
  | "heading"
  | "subheading"
  | "paragraph"
  | "bullet"
  | "quote"
  | "important"
  | "spacer";

export interface ContentBlock {
  id: string;
  type: BlockType;
  spans: TextSpan[];
  indent_level: number;
}

export type PageStyle =
  | "ruled"
  | "college_ruled"
  | "grid"
  | "dotted"
  | "blank"
  | "vintage";

export interface RenderSettings {
  page_style: PageStyle;
  page_size: "a4" | "letter";
  handwriting_size: number;
  line_spacing: number;
  snap_to_lines: boolean;
  margin_top: number;
  margin_bottom: number;
  margin_left: number;
  margin_right: number;
  letter_spacing: number;
  word_spacing: number;
  natural_variation: number;
  ink_realism: number;
  show_header: boolean;
  header_title: string;
  header_date: string;
  show_page_numbers: boolean;
  pen_palette: PenStyle[];
  seed: number;
}

export interface RenderedPageInfo {
  page_number: number;
  image_url: string;
  width: number;
  height: number;
  blocks: ContentBlock[];
}

export interface AssignmentDetail {
  id: string;
  title: string;
  profile_id: string | null;
  source_type: string;
  source_filename: string;
  raw_text: string;
  blocks: ContentBlock[];
  settings: RenderSettings;
  pages: RenderedPageInfo[];
  page_count: number;
  created_at: string;
  updated_at: string;
}

export interface VisionConfig {
  mode: "auto" | "local_hf" | "ollama" | "api" | "paddle_only";
  hf_model_id: string;
  ollama_url: string;
  ollama_model: string;
  api_base_url: string;
  api_key: string;
  api_model: string;
  enable_qwen_for_samples: boolean;
  enable_qwen_for_assignments: boolean;
}

export interface VisionStatus {
  opencv_ready: boolean;
  paddleocr_ready: boolean;
  torch_available: boolean;
  cuda_available: boolean;
  gpu_name: string | null;
  qwen_hf_cached: boolean;
  ollama_qwen_model: string | null;
  api_configured: boolean;
  active_qwen_backend: string;
  models_dir: string;
  config: VisionConfig;
}

export const DEFAULT_RENDER_SETTINGS: RenderSettings = {
  page_style: "ruled",
  page_size: "a4",
  handwriting_size: 1.0,
  line_spacing: 1.0,
  snap_to_lines: true,
  margin_top: 22,
  margin_bottom: 18,
  margin_left: 24,
  margin_right: 14,
  letter_spacing: 0,
  word_spacing: 1.0,
  natural_variation: 0.85,
  ink_realism: 0.78,
  show_header: true,
  header_title: "",
  header_date: "",
  show_page_numbers: true,
  pen_palette: [
    {
      id: "black",
      label: "Black Pen",
      role: "Headings & Questions",
      color: "#18181B",
      mode: "ink",
      thickness_mult: 1.12,
    },
    {
      id: "blue",
      label: "Blue Pen",
      role: "Normal Body Text",
      color: "#163F94",
      mode: "ink",
      thickness_mult: 1.0,
    },
    {
      id: "red",
      label: "Red Pen",
      role: "Important Points",
      color: "#B91C1C",
      mode: "ink",
      thickness_mult: 1.05,
    },
    {
      id: "green",
      label: "Green Pen",
      role: "Highlights & Notes",
      color: "#15803D",
      mode: "ink",
      thickness_mult: 1.02,
    },
  ],
  seed: 42,
};
