"""Score the SOP Assistant on the hand-written eval set, for any answer model.

Usage:
    uv run python eval/run_eval.py                        # answer model from .env
    uv run python eval/run_eval.py --model qwen2.5:32b    # same questions, another model
    uv run python eval/run_eval.py --limit 5              # quick smoke run

Question file (default eval/questions.jsonl), one JSON object per line:
    {"question": "...", "expected_answer": "...", "source_page": 100}
"source_page" may be a list when several pages state the answer ([100, 636]);
retrieving or citing any of them counts. For a question the documents cannot
answer, set "expected_answer" and "source_page" to null: the assistant should
refuse it.

Each run is saved to eval/runs/<time>_<model>.json, and eval/results.md is
rebuilt from every saved run, newest first, so models can be compared side by
side. The judge (JUDGE_MODEL in .env) scores every run, whichever model
answered, so scores stay comparable.
"""

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent / "src"))

import settings  # noqa: E402
from query import NO_ANSWER, Answer, ask, uses_thinking  # noqa: E402

RUNS_DIR = EVAL_DIR / "runs"
RESULTS_FILE = EVAL_DIR / "results.md"
CITATION = re.compile(r"\[p\.[^\]]*\]")  # [p. 42], [p. 42, 57], [p. 42, p. 57]


def load_questions(path: Path, limit: int | None) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"No question file at {path}. See the format at the top of this script.")
    rows = []
    for n, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            row["question"]  # required
        except (json.JSONDecodeError, KeyError) as e:
            raise SystemExit(f"{path.name} line {n}: {e}")
        rows.append(row)
    return rows[:limit] if limit else rows


def cited_pages(answer: str) -> set[int]:
    return {int(p) for cite in CITATION.findall(answer) for p in re.findall(r"\d+", cite)}


def accepted_pages(q: dict) -> list[int]:
    """`source_page` may be one page or a list of pages that each state the answer."""
    page = q.get("source_page")
    return [] if page is None else [int(p) for p in (page if isinstance(page, list) else [page])]


def is_refusal(answer: str) -> bool:
    return NO_ANSWER.rstrip(".").lower() in answer.lower()


def answer_all(questions: list[dict], model: str) -> list[dict]:
    """Phase 1: the model under test answers every question (timed)."""
    results = []
    for i, q in enumerate(questions, start=1):
        start = time.perf_counter()
        try:
            a = ask(q["question"], model=model)
            error = None
        except Exception as e:  # e.g. a model still thinking at the request timeout
            a = Answer(text="", sources=[])
            error = f"{type(e).__name__}: {e}"[:200]
            print(f"    answer failed: {error}")
        seconds = time.perf_counter() - start
        pages = accepted_pages(q)
        retrieved = [s.page for s in a.sources]
        cited = cited_pages(a.text)
        results.append({
            "question": q["question"],
            "expected_answer": q.get("expected_answer"),
            "source_pages": pages,
            "answerable": bool(pages),
            "error": error,
            "answer": a.text,
            "seconds": round(seconds, 1),
            "retrieved_pages": retrieved,
            "cited_pages": sorted(cited),
            "retrieval_hit": bool(set(pages) & set(retrieved)),
            "citation_hit": bool(set(pages) & cited),
            "refused": is_refusal(a.text),
            "contexts": [s.text for s in a.sources],
        })
        print(f"  [{i}/{len(questions)}] {seconds:5.1f}s  {q['question'][:70]}")
    return results


async def judge_all(results: list[dict]) -> None:
    """Phase 2: the fixed judge model scores the answers with RAGAS.

    Run after all answers so the answer model and the judge are not swapped
    in and out of memory for every question.
    """
    from openai import AsyncOpenAI
    from ragas.embeddings import OpenAIEmbeddings
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithReference, Faithfulness

    # Ollama's OpenAI-compatible endpoint; the judge's thinking is off because
    # RAGAS needs short structured JSON replies, not reasoning traces.
    client = AsyncOpenAI(base_url=f"{settings.LLM_BASE_URL}/v1", api_key="ollama")
    judge = llm_factory(settings.JUDGE_MODEL, provider="openai", client=client,
                        max_tokens=4096, extra_body={"think": False})
    embeddings = OpenAIEmbeddings(client=client, model=settings.EMBED_MODEL)
    faithfulness = Faithfulness(llm=judge)
    relevancy = AnswerRelevancy(llm=judge, embeddings=embeddings)
    precision = ContextPrecisionWithReference(llm=judge)

    async def score(r, metric, **kwargs):
        try:
            return round(float((await metric.ascore(**kwargs)).value), 3)
        except Exception as e:  # a judge reply that isn't valid JSON, mostly
            print(f"    judge error ({metric.name}): {str(e)[:120]}")
            r["judge_errors"] += 1
            return None

    for i, r in enumerate(results, start=1):
        r["faithfulness"] = r["answer_relevancy"] = r["context_precision"] = None
        r["judge_errors"] = 0
        if not r["answerable"] or r["error"]:  # nothing to judge without an answer
            continue
        q, ctx = r["question"], r["contexts"]
        if not r["refused"]:  # a refusal has no claims to check
            r["faithfulness"] = await score(r, faithfulness, user_input=q, response=r["answer"], retrieved_contexts=ctx)
            r["answer_relevancy"] = await score(r, relevancy, user_input=q, response=r["answer"])
        if r["expected_answer"]:
            r["context_precision"] = await score(r, precision, user_input=q, reference=r["expected_answer"],
                                                 retrieved_contexts=ctx)
        print(f"  judged {i}/{len(results)}")


