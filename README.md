# HandWrite AI — Personal Handwriting Studio

HandWrite AI is a local Windows web application that learns your personal handwriting style from uploaded sample pages and converts assignments (PDF, DOCX, images, or pasted text) into realistic, printable handwritten notebook pages with multi-color pen support.

## Quick Start (Windows)

1. Double-click **`start.bat`** inside `D:\HandWriteAI`
2. Your browser will open automatically at **`http://127.0.0.1:8000`**

*(For hot-reload development mode, run `start-dev.bat` instead.)*

## Features

- **Learn Your Handwriting Style**: Upload one or multiple handwriting sample images (`.png`, `.jpg`, `.webp`). HandWrite AI removes ruled lines and uneven lighting, measures your slant angle, stroke weight, x-height, and natural variation, and extracts real character glyph variants using **OpenCV + PaddleOCR + Qwen3-VL** + adaptive ink segmentation.
- **Printable Calibration Sheet & Draw Pad**: Download a 1-page PDF calibration sheet or draw/fix individual letters directly in the browser.
- **Assignment Import**: Upload `.pdf` (including scanned PDFs via OCR), `.docx`, images, `.txt`, or paste text directly.
- **Multi-Color Pens & Highlighting**:
  - **Black**: Headings, titles, and numbered questions (`# Heading`, `Q1.`)
  - **Blue**: Normal body text
  - **Red**: Important points and key definitions (`**important**`, `Important:`)
  - **Green**: Highlights, notes, and examples (`==highlight==`, `Example:`)
  - Fully customizable hex colors and Pen Ink vs. Highlighter mode.
- **Notebook Page Styles & Layout**: Classic Ruled, College Ruled, Graph Grid, Dot Grid, Plain A4, and Vintage Cream, plus sliders for handwriting size, line spacing, margins, word spacing, human wobble, and ink realism.
- **Preview, Edit & Export**: Edit text or swap pen colors per page before exporting, regenerate variation seeds, and download high-resolution **300 DPI PDF**, individual **PNG**, or a **ZIP of all pages**.
- **Local Persistence**: All handwriting profiles, extracted glyphs, and previous assignments are saved locally in `backend/data/handwrite_ai.db`.

## Tech Stack

- **Frontend**: TypeScript, React 19, Tailwind CSS v4, Vite, HTML5/CSS3, Lucide Icons
- **Backend**: Python 3.12, FastAPI, Uvicorn, OpenCV, PaddlePaddle, PaddleOCR (3.x), Qwen3-VL (`transformers` / Ollama / OpenAI-compatible API), PyTorch, NumPy, SciPy, Pillow, PyMuPDF (`fitz`), `python-docx`, ReportLab
- **Database & Storage**: SQLite (`handwrite_ai.db`) + local filesystem (`backend/data/`)
- **Automation & Startup**: Windows Batch Scripts (`.bat`)

---

## Working Flow & Which Language Handles What

HandWrite AI splits responsibilities cleanly between **TypeScript/React** (user interface, drawing pad, live customization, and preview) and **Python/FastAPI** (computer vision, OCR, document parsing, handwriting synthesis, and high-DPI PDF/image generation):

```mermaid
flowchart LR
    U["User Browser (TypeScript + React + Tailwind CSS)"] -->|"1. Upload Handwriting Samples / Draw Pad"| API["FastAPI REST Server (Python)"]
    API -->|"2. Remove Paper & Ruled Lines + Extract Glyphs"| CV["OpenCV + PaddleOCR + Qwen3-VL (Python)"]
    CV -->|"Save Profile DNA & Glyph PNGs"| DB["SQLite + Local Disk (SQL + Files)"]

    U -->|"3. Upload PDF / DOCX / Image / Text"| API
    API -->|"4. Extract & Auto-Colorize Blocks"| PARSE["PyMuPDF + python-docx + PaddleOCR + Qwen3-VL (Python)"]

    U -->|"5. Customize Pens, Margins & Page Style"| API
    API -->|"6. Composite Real Glyphs + Style-Matched Strokes"| REND["Pillow + NumPy + Vector Synth (Python)"]
    REND -->|"Preview PNGs & 300 DPI PDF / ZIP"| U
```

### Step-by-Step Breakdown by Language & Module

