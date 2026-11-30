"""Evaluation page: choose or upload a question set, run the eval on chosen
models in the background, and download the PDF report."""

import re
from datetime import datetime
from pathlib import Path

import ollama
import streamlit as st
from dotenv import dotenv_values

import jobs
import settings
from common import background_notice, duration, installed_chat_models, job_panel
from estimates import eval_plan
from run_eval import EVAL_DIR, parse_questions

BUILT_IN = EVAL_DIR / "questions.jsonl"
UPLOADS = EVAL_DIR / "uploads"
NEW_FILE = "Upload a new file…"

st.title("Evaluation")
st.caption("Test answer models on questions with known answers, then download a PDF report that recommends one.")


def runs_dir_for(questions: Path) -> Path:
    """The built-in set keeps its runs in eval/runs/; each uploaded set gets its own folder."""
    return EVAL_DIR / "runs" if questions == BUILT_IN else EVAL_DIR / f"runs-{questions.stem}"


def report_for(questions: Path) -> Path:
    return EVAL_DIR / "eval_report.pdf" if questions == BUILT_IN else runs_dir_for(questions) / "eval_report.pdf"


def save_upload(name: str, data: bytes) -> Path:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem).strip("._") or "questions"
    path, n = UPLOADS / f"{stem}.jsonl", 2
    while path.exists() and path.read_bytes() != data:
        path, n = UPLOADS / f"{stem}-{n}.jsonl", n + 1
    path.write_bytes(data)
    return path


busy = jobs.running()
# Read the judge from .env now, not from when the app started: eval jobs read the current .env too.
JUDGE = dotenv_values(settings.PROJECT_ROOT / ".env").get("JUDGE_MODEL") or settings.JUDGE_MODEL

# ---------- 1. question set ----------
st.subheader("1. Questions")
uploads = sorted(UPLOADS.glob("*.jsonl")) if UPLOADS.exists() else []
built_in = [f"{BUILT_IN.name} (built-in Food Code set)"] if BUILT_IN.exists() else []  # absent if deleted locally
options = built_in + [p.name for p in uploads] + [NEW_FILE]
choice = st.selectbox("Question set", options, disabled=busy is not None)
questions_path, data = None, None
if choice == NEW_FILE:
    with st.expander("File format", expanded=False):
        st.markdown(
            "A `.jsonl` file: one question per line, as JSON.\n\n"
            "```json\n"
            '{"question": "What temperature must hot-held food be kept at?", '
            '"expected_answer": "57°C (135°F) or above", "source_page": 100}\n'
            '{"question": "What is the federal minimum wage?", "expected_answer": null, "source_page": null}\n'
            "```\n"
            "- `source_page`: the PDF page with the answer (position in the file, 1 = first page), or a list "
            "such as `[100, 636]` when several pages state it.\n"
            "- `document` (optional): the PDF's file name as it appears in the library, such as "
            "`\"Guide.pdf\"`. Add it when the library holds several documents; otherwise page 2 of any "
            "document counts as a match.\n"
            "- Set both to `null` for questions the documents can't answer; the assistant should say "
            "“not covered”. Include some: guessing there is the riskiest mistake.\n"
            "- About 50 questions, at least 5 of them unanswerable, gives a usable result.")
    upload = st.file_uploader("Question file (.jsonl)", type=["jsonl", "json", "txt"], disabled=busy is not None)
    if upload:
        data = upload.getvalue()
else:
    questions_path = BUILT_IN if choice in built_in else UPLOADS / choice
    data = questions_path.read_bytes()

rows = []
if data is not None:
    rows, errors, warnings = parse_questions(data.decode("utf-8", errors="replace"))
    for e in errors[:10]:
        st.error(e)
    if len(errors) > 10:
        st.error(f"…and {len(errors) - 10} more problems.")
    if errors:
        rows = []
    else:
        answerable = sum(r.get("source_page") is not None for r in rows)
        st.success(f"{len(rows)} questions: {answerable} the documents answer, {len(rows) - answerable} they "
                   f"don't.")
        if len(rows) - answerable == 0:
            st.warning("No unanswerable questions: the report can't check whether the assistant says "
                       "“not covered” instead of guessing.")
        if warnings:
            with st.expander(f"{len(warnings)} note{'s' if len(warnings) != 1 else ''}"):
                for w in warnings:
                    st.write(f"- {w}")
        with st.expander("Preview"):
            show_doc = any(r.get("document") for r in rows)
            st.dataframe([{"Question": r["question"], "Expected answer": r.get("expected_answer") or "—",
                           # text, since a column can't mix single pages and lists such as [1, 2]
                           "Page": ", ".join(map(str, r["source_page"])) if isinstance(r.get("source_page"), list)
                           else str(r.get("source_page") or "—"),
                           **({"Document": r.get("document") or "—"} if show_doc else {})} for r in rows],
                         hide_index=True, width="stretch")

