import math
import random
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.schemas import ContentBlock, PenStyle, RenderSettings, RenderedPageInfo, TextSpan
from app.services.stroke_synth import synthesize_glyph_mask

# Page dimensions in millimeters
PAGE_SIZES_MM = {
    "a4": (210.0, 297.0),
    "letter": (215.9, 279.4),
}


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return (22, 63, 148)


def mm_to_px(mm: float, dpi: int) -> float:
    return (mm / 25.4) * dpi


class GlyphBank:
    """Loads extracted real handwriting glyphs for a profile and synthesizes missing chars on demand."""

    def __init__(self, glyph_rows: List[dict], style_metrics: dict, target_x_height: float, variation: float):
        self.style_metrics = style_metrics
        self.target_x_height = target_x_height
        self.variation = variation
        self.ref_x_height = max(14.0, float(style_metrics.get("x_height", 34.0)))
        self.scale_ratio = target_x_height / self.ref_x_height

        # char -> list of (alpha_float32, baseline_y_from_top, advance_width)
        self.real_glyphs: Dict[str, List[Tuple[np.ndarray, float, float]]] = {}
        self.synth_cache: Dict[Tuple[str, int], Tuple[np.ndarray, float, float]] = {}

        for row in glyph_rows:
            ch = row.get("char", "")
            p = Path(row.get("image_path", ""))
            if not ch or not p.exists():
                continue
            try:
                img = Image.open(p).convert("RGBA")
                arr = np.asarray(img)
                alpha = arr[:, :, 3].astype(np.float32) / 255.0
                gh, gw = alpha.shape
                if gh < 3 or gw < 2:
                    continue

                # Scale real glyph to target x-height while clamping abnormal outliers
                new_h = int(round(gh * self.scale_ratio))
                new_w = int(round(gw * self.scale_ratio))

                max_h = int(target_x_height * 2.35)
                min_h = max(4, int(target_x_height * 0.22))
                if new_h > max_h:
                    adj = max_h / new_h
                    new_h = max_h
                    new_w = max(3, int(round(new_w * adj)))
                elif new_h < min_h and ch not in ".,:;'\"-_":
                    adj = min_h / max(1, new_h)
                    new_h = min_h
                    new_w = max(3, int(round(new_w * adj)))

                new_w = max(2, new_w)
                new_h = max(2, new_h)
                if (new_w, new_h) != (gw, gh):
                    alpha_img = Image.fromarray((alpha * 255).astype(np.uint8), mode="L").resize(
                        (new_w, new_h), Image.Resampling.LANCZOS
                    )
                    alpha = np.asarray(alpha_img, dtype=np.float32) / 255.0

                desc_px = float(row.get("baseline_offset", 0.0)) * self.scale_ratio
                if desc_px == 0.0 and ch in "gjpqy,":
                    desc_px = new_h * 0.26
                elif ch in "'\"^*":
                    desc_px = -target_x_height * 0.65
                elif ch in "-=~":
                    desc_px = -target_x_height * 0.35

                baseline_from_top = float(new_h) - desc_px
                adv_mult = float(row.get("advance_width", 1.0))
                advance_w = max(float(new_w) * 0.96, target_x_height * 0.36) * adv_mult
                self.real_glyphs.setdefault(ch, []).append((alpha, baseline_from_top, advance_w))
            except Exception:
                continue

    def get_glyph(self, ch: str, rng: random.Random, bold: bool = False) -> Tuple[np.ndarray, float, float]:
        real_list = self.real_glyphs.get(ch)
        if real_list:
            # 88% pick real extracted glyph, or synthesize slight extra variety if only 1 sample exists
            alpha, base_y, adv = rng.choice(real_list)
            if bold:
                # Slightly thicken stroke for bold/headings
                k = max(1, int(round(self.target_x_height * 0.03)))
                alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
                alpha_img = Image.fromarray(alpha_u8, mode="L").filter(ImageFilter.MaxFilter(k * 2 + 1))
                alpha = np.asarray(alpha_img, dtype=np.float32) / 255.0
            return alpha, base_y, adv

        v_idx = rng.randint(0, 3)
        key = (ch, v_idx)
        if key not in self.synth_cache:
            self.synth_cache[key] = synthesize_glyph_mask(
                ch,
                self.style_metrics,
                target_x_height=self.target_x_height,
                variant_seed=v_idx * 101 + ord(ch),
                variation=self.variation,
            )
        alpha, base_y, adv = self.synth_cache[key]
        if bold:
            alpha = np.clip(alpha * 1.18, 0.0, 1.0)
        return alpha, base_y, adv