| Workflow Stage | What Happens | Language & Libraries Used | Where in Code |
| --- | --- | --- | --- |
| **1. Startup & App Hosting** | Checks/builds the frontend bundle and launches the local web server on `127.0.0.1:8000` | **Windows Batch (`.bat`)** + **Python (Uvicorn)** | [start.bat](file:///D:/HandWriteAI/start.bat), [setup.bat](file:///D:/HandWriteAI/setup.bat) |
| **2. Interactive Web UI & Draw Pad** | Renders the 3-step studio UI, drag-and-drop uploaders, HTML5 canvas glyph draw pad, Vision AI modal, pen/page sliders, and saved work drawer | **TypeScript + React 19 + Tailwind CSS v4 + HTML5 Canvas** (bundled with **Vite**) | [App.tsx](file:///D:/HandWriteAI/frontend/src/App.tsx), [SampleUploader.tsx](file:///D:/HandWriteAI/frontend/src/components/SampleUploader.tsx), [VisionSettingsModal.tsx](file:///D:/HandWriteAI/frontend/src/components/VisionSettingsModal.tsx) |
| **3. API Communication** | Sends uploaded files, JSON settings, Vision config, and page edits over HTTP REST calls (`fetch`) | **TypeScript** (client) ↔ **Python + FastAPI + Pydantic** (server) | [client.ts](file:///D:/HandWriteAI/frontend/src/api/client.ts), [main.py](file:///D:/HandWriteAI/backend/app/main.py), [schemas.py](file:///D:/HandWriteAI/backend/app/schemas.py) |
| **4. Vision Preprocessing & Hybrid OCR** | Normalizes lighting/contrast, runs PaddleOCR 3.x for line polygons & draft OCR, and refines tricky text with **Qwen3-VL** (Local HuggingFace, Ollama, or API) | **Python + OpenCV + PaddleOCR + Qwen3-VL (`transformers` / `torch`)** | [vision_engine.py](file:///D:/HandWriteAI/backend/app/services/vision_engine.py) |
| **5. Handwriting Extraction & Style DNA** | Erases notebook ruled lines, measures slant angle / stroke width / x-height, aligns words with hybrid OCR, and saves transparent glyph PNGs | **Python + OpenCV + NumPy + PaddleOCR + Qwen3-VL** | [ink_extractor.py](file:///D:/HandWriteAI/backend/app/services/ink_extractor.py) |
| **6. Printable Calibration Sheet** | Generates a downloadable A4 grid PDF so users can write `A–Z`, `a–z`, `0–9`, and symbols cleanly | **Python + ReportLab** | [ink_extractor.py](file:///D:/HandWriteAI/backend/app/services/ink_extractor.py) |
| **7. Missing-Glyph Stroke Synthesis** | Generates organic Catmull-Rom spline handwriting glyphs warped to your exact slant, stroke thickness, and pressure variation | **Python + NumPy + Pillow** | [stroke_synth.py](file:///D:/HandWriteAI/backend/app/services/stroke_synth.py) |
| **8. Assignment Document Parsing** | Extracts text and structure from PDFs (with hybrid OCR on scanned pages), DOCX files, images, or pasted markup into Black/Blue/Red/Green blocks | **Python + PyMuPDF (`fitz`) + python-docx + PaddleOCR + Qwen3-VL** | [ocr_parser.py](file:///D:/HandWriteAI/backend/app/services/ocr_parser.py) |
| **9. Page Rendering & 300 DPI Export** | Draws paper backgrounds (Ruled, Grid, Dotted, Vintage), composites real/synthesized glyphs with jitter & highlighter bands, and exports PNGs, ZIPs, and PDFs | **Python + Pillow + NumPy** (+ `zipfile`) | [renderer.py](file:///D:/HandWriteAI/backend/app/services/renderer.py) |
| **10. Profile & Assignment Persistence** | Stores handwriting profiles, sample metadata, glyph records, and generated assignments locally | **SQL (SQLite3)** + **Python** | [database.py](file:///D:/HandWriteAI/backend/app/database.py) |

---

### How Data Flows End-to-End

1. **Train Once (`Step 1`)**: You upload handwriting sample images in **React/TypeScript** → **FastAPI (Python)** forwards them to **OpenCV + PaddleOCR + Qwen3-VL**, which strips background paper/lines, measures your writing geometry, verifies handwritten words, and saves individual character PNGs into `backend/data/profiles/` with metadata in **SQLite**.
2. **Prepare Assignment (`Step 2`)**: You paste text or upload a `.pdf`, `.docx`, or image → **PyMuPDF / python-docx / OpenCV + PaddleOCR + Qwen3-VL (Python)** extracts headings, normal paragraphs, bold/important terms, and highlighted notes into color-coded JSON blocks (`black`, `blue`, `red`, `green`), which you can customize in **TypeScript/React**.
3. **Render, Edit & Export (`Step 3`)**: **Pillow + NumPy (Python)** draws the selected notebook paper at target DPI, places your extracted letter variants (and style-matched synthesized fallback strokes) with natural baseline wobble and ink absorption, returns page PNG previews to **React**, lets you edit any page's text/colors, and exports print-ready **300 DPI PDF** or **PNG/ZIP** files.