# ---------- 2. models ----------
st.subheader("2. Models")
models = st.multiselect("Answer models to test", installed_chat_models(),
                        default=[settings.LLM_MODEL] if settings.LLM_MODEL in installed_chat_models() else None,
                        disabled=busy is not None)
try:
    installed = {m.model for m in ollama.Client(host=settings.LLM_BASE_URL).list().models}
except Exception:
    installed = set()
judge_ok = JUDGE in installed or f"{JUDGE}:latest" in installed
st.caption(f"Grader (judge): `{JUDGE}`, set by JUDGE_MODEL in .env. The same grader scores every "
           "model, so results stay comparable.")
if not judge_ok:
    st.error(f"The grader {JUDGE} isn't installed. Run `ollama pull {JUDGE}` "
             "in Terminal, or change JUDGE_MODEL in .env.")
llm_summary = st.checkbox("Add a short AI-written summary to the report", value=True,
                          help="Written by the grader and labelled as AI-written; all other conclusions come "
                               "from fixed rules.")

# ---------- 3. run ----------
st.subheader("3. Run")
plan = None
if rows and models:
    answerable = sum(r.get("source_page") is not None for r in rows)
    plan = eval_plan(models, len(rows), answerable, JUDGE, report=True)
    if busy is None:
        st.caption("Models run one after another: " + ", ".join(
            f"{s['model']} ~{duration(s['answer'] + s['judge'])}" for s in plan["models"])
            + ". Most of the time is grading; times come from earlier runs on this Mac where there are any.")
        background_notice(plan["total"], "The Mac stays awake while it runs. Asking questions meanwhile "
                          "works but is slower, and slows the eval down too.")
ready = bool(rows) and bool(models) and judge_ok and busy is None
if st.button("Start evaluation", type="primary", disabled=not ready):
    if questions_path is None:
        questions_path = save_upload(upload.name, data)
    runs_dir, report = runs_dir_for(questions_path), report_for(questions_path)
    commands = []
    for i, m in enumerate(models, start=1):
        commands.append(["echo", f"######## {m} ({i}/{len(models)})"])
        commands.append(jobs.python("eval/run_eval.py", "--model", m, "--questions", str(questions_path),
                                    "--runs-dir", str(runs_dir)))
    commands.append(["echo", "######## report"])
    commands.append(jobs.python("eval/report.py", "--runs-dir", str(runs_dir), "--out", str(report),
                                "--judge", JUDGE, *(["--llm-summary"] if llm_summary else [])))
    jobs.start("eval", f"Evaluating {', '.join(models)} on {questions_path.name}", commands,
               outputs={"report": str(report), "plan": plan}, estimate=plan["total"])
    st.rerun()
if busy is not None and busy.kind != "eval":
    st.caption(f"Unavailable while another job runs: {busy.label}.")

job_panel("eval")

# ---------- 4. reports ----------
st.subheader("4. Reports")
reports = sorted([EVAL_DIR / "eval_report.pdf", *EVAL_DIR.glob("runs-*/eval_report.pdf")],
                 key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
reports = [p for p in reports if p.exists()]
if not reports:
    st.write("No reports yet.")
for p in reports:
    folder = p.parent.relative_to(EVAL_DIR)
    label = "Food Code set" if str(folder) == "." else f"{str(folder).removeprefix('runs-')} set"
    when = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    st.download_button(f"Download report: {label} ({when})", p.read_bytes(),
                       file_name=f"eval_report_{label.replace(' ', '_')}.pdf", mime="application/pdf",
                       key=f"dl-{p}")
