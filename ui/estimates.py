"""Time estimates before a job starts, and progress while it runs.

Estimates learn from this Mac: indexing reads the per-page and per-chunk
times ingest.py saved on its last run (chroma_db/timings.json), and evals read
answer and grading times from earlier runs with the same grader. The defaults
below are only used until then.

Each job stores its plan (the estimate per step) in job.outputs["plan"], so
progress can be weighted by how long each step should take rather than by
counting steps.
"""

import json
import os
import re
import statistics
from datetime import datetime
from pathlib import Path

import jobs
import settings

STARTUP_SECONDS = 20  # Python imports and loading models before the first step
# Indexing, until ingest.py has timed a run here: seconds per page to convert a new PDF with Docling
# or load cached output, seconds per chunk to embed, and chunks per page (the Food Code's ratio).
INGEST_DEFAULTS = {"convert_seconds": 1.2, "load_seconds": 0.28, "embed_seconds": 0.031, "chunks_per_page": 1.72}
ANSWER_SECONDS = 15  # per question, for a model with no earlier run
JUDGE_SECONDS = 240  # per answerable question, for a grader with no earlier run (gemma3:27b, 16k, M5 Pro)
REPORT_SECONDS = 90  # the PDF report, with the AI-written summary

EVAL_DIR = settings.PROJECT_ROOT / "eval"


# ---------- indexing ----------