def create_paper_background(
    width_px: int,
    height_px: int,
    dpi: int,
    settings: RenderSettings,
    line_step_px: float,
    first_baseline_px: float,
    margin_left_px: float,
    margin_right_px: float,
    margin_top_px: float,
    margin_bottom_px: float,
    seed: int = 42,
) -> Image.Image:
    """Draw realistic paper background (Ruled, College Ruled, Grid, Dotted, Blank, Vintage)."""
    style = settings.page_style
    if style == "vintage":
        base_color = (247, 239, 220)
    elif style == "blank":
        base_color = (252, 252, 250)
    else:
        base_color = (253, 252, 248)

    img = Image.new("RGB", (width_px, height_px), base_color)

    # Add subtle natural paper fiber grain
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 2.2 if style == "vintage" else 1.2, (height_px, width_px, 1)).astype(np.float32)
    arr = np.clip(np.asarray(img, dtype=np.float32) + noise, 0, 255).astype(np.uint8)
    if style == "vintage":
        # Subtle warm edge vignette
        yy, xx = np.ogrid[:height_px, :width_px]
        cx, cy = width_px / 2.0, height_px / 2.0
        dist = ((xx - cx) / max(1.0, cx)) ** 2 + ((yy - cy) / max(1.0, cy)) ** 2
        vignette = np.clip(1.0 - dist * 0.06, 0.90, 1.0)[:, :, None]
        arr = np.clip(arr.astype(np.float32) * vignette, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")

    draw = ImageDraw.Draw(img)
    lw = max(1, int(round(dpi / 150.0)))

    if style in ("ruled", "college_ruled"):
        line_color = (182, 208, 236) if style == "ruled" else (190, 214, 238)
        margin_color = (229, 138, 138)
        top_rule_color = (165, 196, 229)

        # Horizontal ruled lines aligned with text baselines
        y = first_baseline_px
        bottom_limit = height_px - margin_bottom_px * 0.55
        first = True
        while y <= bottom_limit:
            iy = int(round(y))
            if first:
                draw.line([(0, iy), (width_px, iy)], fill=top_rule_color, width=lw + 1)
                first = False
            else:
                draw.line([(0, iy), (width_px, iy)], fill=line_color, width=lw)
            y += line_step_px

        # Vertical red margin line(s)
        mx = int(round(margin_left_px - mm_to_px(3.5, dpi)))
        if mx > 10:
            draw.line([(mx, 0), (mx, height_px)], fill=margin_color, width=lw)
            if style == "ruled":
                draw.line([(mx + max(2, lw * 2), 0), (mx + max(2, lw * 2), height_px)], fill=margin_color, width=lw)

    elif style == "grid":
        minor_step = max(8.0, mm_to_px(5.0, dpi))
        minor_col = (224, 234, 244)
        major_col = (196, 214, 234)
        x = margin_left_px % minor_step
        idx = 0
        while x < width_px:
            col = major_col if idx % 5 == 0 else minor_col
            draw.line([(int(round(x)), 0), (int(round(x)), height_px)], fill=col, width=lw)
            x += minor_step
            idx += 1
        y = first_baseline_px % minor_step
        idx = 0
        while y < height_px:
            col = major_col if idx % 5 == 0 else minor_col
            draw.line([(0, int(round(y))), (width_px, int(round(y)))], fill=col, width=lw)
            y += minor_step
            idx += 1

    elif style == "dotted":
        dot_step = max(10.0, mm_to_px(5.0, dpi))
        dot_col = (188, 196, 208)
        r = max(1, lw)
        y = margin_top_px
        while y < height_px - margin_bottom_px * 0.5:
            x = margin_left_px * 0.6
            while x < width_px - margin_right_px * 0.5:
                ix, iy = int(round(x)), int(round(y))
                draw.ellipse((ix - r, iy - r, ix + r, iy + r), fill=dot_col)
                x += dot_step
            y += dot_step

    return img


def _stamp_glyph(
    canvas_arr: np.ndarray,
    glyph_alpha: np.ndarray,
    x: int,
    y: int,
    ink_rgb: Tuple[int, int, int],
    ink_realism: float,
    rng: random.Random,
) -> None:
    """Alpha-composite an ink glyph onto RGB float32/uint8 canvas with realistic pen pressure."""
    gh, gw = glyph_alpha.shape
    ch, cw, _ = canvas_arr.shape

    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(cw, x + gw)
    y1 = min(ch, y + gh)
    if x0 >= x1 or y0 >= y1:
        return

    gx0 = x0 - x
    gy0 = y0 - y
    gx1 = gx0 + (x1 - x0)
    gy1 = gy0 + (y1 - y0)

    a = glyph_alpha[gy0:gy1, gx0:gx1]
    if ink_realism > 0.05:
        # Subtle ballpoint / gel ink density modulation across stroke
        ink_mod = 1.0 - rng.uniform(0.0, 0.14 * ink_realism)
        a = np.clip(a * ink_mod, 0.0, 1.0)

    a3 = a[:, :, None]
    fg = np.array(ink_rgb, dtype=np.float32)[None, None, :]
    bg = canvas_arr[y0:y1, x0:x1].astype(np.float32)
    # Multiply-like blend for realistic ink absorption into paper
    blended = bg * (1.0 - a3) + (fg * 0.92 + bg * 0.08) * a3
    canvas_arr[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)


def _draw_highlighter_band(
    canvas_arr: np.ndarray,
    x0: int,
    x1: int,
    baseline_y: float,
    x_height: float,
    hl_hex: str,
    rng: random.Random,
) -> None:
    """Draw a translucent organic marker sweep behind handwritten text."""
    ch, cw, _ = canvas_arr.shape
    y0 = max(0, int(round(baseline_y - x_height * 1.12 + rng.uniform(-1.5, 1.5))))
    y1 = min(ch, int(round(baseline_y + x_height * 0.28 + rng.uniform(-1.5, 1.5))))
    rx0 = max(0, x0 - 3)
    rx1 = min(cw, x1 + 3)
    if rx0 >= rx1 or y0 >= y1:
        return

    rgb = np.array(hex_to_rgb(hl_hex), dtype=np.float32)[None, None, :]
    region = canvas_arr[y0:y1, rx0:rx1].astype(np.float32)
    alpha = 0.38
    canvas_arr[y0:y1, rx0:rx1] = np.clip(region * (1.0 - alpha) + rgb * alpha, 0, 255).astype(np.uint8)


def _tokenize_block_words(block: ContentBlock) -> List[Tuple[str, TextSpan]]:
    """Split block spans into word/whitespace tokens preserving per-token TextSpan styling."""
    tokens: List[Tuple[str, TextSpan]] = []
    for sp in block.spans:
        parts = sp.text.split(" ")
        for idx, part in enumerate(parts):
            if part:
                tokens.append((part, sp))
            if idx < len(parts) - 1:
                tokens.append((" ", sp))
    return tokens


def render_assignment_pages(
    assignment_id: str,
    blocks: List[ContentBlock],
    settings: RenderSettings,
    glyph_rows: List[dict],
    style_metrics: dict,
    out_dir: Path,
    dpi: int = 150,
    page_prefix: str = "page",
) -> List[RenderedPageInfo]:
    """
    Layout and render all ContentBlocks into multi-page handwritten notebook images.
    Returns RenderedPageInfo list including the exact blocks placed on each page.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    w_mm, h_mm = PAGE_SIZES_MM.get(settings.page_size, PAGE_SIZES_MM["a4"])
    page_w = int(round(mm_to_px(w_mm, dpi)))
    page_h = int(round(mm_to_px(h_mm, dpi)))

    margin_top = mm_to_px(settings.margin_top, dpi)
    margin_bottom = mm_to_px(settings.margin_bottom, dpi)
    margin_left = mm_to_px(settings.margin_left, dpi)
    margin_right = mm_to_px(settings.margin_right, dpi)
    usable_w = max(100.0, page_w - margin_left - margin_right)

    # Base handwriting x-height at 150 dpi ~ 24 px (~4.0 mm) scaled by handwriting_size
    base_x_height = mm_to_px(4.1, dpi) * settings.handwriting_size
    base_line_step = mm_to_px(8.5, dpi) * settings.line_spacing
    if settings.snap_to_lines and settings.page_style in ("ruled", "college_ruled"):
        if settings.page_style == "college_ruled":
            base_line_step = mm_to_px(7.2, dpi) * max(0.82, min(1.35, settings.line_spacing))
        else:
            base_line_step = mm_to_px(8.5, dpi) * max(0.82, min(1.40, settings.line_spacing))

    bank = GlyphBank(glyph_rows, style_metrics, target_x_height=base_x_height, variation=settings.natural_variation)
    pen_map: Dict[str, PenStyle] = {p.id: p for p in settings.pen_palette}
    default_pen = settings.pen_palette[1] if len(settings.pen_palette) > 1 else settings.pen_palette[0]

    rng = random.Random(settings.seed)
    first_baseline = margin_top + base_line_step * 0.9
    max_baseline = page_h - margin_bottom

    # Track per-page rendered canvas & placed blocks
    pages_output: List[RenderedPageInfo] = []
    page_num = 1

    def start_new_page(p_num: int):
        bg = create_paper_background(
            page_w, page_h, dpi, settings,
            base_line_step, first_baseline,
            margin_left, margin_right, margin_top, margin_bottom,
            seed=settings.seed + p_num * 37,
        )
        arr = np.asarray(bg, dtype=np.uint8).copy()

        # Optional header title & date above first line
        if settings.show_header and (settings.header_title or settings.header_date):
            hdr_bank = GlyphBank(glyph_rows, style_metrics, target_x_height=base_x_height * 0.85, variation=settings.natural_variation)
            hdr_pen = pen_map.get("black", default_pen)
            hdr_rgb = hex_to_rgb(hdr_pen.color)
            hy = margin_top * 0.68
            hx = margin_left
            if settings.header_title:
                for ch in settings.header_title[:48]:
                    if ch == " ":
                        hx += base_x_height * 0.50
                        continue
                    ga, gby, gadv = hdr_bank.get_glyph(ch, rng, bold=True)
                    _stamp_glyph(arr, ga, int(round(hx)), int(round(hy - gby)), hdr_rgb, settings.ink_realism, rng)
                    hx += gadv * (1.0 + settings.letter_spacing)
            if settings.header_date:
                dx = page_w - margin_right - len(settings.header_date) * base_x_height * 0.55
                for ch in settings.header_date[:22]:
                    if ch == " ":
                        dx += base_x_height * 0.45
                        continue
                    ga, gby, gadv = hdr_bank.get_glyph(ch, rng, bold=False)
                    _stamp_glyph(arr, ga, int(round(dx)), int(round(hy - gby)), hdr_rgb, settings.ink_realism, rng)
                    dx += gadv * (1.0 + settings.letter_spacing)

        return arr, first_baseline, []

    def finalize_page(arr: np.ndarray, p_num: int, page_blocks: List[ContentBlock]) -> RenderedPageInfo:
        if settings.show_page_numbers:
            pn_text = f"- {p_num} -"
            pn_rgb = hex_to_rgb(pen_map.get("black", default_pen).color)
            px = page_w * 0.5 - len(pn_text) * base_x_height * 0.25
            py = page_h - margin_bottom * 0.45
            for ch in pn_text:
                if ch == " ":
                    px += base_x_height * 0.4
                    continue
                ga, gby, gadv = bank.get_glyph(ch, rng)
                _stamp_glyph(arr, ga, int(round(px)), int(round(py - gby)), pn_rgb, settings.ink_realism, rng)
                px += gadv

        img_out = Image.fromarray(arr, mode="RGB")
        filename = f"{page_prefix}_{p_num:03d}.png"
        out_path = out_dir / filename
        img_out.save(out_path, format="PNG", optimize=True)
        return RenderedPageInfo(
            page_number=p_num,
            image_url=f"/static/assignments/{assignment_id}/{filename}?v={settings.seed}_{p_num}_{rng.randint(100,999)}",
            width=page_w,
            height=page_h,
            blocks=page_blocks,
        )

    canvas_arr, cursor_y, cur_page_blocks = start_new_page(page_num)

    for block in blocks:
        if block.type == "spacer":
            cursor_y += base_line_step * 0.75
            cur_page_blocks.append(block)
            if cursor_y > max_baseline:
                pages_output.append(finalize_page(canvas_arr, page_num, cur_page_blocks))
                page_num += 1
                canvas_arr, cursor_y, cur_page_blocks = start_new_page(page_num)
            continue

        # Indentation & scale multiplier for headings
        indent_px = block.indent_level * mm_to_px(7.5, dpi)
        line_start_x = margin_left + indent_px
        line_max_x = margin_left + usable_w
        is_heading_block = block.type in ("heading", "subheading")
        scale_mult = 1.18 if block.type == "heading" else (1.07 if block.type == "subheading" else 1.0)

        tokens = _tokenize_block_words(block)
        if not tokens:
            continue

        # Word-wrap tokens into visual lines
        wrapped_lines: List[List[Tuple[str, TextSpan]]] = [[]]
        cur_x = line_start_x
        space_w = base_x_height * 0.48 * settings.word_spacing * scale_mult

        for word, sp in tokens:
            if word == " ":
                if wrapped_lines[-1]:
                    cur_x += space_w
                    wrapped_lines[-1].append((word, sp))
                continue

            # Measure word width using glyph bank
            word_w = 0.0
            for ch in word:
                _, _, adv = bank.get_glyph(ch, rng, bold=(sp.bold or is_heading_block))
                word_w += adv * scale_mult * (1.0 + settings.letter_spacing)

            if wrapped_lines[-1] and cur_x + word_w > line_max_x:
                # Trim trailing space
                if wrapped_lines[-1] and wrapped_lines[-1][-1][0] == " ":
                    wrapped_lines[-1].pop()
                wrapped_lines.append([(word, sp)])
                cur_x = line_start_x + word_w
            else:
                wrapped_lines[-1].append((word, sp))
                cur_x += word_w

        # Add block to current page (if entire block overflows on line 1, start new page)
        if cursor_y > max_baseline:
            pages_output.append(finalize_page(canvas_arr, page_num, cur_page_blocks))
            page_num += 1
            canvas_arr, cursor_y, cur_page_blocks = start_new_page(page_num)

        cur_page_blocks.append(block)

        for l_idx, line_tokens in enumerate(wrapped_lines):
            if cursor_y > max_baseline:
                pages_output.append(finalize_page(canvas_arr, page_num, cur_page_blocks))
                page_num += 1
                canvas_arr, cursor_y, cur_page_blocks = start_new_page(page_num)
                cur_page_blocks.append(ContentBlock(id=block.id, type=block.type, spans=block.spans, indent_level=block.indent_level))

            # Subtle per-line baseline drift & left-margin human wobble
            var = settings.natural_variation
            px = line_start_x + rng.uniform(-2.0, 2.5) * var
            line_drift_y = rng.uniform(-1.2, 1.2) * var

            for word, sp in line_tokens:
                if word == " ":
                    px += space_w * rng.uniform(0.88, 1.15)
                    continue

                pen = pen_map.get(sp.pen_id, default_pen)
                ink_rgb = hex_to_rgb(pen.color)
                word_start_x = int(round(px))
                char_positions: List[Tuple[np.ndarray, int, int]] = []

                for ch in word:
                    ga, gby, gadv = bank.get_glyph(ch, rng, bold=(sp.bold or is_heading_block))
                    if scale_mult != 1.0:
                        nh = max(2, int(round(ga.shape[0] * scale_mult)))
                        nw = max(2, int(round(ga.shape[1] * scale_mult)))
                        ga_img = Image.fromarray((ga * 255).astype(np.uint8), mode="L").resize((nw, nh), Image.Resampling.LANCZOS)
                        ga = np.asarray(ga_img, dtype=np.float32) / 255.0
                        gby *= scale_mult
                        gadv *= scale_mult

                    # Micro baseline wobble per character
                    jitter_y = rng.uniform(-1.3, 1.3) * var * (base_x_height / 24.0)
                    char_positions.append((ga, int(round(px)), int(round(cursor_y + line_drift_y + jitter_y - gby))))
                    px += gadv * (1.0 + settings.letter_spacing) * rng.uniform(0.96, 1.04)

                word_end_x = int(round(px))

                # Draw highlighter background first if pen mode is highlight or span.highlight
                if sp.highlight or pen.mode == "highlight":
                    hl_col = sp.highlight_color if sp.highlight else pen.color
                    _draw_highlighter_band(canvas_arr, word_start_x, word_end_x, cursor_y + line_drift_y, base_x_height * scale_mult, hl_col, rng)

                # Stamp ink glyphs
                for ga, gx, gy in char_positions:
                    _stamp_glyph(canvas_arr, ga, gx, gy, ink_rgb, settings.ink_realism, rng)

                # Optional underline for headings or underlined spans
                if sp.underline or block.type == "heading":
                    uy = int(round(cursor_y + line_drift_y + base_x_height * 0.14))
                    if 0 <= uy < page_h:
                        draw = ImageDraw.Draw(Image.fromarray(canvas_arr))
                        # Draw directly onto array slice for speed
                        ux0 = max(0, word_start_x)
                        ux1 = min(page_w, word_end_x)
                        if ux1 > ux0:
                            lw = max(1, int(round(dpi / 140.0)))
                            canvas_arr[uy:min(page_h, uy + lw), ux0:ux1] = np.array(ink_rgb, dtype=np.uint8)

            cursor_y += base_line_step

        if block.type == "heading":
            cursor_y += base_line_step * 0.25

    pages_output.append(finalize_page(canvas_arr, page_num, cur_page_blocks))
    return pages_output


def export_assignment_pdf(
    assignment_id: str,
    blocks: List[ContentBlock],
    settings: RenderSettings,
    glyph_rows: List[dict],
    style_metrics: dict,
    export_dir: Path,
    dpi: int = 300,
) -> Path:
    """Render all pages at print-quality 300 DPI and compile into a crisp multi-page PDF."""
    export_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = export_dir / f"{assignment_id}_pdf_pages"
    pages = render_assignment_pages(
        assignment_id, blocks, settings, glyph_rows, style_metrics,
        out_dir=tmp_dir, dpi=dpi, page_prefix="print_page"
    )

    pdf_path = export_dir / f"handwrite_{assignment_id}.pdf"
    pil_pages = []
    for p in pages:
        fname = p.image_url.split("?")[0].split("/")[-1]
        img = Image.open(tmp_dir / fname).convert("RGB")
        pil_pages.append(img)

    if not pil_pages:
        raise ValueError("No pages to export.")

    pil_pages[0].save(
        str(pdf_path),
        "PDF",
        resolution=float(dpi),
        save_all=True,
        append_images=pil_pages[1:],
    )
    return pdf_path


def export_assignment_images_zip(
    assignment_id: str,
    blocks: List[ContentBlock],
    settings: RenderSettings,
    glyph_rows: List[dict],
    style_metrics: dict,
    export_dir: Path,
    dpi: int = 300,
) -> Path:
    """Render all pages at 300 DPI and bundle into a downloadable ZIP of PNG images."""
    export_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = export_dir / f"{assignment_id}_img_pages"
    pages = render_assignment_pages(
        assignment_id, blocks, settings, glyph_rows, style_metrics,
        out_dir=tmp_dir, dpi=dpi, page_prefix="page"
    )
    zip_path = export_dir / f"handwrite_{assignment_id}_pages.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in pages:
            fname = p.image_url.split("?")[0].split("/")[-1]
            zf.write(tmp_dir / fname, arcname=fname)
    return zip_path
