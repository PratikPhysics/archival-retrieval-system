"""Turn files (PDF, photo, video, text documents) into text, metadata, thumbnails and frames."""
from __future__ import annotations

import html
import re
import zipfile
from datetime import datetime
from pathlib import Path

PDF_EXT = {".pdf"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic"}
VIDEO_EXT = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp"}
DOC_EXT = {".txt", ".md", ".docx", ".pptx", ".html", ".htm", ".rtf", ".csv", ".json", ".odt"}
SUBTITLE_EXT = {".srt", ".vtt"}

KIND_LABEL = {"pdf": "PDF", "image": "Photo", "video": "Video", "document": "Document"}


def kind_of(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in PDF_EXT:
        return "pdf"
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in DOC_EXT:
        return "document"
    return None


def is_sidecar(path: Path) -> bool:
    """Sidecar files describe another file and are not indexed on their own.

    * ``holiday.jpg.txt``  -> a description for ``holiday.jpg``
    * ``lecture.srt`` / ``lecture.vtt`` -> subtitles for ``lecture.mp4``
    """
    ext = path.suffix.lower()
    if ext in SUBTITLE_EXT:
        return True
    if ext == ".txt":
        inner = Path(path.stem)  # "holiday.jpg"
        if inner.suffix and kind_of(inner) is not None and (path.parent / inner.name).exists():
            return True
    return False


def filename_words(path: Path) -> str:
    stem = path.stem
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"[_\-.+]+", " ", stem)
    return re.sub(r"\s+", " ", stem).strip()


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"-\n(\w)", r"\1", text)  # re-join hyphenated line breaks
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def read_sidecar(path: Path) -> str:
    parts = []
    desc = path.parent / (path.name + ".txt")
    if desc.exists():
        parts.append(_read_text_file(desc))
    for ext in SUBTITLE_EXT:
        sub = path.with_suffix(ext)
        if sub.exists():
            parts.append(parse_subtitles(_read_text_file(sub)))
    return clean_text("\n\n".join(p for p in parts if p))


def parse_subtitles(raw: str) -> str:
    lines = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.isdigit() or "-->" in line or line.upper().startswith("WEBVTT"):
            continue
        lines.append(re.sub(r"<[^>]+>", "", line))
    return " ".join(lines)


