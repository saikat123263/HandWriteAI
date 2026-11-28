import json
import shutil
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.database import (
    ASSIGNMENTS_DIR,
    DATA_DIR,
    EXPORTS_DIR,
    PROFILES_DIR,
    default_style_metrics,
    get_conn,
    init_db,
    json_loads,
    now_iso,
)
from app.schemas import (
    AssignmentCreate,
    AssignmentDetail,
    AssignmentUpdate,
    ContentBlock,
    DrawnGlyphRequest,
    GenerateRequest,
    GlyphInfo,
    GlyphUpdateRequest,
    PageUpdateRequest,
    ProfileCreate,
    ProfileDetail,
    ProfileSummary,
    ProfileUpdate,
    RenderSettings,
    RenderedPageInfo,
    SampleInfo,
    StyleMetrics,
    VisionConfigUpdate,
)
from app.services.ink_extractor import (
    generate_calibration_sheet_pdf,
    merge_profile_metrics,
    process_handwriting_sample,
    save_drawn_glyph,
)
from app.services.ocr_parser import (
    parse_docx_to_blocks,
    parse_image_to_blocks,
    parse_pdf_to_blocks,
    parse_text_to_blocks,
)
from app.services.renderer import (
    export_assignment_images_zip,
    export_assignment_pdf,
    render_assignment_pages,
)
from app.services.vision_engine import (
    download_local_qwen_model,
    get_vision_status,
    save_vision_config,
)