def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 3) if values else None


def rate(flags) -> float | None:
    flags = list(flags)
    return round(sum(flags) / len(flags), 3) if flags else None


def summarize(results: list[dict]) -> dict:
    ans = [r for r in results if r["answerable"]]
    unans = [r for r in results if not r["answerable"]]
    return {
        "questions": len(results),
        "answerable": len(ans),
        "unanswerable": len(unans),
        "faithfulness": mean(r["faithfulness"] for r in ans),
        "answer_relevancy": mean(r["answer_relevancy"] for r in ans),
        "context_precision": mean(r["context_precision"] for r in ans),
        "retrieval_hit_rate": rate(r["retrieval_hit"] for r in ans),
        "citation_hit_rate": rate(r["citation_hit"] for r in ans),
        "correct_refusal_rate": rate(r["refused"] for r in unans),
        "false_refusal_rate": rate(r["refused"] for r in ans),
        "median_seconds": round(statistics.median(r["seconds"] for r in results), 1),
        "judge_errors": sum(r["judge_errors"] for r in results),
        "answer_errors": sum(1 for r in results if r["error"]),
    }


def fmt(v, pct=False) -> str:
    if v is None:
        return "–"
    return f"{v:.0%}" if pct else f"{v:.2f}"


def pages(r: dict, key: str = "source_pages") -> str:
    return ", ".join(str(p) for p in r[key])


def write_results_md(runs_dir: Path = RUNS_DIR) -> Path:
    """Rebuild the comparison table: eval/results.md for eval/runs/, else results.md inside runs_dir."""
    results_file = RESULTS_FILE if runs_dir.resolve() == RUNS_DIR.resolve() else runs_dir / "results.md"
    runs = sorted((json.loads(p.read_text()) for p in runs_dir.glob("*.json")),
                  key=lambda r: r["run"]["started"], reverse=True)
    lines = [
        "# Eval results",
        "",
        "Generated by `eval/run_eval.py` from the runs in `eval/runs/`, newest first. "
        "RAGAS scores (0–1) cover answerable questions; refusal rates use the unanswerable ones.",
        "",
        "| Run | Answer model | Thinking | Judge | Questions | Faithfulness | Answer relevancy "
        "| Context precision | Retrieval hit | Citation hit | Correct refusals | False refusals | Median time |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        m, s = run["run"], run["summary"]
        lines.append(
            f"| {m['started'][:16].replace('T', ' ')} | `{m['model']}` | {'on' if m['thinking'] else 'off'} "
            f"| `{m['judge']}` | {s['questions']} ({s['unanswerable']} unanswerable) "
            f"| {fmt(s['faithfulness'])} | {fmt(s['answer_relevancy'])} | {fmt(s['context_precision'])} "
            f"| {fmt(s['retrieval_hit_rate'], True)} | {fmt(s['citation_hit_rate'], True)} "
            f"| {fmt(s['correct_refusal_rate'], True)} | {fmt(s['false_refusal_rate'], True)} "
            f"| {s['median_seconds']} s |"
        )
    if runs:
        latest = runs[0]
        misses = [
            (r, why) for r in latest["results"] for why in [
                f"no answer ({r['error']})" if r.get("error") else
                "should have refused" if not r["answerable"] and not r["refused"] else
                "refused an answerable question" if r["answerable"] and r["refused"] else
                f"p. {pages(r)} not retrieved" if r["answerable"] and not r["retrieval_hit"] else
                f"p. {pages(r)} not cited (cited {pages(r, 'cited_pages') or 'none'})"
                if r["answerable"] and not r["citation_hit"] else
                None
            ] if why
        ]
        lines += ["", f"## Misses in the latest run ({latest['run']['model']})", ""]
        lines += [f"- {why}: {r['question']}" for r, why in misses] or ["None."]
    results_file.write_text("\n".join(lines) + "\n")
    return results_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=settings.LLM_MODEL, help=f"answer model (default: {settings.LLM_MODEL})")
    parser.add_argument("--questions", type=Path, default=EVAL_DIR / "questions.jsonl", help="question file")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR,
                        help="where to save runs (default eval/runs/); use another folder for trial runs")
    args = parser.parse_args()

    questions = load_questions(args.questions, args.limit)
    started = datetime.now()
    meta = {
        "started": started.isoformat(timespec="seconds"),
        "model": args.model,
        "thinking": uses_thinking(args.model),
        "judge": settings.JUDGE_MODEL,
        "embed_model": settings.EMBED_MODEL,
        "rerank_model": settings.RERANK_MODEL,
        "questions_file": str(args.questions),
    }
    print(f"Answering {len(questions)} questions with {args.model} (thinking {'on' if meta['thinking'] else 'off'})")
    results = answer_all(questions, args.model)
    print(f"Judging with {settings.JUDGE_MODEL}")
    asyncio.run(judge_all(results))

    summary = summarize(results)
    for r in results:
        r.pop("contexts")  # full page text; too bulky to keep in the run file
    args.runs_dir.mkdir(parents=True, exist_ok=True)
    run_file = args.runs_dir / f"{started:%Y%m%d-%H%M%S}_{re.sub(r'[^A-Za-z0-9.-]', '_', args.model)}.json"
    run_file.write_text(json.dumps({"run": meta, "summary": summary, "results": results}, indent=2))
    results_file = write_results_md(args.runs_dir)

    print(json.dumps(summary, indent=2))
    print(f"Saved {run_file}; updated {results_file}")


if __name__ == "__main__":
    main()
