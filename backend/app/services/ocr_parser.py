import re
import uuid
from pathlib import Path
from typing import List, Tuple

import cv2
import fitz  # PyMuPDF
from docx import Document

from app.schemas import ContentBlock, TextSpan
from app.services.ink_extractor import get_ocr_engine

TAG_PATTERN = re.compile(
    r"(\[(black|blue|red|green|hl|highlight)\](.*?)\[/\2\]|\*\*(.+?)\*\*|==(.+?)==)",
    re.DOTALL | re.IGNORECASE,
)


def _new_block_id() -> str:
    return uuid.uuid4().hex[:10]


def parse_inline_spans(text: str, default_pen: str = "blue", default_highlight: bool = False) -> List[TextSpan]:
    """Parse inline semantic tags like **red**, ==highlight==, [black]...[/black], etc."""
    spans: List[TextSpan] = []
    pos = 0
    for m in TAG_PATTERN.finditer(text):
        if m.start() > pos:
            chunk = text[pos:m.start()]
            if chunk:
                spans.append(TextSpan(text=chunk, pen_id=default_pen, highlight=default_highlight))

        if m.group(2) is not None:
            tag = m.group(2).lower()
            inner = m.group(3) or ""
            if tag in ("hl", "highlight"):
                spans.append(TextSpan(text=inner, pen_id="green", highlight=True, highlight_color="#FEF08A"))
            else:
                spans.append(TextSpan(text=inner, pen_id=tag, highlight=(tag == "green" and default_highlight)))
        elif m.group(4) is not None:
            # **important** -> Red pen
            spans.append(TextSpan(text=m.group(4), pen_id="red", bold=True))
        elif m.group(5) is not None:
            # ==highlight== -> Green pen + soft marker highlight
            spans.append(TextSpan(text=m.group(5), pen_id="green", highlight=True, highlight_color="#DCFCE7"))
        pos = m.end()

    if pos < len(text):
        tail = text[pos:]
        if tail:
            spans.append(TextSpan(text=tail, pen_id=default_pen, highlight=default_highlight))

    if not spans:
        spans.append(TextSpan(text=text, pen_id=default_pen, highlight=default_highlight))
    return spans


def _is_question_or_heading(line: str) -> bool:
    stripped = line.strip()
    if re.match(r"^(Q\s*\d+[\.\):]|Question\s+\d+|Chapter\s+\d+|Unit\s+\d+|Part\s+[A-Z0-9]+|Section\s+\d+)", stripped, re.I):
        return True
    if re.match(r"^\d+[\.\)]\s+[A-Z]", stripped) and len(stripped) < 95:
        return True
    if len(stripped) <= 65 and stripped.isupper() and any(c.isalpha() for c in stripped):
        return True
    return False


def _is_important_line(line: str) -> bool:
    stripped = line.strip()
    return bool(re.match(r"^(Important|Note|Key\s*Point|Warning|Remember|Definition|Theorem|Formula)\s*[:\-]", stripped, re.I))


def _is_highlight_line(line: str) -> bool:
    stripped = line.strip()
    return bool(re.match(r"^(Example|Tip|Summary|Takeaway|Highlight|Hint|Answer|Solution)\s*[:\-]", stripped, re.I))


def parse_text_to_blocks(raw_text: str) -> List[ContentBlock]:
    """Convert raw pasted or extracted text into color-coded semantic ContentBlocks."""
    blocks: List[ContentBlock] = []
    lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    for line in lines:
        stripped = line.strip()
        if not stripped:
            blocks.append(ContentBlock(id=_new_block_id(), type="spacer", spans=[TextSpan(text="", pen_id="blue")]))
            continue

        # Markdown headings -> Black pen
        if stripped.startswith("# "):
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="heading",
                    spans=parse_inline_spans(stripped[2:].strip(), default_pen="black"),
                )
            )
        elif stripped.startswith("## ") or stripped.startswith("### "):
            content = stripped.lstrip("#").strip()
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="subheading",
                    spans=parse_inline_spans(content, default_pen="black"),
                )
            )
        elif re.match(r"^[-*•]\s+", stripped):
            content = "• " + re.sub(r"^[-*•]\s+", "", stripped)
            default_pen = "red" if _is_important_line(content[2:]) else ("green" if _is_highlight_line(content[2:]) else "blue")
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="bullet",
                    indent_level=1,
                    spans=parse_inline_spans(content, default_pen=default_pen),
                )
            )
        elif _is_question_or_heading(stripped):
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="subheading",
                    spans=parse_inline_spans(stripped, default_pen="black"),
                )
            )
        elif _is_important_line(stripped):
            # Prefix label in red, rest in red or tagged
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="important",
                    spans=parse_inline_spans(stripped, default_pen="red"),
                )
            )
        elif _is_highlight_line(stripped):
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="quote",
                    spans=parse_inline_spans(stripped, default_pen="green", default_highlight=True),
                )
            )
        else:
            blocks.append(
                ContentBlock(
                    id=_new_block_id(),
                    type="paragraph",
                    spans=parse_inline_spans(stripped, default_pen="blue"),
                )
            )

    # Collapse multiple consecutive spacers
    cleaned: List[ContentBlock] = []
    for b in blocks:
        if b.type == "spacer" and (not cleaned or cleaned[-1].type == "spacer"):
            continue
        cleaned.append(b)
    if cleaned and cleaned[-1].type == "spacer":
        cleaned.pop()
    return cleaned


