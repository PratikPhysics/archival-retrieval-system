"""Central configuration. Values can be overridden in settings.json at the project root."""
from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SETTINGS_FILE = BASE_DIR / "settings.json"

DEFAULTS = {
    # Folder that holds your archive (relative paths are resolved from the project folder)
    "data_dir": "data",
    # Where the index, thumbnails and model cache live
    "cache_dir": ".archive_cache",
    # Sentence-embedding model used for contextual (meaning-based) text search
    "text_model": "all-MiniLM-L6-v2",
    # CLIP model that understands images and video frames; lets text queries find photos/videos
    "clip_model": "clip-ViT-B-32",
    # Use AI models when installed. Set false to force the lightweight offline engine.
    "use_ai_models": True,
    # Optional OCR for photos / scanned PDFs (needs Tesseract + pytesseract installed)
    "enable_ocr": True,
    # Optional speech-to-text for videos (needs faster-whisper installed). Slow on CPU.
    "enable_transcription": False,
    "whisper_model": "base",
    # Video frames sampled for visual understanding
    "video_frames": 8,
    # Max PDF pages read per file
    "max_pdf_pages": 400,
    # Port for the local UI server
    "port": 8765,
}


def load_settings(overrides: dict | None = None) -> dict:
    """Defaults, then settings.json, then ``overrides`` (used by tests and embedding)."""
    cfg = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        try:
            cfg.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except Exception as exc:  # malformed settings should not stop the app
            print(f"[config] could not read settings.json: {exc}")
    if overrides:
        cfg.update(overrides)
    data_dir = Path(cfg["data_dir"])
    cache_dir = Path(cfg["cache_dir"])
    cfg["data_dir"] = data_dir if data_dir.is_absolute() else BASE_DIR / data_dir
    cfg["cache_dir"] = cache_dir if cache_dir.is_absolute() else BASE_DIR / cache_dir
    cfg["thumb_dir"] = cfg["cache_dir"] / "thumbs"
    cfg["data_dir"].mkdir(parents=True, exist_ok=True)
    cfg["thumb_dir"].mkdir(parents=True, exist_ok=True)
    return cfg