app = FastAPI(title="HandWrite AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _seed_starter_profile() -> None:
    conn = get_conn()
    try:
        count = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
        if count == 0:
            pid = "starter-default"
            ts = now_iso()
            conn.execute(
                """
                INSERT INTO profiles (id, name, description, style_metrics, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    "Starter Neat Handwriting",
                    "Ready-to-use balanced pen profile. Upload your own handwriting pages to learn your personal style.",
                    json.dumps(default_style_metrics()),
                    ts,
                    ts,
                ),
            )
            conn.commit()
    finally:
        conn.close()


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    _seed_starter_profile()


app.mount("/static", StaticFiles(directory=str(DATA_DIR)), name="static")


def _to_static_url(abs_path: str) -> str:
    p = Path(abs_path)
    try:
        rel = p.relative_to(DATA_DIR)
        return "/static/" + str(rel).replace("\\", "/")
    except ValueError:
        return "/static/" + p.name


def _get_profile_or_404(conn, profile_id: str) -> dict:
    row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Handwriting profile not found")
    return dict(row)


def _get_assignment_or_404(conn, assignment_id: str) -> dict:
    row = conn.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return dict(row)


def _refresh_profile_counts(conn, profile_id: str) -> dict:
    row = _get_profile_or_404(conn, profile_id)
    metrics = json_loads(row["style_metrics"], default_style_metrics())
    sample_count = conn.execute("SELECT COUNT(*) FROM profile_samples WHERE profile_id = ?", (profile_id,)).fetchone()[0]
    glyph_count = conn.execute("SELECT COUNT(*) FROM glyphs WHERE profile_id = ?", (profile_id,)).fetchone()[0]
    unique_chars = conn.execute("SELECT COUNT(DISTINCT char) FROM glyphs WHERE profile_id = ?", (profile_id,)).fetchone()[0]
    metrics["sample_count"] = sample_count
    metrics["glyph_count"] = glyph_count
    metrics["unique_chars"] = unique_chars
    conn.execute(
        "UPDATE profiles SET style_metrics = ?, updated_at = ? WHERE id = ?",
        (json.dumps(metrics), now_iso(), profile_id),
    )
    conn.commit()
    return metrics


def _row_to_assignment_detail(row: dict) -> AssignmentDetail:
    blocks = [ContentBlock(**b) for b in json_loads(row["blocks_json"], [])]
    settings = RenderSettings(**json_loads(row["settings_json"], {}))
    pages = [RenderedPageInfo(**p) for p in json_loads(row["pages_json"], [])]
    return AssignmentDetail(
        id=row["id"],
        title=row["title"],
        profile_id=row["profile_id"],
        source_type=row["source_type"],
        source_filename=row["source_filename"] or "",
        raw_text=row["raw_text"] or "",
        blocks=blocks,
        settings=settings,
        pages=pages,
        page_count=row["page_count"] or len(pages),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "HandWrite AI", "ocr": "OpenCV + PaddleOCR + Qwen3-VL"}


@app.get("/api/vision/status")
def vision_status():
    return get_vision_status()


@app.patch("/api/vision/config")
def vision_config_update(body: VisionConfigUpdate):
    save_vision_config(body.model_dump(exclude_none=True))
    return get_vision_status()


@app.post("/api/vision/download-qwen")
def vision_download_qwen():
    try:
        res = download_local_qwen_model()
        return {"status": "ok", **res, "vision": get_vision_status()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to download/load Qwen3-VL: {exc}")


@app.get("/api/calibration-sheet")
def download_calibration_sheet():
    out = EXPORTS_DIR / "handwrite_ai_calibration_sheet.pdf"
    generate_calibration_sheet_pdf(out)
    return FileResponse(
        path=str(out),
        media_type="application/pdf",
        filename="HandWriteAI_Calibration_Sheet.pdf",
    )


# ---------------- PROFILES & HANDWRITING SAMPLES ----------------


@app.get("/api/profiles", response_model=List[ProfileSummary])
def list_profiles():
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM profiles ORDER BY updated_at DESC").fetchall()
        out = []
        for r in rows:
            m = json_loads(r["style_metrics"], default_style_metrics())
            out.append(
                ProfileSummary(
                    id=r["id"],
                    name=r["name"],
                    description=r["description"] or "",
                    style_metrics=StyleMetrics(**m),
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
            )
        return out
    finally:
        conn.close()


@app.post("/api/profiles", response_model=ProfileDetail)
def create_profile(body: ProfileCreate):
    pid = uuid.uuid4().hex[:12]
    ts = now_iso()
    metrics = default_style_metrics()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO profiles (id, name, description, style_metrics, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (pid, body.name.strip(), body.description.strip(), json.dumps(metrics), ts, ts),
        )
        conn.commit()
        (PROFILES_DIR / pid / "samples").mkdir(parents=True, exist_ok=True)
        (PROFILES_DIR / pid / "glyphs").mkdir(parents=True, exist_ok=True)
        return ProfileDetail(
            id=pid,
            name=body.name.strip(),
            description=body.description.strip(),
            style_metrics=StyleMetrics(**metrics),
            created_at=ts,
            updated_at=ts,
            samples=[],
            glyph_coverage={},
        )
    finally:
        conn.close()


@app.get("/api/profiles/{profile_id}", response_model=ProfileDetail)
def get_profile(profile_id: str):
    conn = get_conn()
    try:
        row = _get_profile_or_404(conn, profile_id)
        metrics = json_loads(row["style_metrics"], default_style_metrics())
        sample_rows = conn.execute(
            "SELECT * FROM profile_samples WHERE profile_id = ? ORDER BY created_at DESC",
            (profile_id,),
        ).fetchall()
        samples = [
            SampleInfo(
                id=s["id"],
                filename=s["filename"],
                image_url=_to_static_url(s["image_path"]),
                detected_lines=s["detected_lines"],
                extracted_glyphs_count=s["extracted_glyphs_count"],
                created_at=s["created_at"],
            )
            for s in sample_rows
        ]
        cov_rows = conn.execute(
            "SELECT char, COUNT(*) as cnt FROM glyphs WHERE profile_id = ? GROUP BY char",
            (profile_id,),
        ).fetchall()
        coverage = {r["char"]: r["cnt"] for r in cov_rows}
        return ProfileDetail(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            style_metrics=StyleMetrics(**metrics),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            samples=samples,
            glyph_coverage=coverage,
        )
    finally:
        conn.close()


@app.patch("/api/profiles/{profile_id}", response_model=ProfileSummary)
def update_profile(profile_id: str, body: ProfileUpdate):
    conn = get_conn()
    try:
        row = _get_profile_or_404(conn, profile_id)
        name = body.name.strip() if body.name is not None else row["name"]
        desc = body.description.strip() if body.description is not None else (row["description"] or "")
        metrics = body.style_metrics.model_dump() if body.style_metrics is not None else json_loads(row["style_metrics"], default_style_metrics())
        ts = now_iso()
        conn.execute(
            "UPDATE profiles SET name = ?, description = ?, style_metrics = ?, updated_at = ? WHERE id = ?",
            (name, desc, json.dumps(metrics), ts, profile_id),
        )
        conn.commit()
        return ProfileSummary(
            id=profile_id,
            name=name,
            description=desc,
            style_metrics=StyleMetrics(**metrics),
            created_at=row["created_at"],
            updated_at=ts,
        )
    finally:
        conn.close()


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: str):
    conn = get_conn()
    try:
        _get_profile_or_404(conn, profile_id)
        conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
        conn.commit()
        pdir = PROFILES_DIR / profile_id
        if pdir.exists():
            shutil.rmtree(pdir, ignore_errors=True)
        return {"deleted": True, "id": profile_id}
    finally:
        conn.close()


@app.post("/api/profiles/{profile_id}/samples", response_model=ProfileDetail)
async def upload_handwriting_samples(profile_id: str, files: List[UploadFile] = File(...)):
    conn = get_conn()
    try:
        row = _get_profile_or_404(conn, profile_id)
        current_metrics = json_loads(row["style_metrics"], default_style_metrics())
        prev_samples = int(current_metrics.get("sample_count", 0))

        samples_dir = PROFILES_DIR / profile_id / "samples"
        glyphs_dir = PROFILES_DIR / profile_id / "glyphs"
        samples_dir.mkdir(parents=True, exist_ok=True)
        glyphs_dir.mkdir(parents=True, exist_ok=True)

        for up in files:
            ext = Path(up.filename or "sample.png").suffix.lower() or ".png"
            if ext not in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                raise HTTPException(status_code=400, detail=f"Unsupported sample image format: {ext}")

            sid = uuid.uuid4().hex[:12]
            save_path = samples_dir / f"{sid}{ext}"
            content = await up.read()
            save_path.write_bytes(content)

            sample_metrics, extracted_glyphs, detected_lines = process_handwriting_sample(save_path, glyphs_dir, sid)
            current_metrics = merge_profile_metrics(current_metrics, sample_metrics, prev_samples)
            prev_samples += 1

            ts = now_iso()
            conn.execute(
                """
                INSERT INTO profile_samples (id, profile_id, filename, image_path, detected_lines, extracted_glyphs_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, profile_id, up.filename or f"sample{ext}", str(save_path), detected_lines, len(extracted_glyphs), ts),
            )
            for g in extracted_glyphs:
                conn.execute(
                    """
                    INSERT INTO glyphs (id, profile_id, sample_id, char, image_path, width, height, baseline_offset, advance_width, confidence, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        g["id"], profile_id, g["sample_id"], g["char"], g["image_path"],
                        g["width"], g["height"], g["baseline_offset"], g["advance_width"],
                        g["confidence"], g["source"], ts,
                    ),
                )

        conn.execute(
            "UPDATE profiles SET style_metrics = ?, updated_at = ? WHERE id = ?",
            (json.dumps(current_metrics), now_iso(), profile_id),
        )
        conn.commit()
        _refresh_profile_counts(conn, profile_id)
    finally:
        conn.close()

    return get_profile(profile_id)


@app.delete("/api/profiles/{profile_id}/samples/{sample_id}", response_model=ProfileDetail)
def delete_sample(profile_id: str, sample_id: str):
    conn = get_conn()
    try:
        _get_profile_or_404(conn, profile_id)
        srow = conn.execute("SELECT * FROM profile_samples WHERE id = ? AND profile_id = ?", (sample_id, profile_id)).fetchone()
        if not srow:
            raise HTTPException(status_code=404, detail="Sample not found")

        g_rows = conn.execute("SELECT image_path FROM glyphs WHERE sample_id = ?", (sample_id,)).fetchall()
        for g in g_rows:
            Path(g["image_path"]).unlink(missing_ok=True)
        conn.execute("DELETE FROM glyphs WHERE sample_id = ?", (sample_id,))
        conn.execute("DELETE FROM profile_samples WHERE id = ?", (sample_id,))
        Path(srow["image_path"]).unlink(missing_ok=True)
        conn.commit()
        _refresh_profile_counts(conn, profile_id)
    finally:
        conn.close()
    return get_profile(profile_id)


@app.get("/api/profiles/{profile_id}/glyphs", response_model=List[GlyphInfo])
def list_profile_glyphs(profile_id: str, char: Optional[str] = Query(None)):
    conn = get_conn()
    try:
        _get_profile_or_404(conn, profile_id)
        if char:
            rows = conn.execute(
                "SELECT * FROM glyphs WHERE profile_id = ? AND char = ? ORDER BY created_at DESC",
                (profile_id, char),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM glyphs WHERE profile_id = ? ORDER BY char ASC, created_at DESC LIMIT 300",
                (profile_id,),
            ).fetchall()
        return [
            GlyphInfo(
                id=r["id"],
                char=r["char"],
                image_url=_to_static_url(r["image_path"]),
                width=r["width"],
                height=r["height"],
                baseline_offset=r["baseline_offset"],
                advance_width=r["advance_width"],
                confidence=r["confidence"],
                source=r["source"],
            )
            for r in rows
        ]
    finally:
        conn.close()


@app.post("/api/profiles/{profile_id}/glyphs/draw", response_model=GlyphInfo)
def add_drawn_glyph(profile_id: str, body: DrawnGlyphRequest):
    conn = get_conn()
    try:
        _get_profile_or_404(conn, profile_id)
        glyphs_dir = PROFILES_DIR / profile_id / "glyphs"
        glyphs_dir.mkdir(parents=True, exist_ok=True)
        gid = uuid.uuid4().hex[:12]
        out_path = glyphs_dir / f"{gid}.png"
        gw, gh = save_drawn_glyph(body.image_data_url, out_path)
        ts = now_iso()
        conn.execute(
            """
            INSERT INTO glyphs (id, profile_id, sample_id, char, image_path, width, height, baseline_offset, advance_width, confidence, source, created_at)
            VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 1.0, 1.0, 'drawn', ?)
            """,
            (gid, profile_id, body.char, str(out_path), gw, gh, body.baseline_offset, ts),
        )
        conn.commit()
        _refresh_profile_counts(conn, profile_id)
        return GlyphInfo(
            id=gid,
            char=body.char,
            image_url=_to_static_url(str(out_path)),
            width=gw,
            height=gh,
            baseline_offset=body.baseline_offset,
            advance_width=1.0,
            confidence=1.0,
            source="drawn",
        )
    finally:
        conn.close()


@app.patch("/api/profiles/{profile_id}/glyphs/{glyph_id}", response_model=GlyphInfo)
def update_glyph(profile_id: str, glyph_id: str, body: GlyphUpdateRequest):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM glyphs WHERE id = ? AND profile_id = ?", (glyph_id, profile_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Glyph not found")
        ch = body.char if body.char is not None else row["char"]
        boff = body.baseline_offset if body.baseline_offset is not None else row["baseline_offset"]
        adv = body.advance_width if body.advance_width is not None else row["advance_width"]
        conn.execute(
            "UPDATE glyphs SET char = ?, baseline_offset = ?, advance_width = ?, source = 'manual' WHERE id = ?",
            (ch, boff, adv, glyph_id),
        )
        conn.commit()
        _refresh_profile_counts(conn, profile_id)
        return GlyphInfo(
            id=glyph_id,
            char=ch,
            image_url=_to_static_url(row["image_path"]),
            width=row["width"],
            height=row["height"],
            baseline_offset=boff,
            advance_width=adv,
            confidence=row["confidence"],
            source="manual",
        )
    finally:
        conn.close()


@app.delete("/api/profiles/{profile_id}/glyphs/{glyph_id}")
def delete_glyph(profile_id: str, glyph_id: str):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM glyphs WHERE id = ? AND profile_id = ?", (glyph_id, profile_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Glyph not found")
        Path(row["image_path"]).unlink(missing_ok=True)
        conn.execute("DELETE FROM glyphs WHERE id = ?", (glyph_id,))
        conn.commit()
        _refresh_profile_counts(conn, profile_id)
        return {"deleted": True, "id": glyph_id}
    finally:
        conn.close()


# ---------------- ASSIGNMENTS & GENERATION ----------------


@app.get("/api/assignments", response_model=List[AssignmentDetail])
def list_assignments():
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM assignments ORDER BY updated_at DESC").fetchall()
        return [_row_to_assignment_detail(dict(r)) for r in rows]
    finally:
        conn.close()


@app.post("/api/assignments/parse-text")
def parse_text_endpoint(raw_text: str = Form(...)):
    blocks = parse_text_to_blocks(raw_text)
    return {"raw_text": raw_text, "blocks": [b.model_dump() for b in blocks]}


@app.post("/api/assignments/parse-upload")
async def parse_uploaded_assignment(file: UploadFile = File(...)):
    fname = file.filename or "assignment.txt"
    ext = Path(fname).suffix.lower()
    tmp_dir = ASSIGNMENTS_DIR / "_uploads"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"{uuid.uuid4().hex[:10]}{ext}"
    tmp_path.write_bytes(await file.read())

    ocr_engine = "Text"
    try:
        if ext == ".pdf":
            raw_text, blocks, ocr_engine = parse_pdf_to_blocks(tmp_path)
            source_type = "pdf"
        elif ext in (".docx", ".doc"):
            if ext == ".doc":
                raise HTTPException(status_code=400, detail="Legacy .doc binary format is not supported; please save as .docx or PDF.")
            raw_text, blocks = parse_docx_to_blocks(tmp_path)
            source_type = "docx"
            ocr_engine = "python-docx"
        elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            raw_text, blocks, ocr_engine = parse_image_to_blocks(tmp_path)
            source_type = "image"
        elif ext in (".txt", ".md"):
            raw_text = tmp_path.read_text(encoding="utf-8", errors="ignore")
            blocks = parse_text_to_blocks(raw_text)
            source_type = "paste"
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported assignment format: {ext}")
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "title": Path(fname).stem.replace("_", " ").replace("-", " ").title(),
        "source_type": source_type,
        "source_filename": fname,
        "raw_text": raw_text,
        "blocks": [b.model_dump() for b in blocks],
        "ocr_engine": ocr_engine,
    }


@app.post("/api/assignments", response_model=AssignmentDetail)
def create_assignment(body: AssignmentCreate):
    aid = uuid.uuid4().hex[:12]
    ts = now_iso()
    blocks = body.blocks if body.blocks else parse_text_to_blocks(body.raw_text)
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO assignments (id, title, profile_id, source_type, source_filename, raw_text, blocks_json, settings_json, pages_json, page_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                aid,
                body.title.strip() or "Untitled Assignment",
                body.profile_id,
                body.source_type,
                body.source_filename,
                body.raw_text,
                json.dumps([b.model_dump() for b in blocks]),
                json.dumps(body.settings.model_dump()),
                "[]",
                ts,
                ts,
            ),
        )
        conn.commit()
        row = _get_assignment_or_404(conn, aid)
        return _row_to_assignment_detail(row)
    finally:
        conn.close()


@app.get("/api/assignments/{assignment_id}", response_model=AssignmentDetail)
def get_assignment(assignment_id: str):
    conn = get_conn()
    try:
        return _row_to_assignment_detail(_get_assignment_or_404(conn, assignment_id))
    finally:
        conn.close()


@app.patch("/api/assignments/{assignment_id}", response_model=AssignmentDetail)
def update_assignment(assignment_id: str, body: AssignmentUpdate):
    conn = get_conn()
    try:
        row = _get_assignment_or_404(conn, assignment_id)
        title = body.title.strip() if body.title is not None else row["title"]
        profile_id = body.profile_id if body.profile_id is not None else row["profile_id"]
        raw_text = body.raw_text if body.raw_text is not None else row["raw_text"]
        blocks_json = json.dumps([b.model_dump() for b in body.blocks]) if body.blocks is not None else row["blocks_json"]
        settings_json = json.dumps(body.settings.model_dump()) if body.settings is not None else row["settings_json"]
        ts = now_iso()
        conn.execute(
            """
            UPDATE assignments
            SET title = ?, profile_id = ?, raw_text = ?, blocks_json = ?, settings_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, profile_id, raw_text, blocks_json, settings_json, ts, assignment_id),
        )
        conn.commit()
        return _row_to_assignment_detail(_get_assignment_or_404(conn, assignment_id))
    finally:
        conn.close()


