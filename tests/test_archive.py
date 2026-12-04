"""End-to-end tests on the generated demo archive, using the offline (lite) engine so they run
anywhere without downloading AI models. Run with:  python -m pytest -q"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from archive import enrich  # noqa: E402
from archive.config import load_settings  # noqa: E402
from archive.indexer import Indexer  # noqa: E402


@pytest.fixture(scope="session")
def archive_dir(tmp_path_factory):
    import make_demo_data

    root = tmp_path_factory.mktemp("archive")
    data = root / "data"
    make_demo_data.main(data / "demo")
    # plant an exact duplicate to exercise duplicate detection
    src = data / "demo" / "photos" / "IMG_2031_beach_sunset.jpg"
    (data / "demo" / "photos" / "IMG_2031_beach_sunset_copy.jpg").write_bytes(src.read_bytes())
    return root


@pytest.fixture(scope="session")
def indexer(archive_dir):
    cfg = load_settings({"data_dir": str(archive_dir / "data"), "cache_dir": str(archive_dir / "cache"),
                         "use_ai_models": False, "enable_ocr": False})
    ix = Indexer(cfg)
    ix.build()
    assert ix.status["state"] == "ready", ix.status
    return ix


def test_indexes_every_kind(indexer):
    counts = indexer.stats()
    assert counts["pdf"] >= 6 and counts["image"] >= 4 and counts["document"] >= 4
    assert counts["video"] == 1
    assert not indexer.status["errors"]


def test_sidecar_files_are_not_items(indexer):
    names = {d["name"] for d in indexer.items()}
    assert "plant_visit_cooling_towers.png.txt" not in names
    assert "reactor_control_room_tour.srt" not in names


def test_search_finds_related_documents(indexer):
    results = indexer.search("nuclear fission reactor", min_score=0.2)
    titles = " ".join(r["title"] for r in results[:6]).lower()
    assert "fission" in titles
    assert all(r["score"] >= 0.2 for r in results)
    assert "butter chicken" not in " ".join(r["title"].lower() for r in results[:3])


def test_sidecar_description_makes_photo_searchable(indexer):
    results = indexer.search("atomic power station school trip", min_score=0.2)
    assert any(r["name"] == "plant_visit_cooling_towers.png" for r in results)


def test_subtitles_make_video_searchable(indexer):
    results = indexer.search("control rods absorb neutrons", min_score=0.2)
    assert any(r["kind"] == "video" for r in results)


def test_category_filter(indexer):
    assert {r["kind"] for r in indexer.search("energy", kinds=["pdf"], min_score=0.05)} <= {"pdf"}


def test_knowledge_graph(indexer):
    g = indexer.graph(threshold=0.2)
    ids = {n["id"] for n in g["nodes"]}
    assert len([n for n in g["nodes"] if n["kind"] not in ("topic", "entity")]) == indexer.stats()["all"]
    assert g["edges"] and all(e["from"] in ids and e["to"] in ids for e in g["edges"])


def test_item_detail_and_related(indexer):
    d = indexer.items(kind="pdf")[0]
    item = indexer.item(d["id"])
    assert item["title"] and "related" in item and "entities" in item


def test_timeline_dates(indexer):
    tl = {d["name"]: d for d in indexer.timeline()}
    assert tl["1986-04-29_Chernobyl_Accident_Report.txt"]["date"] == "1986-04-29"
    assert tl["1986-04-29_Chernobyl_Accident_Report.txt"]["date_source"] == "file name"
    assert tl["IMG_2031_beach_sunset.jpg"]["undated"]      # camera counter is not a year


def test_duplicates(indexer):
    groups = indexer.duplicates()
    names = [{i["name"] for i in g["items"]} for g in groups]
    assert {"IMG_2031_beach_sunset.jpg", "IMG_2031_beach_sunset_copy.jpg"} in names


def test_search_by_image(indexer, archive_dir):
    from PIL import Image

    img = Image.open(archive_dir / "data" / "demo" / "photos" / "DSC_7781.jpg")
    assert indexer.search_image(img)[0]["name"] == "DSC_7781.jpg"


def test_passages_for_questions(indexer):
    passages = indexer.passages("What happened at Chernobyl?")
    assert passages and "Chernobyl" in passages[0]["name"]


def test_rebuild_uses_cache(indexer):
    import time

    t = time.time()
    indexer.build()
    assert time.time() - t < 10


# ---------------------------------------------------------------- enrichment units

@pytest.mark.parametrize("name,expected", [
    ("1944-03-12_letter.jpg", "1944-03-12"),
    ("arXiv-2610.20072_paper.pdf", "2026-10"),
    ("1954_Einstein_photo.jpg", "1954"),
    ("P-2003-000010001 - Copy.jpeg", None),   # catalogue number, not a year
    ("DSC_1987.jpg", None),                   # camera counter, not a year
])
def test_dates_from_file_names(name, expected):
    got = enrich.extract_date(Path(name), "image", {}, [], {"mtime": 1.7e9})
    assert (None if got["undated"] else got["date"]) == expected


def test_dates_in_text():
    assert enrich.best_text_date("KIEV, April 29, 1986 — An explosion") == (1986, 4, 29)
    assert enrich.best_text_date("his letter of 12 March 1944 to the Trust") == (1944, 3, 12)


def test_entity_name_variants_merge():
    per_doc = [[("Homi J. Bhabha", "person", 2)], [("Bhabha", "person", 1)], [("Bhabha", "norp", 1)]]
    ents, doc_keys = enrich.canonicalize(per_doc)
    assert ents["person:bhabha"]["name"] == "Homi J. Bhabha"
    assert ents["person:bhabha"]["docs"] == [0, 1, 2]


def test_dhash_detects_resized_copy():
    from PIL import Image, ImageDraw

    a = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(a).ellipse((100, 50, 300, 250), fill="black")
    b = a.resize((200, 150))
    c = Image.new("RGB", (400, 300), "black")
    assert enrich.hamming(enrich.dhash(a), enrich.dhash(b)) <= 6
    assert enrich.hamming(enrich.dhash(a), enrich.dhash(c)) > 6


# ---------------------------------------------------------------- HTTP API

def test_http_api(indexer):
    from archive.server import create_app

    app, svc = create_app(indexer.cfg)
    svc.indexer.index = indexer.index          # reuse the built index
    svc.indexer.engine = indexer.engine
    c = app.test_client()
    assert c.get("/").status_code == 200
    st = c.get("/api/status").get_json()
    assert st["counts"]["all"] == indexer.stats()["all"]
    item = c.get("/api/items?kind=pdf").get_json()[0]
    assert c.get(f"/pdfpage/{item['id']}/1").mimetype == "image/png"
    r = c.get(f"/media/{item['id']}", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.data) == 100
    assert c.get("/api/search?q=solar+panels").get_json()
    assert c.get("/api/timeline").get_json()
    assert "nodes" in c.get("/api/graph").get_json()
    buf = io.BytesIO()
    from PIL import Image
    Image.new("RGB", (64, 64), "red").save(buf, "PNG")
    buf.seek(0)
    assert c.post("/api/search-image", data={"image": (buf, "x.png")}).status_code == 200
    ask = c.post("/api/ask", json={"q": "What happened at Chernobyl?"})
    first = ask.get_data(as_text=True).splitlines()[0]
    assert '"sources"' in first