def parse_pdf_to_blocks(pdf_path: Path) -> Tuple[str, List[ContentBlock]]:
    """Extract text & semantic headings/importance from PDF (with OCR fallback for scanned PDFs)."""
    doc = fitz.open(str(pdf_path))
    blocks: List[ContentBlock] = []
    raw_lines: List[str] = []

    for page in doc:
        page_dict = page.get_text("dict")
        text_blocks = [b for b in page_dict.get("blocks", []) if b.get("type") == 0]

        if not text_blocks or len(page.get_text("text").strip()) < 15:
            # Scanned PDF page -> render & run OCR
            pix = page.get_pixmap(dpi=200)
            import numpy as np
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
            elif pix.n == 3:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            ocr = get_ocr_engine()
            res, _ = ocr(arr)
            if res:
                res_sorted = sorted(res, key=lambda r: (min(pt[1] for pt in r[0]), min(pt[0] for pt in r[0])))
                for item in res_sorted:
                    line_txt = item[1].strip()
                    if line_txt:
                        raw_lines.append(line_txt)
                        blocks.extend(parse_text_to_blocks(line_txt))
            continue

        # Collect median body font size on page
        sizes = []
        for tb in text_blocks:
            for ln in tb.get("lines", []):
                for sp in ln.get("spans", []):
                    if sp.get("text", "").strip():
                        sizes.append(sp.get("size", 11.0))
        body_size = sorted(sizes)[len(sizes) // 2] if sizes else 11.0

        for tb in text_blocks:
            for ln in tb.get("lines", []):
                ln_spans: List[TextSpan] = []
                line_texts: List[str] = []
                max_sz = 0.0
                for sp in ln.get("spans", []):
                    txt = sp.get("text", "")
                    if not txt:
                        continue
                    sz = float(sp.get("size", body_size))
                    max_sz = max(max_sz, sz)
                    flags = int(sp.get("flags", 0))
                    is_bold = bool(flags & 16)
                    color_int = int(sp.get("color", 0))
                    r = (color_int >> 16) & 255
                    g = (color_int >> 8) & 255
                    b = color_int & 255

                    pen = "blue"
                    hl = False
                    if sz >= body_size * 1.18:
                        pen = "black"
                    elif r > 150 and g < 90 and b < 90:
                        pen = "red"
                    elif g > 120 and r < 95 and b < 95:
                        pen = "green"
                        hl = True
                    elif is_bold and sz < body_size * 1.15:
                        pen = "red"

                    ln_spans.append(TextSpan(text=txt, pen_id=pen, bold=is_bold, highlight=hl))
                    line_texts.append(txt)

                full_line = "".join(line_texts).strip()
                if not full_line:
                    continue
                raw_lines.append(full_line)

                b_type = "paragraph"
                if max_sz >= body_size * 1.32:
                    b_type = "heading"
                    ln_spans = [TextSpan(text=s.text, pen_id="black", bold=True) for s in ln_spans]
                elif max_sz >= body_size * 1.15 or _is_question_or_heading(full_line):
                    b_type = "subheading"
                    ln_spans = [TextSpan(text=s.text, pen_id="black", bold=True) for s in ln_spans]
                elif _is_important_line(full_line):
                    b_type = "important"
                    ln_spans = [TextSpan(text=s.text, pen_id="red", bold=s.bold) for s in ln_spans]
                elif _is_highlight_line(full_line):
                    b_type = "quote"
                    ln_spans = [TextSpan(text=s.text, pen_id="green", highlight=True, highlight_color="#DCFCE7") for s in ln_spans]
                elif re.match(r"^[-*•]\s+", full_line):
                    b_type = "bullet"

                blocks.append(ContentBlock(id=_new_block_id(), type=b_type, spans=ln_spans, indent_level=1 if b_type == "bullet" else 0))

            blocks.append(ContentBlock(id=_new_block_id(), type="spacer", spans=[TextSpan(text="", pen_id="blue")]))

    doc.close()
    raw_text = "\n".join(raw_lines)
    if not blocks:
        return raw_text, parse_text_to_blocks(raw_text)
    if blocks and blocks[-1].type == "spacer":
        blocks.pop()
    return raw_text, blocks


def parse_docx_to_blocks(docx_path: Path) -> Tuple[str, List[ContentBlock]]:
    """Extract paragraphs, headings, bullets, bold (red) & highlighted (green) runs from DOCX."""
    doc = Document(str(docx_path))
    blocks: List[ContentBlock] = []
    raw_lines: List[str] = []

    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            if blocks and blocks[-1].type != "spacer":
                blocks.append(ContentBlock(id=_new_block_id(), type="spacer", spans=[TextSpan(text="", pen_id="blue")]))
            continue

        raw_lines.append(txt)
        style_name = (para.style.name or "").lower() if para.style else ""

        if "heading 1" in style_name or "title" in style_name:
            blocks.append(ContentBlock(id=_new_block_id(), type="heading", spans=[TextSpan(text=txt, pen_id="black", bold=True)]))
            continue
        if "heading" in style_name or _is_question_or_heading(txt):
            blocks.append(ContentBlock(id=_new_block_id(), type="subheading", spans=[TextSpan(text=txt, pen_id="black", bold=True)]))
            continue

        is_bullet = "list" in style_name or bool(re.match(r"^[-*•]\s+", txt))
        spans: List[TextSpan] = []
        if is_bullet and not re.match(r"^[-*•]\s+", txt):
            spans.append(TextSpan(text="• ", pen_id="black", bold=True))

        for run in para.runs:
            rtxt = run.text
            if not rtxt:
                continue
            pen = "blue"
            hl = False
            if run.font and run.font.highlight_color is not None:
                pen = "green"
                hl = True
            elif run.bold:
                pen = "red"
            elif run.italic:
                pen = "green"
            spans.append(TextSpan(text=rtxt, pen_id=pen, bold=bool(run.bold), underline=bool(run.underline), highlight=hl))

        if not spans:
            spans = parse_inline_spans(txt, default_pen="blue")

        b_type = "bullet" if is_bullet else ("important" if _is_important_line(txt) else "paragraph")
        blocks.append(ContentBlock(id=_new_block_id(), type=b_type, spans=spans, indent_level=1 if is_bullet else 0))

    raw_text = "\n".join(raw_lines)
    if blocks and blocks[-1].type == "spacer":
        blocks.pop()
    return raw_text, blocks


def parse_image_to_blocks(image_path: Path) -> Tuple[str, List[ContentBlock]]:
    """OCR an assignment image (photo/screenshot) and structure into pen-colored blocks."""
    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Could not read image: {image_path.name}")

    ocr = get_ocr_engine()
    res, _ = ocr(img)
    if not res:
        return "", []

    # Sort top-to-bottom, group boxes on roughly the same horizontal line
    items = []
    for box, txt, conf in res:
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        items.append((min(ys), max(ys), min(xs), txt.strip()))

    items.sort(key=lambda it: (it[0], it[2]))
    lines: List[str] = []
    current_line: List[Tuple[float, str]] = []
    last_mid_y = None
    last_h = 20.0

    for y0, y1, x0, txt in items:
        if not txt:
            continue
        mid_y = (y0 + y1) * 0.5
        h = max(10.0, y1 - y0)
        if last_mid_y is None or abs(mid_y - last_mid_y) <= max(last_h, h) * 0.55:
            current_line.append((x0, txt))
            last_mid_y = mid_y if last_mid_y is None else (last_mid_y + mid_y) * 0.5
            last_h = max(last_h, h)
        else:
            current_line.sort(key=lambda t: t[0])
            lines.append(" ".join(t[1] for t in current_line))
            current_line = [(x0, txt)]
            last_mid_y = mid_y
            last_h = h

    if current_line:
        current_line.sort(key=lambda t: t[0])
        lines.append(" ".join(t[1] for t in current_line))

    raw_text = "\n".join(lines)
    return raw_text, parse_text_to_blocks(raw_text)