@app.delete("/api/assignments/{assignment_id}")
def delete_assignment(assignment_id: str):
    conn = get_conn()
    try:
        _get_assignment_or_404(conn, assignment_id)
        conn.execute("DELETE FROM assignments WHERE id = ?", (assignment_id,))
        conn.commit()
        adir = ASSIGNMENTS_DIR / assignment_id
        if adir.exists():
            shutil.rmtree(adir, ignore_errors=True)
        return {"deleted": True, "id": assignment_id}
    finally:
        conn.close()


def _load_profile_glyphs_and_metrics(conn, profile_id: Optional[str]):
    if not profile_id:
        return [], default_style_metrics()
    prow = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if not prow:
        return [], default_style_metrics()
    metrics = json_loads(prow["style_metrics"], default_style_metrics())
    glyphs = [
        dict(r)
        for r in conn.execute("SELECT * FROM glyphs WHERE profile_id = ?", (profile_id,)).fetchall()
    ]
    return glyphs, metrics


@app.post("/api/assignments/{assignment_id}/generate", response_model=AssignmentDetail)
def generate_handwritten_assignment(assignment_id: str, body: GenerateRequest):
    conn = get_conn()
    try:
        row = _get_assignment_or_404(conn, assignment_id)
        profile_id = body.profile_id if body.profile_id is not None else row["profile_id"]
        blocks = body.blocks if body.blocks is not None else [ContentBlock(**b) for b in json_loads(row["blocks_json"], [])]
        settings = body.settings if body.settings is not None else RenderSettings(**json_loads(row["settings_json"], {}))

        glyph_rows, style_metrics = _load_profile_glyphs_and_metrics(conn, profile_id)
        out_dir = ASSIGNMENTS_DIR / assignment_id
        if out_dir.exists():
            for old_png in out_dir.glob("page_*.png"):
                old_png.unlink(missing_ok=True)

        dpi = max(110, min(240, body.preview_dpi))
        pages = render_assignment_pages(
            assignment_id=assignment_id,
            blocks=blocks,
            settings=settings,
            glyph_rows=glyph_rows,
            style_metrics=style_metrics,
            out_dir=out_dir,
            dpi=dpi,
        )

        ts = now_iso()
        conn.execute(
            """
            UPDATE assignments
            SET profile_id = ?, blocks_json = ?, settings_json = ?, pages_json = ?, page_count = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                profile_id,
                json.dumps([b.model_dump() for b in blocks]),
                json.dumps(settings.model_dump()),
                json.dumps([p.model_dump() for p in pages]),
                len(pages),
                ts,
                assignment_id,
            ),
        )
        conn.commit()
        return _row_to_assignment_detail(_get_assignment_or_404(conn, assignment_id))
    finally:
        conn.close()


@app.put("/api/assignments/{assignment_id}/pages/{page_number}", response_model=AssignmentDetail)
def update_single_page_blocks(assignment_id: str, page_number: int, body: PageUpdateRequest):
    """Replace the blocks belonging to `page_number` and re-render the assignment."""
    conn = get_conn()
    try:
        row = _get_assignment_or_404(conn, assignment_id)
        pages = [RenderedPageInfo(**p) for p in json_loads(row["pages_json"], [])]
        if page_number < 1 or page_number > len(pages):
            raise HTTPException(status_code=404, detail="Page number out of range")

        # Rebuild full blocks list replacing page_number's blocks cleanly
        new_full_blocks: List[ContentBlock] = []
        seen_ids = set()
        for p in pages:
            src_blocks = body.blocks if p.page_number == page_number else p.blocks
            for b in src_blocks:
                if b.id not in seen_ids or p.page_number == page_number:
                    new_full_blocks.append(b)
                    seen_ids.add(b.id)

        settings = RenderSettings(**json_loads(row["settings_json"], {}))
        glyph_rows, style_metrics = _load_profile_glyphs_and_metrics(conn, row["profile_id"])
        out_dir = ASSIGNMENTS_DIR / assignment_id
        for old_png in out_dir.glob("page_*.png"):
            old_png.unlink(missing_ok=True)

        rendered = render_assignment_pages(
            assignment_id=assignment_id,
            blocks=new_full_blocks,
            settings=settings,
            glyph_rows=glyph_rows,
            style_metrics=style_metrics,
            out_dir=out_dir,
            dpi=max(110, min(240, body.preview_dpi)),
        )

        ts = now_iso()
        conn.execute(
            """
            UPDATE assignments
            SET blocks_json = ?, pages_json = ?, page_count = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                json.dumps([b.model_dump() for b in new_full_blocks]),
                json.dumps([p.model_dump() for p in rendered]),
                len(rendered),
                ts,
                assignment_id,
            ),
        )
        conn.commit()
        return _row_to_assignment_detail(_get_assignment_or_404(conn, assignment_id))
    finally:
        conn.close()


