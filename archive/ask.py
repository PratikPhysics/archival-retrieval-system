"""Ask the archive: answers questions from your own files using a local Ollama model, with citations."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA

# Preferred chat models, best first (first match among the models you have pulled is used)
PREFERRED = ["qwen3", "qwen2.5", "llama3.1", "llama3.2", "gemma3", "gemma2", "mistral", "phi4", "phi3", "deepseek-r1"]

SYSTEM = """You are a careful archivist. Answer the user's question using ONLY the numbered sources from their archive.
- Cite every claim with the source numbers in square brackets, e.g. [1] or [2][4].
- If the sources do not contain the answer, say so plainly and mention what they do contain.
- Be concise: a short paragraph or a few bullet points. Do not invent dates, names or facts."""


def list_models(timeout=2.5) -> tuple[list[str], str]:
    """Return (chat model names, error message)."""
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=timeout) as r:
            data = json.load(r)
    except Exception as exc:
        return [], f"Ollama is not running at {OLLAMA} ({type(exc).__name__})"
    names = [m.get("name", "") for m in data.get("models", [])]
    names = [n for n in names if n and "embed" not in n.lower()]
    if not names:
        return [], "Ollama is running but has no chat models. Open a terminal and run:  ollama pull llama3.2"
    return names, ""


def pick_model(models: list[str], wanted: str | None = None) -> str | None:
    if wanted and wanted in models:
        return wanted
    for pref in PREFERRED:
        for m in models:
            if m.lower().startswith(pref):
                return m
    return models[0] if models else None


def build_prompt(question: str, passages: list[dict]) -> str:
    parts = []
    for n, p in enumerate(passages, 1):
        where = f", page {p['page']}" if p.get("page") else ""
        date = f", dated {p['date']}" if p.get("date") else ""
        parts.append(f"[{n}] {p['title']} ({p['kind']}{where}{date})\n{p['text'].strip()}")
    return "Sources:\n\n" + "\n\n".join(parts) + f"\n\nQuestion: {question}\nAnswer (with [n] citations):"


def stream_chat(model: str, question: str, passages: list[dict]):
    """Yield text pieces as the model writes them."""
    body = json.dumps({
        "model": model,
        "stream": True,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": build_prompt(question, passages)}],
        "options": {"temperature": 0.2, "num_ctx": 8192},
    }).encode()
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"})
    in_think = False
    with urllib.request.urlopen(req, timeout=600) as r:
        for line in r:
            if not line.strip():
                continue
            msg = json.loads(line)
            if msg.get("error"):
                raise RuntimeError(msg["error"])
            piece = (msg.get("message") or {}).get("content", "")
            # hide the private reasoning of "thinking" models (e.g. deepseek-r1, qwen3)
            buf, out = piece, ""
            while buf:
                if in_think:
                    if "</think>" in buf:
                        buf, in_think = buf.split("</think>", 1)[1], False
                    else:
                        buf = ""
                elif "<think>" in buf:
                    before, buf = buf.split("<think>", 1)
                    out, in_think = out + before, True
                else:
                    out, buf = out + buf, ""
            if out:
                yield out
            if msg.get("done"):
                break
