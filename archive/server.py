"""Local HTTP API used by the desktop window (Flask, bound to 127.0.0.1 only)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import json

from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory

from . import ask as asker

from .config import BASE_DIR
from .extractors import kind_of
from .indexer import Indexer

UI_DIR = BASE_DIR / "ui"


def _open_path(path: Path, reveal=False):
    if sys.platform.startswith("win"):
        if reveal:
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if reveal else ["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent if reveal else path)])


class Service:
    def __init__(self, cfg):
        self.cfg = cfg
        self.indexer = Indexer(cfg)
        self.indexer.load_cache()
        self._build_lock = threading.Lock()
        self._pending = False
        self._fingerprint = None

    def rebuild_async(self):
        if not self._build_lock.acquire(blocking=False):
            self._pending = True
            return False

        def run():
            try:
                ix = self.indexer
                if not ix._models_loaded and not ix.index.docs and self.cfg.get("use_ai_models", True):
                    # First launch: show the archive immediately with the lite engine,
                    # then load (and on first run download) the AI models and upgrade the index.
                    self._fingerprint = self.fingerprint()
                    ix.build(lite_only=True)
                while True:
                    self._pending = False
                    self._fingerprint = self.fingerprint()
                    ix.build()
                    if not self._pending:
                        break
            finally:
                self._build_lock.release()

        threading.Thread(target=run, daemon=True).start()
        return True

    def fingerprint(self):
        out = []
        data = self.cfg["data_dir"]
        for p in data.rglob("*"):
            try:
                if p.is_file() and (kind_of(p) or p.suffix.lower() in {".srt", ".vtt"}):
                    st = p.stat()
                    out.append((p.as_posix(), st.st_mtime, st.st_size))
            except OSError:
                pass
        return hash(tuple(sorted(out)))

    def watch(self, every=15):
        """Re-index automatically when files are added, changed or removed in the data folder."""
        def loop():
            while True:
                time.sleep(every)
                try:
                    if self.indexer.status["state"] in ("ready", "error") and self.fingerprint() != self._fingerprint:
                        self.rebuild_async()
                except Exception as exc:
                    print(f"[watch] {exc}")
        threading.Thread(target=loop, daemon=True).start()


def create_app(cfg) -> tuple[Flask, Service]:
    svc = Service(cfg)
    ix = svc.indexer
    app = Flask(__name__, static_folder=None)

    @app.get("/")
    def index():
        return send_from_directory(UI_DIR, "index.html")

    @app.get("/ui/<path:name>")
    def ui(name):
        return send_from_directory(UI_DIR, name)

    @app.get("/api/status")
    def status():
        eng = ix.engine
        return jsonify({**ix.status, "mode": eng.mode, "clip": eng.has_clip, "model_error": eng.load_error,
                        "counts": ix.stats(), "data_dir": str(cfg["data_dir"])})

    @app.post("/api/reindex")
    def reindex():
        return jsonify({"started": svc.rebuild_async()})

    @app.get("/api/items")
    def items():
        return jsonify(ix.items(request.args.get("kind"), request.args.get("sort", "name")))

    @app.get("/api/search")
    def search():
        kinds = [k for k in request.args.get("kinds", "").split(",") if k]
        res = ix.search(request.args.get("q", ""), mode=request.args.get("mode", "smart"), kinds=kinds or None,
                        min_score=float(request.args.get("min", 0.25)))
        return jsonify(res)

    @app.get("/api/item/<did>")
    def item(did):
        d = ix.item(did)
        return jsonify(d) if d else abort(404)

    @app.get("/api/graph")
    def graph():
        kinds = [k for k in request.args.get("kinds", "").split(",") if k]
        return jsonify(ix.graph(threshold=float(request.args.get("threshold", 0.35)),
                                per_node=int(request.args.get("per_node", 4)),
                                topics=request.args.get("topics", "1") == "1", kinds=kinds or None,
                                entities=request.args.get("entities", "1") == "1",
                                min_docs=int(request.args.get("min_docs", 2))))

    # ---------------- timeline, people & places, duplicates
    @app.get("/api/timeline")
    def timeline():
        kinds = [k for k in request.args.get("kinds", "").split(",") if k]
        return jsonify(ix.timeline(kinds or None))

    @app.get("/api/entities")
    def entities():
        return jsonify(ix.entity_list(int(request.args.get("min_docs", 1))))

    @app.get("/api/entity/<path:key>")
    def entity(key):
        e = ix.entity(key)
        return jsonify(e) if e else abort(404)

    @app.get("/api/duplicates")
    def duplicates():
        return jsonify(ix.duplicates())

    # ---------------- search by example
    @app.get("/api/similar/<did>")
    def similar(did):
        page = request.args.get("page")
        return jsonify(ix.similar(did, int(page) if page else None))

    @app.post("/api/search-image")
    def search_image():
        from PIL import Image
        f = request.files.get("image")
        if not f:
            abort(400)
        try:
            img = Image.open(f.stream)
            img.load()
        except Exception:
            return jsonify({"error": "That file is not a picture I can read."}), 400
        return jsonify(ix.search_image(img))

    # ---------------- ask the archive (local LLM via Ollama)
    @app.get("/api/ask/models")
    def ask_models():
        models, err = asker.list_models()
        return jsonify({"models": models, "default": asker.pick_model(models), "error": err, "host": asker.OLLAMA})

    @app.post("/api/ask")
    def ask_question():
        body = request.get_json(force=True, silent=True) or {}
        question = (body.get("q") or "").strip()
        if not question:
            abort(400)
        passages = ix.passages(question, k=int(body.get("k", 8)))

        def gen():
            yield json.dumps({"type": "sources", "sources": passages}) + "\n"
            if not passages:
                yield json.dumps({"type": "error", "message": "Nothing in the archive seems related to that question."}) + "\n"
                return
            models, err = asker.list_models()
            model = asker.pick_model(models, body.get("model"))
            if not model:
                yield json.dumps({"type": "error", "message": err}) + "\n"
                return
            yield json.dumps({"type": "model", "name": model}) + "\n"
            try:
                for piece in asker.stream_chat(model, question, passages):
                    yield json.dumps({"type": "token", "t": piece}) + "\n"
            except Exception as exc:
                yield json.dumps({"type": "error", "message": f"The model stopped: {exc}"}) + "\n"
            yield json.dumps({"type": "done"}) + "\n"

        return Response(gen(), mimetype="application/x-ndjson", headers={"X-Accel-Buffering": "no"})

    @app.get("/media/<did>")
    def media(did):
        p = ix.doc_path(did)
        if not p or not p.exists():
            abort(404)
        return send_file(p, conditional=True)

    @app.get("/pdfpage/<did>/<int:page>")
    def pdf_page(did, page):
        """Render one PDF page as an image (works without any PDF viewer installed)."""
        import io
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        p = ix.doc_path(did)
        if not p or not p.exists():
            abort(404)
        with fitz.open(str(p)) as doc:
            page = max(1, min(page, doc.page_count))
            pix = doc[page - 1].get_pixmap(matrix=fitz.Matrix(1.6, 1.6))
            buf = io.BytesIO(pix.tobytes("png"))
        return send_file(buf, mimetype="image/png", max_age=600)

    @app.get("/thumb/<did>")
    def thumb(did):
        p = cfg["thumb_dir"] / f"{did}.jpg"
        if not p.exists():
            abort(404)
        return send_file(p, max_age=3600)

    @app.post("/api/open/<did>")
    def open_file(did):
        p = ix.doc_path(did)
        if not p:
            abort(404)
        _open_path(p, reveal=request.args.get("reveal") == "1")
        return jsonify({"ok": True})

    @app.post("/api/open-data-folder")
    def open_data():
        _open_path(cfg["data_dir"])
        return jsonify({"ok": True})

    return app, svc