@app.get("/api/assignments/{assignment_id}/export/pdf")
def export_pdf(assignment_id: str, dpi: int = Query(300, ge=150, le=300)):
    conn = get_conn()
    try:
        row = _get_assignment_or_404(conn, assignment_id)
        blocks = [ContentBlock(**b) for b in json_loads(row["blocks_json"], [])]
        settings = RenderSettings(**json_loads(row["settings_json"], {}))
        glyph_rows, style_metrics = _load_profile_glyphs_and_metrics(conn, row["profile_id"])
        pdf_path = export_assignment_pdf(
            assignment_id, blocks, settings, glyph_rows, style_metrics, EXPORTS_DIR, dpi=dpi
        )
        safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in row["title"]).strip() or "assignment"
        return FileResponse(
            path=str(pdf_path),
            media_type="application/pdf",
            filename=f"{safe_title}_Handwritten.pdf",
        )
    finally:
        conn.close()


@app.get("/api/assignments/{assignment_id}/export/images")
def export_images(assignment_id: str, page: Optional[int] = Query(None), dpi: int = Query(300, ge=150, le=300)):
    conn = get_conn()
    try:
        row = _get_assignment_or_404(conn, assignment_id)
        blocks = [ContentBlock(**b) for b in json_loads(row["blocks_json"], [])]
        settings = RenderSettings(**json_loads(row["settings_json"], {}))
        glyph_rows, style_metrics = _load_profile_glyphs_and_metrics(conn, row["profile_id"])
        safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in row["title"]).strip() or "assignment"

        if page is not None:
            tmp_dir = EXPORTS_DIR / f"{assignment_id}_img_pages"
            pages = render_assignment_pages(
                assignment_id, blocks, settings, glyph_rows, style_metrics,
                out_dir=tmp_dir, dpi=dpi, page_prefix="page"
            )
            match = next((p for p in pages if p.page_number == page), None)
            if not match:
                raise HTTPException(status_code=404, detail="Requested page not found")
            fname = match.image_url.split("?")[0].split("/")[-1]
            return FileResponse(
                path=str(tmp_dir / fname),
                media_type="image/png",
                filename=f"{safe_title}_Page_{page}.png",
            )

        zip_path = export_assignment_images_zip(
            assignment_id, blocks, settings, glyph_rows, style_metrics, EXPORTS_DIR, dpi=dpi
        )
        return FileResponse(
            path=str(zip_path),
            media_type="application/zip",
            filename=f"{safe_title}_Handwritten_Pages.zip",
        )
    finally:
        conn.close()


# Serve built frontend SPA in production mode if dist exists
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("static/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
