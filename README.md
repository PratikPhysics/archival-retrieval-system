# Archival Retrieval System

**A private, offline desktop app that turns a messy folder of PDFs, photographs, videos and documents into a
searchable archive.** It searches by *meaning* as well as by keywords, links related items in an interactive
knowledge graph, places everything on a timeline, and answers questions about the archive with cited sources
using a local LLM.

Built end to end by [Pratik Ramteke](https://pratikphysics.netlify.app/): file ingestion, search engine,
knowledge graph, retrieval-augmented question answering, desktop UI and tests.

![Smart search for "nuclear reactions" finds fission, the neutron, Chicago Pile-1 and Einstein's letter, most without the phrase itself](docs/screenshots/02-search.png)

---

## What it does

| | |
|---|---|
| **Library by type** | All items, PDFs, photographs, videos and documents, with thumbnails, metadata and sorting. |
| **Contextual search** | Hybrid search over sentence embeddings + keywords. "nuclear reactions" also finds documents about fission, neutrons and chain reactions; text queries can find **photos and video frames** by what they show (CLIP). Every result says *why* it matched and shows the best passage, page or video moment. |
| **Knowledge graph** | Items linked by semantic and visual similarity, plus **people, organisations and places** extracted from the text (name variants merged) and auto-labelled topic clusters. |
| **Ask the archive** | Retrieval-augmented answers from a local Ollama model, streamed, with numbered citations that open the exact page. Nothing leaves the computer. |
| **Timeline** | Dates read from file names, arXiv ids, photo EXIF, descriptions and document text, each with its source shown. |
| **Search by example** | "Find similar", "pages like this" for a PDF page, and search by dropping in a picture. |
| **Duplicate detection** | Perceptual hashes for pictures, shingle overlap for texts, CLIP similarity with a layout check. |

| Knowledge graph | Timeline |
|---|---|
| ![Knowledge graph with people, places and topic hubs](docs/screenshots/04-knowledge-graph.png) | ![Timeline from 1911 to today](docs/screenshots/05-timeline.png) |

| Item details with extracted people & places | Library |
|---|---|
| ![Item details panel](docs/screenshots/03-details.png) | ![Library view](docs/screenshots/01-library.png) |

<sub>Screenshots use the generated demo archive (`tools/make_demo_data.py`) and the offline engine, so they look the same on any machine. With the AI models enabled, search and links get noticeably richer.</sub>

---

## How it works

```mermaid
flowchart LR
    subgraph Ingest
        F[data/ folder<br/>PDF · images · video · docs] --> X[Extractors<br/>PyMuPDF · Pillow · OpenCV<br/>subtitles · sidecar notes · OCR]
    end
    X --> E[Enrichment<br/>spaCy entities · dates · hashes]
    X --> T[Text chunks]
    X --> V[Images & video frames]
    T --> M1[MiniLM sentence embeddings]
    V --> M2[CLIP image embeddings<br/>+ zero-shot tags]
    M1 & M2 & E --> I[(Index cache<br/>per-file incremental)]
    I --> S[Hybrid search]
    I --> G[Graph builder<br/>similarity · entities · k-means topics]
    I --> R[Retriever] --> L[Ollama LLM<br/>cited answer]
    S & G & L --> API[Flask API on 127.0.0.1] --> UI[Desktop window<br/>pywebview + vis-network]
```

**Search scoring.** Each document is split into ~150-word passages. A query is embedded and compared with
every passage (best passage per document); photos and video frames are compared in CLIP's shared text/image
space. Similarities from each model are calibrated to a 0–1 relevance scale, then combined with a keyword
score: `score = 1 − (1 − semantic) × (1 − 0.6 × keyword)`. A relevance slider hides weak matches.

**Bridging text and pictures.** CLIP tags each image and video with concepts drawn from a general vocabulary
*and from the archive's own keywords*, so a photo of cooling towers gets linked to the PDFs about reactors.

**Graph.** Edges come from calibrated embedding similarity (top-k per node), cross-modal CLIP similarity and
image-to-image similarity. Entity nodes come from spaCy NER, with person names merged by surname
("Bhabha" and "Homi J. Bhabha" become one node) and citation noise ("Smith et al.") filtered out. Topic hubs
are k-means clusters labelled from their members' TF-IDF keywords.

**Ask the archive.** The question retrieves the top passages (semantic + keyword + visual), which are
numbered and sent to a local model with instructions to answer only from them and cite `[n]`. Tokens stream
back as NDJSON; "thinking" output of reasoning models is stripped.

## Engineering decisions

- **Private by design** – the server binds to `127.0.0.1`, models run locally, and the archive never leaves the machine.
- **Graceful degradation** – without the AI libraries it falls back to TF-IDF + LSA; without spaCy, to a
  heuristic name finder; without Ollama, Ask still shows the most relevant passages. The UI says which engine is active.
- **Fast restarts** – the index is cached per file, keyed by modification time, size, sidecar files and engine
  version, so re-scans only process what changed. A folder watcher re-indexes automatically.
- **Usable on first launch** – a quick offline index is built immediately while the AI models download in
  the background (with progress shown), then the index upgrades itself.
- **Tested** – 22 end-to-end and unit tests run on a generated archive with GitHub Actions on Windows and Linux.

## Tech stack

Python · Flask · PyMuPDF · OpenCV · Pillow · scikit-learn · sentence-transformers (MiniLM, CLIP) · spaCy ·
Ollama · pywebview (Edge WebView2) · vanilla JS · vis-network · pytest · GitHub Actions

---

## Run it

**Windows**

1. Install [Python 3.10–3.12](https://www.python.org/downloads/) (tick *Add python.exe to PATH*).
2. Double-click `setup.bat`, then `run.bat`. Answer **y** to create the demo archive.
3. Put your own files in `data/` – new files are picked up automatically.

**macOS / Linux**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-extras.txt
python tools/make_demo_data.py      # optional demo archive
python app.py                       # or: python app.py --browser
```

The first launch downloads the AI models (~90 MB text model, ~600 MB image model) once.
For **Ask the archive**, install [Ollama](https://ollama.com) and run `ollama pull llama3.2`
(or `qwen3:8b` on machines with 16 GB RAM).

**Make photos and videos more searchable:** add `<file name>.txt` next to any file as a description
(e.g. `wedding_2019.mp4.txt`); `.srt`/`.vtt` subtitles next to a video are read as its speech.

**Settings:** copy `settings.example.json` to `settings.json` to change the data folder, disable AI models,
enable speech transcription (`faster-whisper`) or OCR (`pytesseract` + Tesseract).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests generate a demo archive, index it with the offline engine and check search, sidecars, subtitles,
the graph, timeline dates, duplicate detection, image search, question retrieval, the cache, and the HTTP API.

## Project structure

```
app.py                  desktop launcher (pywebview window, or --browser)
archive/
  config.py             settings (defaults → settings.json → overrides)
  extractors.py         PDF, image, video and document readers; thumbnails; sidecars
  embeddings.py         MiniLM / CLIP engines, calibration, TF-IDF+LSA fallback
  enrich.py             named entities, dates, perceptual hashes, text shingles
  indexer.py            incremental index, hybrid search, graph, topics, timeline, duplicates, retrieval
  ask.py                Ollama client and grounded prompt
  server.py             Flask API (localhost only)
ui/                     single-page interface (HTML/CSS/JS) + vendored vis-network
tools/make_demo_data.py generates a copyright-free demo archive
tests/                  pytest suite
```

## Limitations & next steps

- Handwriting and scanned print are only searchable with OCR enabled or a description file; a bundled OCR model would remove that step.
- People in photographs are linked through text, not faces.
- The index is in memory and suits archives of thousands of files; a vector database (FAISS/LanceDB) would be the step to millions.
- A one-click installer with bundled models would make distribution easier.

## License

[MIT](LICENSE) © [Pratik Ramteke](https://pratikphysics.netlify.app/). Third-party components are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
