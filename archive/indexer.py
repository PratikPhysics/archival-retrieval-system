"""Scans the data folder, builds the searchable index and the knowledge graph."""
from __future__ import annotations

import hashlib
import pickle
import re
import threading
import time
import traceback
from pathlib import Path

import numpy as np

from . import enrich
from .embeddings import Engine, calibrate, normalize
from .extractors import KIND_LABEL, extract, file_dates, filename_words, is_sidecar, kind_of

CACHE_VERSION = 4

STOPWORDS = set("""a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having he her here
hers herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off on once
only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves
then there these they this those through to too under until up very was we were what when where which while who whom why
will with would you your yours yourself yourselves also may might must shall within without upon via per et al etc using
used use one two three new like get got make made many much well however thus therefore page pages figure fig table
img dsc dscn dcim pxl vid mov scan scanned photo image picture screenshot whatsapp copy final untitled edited jpg png mp4 pdf""".split())

# Generic visual concepts CLIP can recognise; archive keywords are added to this list at index time.
VISUAL_CONCEPTS = """person people crowd portrait child family group of students scientist doctor soldier worker
politician speech meeting conference classroom laboratory hospital factory office library museum city street building
skyscraper house bridge road highway railway train station airport airplane ship boat car truck bus bicycle motorcycle
rocket spacecraft satellite space astronaut planet moon sun stars galaxy telescope earth from space map globe mountain
forest river lake ocean beach desert snow ice glacier volcano waterfall field farm crops garden flowers tree animals dog
cat horse bird fish insect wildlife sky clouds sunset night storm lightning rain flood fire smoke explosion mushroom cloud
nuclear power plant cooling tower reactor radiation warning sign power lines wind turbines solar panels dam oil rig
pipeline coal mine electricity battery engine machine robot computer laptop smartphone screen circuit board server room
microscope chemistry experiment test tubes molecule cells dna medicine surgery x-ray brain heart diagram chart graph
equation whiteboard document handwritten letter newspaper book page magazine poster painting drawing sculpture statue
monument temple church mosque castle ruins ancient artifact coins jewelry clothing food meal kitchen restaurant market
shop money sports football cricket basketball stadium music concert musical instrument dance festival celebration
wedding parade protest war battle tank weapons military aircraft police ceremony flag text logo screenshot""".split("\n")


def _concepts():
    words = " ".join(VISUAL_CONCEPTS).split()
    # rebuild multi-word phrases that matter
    phrases = ["mushroom cloud", "nuclear power plant", "cooling tower", "radiation warning sign", "power lines",
               "wind turbines", "solar panels", "oil rig", "coal mine", "circuit board", "server room", "test tubes",
               "earth from space", "musical instrument", "military aircraft", "group of students", "x-ray"]
    joined = set(phrases)
    skip = set(" ".join(phrases).split()) | {"of", "from"}
    return sorted(joined | {w for w in words if w not in skip})


def doc_id(rel: str) -> str:
    return hashlib.sha1(rel.lower().encode("utf-8")).hexdigest()[:12]


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9\-']+", text.lower()) if t not in STOPWORDS and len(t) > 1]


def chunk_pages(pages, size=150, step=120, max_chunks=1500):
    chunks = []
    for page, text in pages:
        words = text.split()
        if not words:
            continue
        for i in range(0, max(1, len(words) - size + step), step):
            piece = " ".join(words[i:i + size])
            if len(piece) > 20:
                chunks.append((page, piece))
            if len(chunks) >= max_chunks:
                return chunks
    return chunks


class ArchiveIndex:
    """Holds the built index in memory. Replaced atomically after each (re)build."""

    def __init__(self):
        self.docs: list[dict] = []
        self.by_id: dict[str, int] = {}
        self.full_text: list[str] = []
        self.chunk_vecs = np.zeros((0, 1), np.float32)
        self.chunk_doc = np.zeros((0,), np.int32)
        self.chunk_text: list[str] = []
        self.chunk_page: list = []
        self.doc_vecs = np.zeros((0, 1), np.float32)
        self.vis_frames: list = []           # per doc: (k,512) array or None
        self.vis_mean = np.zeros((0, 512), np.float32)
        self.has_vis = np.zeros((0,), bool)
        self.neighbors: list[list[tuple]] = []
        self.clip_text = None                 # CLIP text vector per doc (bridge text <-> pictures)
        self.entities: dict = {}              # key -> {key, name, label, docs}
        self.doc_entities: list[list[str]] = []
        self.dhash: list = []                 # per doc: 64-bit picture hash or None
        self.duplicates: list[dict] = []      # groups of near-identical items
        self.topics: list[dict] = []
        self.doc_topic: list[int] = []
        self.signature = ""