def ingest_rates() -> dict:
    try:
        saved = json.loads((settings.CHROMA_PATH / "timings.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        saved = {}
    return INGEST_DEFAULTS | {k: v for k, v in saved.items() if k in INGEST_DEFAULTS}


def pdf_pages(source: Path | bytes) -> int:
    """Page count, read quickly with pdfium (no parsing)."""
    import pypdfium2

    try:
        pdf = pypdfium2.PdfDocument(source if isinstance(source, bytes) else str(source))
        n = len(pdf)
        pdf.close()
        return n
    except Exception:
        size = len(source) if isinstance(source, bytes) else source.stat().st_size
        return max(1, size // 50_000)  # unreadable here; a rough guess from the file size


def ingest_plan(docs: list[tuple[str, int, bool]]) -> dict:
    """docs: (name, pages, has cached Docling output) for every PDF the run will read."""
    rates = ingest_rates()
    pdfs = []
    for name, pages, cached in docs:
        step = "load" if cached else "convert"
        pdfs.append({"name": name, "pages": pages, "step": step, "seconds": pages * rates[f"{step}_seconds"]})
    chunks = sum(p["pages"] for p in pdfs) * rates["chunks_per_page"]
    embed = chunks * rates["embed_seconds"]
    return {"pdfs": pdfs, "chunks": round(chunks), "embed": embed,
            "total": STARTUP_SECONDS + sum(p["seconds"] for p in pdfs) + embed}


def library_plan(new: dict[str, bytes] | None = None, drop=(), restore: list[Path] = ()) -> dict:
    """The plan for rebuilding the index over data/raw/, plus uploads not saved yet (name -> bytes),
    minus documents about to be removed (names), plus removed PDFs about to be restored (paths).

    An upload replacing a file of the same name is converted again, since its cached output is dropped.
    A restored PDF brings its cached output back with it when it has one.
    """
    new = new or {}
    docs = {p.name: (pdf_pages(p), (settings.PROCESSED_DIR / f"{p.stem}.json").exists())
            for p in settings.RAW_DIR.glob("*.pdf") if p.name not in drop}
    for name, data in new.items():
        docs[name] = (pdf_pages(data), False)
    for pdf in restore:
        docs[pdf.name] = (pdf_pages(pdf), (pdf.parent / f"{pdf.stem}.json").exists())
    return ingest_plan([(name, pages, cached) for name, (pages, cached) in sorted(docs.items())])


def ingest_progress(job: jobs.Job):
    text = job.log_text()
    if "Stored" in text:
        return 1.0, "Done"
    plan = job.outputs.get("plan")
    if not plan:  # a job started before plans existed
        return (0.6, "Embedding the text…") if "Embedding with" in text else (0.2, "Reading the documents…")
    total, pdfs = plan["total"], plan["pdfs"]
    before_embed = total - plan["embed"]
    embedded = re.findall(r"embedded (\d+)/(\d+) chunks", text)
    if embedded:
        k, n = map(int, embedded[-1])
        return (before_embed + plan["embed"] * k / n) / total, f"Embedding the text: {k} of {n} chunks"
    if "Embedding with" in text:
        return before_embed / total, "Embedding the text…"
    if re.search(r"^\d+ chunks$", text, re.M):
        return before_embed / total, "Splitting into chunks…"
    docs = re.findall(r"^\[(\d+)/(\d+)\] (.+)$", text, re.M)
    if not docs:
        return 0.0, "Starting…"
    i, n, name = int(docs[-1][0]), int(docs[-1][1]), docs[-1][2]
    done = STARTUP_SECONDS + sum(p["seconds"] for p in pdfs[:i - 1])
    current = pdfs[i - 1] if i <= len(pdfs) else None
    if current is None:
        return done / total, f"Document {i} of {n}: {name}"
    # No progress lines inside one document: assume it goes at the planned pace, never quite finishing.
    within = min(0.95, max(0.0, job.elapsed() - done) / max(current["seconds"], 1))
    what = ("converting with Docling (the slow step; it can't pause mid-document)"
            if current["step"] == "convert" else "reading")
    return (done + within * current["seconds"]) / total, f"Document {i} of {n}: {what} {name}"


# ---------- evaluation ----------

def _past_runs() -> list[tuple[dict, list[dict], float]]:
    """(meta, results, seconds from start to saved) for every run answered and judged in one go."""
    runs = []
    for p in sorted([*EVAL_DIR.glob("runs/*.json"), *EVAL_DIR.glob("runs-*/*.json")]):
        try:
            run = json.loads(p.read_text())
            meta, results = run["run"], run["results"]
            if "rejudged_from" in meta:  # graded again later: its file time says nothing about grading
                continue
            took = os.path.getmtime(p) - datetime.fromisoformat(meta["started"]).timestamp()
            runs.append((meta, results, took))
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            continue
    return runs


def answer_seconds(model: str) -> float:
    """Mean seconds per question from the model's latest run."""
    for meta, results, _ in reversed(_past_runs()):
        if meta.get("model") == model and results:
            return statistics.mean(r["seconds"] for r in results)
    return ANSWER_SECONDS


def judge_seconds(model: str, judge: str) -> float:
    """Seconds to grade one answerable question with this grader: this model's latest run if it has
    one (longer answers take longer to grade), else the median over other models."""
    per_model = {}
    for meta, results, took in _past_runs():
        if meta.get("judge") != judge:
            continue
        graded = sum(1 for r in results if r["answerable"] and not r["error"])
        if not graded:
            continue
        secs = meta.get("judging_seconds") or took - sum(r["seconds"] for r in results)
        per_model[meta["model"]] = secs / graded
    if model in per_model:
        return per_model[model]
    return statistics.median(per_model.values()) if per_model else JUDGE_SECONDS


def eval_plan(models: list[str], questions: int, answerable: int, judge: str, report: bool = True) -> dict:
    steps = [{"model": m, "answer": STARTUP_SECONDS + questions * answer_seconds(m),
              "judge": answerable * judge_seconds(m, judge)} for m in models]
    report_secs = REPORT_SECONDS if report else 0
    return {"models": steps, "answerable": answerable, "report": report_secs,
            "total": sum(s["answer"] + s["judge"] for s in steps) + report_secs}


def eval_progress(job: jobs.Job):
    """Overall progress from the markers the job prints and run_eval's own progress lines."""
    text = job.log_text()
    plan = job.outputs.get("plan")
    marks = re.findall(r"^######## (.+?) \((\d+)/(\d+)\)$", text, re.M)
    if "######## report" in text:
        return (1 - plan["report"] / plan["total"] if plan else 0.98), "Writing the PDF report…"
    if not marks:
        return 0.0, "Starting…"
    model, i, n = marks[-1][0], int(marks[-1][1]), int(marks[-1][2])
    tail = text[text.rfind(f"######## {model} ({i}/{n})"):]
    judged = re.findall(r"judged (\d+)/(\d+)", tail)
    answered = re.findall(r"\[(\d+)/(\d+)\]", tail)
    if plan:
        step = plan["models"][i - 1]
        a, j, graded = step["answer"], step["judge"], max(plan["answerable"], 1)
    else:  # a job started before plans existed: answering ~10% of a model's time
        a, j, graded = 0.1, 0.9, None
    if judged:  # one line per graded answer, numbered by position among all questions
        k, m = len(judged), graded or int(judged[-1][1])
        within, what = a + j * min(k / m, 1.0), f"grading answer {k} of {m}"
    elif "Judging with" in tail:
        within, what = a, "loading the grader"
    elif answered:
        k, m = map(int, answered[-1])
        within, what = a * k / m, f"answering question {k} of {m}"
    else:
        within, what = 0.0, "loading the model"
    if plan:
        before = sum(s["answer"] + s["judge"] for s in plan["models"][:i - 1])
        fraction = (before + within) / plan["total"]
    else:
        fraction = (i - 1 + within) / n * 0.97
    return fraction, f"Model {i} of {n} ({model}): {what}"


PROGRESS = {"ingest": ingest_progress, "eval": eval_progress}
PAUSE_POINT = {"ingest": "the current document or batch of chunks", "eval": "the current question"}
