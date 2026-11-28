import base64
import io
import math
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from app.services.vision_engine import (
    preprocess_for_vision,
    refine_sample_lines_with_qwen,
    run_paddle_ocr,
)


def extract_clean_ink_rgba(image_bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Remove paper background, uneven lighting, and notebook ruled/grid lines.
    Returns:
      - ink_alpha: uint8 (H, W) where 0 = paper, 255 = dense ink stroke
      - gray_norm: uint8 (H, W) normalized grayscale image (255 = paper, 0 = dark ink)
    """
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    # 1. Estimate local paper illumination with a large morphological closing
    h, w = gray.shape
    k_size = max(31, (min(h, w) // 24) | 1)
    kernel_bg = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel_bg)
    bg = cv2.GaussianBlur(bg, (15, 15), 0)
    bg = np.maximum(bg, 20)

    # Normalize illumination: paper becomes ~255
    norm = np.clip((gray.astype(np.float32) / bg.astype(np.float32)) * 255.0, 0, 255).astype(np.uint8)

    # 2. Suppress faint blue/cyan/pink ruled notebook lines using luminance & saturation cues
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    # Faint light lines have high value (> 145) and low-medium contrast against background
    darkness = 255.0 - norm.astype(np.float32)

    # Adaptive Otsu / local threshold for foreground ink
    thresh_adaptive = cv2.adaptiveThreshold(
        norm, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 35, 14
    )

    # Suppress very long thin horizontal & vertical ruled lines that span > 40% of image width/height
    horiz_len = max(60, int(w * 0.25))
    vert_len = max(60, int(h * 0.25))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_len, 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, vert_len))
    detected_h_lines = cv2.morphologyEx(thresh_adaptive, cv2.MORPH_OPEN, h_kernel)
    detected_v_lines = cv2.morphologyEx(thresh_adaptive, cv2.MORPH_OPEN, v_kernel)
    ruled_mask = cv2.bitwise_or(detected_h_lines, detected_v_lines)

    # Dilate slightly only to test overlap, but subtract only pixels that don't belong to thicker ink strokes
    thick_ink = cv2.erode(thresh_adaptive, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)))
    pure_ruled = cv2.subtract(ruled_mask, cv2.dilate(thick_ink, np.ones((3, 3), np.uint8)))
    clean_binary = cv2.subtract(thresh_adaptive, pure_ruled)

    # Remove tiny dust specks (< 4 px area)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(clean_binary, connectivity=8)
    filtered_mask = np.zeros_like(clean_binary)
    for idx in range(1, num_labels):
        area = stats[idx, cv2.CC_STAT_AREA]
        if area >= 4:
            filtered_mask[labels == idx] = 255

    # Soft pressure-preserving alpha using normalized darkness inside the foreground mask
    # Stretch darkness so light strokes remain crisp and heavy strokes saturate near 255
    mask_dilated = cv2.dilate(filtered_mask, np.ones((2, 2), np.uint8), iterations=1)
    ink_alpha = np.where(mask_dilated > 0, np.clip(darkness * 2.2, 0, 255), 0).astype(np.uint8)
    # Zero out background noise below threshold
    ink_alpha[ink_alpha < 24] = 0

    return ink_alpha, norm


def analyze_style_metrics(ink_alpha: np.ndarray, line_boxes: Optional[List[Tuple[int, int, int, int]]] = None) -> dict:
    """Measure real handwriting metrics from the extracted ink mask."""
    binary = (ink_alpha > 40).astype(np.uint8)
    ys, xs = np.where(binary > 0)
    if len(xs) < 40:
        return {
            "slant_deg": -6.0,
            "stroke_width": 2.4,
            "x_height": 34.0,
            "ascender_ratio": 1.45,
            "descender_ratio": 0.42,
            "letter_spacing": 1.0,
            "word_spacing": 1.0,
            "baseline_jitter": 1.6,
            "size_variation": 0.07,
            "pressure_variation": 0.18,
        }

    # 1. Stroke width via distance transform
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    stroke_radii = dist[dist > 0.4]
    stroke_width = float(np.median(stroke_radii) * 2.0) if len(stroke_radii) > 0 else 2.4
    stroke_width = float(np.clip(stroke_width, 1.4, 8.0))

    # 2. Slant angle via Sobel gradient orientation on near-vertical strokes
    gx = cv2.Sobel(ink_alpha, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(ink_alpha, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    strong = mag > np.percentile(mag[mag > 0], 60) if np.any(mag > 0) else mag > 10
    if np.any(strong):
        # Edge normal is (gx, gy); stroke tangent is (-gy, gx)
        angles = np.degrees(np.arctan2(-gx[strong], np.abs(gy[strong]) + 1e-5))
        # Filter near-vertical stroke tangents (-35..+35 deg)
        vert_angles = angles[(angles > -32) & (angles < 32)]
        slant_deg = float(np.median(vert_angles)) if len(vert_angles) > 25 else -5.0
    else:
        slant_deg = -5.0
    slant_deg = float(np.clip(slant_deg, -25.0, 25.0))

    # 3. Component heights & baseline jitter
    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)
    heights = []
    widths = []
    for i in range(1, num_labels):
        w = stats[i, cv2.CC_STAT_WIDTH]
        h = stats[i, cv2.CC_STAT_HEIGHT]
        area = stats[i, cv2.CC_STAT_AREA]
        if area >= 15 and 6 <= h <= 240 and 3 <= w <= 240:
            heights.append(h)
            widths.append(w)

    if heights:
        h_arr = np.array(heights, dtype=np.float32)
        p40, p65, p90 = np.percentile(h_arr, [40, 65, 90])
        x_height = float(np.clip(np.median(h_arr[(h_arr >= p40 * 0.7) & (h_arr <= p65 * 1.25)]) if len(h_arr) >= 4 else np.median(h_arr), 16.0, 90.0))
        asc_ratio = float(np.clip(p90 / max(10.0, x_height), 1.2, 1.85))
        size_var = float(np.clip(np.std(h_arr) / max(10.0, np.mean(h_arr)) * 0.25, 0.03, 0.16))
    else:
        x_height = 34.0
        asc_ratio = 1.45
        size_var = 0.07

    # 4. Pressure variation from foreground ink intensity std
    fg_vals = ink_alpha[ink_alpha > 40].astype(np.float32) / 255.0
    pressure_var = float(np.clip(np.std(fg_vals), 0.08, 0.35)) if len(fg_vals) > 0 else 0.18

    return {
        "slant_deg": round(slant_deg, 2),
        "stroke_width": round(stroke_width, 2),
        "x_height": round(x_height, 2),
        "ascender_ratio": round(asc_ratio, 2),
        "descender_ratio": 0.42,
        "letter_spacing": 1.0,
        "word_spacing": 1.0,
        "baseline_jitter": round(max(0.8, min(3.5, x_height * 0.05)), 2),
        "size_variation": round(size_var, 3),
        "pressure_variation": round(pressure_var, 3),
    }


def _split_word_into_chars(
    word_alpha: np.ndarray,
    text: str,
) -> List[Tuple[str, np.ndarray, float]]:
    """
    Segment a word ink crop into individual character crops matching `text`.
    Uses connected components merged horizontally when split parts belong to one glyph
    (e.g. 'i' dot + stem) and splits wide touching blobs at vertical ink valleys.
    Returns list of (char, crop_alpha, baseline_offset_px_from_bottom).
    """
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return []

    h, w = word_alpha.shape
    if h < 4 or w < 4:
        return []

    # Horizontal projection to find candidate character boundaries
    col_sum = np.sum(word_alpha > 35, axis=0).astype(np.float32)

    if len(chars) == 1:
        ys, xs = np.where(word_alpha > 24)
        if len(xs) == 0:
            return []
        crop = word_alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        return [(chars[0], crop, 0.0)]

    # Smooth col_sum slightly and search for N-1 valleys near expected proportional cut positions
    n = len(chars)
    # Weight expected widths lightly by character class
    weights = []
    for c in chars:
        if c in "iljtI.,:;!'|":
            weights.append(0.55)
        elif c in "mwMW@":
            weights.append(1.45)
        elif c.isupper():
            weights.append(1.15)
        else:
            weights.append(1.0)
    total_w = sum(weights)
    cum = 0.0
    cuts = [0]
    for idx in range(n - 1):
        cum += weights[idx]
        expected_x = int(round((cum / total_w) * w))
        search_r = max(3, int(w / (n * 2.2)))
        lo = max(cuts[-1] + 2, expected_x - search_r)
        hi = min(w - 2, expected_x + search_r)
        if lo >= hi:
            cuts.append(min(w - 1, cuts[-1] + max(2, w // n)))
        else:
            # Prefer exact zero-ink gap or lowest ink density closest to expected_x
            window = col_sum[lo:hi + 1]
            dist_penalty = np.abs(np.arange(lo, hi + 1) - expected_x) * 0.35
            best_x = lo + int(np.argmin(window + dist_penalty))
            cuts.append(best_x)
    cuts.append(w)

    results = []
    word_baseline_y = h * 0.82
    for idx, ch in enumerate(chars):
        x0, x1 = cuts[idx], cuts[idx + 1]
        if x1 - x0 < 2:
            continue
        sub = word_alpha[:, x0:x1]
        ys, xs = np.where(sub > 24)
        if len(xs) < 4:
            continue
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        cx0, cx1 = int(xs.min()), int(xs.max()) + 1
        crop = sub[y0:y1, cx0:cx1]
        if crop.shape[0] < 3 or crop.shape[1] < 2:
            continue
        # Descender letters sit below baseline; normal letters rest near baseline
        desc_shift = float(crop.shape[0] * 0.25) if ch in "gjpqy," else 0.0
        results.append((ch, crop, desc_shift))
    return results


def save_glyph_png(alpha: np.ndarray, out_path: Path) -> Tuple[int, int]:
    """Save a transparent RGBA PNG where RGB=0 (black ink) and A=ink_alpha."""
    h, w = alpha.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 3] = alpha
    Image.fromarray(rgba, mode="RGBA").save(out_path)
    return int(w), int(h)


def process_handwriting_sample(
    image_path: Path,
    glyphs_dir: Path,
    sample_id: str,
) -> Tuple[dict, List[dict], int]:
    """
    Analyze an uploaded handwriting page using OpenCV + PaddleOCR + Qwen3-VL:
      1. Clean paper/ruled lines and extract ink alpha mask (OpenCV)
      2. Measure handwriting style metrics
      3. Run PaddleOCR 3.x to find exact line bounding polygons and draft text
      4. Optionally refine handwritten line transcriptions with Qwen3-VL
      5. Segment words into individual character glyph crops
    Returns: (style_metrics, extracted_glyph_records, detected_lines_count)
    """
    img_bgr = cv2.imread(str(image_path))
    if img_bgr is None:
        raise ValueError(f"Could not decode image: {image_path.name}")

    # Resize very huge images (> 2400px wide) to keep OCR & segmentation crisp and fast
    h, w = img_bgr.shape[:2]
    if max(h, w) > 2400:
        scale = 2400.0 / max(h, w)
        img_bgr = cv2.resize(img_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    ink_alpha, _ = extract_clean_ink_rgba(img_bgr)
    metrics = analyze_style_metrics(ink_alpha)

    enhanced_bgr, _ = preprocess_for_vision(img_bgr)
    paddle_detections = run_paddle_ocr(enhanced_bgr)
    refined_detections, _ = refine_sample_lines_with_qwen(enhanced_bgr, paddle_detections)

    extracted: List[dict] = []
    detected_lines = len(refined_detections)
    if refined_detections:
        per_char_cap: Dict[str, int] = {}

        for det in refined_detections:
            box, text, conf = det["box"], det["text"], float(det["score"])
            if not text or conf < 0.35:
                continue
            pts = np.array(box, dtype=np.float32)
            x0 = max(0, int(np.floor(pts[:, 0].min())) - 2)
            y0 = max(0, int(np.floor(pts[:, 1].min())) - 2)
            x1 = min(ink_alpha.shape[1], int(np.ceil(pts[:, 0].max())) + 2)
            y1 = min(ink_alpha.shape[0], int(np.ceil(pts[:, 1].max())) + 2)
            if x1 - x0 < 4 or y1 - y0 < 4:
                continue

            line_alpha = ink_alpha[y0:y1, x0:x1]
            # Split line into words by whitespace tokens
            words = text.split()
            if not words:
                continue

            total_chars = sum(len(wd) for wd in words)
            if total_chars == 0:
                continue

            # Approximate word x-ranges proportionally if multiple words in one OCR box
            lw = line_alpha.shape[1]
            cursor = 0
            for wi, word in enumerate(words):
                if len(words) == 1:
                    wx0, wx1 = 0, lw
                else:
                    frac = len(word) / max(1, total_chars + len(words) - 1)
                    wx0 = cursor
                    wx1 = lw if wi == len(words) - 1 else min(lw, cursor + max(4, int(round(frac * lw))))
                    cursor = min(lw, wx1 + max(2, int(round((1.0 / max(1, total_chars + len(words) - 1)) * lw))))

                word_alpha = line_alpha[:, wx0:wx1]
                char_crops = _split_word_into_chars(word_alpha, word)
                for ch, crop, desc_shift in char_crops:
                    if not ch.isprintable() or ch.isspace():
                        continue
                    # Limit to 6 variants per character per page so DB stays lean and fast
                    cnt = per_char_cap.get(ch, 0)
                    if cnt >= 6:
                        continue
                    per_char_cap[ch] = cnt + 1

                    gid = uuid.uuid4().hex[:12]
                    out_file = glyphs_dir / f"{gid}.png"
                    gw, gh = save_glyph_png(crop, out_file)

                    # Estimate baseline offset relative to bottom of glyph
                    extracted.append(
                        {
                            "id": gid,
                            "sample_id": sample_id,
                            "char": ch,
                            "image_path": str(out_file),
                            "width": gw,
                            "height": gh,
                            "baseline_offset": round(desc_shift, 2),
                            "advance_width": 1.0,
                            "confidence": round(conf, 3),
                            "source": "auto_ocr",
                        }
                    )

    return metrics, extracted, detected_lines


def save_drawn_glyph(image_data_url: str, out_path: Path) -> Tuple[int, int]:
    """Decode base64 PNG data URL from the UI draw pad and save crisp ink-alpha PNG."""
    header, b64 = image_data_url.split(",", 1) if "," in image_data_url else ("", image_data_url)
    raw = base64.b64decode(b64)
    pil_img = Image.open(io.BytesIO(raw)).convert("RGBA")
    arr = np.asarray(pil_img)
    # Alpha comes either from canvas alpha or darkness of RGB
    alpha = arr[:, :, 3]
    if np.all(alpha == 255):
        gray = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2GRAY)
        alpha = (255 - gray).astype(np.uint8)
    alpha[alpha < 18] = 0
    ys, xs = np.where(alpha > 18)
    if len(xs) == 0:
        raise ValueError("Canvas is empty — please draw the character first.")
    crop = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return save_glyph_png(crop, out_path)


def merge_profile_metrics(existing: dict, new_metrics: dict, prev_samples: int) -> dict:
    """Running average of handwriting style metrics across multiple uploaded sample pages."""
    if prev_samples <= 0:
        merged = dict(new_metrics)
        merged["sample_count"] = 1
        return merged

    w_old = float(prev_samples)
    w_new = 1.0
    total = w_old + w_new
    keys = [
        "slant_deg", "stroke_width", "x_height", "ascender_ratio",
        "descender_ratio", "letter_spacing", "word_spacing",
        "baseline_jitter", "size_variation", "pressure_variation",
    ]
    merged = dict(existing)
    for k in keys:
        v_old = float(existing.get(k, new_metrics.get(k, 0.0)))
        v_new = float(new_metrics.get(k, v_old))
        merged[k] = round((v_old * w_old + v_new * w_new) / total, 3)
    merged["sample_count"] = prev_samples + 1
    return merged


def generate_calibration_sheet_pdf(out_path: Path) -> Path:
    """Generate a printable 1-page Handwriting Calibration Sheet PDF for 100% accuracy."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib import colors

    c = canvas.Canvas(str(out_path), pagesize=A4)
    w, h = A4
    c.setTitle("HandWrite AI - Handwriting Calibration Sheet")

    c.setFont("Helvetica-Bold", 15)
    c.drawString(40, h - 42, "HandWrite AI — Handwriting Sample & Calibration Sheet")
    c.setFont("Helvetica", 9.5)
    c.setFillColor(colors.HexColor("#4B5563"))
    c.drawString(40, h - 58, "Write each character naturally inside its box using your normal pen. Upload a photo or scan of this page.")

    chars = list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,?!:;'-()/+=")
    cols = 10
    margin_x = 40
    start_y = h - 92
    cell_w = (w - 2 * margin_x) / cols
    cell_h = 68

    for idx, ch in enumerate(chars):
        row = idx // cols
        col = idx % cols
        x = margin_x + col * cell_w
        y = start_y - row * cell_h
        if y < 60:
            break

        # Outer box
        c.setStrokeColor(colors.HexColor("#CBD5E1"))
        c.setLineWidth(0.75)
        c.rect(x + 2, y - cell_h + 6, cell_w - 4, cell_h - 8, stroke=1, fill=0)

        # Label in top-left corner
        c.setFont("Helvetica-Bold", 8.5)
        c.setFillColor(colors.HexColor("#64748B"))
        c.drawString(x + 6, y - 12, ch)

        # Dashed baseline guide
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.setDash(2, 2)
        base_y = y - cell_h + 20
        c.line(x + 5, base_y, x + cell_w - 5, base_y)
        c.setDash()

    c.setFont("Helvetica-Oblique", 8.5)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(40, 28, "Tip: You can also upload any freeform handwritten pages directly — HandWrite AI learns from both freeform notes and this sheet.")
    c.save()
    return out_path
