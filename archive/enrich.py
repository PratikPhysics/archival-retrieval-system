"""Per-file enrichment: named entities (people, organisations, places), dates for the timeline,
and fingerprints for duplicate detection."""
from __future__ import annotations

import re
import zlib
from datetime import datetime

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
MON_RE = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
THIS_YEAR = datetime.now().year

# --------------------------------------------------------------------------- duplicates

def dhash(pil_image, size=8) -> int:
    """64-bit difference hash: near-identical pictures have hashes a few bits apart."""
    img = pil_image.convert("L").resize((size + 1, size))
    px = list(img.tobytes())  # one byte per pixel in "L" mode
    bits = 0
    for row in range(size):
        for col in range(size):
            left = px[row * (size + 1) + col]
            right = px[row * (size + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def shingles(text: str, k=5, keep_mod=3, limit=4000) -> frozenset:
    """A sketch of overlapping 5-word phrases, used to spot near-identical documents."""
    words = re.findall(r"[a-z0-9]+", text.lower())[:20000]
    out = set()
    for i in range(max(0, len(words) - k + 1)):
        h = zlib.crc32(" ".join(words[i:i + k]).encode())
        if h % keep_mod == 0:
            out.add(h)
            if len(out) >= limit:
                break
    return frozenset(out)


def jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# --------------------------------------------------------------------------- entities

_NLP = None
_NLP_TRIED = False

BLACKLIST = set("""arxiv phys rev lett fig figs figure table eq eqs ref refs et al doi http https www journal
appendix section supplementary preprint abstract introduction conclusion theorem lemma proof page pages vol
copyright license creative commons university press springer elsevier nature science ieee aps aip iop
monte carlo gev mev kev tev qcd lhc rhic eft nnlo nlo lo pdf jpg png img dsc fig. tab. eqs. sec sun earth moon
god internet web online inc-ruu""".split())

HONORIFICS = {"sir", "dr", "dr.", "prof", "prof.", "professor", "mr", "mr.", "mrs", "mrs.", "ms", "ms.", "lord",
              "lady", "shri", "sri", "smt", "president", "dear", "my"}

ORG_WORDS = re.compile(r"\b(Institute|University|Trust|Society|Laboratory|Commission|Project|Agency|Library|Archives?|"
                       r"Museum|Company|Corporation|Council|Academy|College|Centre|Center|Foundation|Department|"
                       r"Ministry|Observatory|Organi[sz]ation|Association|Bureau|Office)\b")


def _nlp():
    global _NLP, _NLP_TRIED
    if not _NLP_TRIED:
        _NLP_TRIED = True
        try:
            import spacy
            _NLP = spacy.load("en_core_web_sm", disable=["lemmatizer"])
            _NLP.max_length = 2_000_000
        except Exception as exc:
            print(f"[entities] spaCy model not available ({exc}); using simple name detection")
            _NLP = None
    return _NLP


def ner_text(title: str, fname_words: str, pages) -> str:
    """Text used for entity/date extraction: title, file name, notes, and the start of the content
    (references sections are cut off so that cited authors don't swamp the real subject)."""
    notes = " ".join(t for p, t in pages if p in ("notes", "transcript"))
    # provenance lines ("Source: ...", "Rights: ...") describe the archive, not the subject
    notes = re.sub(r"(?im)^\s*(source|rights|licen[cs]e|credit)s?\s*:.*$", " ", notes)
    notes = re.sub(r"(?i)\b(source|rights)\s*:[^\n]*", " ", notes)
    body = " ".join(t for p, t in pages if p not in ("notes", "transcript"))
    body = re.split(r"\n\s*(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY|Acknowledg(?:e)?ments)\b", body)[0]
    return f"{title}.\n{fname_words}.\n{notes}\n{body[:15000]}"


def extract_entities(text: str) -> list[tuple[str, str, int]]:
    """Return [(surface name, label, count)] with label in person / org / place / norp."""
    counts: dict[tuple[str, str], int] = {}
    nlp = _nlp()
    if nlp is not None:
        for ent in nlp(text).ents:
            label = {"PERSON": "person", "ORG": "org", "GPE": "place", "LOC": "place", "FAC": "place",
                     "NORP": "norp"}.get(ent.label_)
            if label:
                name = _clean(ent.text)
                if name and ORG_WORDS.search(name):
                    label = "org"                       # "... Archives Center", "... Institute"
                elif name and label == "org" and " " not in name and name[1:].islower():
                    label = "person"                    # single capitalised word tagged ORG is usually a surname
                if name:
                    counts[(name, label)] = counts.get((name, label), 0) + 1
    else:
        pat = re.compile(r"\b([A-Z][a-z]+(?:\s+(?:[A-Z]\.\s*)*(?:of\s+|the\s+)?[A-Z][a-z]+){1,4})\b")
        for m in pat.finditer(text):
            name = _clean(m.group(1))
            if name:
                label = "org" if ORG_WORDS.search(name) else "person"
                counts[(name, label)] = counts.get((name, label), 0) + 1
    return [(n, l, c) for (n, l), c in counts.items()]


def _clean(name: str) -> str:
    name = re.sub(r"\s+", " ", name.replace("\n", " ")).strip(" .,;:'\"()[]-")
    name = re.sub(r"['’]s$", "", name)
    if re.search(r"\bet\s+al\b", name):      # citation ("Smith et al."), not a subject of the archive
        return ""
    name = re.sub(r"^(the|The)\s+", "", name)
    if len(name) < 3 or len(name) > 60 or not re.search(r"[A-Za-z]{3}", name):
        return ""
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ .'’&\-]+", name):   # Latin-script names only (drops symbols, Greek letters)
        return ""
    words = name.split()
    if not name[0].isupper():
        return ""
    if len(words) == 1 and len(name) <= 4 and not name.isupper():   # "EoS", "Fig" ...
        return ""
    if len(words) > 6 or name.lower() in BLACKLIST or words[0].lower() in BLACKLIST:
        return ""
    if name.isupper() and len(name) > 8:  # shouted headings, not names
        return ""
    return name


def entity_key(name: str, label: str) -> str:
    words = [w for w in re.split(r"\s+", name) if w.lower().strip(".") not in HONORIFICS]
    if not words:
        return ""
    if label == "person":
        return "person:" + words[-1].lower().strip(".")
    return f"{label}:" + " ".join(w.lower() for w in words)


def canonicalize(per_doc: list[list[tuple[str, str, int]]]):
    """Merge name variants across the archive ("Bhabha", "Homi J. Bhabha" -> one person) and
    return (entities: {key: {...}}, doc_keys: [[key, ...] per doc])."""
    variants: dict[str, dict[str, int]] = {}
    person_keys = set()
    for ents in per_doc:
        for name, label, c in ents:
            if label == "person":
                k = entity_key(name, "person")
                if k:
                    person_keys.add(k)
    doc_keys = []
    for ents in per_doc:
        weights: dict[str, int] = {}
        for name, label, c in ents:
            single = len(name.split()) == 1
            pk = entity_key(name, "person")
            if label != "person" and pk in person_keys and (single or (len(name.split()) <= 3 and not ORG_WORDS.search(name))):
                label = "person"          # e.g. "Tagore" tagged as a nationality/place but known as a person
            if label == "norp":
                continue
            k = entity_key(name, label)
            if not k:
                continue
            weights[k] = weights.get(k, 0) + c
            variants.setdefault(k, {})
            variants[k][name] = variants[k].get(name, 0) + c
        doc_keys.append([k for k, _ in sorted(weights.items(), key=lambda kv: -kv[1])][:25])
    entities = {}
    for k, names in variants.items():
        label = k.split(":", 1)[0]
        multi = {n: c for n, c in names.items() if len(n.split()) > 1}
        pool = multi if (label == "person" and multi) else names
        display = max(pool.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
        entities[k] = {"key": k, "name": display, "label": label, "docs": []}
    for i, keys in enumerate(doc_keys):
        for k in keys:
            entities[k]["docs"].append(i)
    return entities, doc_keys


# --------------------------------------------------------------------------- dates

def _mk(y, m=None, d=None):
    try:
        y = int(y)
        if not 1700 <= y <= THIS_YEAR + 1:
            return None
        if m is not None:
            m = int(m)
            if not 1 <= m <= 12:
                return None
        if d is not None:
            d = int(d)
            datetime(y, m or 1, d)  # validates day
        return (y, m, d)
    except (ValueError, TypeError):
        return None


def _mon(s: str) -> int:
    s = s.lower().rstrip(".")
    return MONTHS.get(s) or MONTHS[s[:3]]


def dates_in_text(text: str):
    """Yield (y, m, d) tuples found in free text, best-specified first in order of appearance."""
    t = text
    for m in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MON_RE}\.?,?\s+(\d{{4}})\b", t, re.I):
        r = _mk(m.group(3), _mon(m.group(2)), m.group(1))
        if r:
            yield m.start(), r
    for m in re.finditer(rf"\b{MON_RE}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", t, re.I):
        r = _mk(m.group(3), _mon(m.group(1)), m.group(2))
        if r:
            yield m.start(), r
    for m in re.finditer(rf"\b{MON_RE}\.?,?\s+(\d{{4}})\b", t, re.I):
        r = _mk(m.group(2), _mon(m.group(1)))
        if r:
            yield m.start(), r
    for m in re.finditer(r"\b(1[7-9]\d{2}|20\d{2})-(\d{2})-(\d{2})\b", t):
        r = _mk(*m.groups())
        if r:
            yield m.start(), r
    for m in re.finditer(r"(?:\b(?:in|of|on|circa|c\.|around|year|dated|since|from)\s+|,\s+)(1[7-9]\d{2}|20\d{2})\b", t, re.I):
        r = _mk(m.group(1))
        if r:
            yield m.start(), r


def best_text_date(text: str):
    found = sorted(dates_in_text(text), key=lambda x: x[0])
    if not found:
        return None
    # prefer the first fully specified date within the opening part, else the first date at all
    first_pos = found[0][0]
    full = [r for pos, r in found if r[2] is not None and pos < first_pos + 400]
    return full[0] if full else found[0][1]


CAMERA_PREFIX = re.compile(r"^(img|dsc|dscn|dcim|pxl|vid|mov|scan|image|photo|p)[_\- ]?\d+", re.I)


def extract_date(path, kind: str, meta: dict, pages, info: dict):
    """Return {"date": "YYYY[-MM[-DD]]", "year": int, "source": str, "sort": float}."""
    name = path.stem
    cand = None
    source = ""
    # 1. explicit date in the file name
    m = re.search(r"(?<!\d)(1[7-9]\d{2}|20\d{2})[-_. ](\d{2})[-_. ](\d{2})(?!\d)", name)
    if m:
        cand, source = _mk(*m.groups()), "file name"
    if not cand:
        m = re.search(r"(?<!\d)(1[7-9]\d{2}|20\d{2})[-_. ](\d{2})(?![\d])", name)
        if m and not CAMERA_PREFIX.match(name):
            cand, source = _mk(m.group(1), m.group(2)), "file name"
    # 2. arXiv identifier (YYMM.NNNNN)
    if not cand:
        m = re.search(r"arxiv[-_ ]?(\d{2})(\d{2})\.\d{4,5}", name, re.I)
        if m:
            cand, source = _mk(2000 + int(m.group(1)), m.group(2)), "arXiv id"
    # 3. a lone year in the file name (not camera counters like IMG_2031)
    if not cand and not CAMERA_PREFIX.match(name):
        # skip catalogue numbers such as "P-2003-000010001" (year followed by a long serial)
        m = re.search(r"(?<!\d)(1[7-9]\d{2}|20[0-2]\d)(?!\d)(?![-_. ]\d{3,})", name)
        if m:
            cand, source = _mk(m.group(1)), "file name"
    # 4. camera EXIF
    if not cand and meta.get("taken"):
        m = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})", meta["taken"])
        if m:
            cand, source = _mk(*m.groups()), "photo EXIF"
    # 5. description / subtitles, then the opening text of the document
    if not cand:
        notes = " ".join(t for p, t in pages if p == "notes")
        if notes:
            cand = best_text_date(notes)
            source = "description" if cand else source
    if not cand:
        body = " ".join(t for p, t in pages if p not in ("notes", "transcript"))[:2500]
        if body:
            cand = best_text_date(body)
            source = "document text" if cand else source
    # 6. PDF metadata
    if not cand and meta.get("created"):
        parts = meta["created"].split("-")
        cand, source = _mk(*parts[:3]), "PDF properties"
    undated = False
    if not cand:
        dt = datetime.fromtimestamp(info["mtime"])
        cand, source, undated = (dt.year, dt.month, dt.day), "file modified", True
    y, mo, d = cand
    label = str(y) + (f"-{mo:02d}" if mo else "") + (f"-{d:02d}" if d else "")
    sort = y + ((mo or 1) - 1) / 12 + ((d or 1) - 1) / 372
    return {"date": label, "year": y, "source": source, "sort": sort, "undated": undated}


def pretty_date(label: str) -> str:
    parts = label.split("-")
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    if len(parts) == 3:
        return f"{int(parts[2])} {names[int(parts[1]) - 1]} {parts[0]}"
    if len(parts) == 2:
        return f"{names[int(parts[1]) - 1]} {parts[0]}"
    return parts[0]
