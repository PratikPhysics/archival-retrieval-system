"""Embedding engines.

AI mode (preferred):
  * Sentence-Transformers text model -> meaning-based text vectors (contextual search)
  * CLIP -> shared image/text space, so the words "nuclear reactor" can find a photo of one

Lite mode (automatic fallback when the AI libraries are not installed):
  * TF-IDF + Latent Semantic Analysis (LSA), which still links related vocabulary
"""
from __future__ import annotations

import numpy as np


def normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    if m.ndim == 1:
        n = np.linalg.norm(m)
        return m / n if n > 0 else m
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return m / n


# Calibration: raw cosine similarity -> 0..1 relevance. Each model has its own "scale".
CALIBRATION = {
    "ai_text": (0.12, 0.55),     # MiniLM: unrelated ~0.0-0.15, strongly related ~0.6+
    "lite_text": (0.08, 0.62),   # LSA vectors
    "clip_cross": (0.19, 0.12),  # CLIP text<->image: unrelated ~0.15-0.19, match ~0.27-0.33
    "clip_image": (0.62, 0.30),  # CLIP image<->image
}


def calibrate(sim, kind: str):
    lo, span = CALIBRATION[kind]
    return np.clip((np.asarray(sim, dtype=np.float32) - lo) / span, 0.0, 1.0)


class Engine:
    def __init__(self, cfg: dict, log=print):
        self.cfg = cfg
        self.log = log
        self.text_model = None
        self.clip_model = None
        self.mode = "lite"
        self.lsa = None  # (vectorizer, svd or None) in lite mode
        self.load_error = ""

    # ------------------------------------------------------------------ loading
    def load(self):
        if not self.cfg.get("use_ai_models", True):
            self.load_error = "AI models disabled in settings.json"
            return
        import threading
        stop = threading.Event()
        threading.Thread(target=self._watch_downloads, args=(stop,), daemon=True).start()
        try:
            import os
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            # Plain HTTP downloads (the newer Xet transfer can stall on some Windows networks)
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")
            os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "30")
            from sentence_transformers import SentenceTransformer
            cache = str(self.cfg["cache_dir"] / "models")
            self._phase = "text model (one-time ~90 MB)"
            self.log("Loading AI text model…")
            text_model = SentenceTransformer(self.cfg["text_model"], device="cpu", cache_folder=cache)
            try:
                self._phase = "image model (one-time ~600 MB)"
                self.log("Loading AI image model…")
                self.clip_model = SentenceTransformer(self.cfg["clip_model"], device="cpu", cache_folder=cache)
            except Exception as exc:
                self.clip_model = None
                self.load_error = f"CLIP unavailable: {exc}"
                self.log(self.load_error)
            # switch engines only once loading has finished, so search keeps working meanwhile
            self.text_model = text_model
            self.mode = "ai"
        except Exception as exc:
            self.text_model = None
            self.mode = "lite"
            self.load_error = f"{type(exc).__name__}: {exc}"
            self.log(f"AI models unavailable, using lite engine ({self.load_error})")
        finally:
            stop.set()

    def _watch_downloads(self, stop):
        """Report first-run model download progress (Hugging Face writes *.incomplete files)."""
        root = self.cfg["cache_dir"] / "models"
        while not stop.wait(1.5):
            try:
                partial = sum(f.stat().st_size for f in root.rglob("*.incomplete"))
            except OSError:
                continue
            if partial > 0:
                self.log(f"Downloading AI {getattr(self, '_phase', 'model')}: {partial / 1e6:.0f} MB so far")

    @property
    def signature(self) -> str:
        if self.mode == "ai":
            return f"ai|{self.cfg['text_model']}|{self.cfg['clip_model'] if self.clip_model else '-'}"
        return "lite"

    @property
    def has_clip(self) -> bool:
        return self.clip_model is not None

    @property
    def text_cal(self) -> str:
        return "ai_text" if self.mode == "ai" else "lite_text"

    # ------------------------------------------------------------------ text space
    def fit_lite(self, corpus: list[str]):
        """Lite mode only: learn the TF-IDF/LSA space from the whole archive."""
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.decomposition import TruncatedSVD

        corpus = [c if c.strip() else "empty" for c in corpus] or ["empty"]
        vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2),
                              min_df=1, max_df=0.9 if len(corpus) > 10 else 1.0, max_features=60000)
        x = vec.fit_transform(corpus)
        n_comp = min(150, x.shape[0] - 1, x.shape[1] - 1)
        svd = None
        if n_comp >= 2:
            svd = TruncatedSVD(n_components=n_comp, random_state=0)
            svd.fit(x)
        self.lsa = (vec, svd)

    def encode_text(self, texts: list[str], batch_size=32) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.text_dim), dtype=np.float32)
        if self.mode == "ai":
            v = self.text_model.encode(texts, batch_size=batch_size, show_progress_bar=False,
                                       convert_to_numpy=True, normalize_embeddings=True)
            return np.asarray(v, dtype=np.float32)
        vec, svd = self.lsa
        x = vec.transform(texts)
        if svd is not None:
            # blend latent topics (context) with the raw vocabulary (precision)
            latent = normalize(svd.transform(x))
            return latent
        return normalize(x.toarray())

    @property
    def text_dim(self) -> int:
        if self.mode == "ai":
            return int(self.text_model.get_sentence_embedding_dimension())
        vec, svd = self.lsa
        return svd.n_components if svd is not None else len(vec.vocabulary_)

    # ------------------------------------------------------------------ CLIP space
    def encode_images(self, images) -> np.ndarray:
        if not self.has_clip or not images:
            return np.zeros((0, 512), dtype=np.float32)
        v = self.clip_model.encode(list(images), batch_size=16, show_progress_bar=False, convert_to_numpy=True)
        return normalize(v)

    def encode_clip_text(self, texts: list[str]) -> np.ndarray:
        if not self.has_clip or not texts:
            return np.zeros((0, 512), dtype=np.float32)
        # CLIP reads at most 77 tokens; keep prompts short
        short = [" ".join(t.split()[:40]) for t in texts]
        v = self.clip_model.encode(short, batch_size=64, show_progress_bar=False, convert_to_numpy=True)
        return normalize(v)
