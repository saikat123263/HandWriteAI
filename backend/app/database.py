import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PROFILES_DIR = DATA_DIR / "profiles"
ASSIGNMENTS_DIR = DATA_DIR / "assignments"
EXPORTS_DIR = DATA_DIR / "exports"
DB_PATH = DATA_DIR / "handwrite_ai.db"

for _d in (DATA_DIR, PROFILES_DIR, ASSIGNMENTS_DIR, EXPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                style_metrics TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS profile_samples (
                id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                image_path TEXT NOT NULL,
                detected_lines INTEGER DEFAULT 0,
                extracted_glyphs_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS glyphs (
                id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                sample_id TEXT,
                char TEXT NOT NULL,
                image_path TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                baseline_offset REAL DEFAULT 0.0,
                advance_width REAL DEFAULT 1.0,
                confidence REAL DEFAULT 1.0,
                source TEXT DEFAULT 'auto_ocr',
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_glyphs_profile_char
                ON glyphs(profile_id, char);

            CREATE TABLE IF NOT EXISTS assignments (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                profile_id TEXT,
                source_type TEXT DEFAULT 'paste',
                source_filename TEXT DEFAULT '',
                raw_text TEXT DEFAULT '',
                blocks_json TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                pages_json TEXT NOT NULL,
                page_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE SET NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def default_style_metrics() -> dict:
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
        "sample_count": 0,
        "glyph_count": 0,
        "unique_chars": 0,
    }


def json_loads(raw: str, fallback):
    try:
        return json.loads(raw)
    except Exception:
        return fallback