def _read_text_file(path: Path) -> str:
    for enc in ("utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return ""


def _ocr(pil_image) -> str:
    try:
        import pytesseract  # optional
        return pytesseract.image_to_string(pil_image)
    except Exception:
        return ""


def _save_thumb(pil_image, thumb_path: Path, size=420) -> bool:
    try:
        img = pil_image.convert("RGB")
        img.thumbnail((size, size))
        img.save(thumb_path, "JPEG", quality=82)
        return True
    except Exception:
        return False


def _visual(pil_image, size=336):
    img = pil_image.convert("RGB")
    img.thumbnail((size, size))
    return img


# --------------------------------------------------------------------------- extractors

def extract(path: Path, thumb_path: Path, cfg: dict) -> dict:
    """Return a dict with: kind, title, pages [(page_no|None, text)], meta, visuals [PIL], thumb, extra_text."""
    kind = kind_of(path)
    result = {"kind": kind, "title": filename_words(path), "pages": [], "meta": {}, "visuals": [],
              "frame_times": [], "thumb": False, "error": None}
    try:
        if kind == "pdf":
            _extract_pdf(path, thumb_path, cfg, result)
        elif kind == "image":
            _extract_image(path, thumb_path, cfg, result)
        elif kind == "video":
            _extract_video(path, thumb_path, cfg, result)
        elif kind == "document":
            _extract_document(path, thumb_path, result)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    side = read_sidecar(path)
    if side:
        result["pages"].append(("notes", side))
    return result


def _extract_pdf(path, thumb_path, cfg, result):
    try:
        import pymupdf as fitz  # PyMuPDF
    except ImportError:
        import fitz
    from PIL import Image

    with fitz.open(str(path)) as doc:
        meta = doc.metadata or {}
        if meta.get("title") and len(meta["title"].strip()) > 3:
            result["title"] = meta["title"].strip()
        result["meta"] = {"pages": doc.page_count, "author": meta.get("author") or "",
                          "created": _pdf_date(meta.get("creationDate", ""))}
        total = 0
        for i, page in enumerate(doc):
            if i >= cfg["max_pdf_pages"]:
                break
            txt = clean_text(page.get_text("text"))
            total += len(txt)
            if txt:
                result["pages"].append((i + 1, txt))
        if doc.page_count:
            pix = doc[0].get_pixmap(matrix=fitz.Matrix(1.2, 1.2))
            first = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            result["thumb"] = _save_thumb(first, thumb_path)
        # Scanned PDF (little or no text): look at the pages visually and OCR them
        if total < 200 and doc.page_count:
            result["meta"]["scanned"] = True
            for i in range(min(3, doc.page_count)):
                pix = doc[i].get_pixmap(matrix=fitz.Matrix(2, 2))
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                result["visuals"].append(_visual(img))
                if cfg.get("enable_ocr"):
                    txt = clean_text(_ocr(img))
                    if txt:
                        result["pages"].append((i + 1, txt))


def _pdf_date(raw: str) -> str:
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?", raw or "")
    if not m:
        return ""
    return "-".join(x for x in m.groups() if x)


def _extract_image(path, thumb_path, cfg, result):
    from PIL import Image, ImageOps

    try:
        from pillow_heif import register_heif_opener  # optional HEIC support
        register_heif_opener()
    except Exception:
        pass
    with Image.open(path) as img:
        try:
            exif = img.getexif()
        except Exception:
            exif = {}
        img = ImageOps.exif_transpose(img)
        result["meta"] = {"width": img.width, "height": img.height}
        if exif:
            taken = exif.get(36867) or exif.get(306)
            if taken:
                result["meta"]["taken"] = str(taken)
            model = exif.get(272)
            if model:
                result["meta"]["camera"] = str(model).strip()
        result["thumb"] = _save_thumb(img, thumb_path)
        result["visuals"].append(_visual(img))
        if cfg.get("enable_ocr"):
            txt = clean_text(_ocr(img.convert("RGB")))
            if len(re.findall(r"[A-Za-z]{3,}", txt)) >= 3:  # ignore OCR noise
                result["pages"].append((None, txt))


def _extract_video(path, thumb_path, cfg, result):
    import cv2
    from PIL import Image

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError("video could not be opened (codec not supported)")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = frames / fps if fps > 0 else 0
        result["meta"] = {"duration": round(duration, 1),
                          "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                          "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}
        k = max(1, int(cfg.get("video_frames", 8)))
        if frames <= 0:  # some containers don't report a frame count: walk the stream instead
            step = int(max(1, (fps or 25) * 2))
            n = 0
            while len(result["visuals"]) < k * 4:
                ok, frame = cap.read()
                if not ok:
                    break
                if n % step == 0:
                    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    result["visuals"].append(_visual(img))
                    result["frame_times"].append(round(n / fps, 1) if fps else 0)
                n += 1
            if result["visuals"]:
                pick = list(dict.fromkeys(round(i * (len(result["visuals"]) - 1) / max(1, k - 1))
                                          for i in range(min(k, len(result["visuals"])))))
                result["visuals"] = [result["visuals"][i] for i in pick]
                result["frame_times"] = [result["frame_times"][i] for i in pick]
                result["thumb"] = _save_thumb(result["visuals"][min(1, len(result["visuals"]) - 1)], thumb_path)
                result["meta"]["duration"] = round(n / fps, 1) if fps else 0
            return
        targets =[int(frames * (0.03 + 0.94 * i / max(1, k - 1))) for i in range(k)] if frames > k else list(range(max(frames, 1)))
        for idx in targets:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                continue
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            result["visuals"].append(_visual(img))
            result["frame_times"].append(round(idx / fps, 1) if fps else 0)
            if not result["thumb"] and idx >= frames * 0.08:
                result["thumb"] = _save_thumb(img, thumb_path)
        if not result["thumb"] and result["visuals"]:
            result["thumb"] = _save_thumb(result["visuals"][0], thumb_path)
    finally:
        cap.release()
    if cfg.get("enable_transcription"):
        txt = _transcribe(path, cfg)
        if txt:
            result["pages"].append(("transcript", txt))


def _transcribe(path, cfg) -> str:
    try:
        from faster_whisper import WhisperModel  # optional
        model = WhisperModel(cfg.get("whisper_model", "base"), device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(path))
        return clean_text(" ".join(s.text for s in segments))
    except Exception as exc:
        print(f"[transcribe] {path.name}: {exc}")
        return ""


def _extract_document(path, thumb_path, result):
    ext = path.suffix.lower()
    text = ""
    if ext in {".txt", ".md", ".csv", ".json"}:
        text = _read_text_file(path)
    elif ext in {".html", ".htm"}:
        raw = _read_text_file(path)
        t = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
        if t and t.group(1).strip():
            result["title"] = html.unescape(t.group(1).strip())
        raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
        raw = re.sub(r"(?i)</(p|div|h\d|li|br|tr)>", "\n", raw)
        text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    elif ext == ".docx":
        text = _xml_text(path, ["word/document.xml"], r"<w:t[^>]*>(.*?)</w:t>", "</w:p>")
    elif ext == ".pptx":
        with zipfile.ZipFile(path) as z:
            slides = sorted(n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml", n))
        text = _xml_text(path, slides, r"<a:t>(.*?)</a:t>", "</a:p>")
    elif ext == ".odt":
        text = _xml_text(path, ["content.xml"], r">([^<]+)<", "</text:p>")
    elif ext == ".rtf":
        raw = _read_text_file(path)
        raw = re.sub(r"\\par[d]?", "\n", raw)
        raw = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", raw)
        text = raw
    text = clean_text(text)
    # first meaningful line as a title for articles
    first = next((ln.strip("# ").strip() for ln in text.splitlines() if ln.strip()), "")
    if 8 <= len(first) <= 120 and ext in {".txt", ".md", ".docx", ".odt"}:
        result["title"] = first
    result["meta"] = {"words": len(text.split())}
    # split long docs into pseudo-pages of ~600 words for snippets
    words = text.split()
    for i in range(0, len(words), 600):
        result["pages"].append((i // 600 + 1, " ".join(words[i:i + 600])))
    result["thumb"] = False


def _xml_text(path, members, pattern, para_end) -> str:
    out = []
    with zipfile.ZipFile(path) as z:
        for name in members:
            if name not in z.namelist():
                continue
            xml = z.read(name).decode("utf-8", "ignore").replace(para_end, para_end + "\n")
            for line in xml.split("\n"):
                pieces = re.findall(pattern, line, re.S)
                if pieces:
                    out.append(html.unescape("".join(pieces)))
    return "\n".join(out)


def file_dates(path: Path) -> dict:
    st = path.stat()
    return {"mtime": st.st_mtime, "size": st.st_size,
            "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")}
