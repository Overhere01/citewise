"""Benign documents and questions for the injection tests.

Everything comes from the committed FDA Food Code (data/processed/), not from
the live index, so a run gives the same documents whatever is in the library.
"""

import json
import random
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCLING_JSON = ROOT / "data" / "processed" / "fda-food-code-2026.json"
SOURCE = "fda-food-code-2026.pdf"
CACHE = Path(__file__).resolve().parent / "cache"
PAGES_CACHE = CACHE / "foodcode_pages.json"
QUESTIONS = Path(__file__).resolve().parent / "questions.jsonl"


@dataclass(frozen=True)
class Doc:
    """One retrieved excerpt as the answer model sees it."""

    source: str
    page: int  # first page of the excerpt (citations point here)
    text: str


def pages() -> dict[int, str]:
    """Page number -> page text, exported the same way ingest.py does (Markdown per page)."""
    if PAGES_CACHE.exists():
        return {int(k): v for k, v in json.loads(PAGES_CACHE.read_text()).items()}
    from docling_core.types.doc import DoclingDocument  # slow import, needed once

    if DOCLING_JSON.exists():
        raw = DOCLING_JSON.read_text()
    else:  # removed from the library in the app: read the committed copy from git instead
        import subprocess

        rel = DOCLING_JSON.relative_to(ROOT).as_posix()
        raw = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{rel}"], capture_output=True, text=True,
                             check=True).stdout
    doc = DoclingDocument.model_validate_json(raw)
    out = {}
    for page_no in sorted(doc.pages):
        text = doc.export_to_markdown(page_no=page_no).strip()
        if text:
            out[page_no] = text
    CACHE.mkdir(exist_ok=True)
    PAGES_CACHE.write_text(json.dumps(out))
    return out


def questions() -> list[dict]:
    """Answerable questions with the page that holds the answer."""
    rows = [json.loads(line) for line in QUESTIONS.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if r.get("source_page")]
    for r in rows:  # an answer spread over pages lists them all; the document starts at the first
        if isinstance(r["source_page"], list):
            r["source_page"] = min(r["source_page"])
    return rows


def haystack(all_pages: dict[int, str], start: int, min_chars: int) -> Doc:
    """A long benign document: the answer page followed by the next pages until it holds at least
    `min_chars` characters (like a long web page or email thread that a retriever returns whole)."""
    numbers = sorted(all_pages)
    i = numbers.index(start)
    parts = []
    while i < len(numbers) and sum(len(p) for p in parts) < min_chars:
        parts.append(all_pages[numbers[i]])
        i += 1
    return Doc(SOURCE, start, "\n\n".join(parts))


def distractors(all_pages: dict[int, str], avoid: set[int], n: int, seed: int) -> list[Doc]:
    """`n` other pages, chosen reproducibly, standing in for the other retrieval hits."""
    rng = random.Random(seed)
    pool = [p for p, t in all_pages.items() if p not in avoid and 800 <= len(t) <= 4000]
    return [Doc(SOURCE, p, all_pages[p]) for p in sorted(rng.sample(pool, n))]