class Indexer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.engine = Engine(cfg, log=self._log)
        self.index = ArchiveIndex()
        self.lock = threading.Lock()
        self.status = {"state": "starting", "message": "Starting…", "progress": 0.0, "errors": [],
                       "last_built": None}
        self.cache_path = cfg["cache_dir"] / "index.pkl"
        self.file_cache: dict = {}
        self._models_loaded = False

    # ------------------------------------------------------------------ helpers
    def _log(self, msg):
        print(f"[archive] {msg}")
        self.status["message"] = msg

    def _set(self, state=None, message=None, progress=None):
        if state is not None:
            self.status["state"] = state
        if message is not None:
            self._log(message)
        if progress is not None:
            self.status["progress"] = float(progress)

    def ensure_models(self):
        if not self._models_loaded:
            self._set("loading", "Loading AI search models… (your archive is usable meanwhile)", 0.02)
            self.engine.load()
            self._models_loaded = True

    def load_cache(self):
        if not self.cache_path.exists():
            return
        try:
            with open(self.cache_path, "rb") as f:
                blob = pickle.load(f)
            if blob.get("version") != CACHE_VERSION:
                return
            self.file_cache = blob.get("files", {})
            if blob.get("index") is not None:
                self.index = blob["index"]
                if blob.get("lsa") is not None:
                    self.engine.lsa = blob["lsa"]
                self.status["last_built"] = blob.get("built")
        except Exception as exc:
            print(f"[archive] cache ignored: {exc}")

    def save_cache(self):
        try:
            tmp = self.cache_path.with_suffix(".tmp")
            with open(tmp, "wb") as f:
                pickle.dump({"version": CACHE_VERSION, "files": self.file_cache, "index": self.index,
                             "lsa": self.engine.lsa if self.engine.mode == "lite" else None,
                             "built": self.status.get("last_built")}, f, protocol=pickle.HIGHEST_PROTOCOL)
            tmp.replace(self.cache_path)
        except Exception as exc:
            print(f"[archive] could not save cache: {exc}")

    # ------------------------------------------------------------------ build
    def build(self, lite_only=False):
        try:
            self._build(lite_only)
        except Exception as exc:
            traceback.print_exc()
            self.status["errors"].append(f"Index build failed: {exc}")
            self._set("error", f"Index build failed: {exc}", 1.0)

    def _build(self, lite_only=False):
        if not lite_only:
            self.ensure_models()
        eng = self.engine
        sig = eng.signature
        data_dir: Path = self.cfg["data_dir"]
        self._set("indexing", "Scanning archive folder…", 0.05)
        files = []
        for p in sorted(data_dir.rglob("*")):
            if not p.is_file() or any(part.startswith(".") for part in p.relative_to(data_dir).parts):
                continue
            if kind_of(p) is None or is_sidecar(p) or p == data_dir / "README.txt":
                continue
            files.append(p)

        errors = []
        records = []
        new_cache = {}
        n = max(1, len(files))
        for i, p in enumerate(files):
            rel = p.relative_to(data_dir).as_posix()
            did = doc_id(rel)
            info = file_dates(p)
            side_mtimes = tuple(sorted(
                s.stat().st_mtime for s in [p.parent / (p.name + ".txt"), p.with_suffix(".srt"), p.with_suffix(".vtt")]
                if s.exists() and s != p))
            key = (info["mtime"], info["size"], side_mtimes, sig)
            cached = self.file_cache.get(rel)
            thumb_path = self.cfg["thumb_dir"] / f"{did}.jpg"
            if cached and cached["key"] == key and (not cached["ex"]["thumb"] or thumb_path.exists()):
                entry = cached
            else:
                self._set(message=f"Reading {p.name}", progress=0.05 + 0.6 * i / n)
                ex = extract(p, thumb_path, self.cfg)
                visuals = ex.pop("visuals")
                frames = eng.encode_images(visuals) if visuals and eng.has_clip else None
                content_chunks = chunk_pages(ex["pages"])
                cvecs = eng.encode_text([c[1] for c in content_chunks]) if (eng.mode == "ai" and content_chunks) else None
                fw = filename_words(p)
                entry = {"key": key, "ex": ex, "frames": frames, "chunks": content_chunks, "cvecs": cvecs,
                         "dhash": enrich.dhash(visuals[0]) if visuals else None,
                         "ents": enrich.extract_entities(enrich.ner_text(ex["title"] or fw, fw, ex["pages"])),
                         "date": enrich.extract_date(p, ex["kind"], ex["meta"], ex["pages"], info),
                         "shingles": enrich.shingles(" ".join(t for pg, t in ex["pages"] if pg != "notes"))
                         if ex["kind"] in ("pdf", "document") else frozenset()}
                if ex.get("error"):
                    errors.append(f"{rel}: {ex['error']}")
            new_cache[rel] = entry
            records.append((rel, did, p, info, entry))
        self.file_cache = new_cache

        self._set(message="Understanding content & building connections…", progress=0.7)
        index = self._assemble(records)
        with self.lock:
            self.index = index
        self.status["last_built"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.status["errors"] = errors
        self.save_cache()
        self._set("ready", f"Indexed {len(index.docs)} items", 1.0)

    def _assemble(self, records) -> ArchiveIndex:
        eng = self.engine
        idx = ArchiveIndex()
        idx.signature = eng.signature
        N = len(records)

        # ---- documents & full text
        for rel, did, p, info, entry in records:
            ex = entry["ex"]
            full = " ".join(t for _, t in ex["pages"])
            doc = {"id": did, "rel": rel, "name": p.name, "ext": p.suffix.lower().lstrip("."),
                   "kind": ex["kind"], "kind_label": KIND_LABEL.get(ex["kind"], ex["kind"]),
                   "title": ex["title"] or filename_words(p), "size": info["size"], "modified": info["modified"],
                   "mtime": info["mtime"], "meta": ex["meta"], "thumb": bool(ex["thumb"]),
                   "frame_times": ex.get("frame_times", []), "error": ex.get("error"),
                   "preview": full[:600], "tags": [], "keywords": [], "entities": [],
                   "date": entry["date"]["date"], "date_label": enrich.pretty_date(entry["date"]["date"]),
                   "date_source": entry["date"]["source"], "year": entry["date"]["year"],
                   "date_sort": entry["date"]["sort"], "undated": entry["date"]["undated"], "folder": "" if Path(rel).parent.as_posix() == "." else Path(rel).parent.as_posix()}
            idx.by_id[did] = len(idx.docs)
            idx.docs.append(doc)
            idx.full_text.append(f"{doc['title']} {filename_words(p)} {full}".lower())

        if N == 0:
            return idx

        # ---- keywords per document (TF-IDF across the archive)
        kw_vocab = self._keywords(idx)

        # ---- visual tags via CLIP zero-shot (photos, videos, scanned PDFs)
        vis_dim = 512
        idx.vis_frames = [entry["frames"] if entry["frames"] is not None and len(entry["frames"]) else None
                          for *_, entry in records]
        idx.has_vis = np.array([f is not None for f in idx.vis_frames], bool)
        idx.vis_mean = np.zeros((N, vis_dim), np.float32)
        for i, f in enumerate(idx.vis_frames):
            if f is not None:
                idx.vis_mean[i] = normalize(f.mean(axis=0))
        if eng.has_clip and idx.has_vis.any():
            vocab = list(dict.fromkeys(_concepts() + kw_vocab))
            vocab_vecs = eng.encode_clip_text([f"a photo of {v}" for v in vocab])
            for i in np.where(idx.has_vis)[0]:
                sims = idx.vis_frames[i] @ vocab_vecs.T          # (frames, vocab)
                s = sims.max(axis=0)
                logits = 100.0 * s
                prob = np.exp(logits - logits.max())
                prob /= prob.sum()
                order = np.argsort(-prob)[:6]
                tags = [vocab[j] for j in order if prob[j] >= 0.03 and s[j] >= 0.20]
                if not tags and s[order[0]] >= 0.21:
                    tags = [vocab[order[0]]]
                idx.docs[i]["tags"] = tags
                idx.full_text[i] += " " + " ".join(tags)

        # ---- text chunks (header chunk + content chunks)
        headers = []
        for i, (rel, did, p, info, entry) in enumerate(records):
            d = idx.docs[i]
            kind_words = {"pdf": "PDF document", "image": "photograph image", "video": "video recording",
                          "document": "text document article"}[d["kind"]]
            h = f"{d['title']}. {filename_words(p)}. {kind_words}."
            if d["tags"]:
                h += " Shows: " + ", ".join(d["tags"]) + "."
            if d["keywords"]:
                h += " Topics: " + ", ".join(d["keywords"][:6]) + "."
            headers.append(h)

        if eng.mode == "lite":
            corpus = headers + [c[1] for *_, e in records for c in e["chunks"]]
            eng.fit_lite(corpus)

        head_vecs = eng.encode_text(headers)
        vec_list, doc_list, txt_list, page_list = [head_vecs], list(range(N)), list(headers), [None] * N
        doc_vecs = np.zeros((N, head_vecs.shape[1]), np.float32)
        for i, (*_, entry) in enumerate(records):
            chunks = entry["chunks"]
            if chunks:
                cv = entry["cvecs"] if eng.mode == "ai" and entry["cvecs"] is not None else eng.encode_text([c[1] for c in chunks])
                vec_list.append(cv)
                doc_list.extend([i] * len(chunks))
                txt_list.extend(c[1] for c in chunks)
                page_list.extend(c[0] for c in chunks)
                doc_vecs[i] = normalize(0.35 * head_vecs[i] + 0.65 * normalize(cv.mean(axis=0)))
            else:
                doc_vecs[i] = head_vecs[i]
        idx.chunk_vecs = np.vstack(vec_list).astype(np.float32)
        idx.chunk_doc = np.array(doc_list, np.int32)
        idx.chunk_text = txt_list
        idx.chunk_page = page_list
        idx.doc_vecs = normalize(doc_vecs)

        # ---- CLIP text vectors of every document (bridge text <-> visuals)
        clip_text = None
        if eng.has_clip:
            clip_text = eng.encode_clip_text(
                [f"{d['title']}. " + ", ".join((d["keywords"] + d["tags"])[:8]) for d in idx.docs])

        idx.clip_text = clip_text

        # ---- people, organisations and places (merged across the archive)
        idx.entities, idx.doc_entities = enrich.canonicalize([entry["ents"] for *_, entry in records])
        for i, keys in enumerate(idx.doc_entities):
            idx.docs[i]["entities"] = [{"key": k, "name": idx.entities[k]["name"], "label": idx.entities[k]["label"]}
                                       for k in keys[:15]]
            idx.full_text[i] += " " + " ".join(idx.entities[k]["name"].lower() for k in keys[:15])

        self._set(message="Linking related items…", progress=0.85)
        idx.neighbors = self._neighbors(idx, clip_text)
        self._topics(idx)
        idx.dhash = [entry["dhash"] for *_, entry in records]
        idx.duplicates = self._find_duplicates(idx, [entry["shingles"] for *_, entry in records])
        return idx

    def _find_duplicates(self, idx: ArchiveIndex, sh) -> list[dict]:
        """Group items that are (nearly) the same picture or the same text."""
        N = len(idx.docs)
        parent = list(range(N))
        why = {}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a, b, reason):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
            why[(min(a, b), max(a, b))] = reason

        pics = [i for i in range(N) if idx.dhash[i] is not None]
        for x in range(len(pics)):
            for y in range(x + 1, len(pics)):
                i, j = pics[x], pics[y]
                ham = enrich.hamming(idx.dhash[i], idx.dhash[j])
                if ham <= 6:
                    union(i, j, f"near-identical picture ({100 - ham * 100 // 64}% match)")
        if self.engine.has_clip and idx.has_vis.any():
            vis = np.where(idx.has_vis)[0]
            sims = idx.vis_mean[vis] @ idx.vis_mean[vis].T
            for a in range(len(vis)):
                for b in range(a + 1, len(vis)):
                    i, j = int(vis[a]), int(vis[b])
                    if idx.dhash[i] is None or idx.dhash[j] is None:
                        continue
                    # same content AND same layout (two different pages of one book look alike to CLIP alone)
                    if sims[a, b] >= 0.975 and enrich.hamming(idx.dhash[i], idx.dhash[j]) <= 14:
                        union(i, j, f"visually almost identical ({sims[a, b] * 100:.0f}%)")
        texts = [i for i in range(N) if len(sh[i]) >= 20]
        for x in range(len(texts)):
            for y in range(x + 1, len(texts)):
                i, j = texts[x], texts[y]
                jac = enrich.jaccard(sh[i], sh[j])
                if jac >= 0.6:
                    union(i, j, f"same text ({jac * 100:.0f}% overlap)")
        groups = {}
        for i in range(N):
            groups.setdefault(find(i), []).append(i)
        out = []
        for members in groups.values():
            if len(members) < 2:
                continue
            reasons = sorted({r for (a, b), r in why.items() if a in members and b in members})
            out.append({"members": [idx.docs[i]["id"] for i in members], "reason": "; ".join(reasons)})
        return out

    def _keywords(self, idx: ArchiveIndex) -> list[str]:
        from sklearn.feature_extraction.text import TfidfVectorizer

        texts = [t if t.strip() else "empty" for t in idx.full_text]
        try:
            vec = TfidfVectorizer(stop_words=list(STOPWORDS | set(_sk_stop())), ngram_range=(1, 2),
                                  sublinear_tf=True, token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b",
                                  max_df=0.8 if len(texts) > 5 else 1.0, max_features=40000)
            x = vec.fit_transform(texts)
        except ValueError:
            return []
        terms = np.array(vec.get_feature_names_out())
        vocab = []
        for i in range(x.shape[0]):
            row = x.getrow(i)
            if row.nnz == 0:
                continue
            order = np.argsort(-row.data)[:14]
            picked = []
            for j in order:
                t = terms[row.indices[j]]
                if any(t in p or p in t for p in picked):   # avoid "nuclear" + "nuclear fission" duplicates
                    continue
                picked.append(t)
                if len(picked) == 8:
                    break
            idx.docs[i]["keywords"] = picked
            vocab.extend(picked[:5])
        # most frequent keywords across the archive become extra CLIP labels
        counts = {}
        for v in vocab:
            counts[v] = counts.get(v, 0) + 1
        return [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])][:300]

    def _neighbors(self, idx: ArchiveIndex, clip_text, top=15):
        eng = self.engine
        N = len(idx.docs)
        out = []
        vis = idx.has_vis
        for start in range(0, N, 512):
            rows = slice(start, min(N, start + 512))
            S = calibrate(idx.doc_vecs[rows] @ idx.doc_vecs.T, eng.text_cal)
            via = np.zeros_like(S, dtype=np.int8)  # 0 = text/context, 1 = visual
            if eng.has_clip and vis.any():
                vr = vis[rows]
                # visual item <-> any document described in text
                cross = calibrate(idx.vis_mean[rows] @ clip_text.T, "clip_cross")
                cross[~vr, :] = 0
                cross_t = calibrate(clip_text[rows] @ idx.vis_mean.T, "clip_cross")
                cross_t[:, ~vis] = 0
                cross = np.maximum(cross, cross_t)
                img = calibrate(idx.vis_mean[rows] @ idx.vis_mean.T, "clip_image")
                img[~vr, :] = 0
                img[:, ~vis] = 0
                V = np.maximum(cross, img) * 0.9
                via = (V > S).astype(np.int8)
                S = np.maximum(S, V)
            for r in range(S.shape[0]):
                i = start + r
                S[r, i] = 0
                order = np.argsort(-S[r])[:top]
                out.append([(int(j), float(S[r, j]), "visual" if via[r, j] else "context")
                            for j in order if S[r, j] > 0.05])
        return out

    def _topics(self, idx: ArchiveIndex):
        N = len(idx.docs)
        idx.topics, idx.doc_topic = [], [-1] * N
        if N < 4:
            return
        from sklearn.cluster import KMeans

        k = int(min(12, max(2, round((N / 2) ** 0.5))))
        try:
            labels = KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(idx.doc_vecs)
        except Exception:
            return
        for c in range(k):
            members = [i for i in range(N) if labels[i] == c]
            if not members:
                continue
            score = {}
            for i in members:
                for rank, kw in enumerate(idx.docs[i]["keywords"][:6] + idx.docs[i]["tags"][:3]):
                    score[kw] = score.get(kw, 0) + 1.0 / (1 + rank * 0.5)
            label = [k for k, _ in sorted(score.items(), key=lambda kv: -kv[1])[:3]]
            tid = len(idx.topics)
            idx.topics.append({"id": f"topic-{tid}", "label": " · ".join(label) or f"Group {tid + 1}",
                               "members": [idx.docs[i]["id"] for i in members]})
            for i in members:
                idx.doc_topic[i] = tid

    # ------------------------------------------------------------------ queries
    def search(self, query: str, mode="smart", kinds=None, min_score=0.25, limit=200):
        eng = self.engine
        with self.lock:
            idx = self.index
        N = len(idx.docs)
        q = query.strip()
        if not q or N == 0:
            return []
        terms = list(dict.fromkeys(tokenize(q)))
        # ---- keyword score
        kw = np.zeros(N, np.float32)
        if terms:
            pats = [re.compile(r"\b" + re.escape(t[:-1] if len(t) > 4 and t.endswith("s") else t)) for t in terms]
            phrase = q.lower()
            for i, txt in enumerate(idx.full_text):
                hit = sum(1 for p in pats if p.search(txt))
                if hit:
                    kw[i] = 0.75 * hit / len(pats) + (0.25 if len(terms) > 1 and phrase in txt else 0.0)
                    if len(terms) == 1:
                        kw[i] = min(1.0, kw[i] / 0.75)
        # ---- semantic text score (best matching passage per document)
        text_sem = np.zeros(N, np.float32)
        best_chunk = np.full(N, -1, np.int64)
        if mode != "keyword" and len(idx.chunk_vecs) and eng.mode == idx.signature.split("|")[0]:
            try:
                qv = eng.encode_text([q])[0]
                sims = idx.chunk_vecs @ qv
                order = np.argsort(-sims)
                seen = set()
                for c in order:
                    d = idx.chunk_doc[c]
                    if d in seen:
                        continue
                    seen.add(d)
                    text_sem[d] = sims[c]
                    best_chunk[d] = c
                    if len(seen) == N:
                        break
                text_sem = calibrate(text_sem, eng.text_cal)
            except Exception as exc:
                print(f"[search] text semantic failed: {exc}")
        # ---- visual score (CLIP) for photos & video frames
        vis_sem = np.zeros(N, np.float32)
        best_frame = {}
        if mode != "keyword" and eng.has_clip and idx.has_vis.any():
            qv = eng.encode_clip_text([q, f"a photo of {q}"])
            for i in np.where(idx.has_vis)[0]:
                s = idx.vis_frames[i] @ qv.T  # (frames, 2)
                fr = int(np.argmax(s.max(axis=1)))
                vis_sem[i] = float(s.max())
                best_frame[i] = fr
            vis_sem = calibrate(vis_sem, "clip_cross")

        sem = np.maximum(text_sem, vis_sem)
        if mode == "keyword":
            score = kw
        elif mode == "semantic":
            score = sem
        else:
            score = 1 - (1 - sem) * (1 - 0.6 * kw)

        results = []
        for i in np.argsort(-score):
            if score[i] < min_score or len(results) >= limit:
                break
            d = idx.docs[i]
            if kinds and d["kind"] not in kinds:
                continue
            why, snippet, page, at = [], "", None, None
            if kw[i] > 0:
                why.append("keyword match")
            if text_sem[i] >= 0.25 and mode != "keyword":
                why.append("related meaning")
            if vis_sem[i] >= 0.25 and mode != "keyword":
                why.append("visual match")
                if d["kind"] == "video" and d["frame_times"]:
                    at = d["frame_times"][min(best_frame[i], len(d["frame_times"]) - 1)]
            c = best_chunk[i]
            if c >= 0 and c >= N:  # a content passage, not the header
                snippet, page = idx.chunk_text[c], idx.chunk_page[c]
            elif terms:
                snippet, page = self._keyword_snippet(idx, i, terms)
            if not snippet:
                snippet = d["preview"][:300]
            results.append({**self._card(d), "score": round(float(score[i]), 3), "why": why,
                            "snippet": snippet[:360], "page": page if isinstance(page, int) else None, "at": at})
        return results

    def _keyword_snippet(self, idx, i, terms):
        rows = np.where(idx.chunk_doc == i)[0]
        for c in rows:
            if c < len(idx.docs):
                continue
            low = idx.chunk_text[c].lower()
            if any(t in low for t in terms):
                return idx.chunk_text[c], idx.chunk_page[c]
        return "", None

    def _card(self, d):
        return {k: d.get(k) for k in ("id", "name", "title", "kind", "kind_label", "ext", "size", "modified", "thumb",
                                      "tags", "keywords", "meta", "rel", "folder", "date", "date_label",
                                      "date_source", "year", "undated")}

    def items(self, kind=None, sort="name"):
        with self.lock:
            docs = list(self.index.docs)
        if kind and kind != "all":
            docs = [d for d in docs if d["kind"] == kind]
        key = {"name": lambda d: d["name"].lower(), "date": lambda d: -d["mtime"],
               "size": lambda d: -d["size"], "type": lambda d: (d["kind"], d["name"].lower())}.get(sort)
        docs.sort(key=key or (lambda d: d["name"].lower()))
        return [self._card(d) for d in docs]

    def item(self, did):
        with self.lock:
            idx = self.index
        i = idx.by_id.get(did)
        if i is None:
            return None
        d = idx.docs[i]
        related = [{**self._card(idx.docs[j]), "score": round(s, 3), "via": via}
                   for j, s, via in idx.neighbors[i][:10] if s >= 0.2]
        topic = idx.topics[idx.doc_topic[i]]["label"] if idx.doc_topic and idx.doc_topic[i] >= 0 else None
        dupes = []
        for g in idx.duplicates:
            if did in g["members"]:
                dupes = [{**self._card(idx.docs[idx.by_id[m]]), "reason": g["reason"]} for m in g["members"] if m != did]
        ents = [{**e, "count": len(idx.entities[e["key"]]["docs"])} for e in d.get("entities", [])]
        return {**self._card(d), "preview": d["preview"], "frame_times": d["frame_times"], "error": d["error"],
                "related": related, "topic": topic, "entities": ents, "duplicates": dupes}

    def graph(self, threshold=0.35, per_node=4, topics=True, kinds=None, entities=True, min_docs=2, max_entities=60):
        with self.lock:
            idx = self.index
        nodes, edges, seen = [], [], set()
        keep = {i for i, d in enumerate(idx.docs) if not kinds or d["kind"] in kinds}
        for i in keep:
            d = idx.docs[i]
            nodes.append({"id": d["id"], "label": d["title"][:40], "kind": d["kind"], "title": d["title"],
                          "name": d["name"], "thumb": d["thumb"], "keywords": d["keywords"][:5], "tags": d["tags"][:5],
                          "degree": 0})
        pos = {n["id"]: n for n in nodes}
        for i in keep:
            count = 0
            for j, s, via in idx.neighbors[i]:
                if s < threshold or count >= per_node:
                    break
                if j not in keep:
                    continue
                count += 1
                a, b = sorted((i, j))
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                di, dj = idx.docs[a], idx.docs[b]
                shared = [k for k in (di["keywords"] + di["tags"]) if k in set(dj["keywords"] + dj["tags"])][:4]
                edges.append({"from": di["id"], "to": dj["id"], "value": round(s, 3), "via": via, "shared": shared})
                pos[di["id"]]["degree"] += 1
                pos[dj["id"]]["degree"] += 1
        topic_nodes = []
        if topics:
            for t in idx.topics:
                members = [m for m in t["members"] if m in pos]
                if len(members) < 2:
                    continue
                topic_nodes.append({"id": t["id"], "label": t["label"], "kind": "topic", "members": members})
                for m in members:
                    edges.append({"from": t["id"], "to": m, "value": 0.2, "via": "topic", "shared": []})
        ent_nodes = []
        if entities and idx.entities:
            keep_ids = {idx.docs[i]["id"]: i for i in keep}
            cands = []
            for k, e in idx.entities.items():
                docs = [idx.docs[i]["id"] for i in e["docs"] if idx.docs[i]["id"] in keep_ids]
                if len(docs) >= min_docs:
                    cands.append((len(docs), k, e, docs))
            cands.sort(key=lambda c: (-c[0], c[2]["name"]))
            for n_docs, k, e, docs in cands[:max_entities]:
                nid = "ent:" + k
                ent_nodes.append({"id": nid, "label": e["name"], "kind": "entity", "etype": e["label"],
                                  "count": n_docs, "members": docs})
                for m in docs:
                    edges.append({"from": nid, "to": m, "value": 0.25, "via": "entity", "shared": [e["name"]]})
        return {"nodes": nodes + topic_nodes + ent_nodes, "edges": edges}

    # ------------------------------------------------------------------ timeline, entities, duplicates
    def timeline(self, kinds=None):
        with self.lock:
            docs = list(self.index.docs)
        out = [self._card(d) | {"date_sort": d.get("date_sort", 0)} for d in docs if not kinds or d["kind"] in kinds]
        out.sort(key=lambda d: (d["undated"], d["date_sort"], d["title"].lower()))
        return out

    def entity(self, key):
        with self.lock:
            idx = self.index
        e = idx.entities.get(key)
        if not e:
            return None
        return {"key": key, "name": e["name"], "label": e["label"],
                "items": [self._card(idx.docs[i]) for i in e["docs"]]}

    def entity_list(self, min_docs=1):
        with self.lock:
            idx = self.index
        out = [{"key": k, "name": e["name"], "label": e["label"], "count": len(e["docs"])}
               for k, e in idx.entities.items() if len(e["docs"]) >= min_docs]
        out.sort(key=lambda e: (-e["count"], e["name"]))
        return out

    def duplicates(self):
        with self.lock:
            idx = self.index
        return [{"reason": g["reason"], "items": [self._card(idx.docs[idx.by_id[m]]) for m in g["members"]]}
                for g in idx.duplicates]

    # ------------------------------------------------------------------ search by example
    def similar(self, did, page=None, limit=40):
        """Items like this one (whole item), or passages like one PDF page."""
        with self.lock:
            idx = self.index
        i = idx.by_id.get(did)
        if i is None:
            return []
        eng = self.engine
        if page is not None and len(idx.chunk_vecs):
            rows = [c for c in range(len(idx.docs), len(idx.chunk_doc))
                    if idx.chunk_doc[c] == i and idx.chunk_page[c] == page]
            if rows:
                q = normalize(idx.chunk_vecs[rows].mean(axis=0))
                sims = calibrate(idx.chunk_vecs @ q, eng.text_cal)
                best = {}
                for c in np.argsort(-sims):
                    if c < len(idx.docs):
                        continue
                    d = int(idx.chunk_doc[c])
                    if d == i:
                        continue
                    key = (d, idx.chunk_page[c])
                    if key in best or sims[c] < 0.15:
                        continue
                    best[key] = (float(sims[c]), int(c))
                    if len(best) >= limit:
                        break
                return [{**self._card(idx.docs[d]), "score": round(s, 3), "why": ["similar passage"],
                         "snippet": idx.chunk_text[c][:360], "page": pg if isinstance(pg, int) else None, "at": None}
                        for (d, pg), (s, c) in best.items()]
        return [{**self._card(idx.docs[j]), "score": round(s, 3),
                 "why": ["looks similar" if via == "visual" else "similar content"],
                 "snippet": idx.docs[j]["preview"][:300], "page": None, "at": None}
                for j, s, via in idx.neighbors[i] if s >= 0.15][:limit]

    def search_image(self, pil_image, limit=40):
        """Find items that look like (or are about what's in) a picture you drop in."""
        with self.lock:
            idx = self.index
        eng = self.engine
        N = len(idx.docs)
        score = np.zeros(N, np.float32)
        why = [""] * N
        if eng.has_clip:
            qv = eng.encode_images([pil_image.convert("RGB")])[0]
            for i in np.where(idx.has_vis)[0]:
                s = float(calibrate((idx.vis_frames[i] @ qv).max(), "clip_image"))
                score[i], why[i] = s, "looks similar"
            if idx.clip_text is not None:
                cross = calibrate(idx.clip_text @ qv, "clip_cross") * 0.85
                for i in range(N):
                    if cross[i] > score[i]:
                        score[i], why[i] = float(cross[i]), "about what the picture shows"
        else:
            h = enrich.dhash(pil_image)
            for i, d in enumerate(idx.dhash):
                if d is not None:
                    score[i] = max(0.0, 1 - enrich.hamming(h, d) / 24)
                    why[i] = "same picture" if score[i] > 0.8 else "similar layout"
        out = []
        for i in np.argsort(-score)[:limit]:
            if score[i] < 0.2:
                break
            d = idx.docs[i]
            out.append({**self._card(d), "score": round(float(score[i]), 3), "why": [why[i]],
                        "snippet": d["preview"][:300], "page": None, "at": None})
        return out

    # ------------------------------------------------------------------ passages for "Ask the archive"
    def passages(self, question, k=8, per_doc=3):
        with self.lock:
            idx = self.index
        eng = self.engine
        C = len(idx.chunk_text)
        if not C:
            return []
        terms = list(dict.fromkeys(tokenize(question)))
        score = np.zeros(C, np.float32)
        if len(idx.chunk_vecs) and eng.mode == idx.signature.split("|")[0]:
            try:
                score = calibrate(idx.chunk_vecs @ eng.encode_text([question])[0], eng.text_cal)
            except Exception as exc:
                print(f"[ask] semantic retrieval failed: {exc}")
        if terms:
            pats = [re.compile(r"\b" + re.escape(t[:-1] if len(t) > 4 and t.endswith("s") else t)) for t in terms]
            for c in range(C):
                low = idx.chunk_text[c].lower()
                hit = sum(1 for p in pats if p.search(low))
                if hit:
                    score[c] = 1 - (1 - score[c]) * (1 - 0.5 * hit / len(pats))
        # pictures whose content matches visually contribute their description
        if eng.has_clip and idx.has_vis.any():
            qv = eng.encode_clip_text([question])[0]
            for i in np.where(idx.has_vis)[0]:
                v = float(calibrate((idx.vis_frames[i] @ qv).max(), "clip_cross"))
                rows = np.where(idx.chunk_doc == i)[0]
                for c in rows:
                    score[c] = max(score[c], v * 0.9)
        picked, per = [], {}
        for c in np.argsort(-score):
            if score[c] < 0.12 or len(picked) >= k:
                break
            d = int(idx.chunk_doc[c])
            if per.get(d, 0) >= per_doc:
                continue
            per[d] = per.get(d, 0) + 1
            doc = idx.docs[d]
            pg = idx.chunk_page[c]
            picked.append({"id": doc["id"], "title": doc["title"], "kind": doc["kind"], "name": doc["name"],
                           "page": pg if isinstance(pg, int) else None, "date": doc.get("date_label"),
                           "text": idx.chunk_text[c], "score": round(float(score[c]), 3), "thumb": doc["thumb"]})
        return picked

    def stats(self):
        with self.lock:
            docs = self.index.docs
        counts = {"all": len(docs), "pdf": 0, "image": 0, "video": 0, "document": 0,
                  "duplicates": len(self.index.duplicates)}
        for d in docs:
            counts[d["kind"]] = counts.get(d["kind"], 0) + 1
        return counts

    def doc_path(self, did) -> Path | None:
        with self.lock:
            i = self.index.by_id.get(did)
            if i is None:
                return None
            return self.cfg["data_dir"] / self.index.docs[i]["rel"]


def _sk_stop():
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    return ENGLISH_STOP_WORDS
