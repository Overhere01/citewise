"""Score Citewise on the hand-written eval set, for any answer model.

Usage:
    uv run python eval/run_eval.py                        # answer model from .env
    uv run python eval/run_eval.py --model qwen2.5:32b    # same questions, another model
    uv run python eval/run_eval.py --limit 5              # quick smoke run
    uv run python eval/run_eval.py --mode excerpts        # the MCP server's excerpts-only mode

Question file (default eval/questions.jsonl), one JSON object per line:
    {"question": "...", "expected_answer": "...", "source_page": 100}
"source_page" may be a list when several pages state the answer ([100, 636]);
retrieving or citing any of them counts. With several documents in the library,
add "document" (the PDF's file name in data/raw/) so a page only counts when it
comes from that document:
    {"question": "...", "expected_answer": "...", "source_page": 2, "document": "Guide.pdf"} For a question the documents cannot
answer, set "expected_answer" and "source_page" to null: the assistant should
refuse it.

Each run is saved to eval/runs/<time>_<model>.json, and eval/results.md is
rebuilt from every saved run, newest first, so models can be compared side by
side. The judge (JUDGE_MODEL in .env) scores every run, whichever model
answered, so scores stay comparable.

--mode excerpts tests the MCP server's excerpts-only mode: the server's own code picks the
pages (or returns not_covered), and --model stands in for the MCP client, answering from
the tool result with the server's instructions. A not_covered result counts as a refusal
without asking the model. A refusal is any reply saying the documents don't cover, state
or mention the answer, since a client won't use citewise's fixed no-answer sentence.
"""

import argparse
import asyncio
import functools
import importlib.util
import json
import math
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent / "src"))

import settings  # noqa: E402
import jobs  # noqa: E402
import lmstudio  # noqa: E402
from jobs import checkpoint  # noqa: E402
from query import (NO_ANSWER, TOP_K, Source, StreamingAnswer, _llm, search, stream,  # noqa: E402
                   uses_thinking)

RUNS_DIR = EVAL_DIR / "runs"
RESULTS_FILE = EVAL_DIR / "results.md"
# [p. 42], [p. 42, 57], [p. 42, p. 57], and with file names: [Guide.pdf, p. 2; Other.pdf, p. 1]
CITATION = re.compile(r"\[[^\]]*\bp\.\s*\d[^\]]*\]")
CITED_PAGES = re.compile(r"\bp\.\s*(\d+(?:\s*,\s*\d+)*)")  # the numbers after each "p.", not those in names
# The judge reads 8 full pages plus RAGAS instructions (often 4,000+ tokens) and
# then writes a claim-by-claim verdict. Ollama's default 4,096-token context
# truncates that, so the judge runs as a local copy with a larger context.
JUDGE_CONTEXT = 16_384


def parse_questions(text: str) -> tuple[list[dict], list[str], list[str]]:
    """Check a question file. Returns (questions, errors, warnings); errors make the file unusable."""
    rows, errors, warnings, seen = [], [], [], set()
    missing_docs, no_doc = set(), 0
    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"Line {n}: not valid JSON ({e.msg}).")
            continue
        if not isinstance(row, dict):
            errors.append(f"Line {n}: expected an object like {{\"question\": ...}}.")
            continue
        q, answer, page, doc = row.get("question"), row.get("expected_answer"), row.get("source_page"), row.get("document")
        if not isinstance(q, str) or not q.strip():
            errors.append(f"Line {n}: \"question\" is missing or empty.")
            continue
        pages = page if isinstance(page, list) else [page]
        if page is not None and not (pages and all(isinstance(p, int) and not isinstance(p, bool) and p >= 1
                                                   for p in pages)):
            errors.append(f"Line {n}: \"source_page\" must be a page number, a list of page numbers, or null.")
            continue
        if answer is not None and not isinstance(answer, str):
            errors.append(f"Line {n}: \"expected_answer\" must be text or null.")
            continue
        if doc is not None and (not isinstance(doc, str) or not doc.strip()):
            errors.append(f"Line {n}: \"document\" must be a PDF file name, such as \"Guide.pdf\", or left out.")
            continue
        if doc:  # match the name the app gives an upload, so "A — B.pdf" finds "A _ B.pdf"
            doc = row["document"] = (doc.strip() if (settings.RAW_DIR / doc.strip()).exists()
                                     else settings.library_name(doc.strip()))
        if doc and page is None:
            warnings.append(f"Line {n}: has a document but no source_page; the document is ignored.")
        elif doc and not (settings.RAW_DIR / doc).exists():
            missing_docs.add(doc)
        if page is not None and not doc:
            no_doc += 1
        if page is None and answer:
            warnings.append(f"Line {n}: has an expected answer but no source_page, so it counts as a question "
                            "the documents can't answer.")
        if page is not None and not answer:
            warnings.append(f"Line {n}: has a source_page but no expected_answer; context precision is skipped.")
        if q.strip().lower() in seen:
            warnings.append(f"Line {n}: same question as an earlier line.")
        seen.add(q.strip().lower())
        rows.append(row)
    if not rows and not errors:
        errors.append("The file has no questions.")
    for doc in sorted(missing_docs):
        warnings.append(f"\"{doc}\" isn't in the library (data/raw/), so its questions can't find their pages. "
                        "Add it on the Documents page first, or check the spelling.")
    if no_doc and len(list(settings.RAW_DIR.glob("*.pdf"))) > 1:
        warnings.append(f"{no_doc} answerable question{'s have' if no_doc != 1 else ' has'} no \"document\": "
                        "with several documents in the library, the same page number in any of them counts. "
                        "Add \"document\" for exact page checks.")
    return rows, errors, warnings


def load_questions(path: Path, limit: int | None) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"No question file at {path}. See the format at the top of this script.")
    rows, errors, warnings = parse_questions(path.read_text())
    if errors:
        raise SystemExit(f"{path.name}:\n  " + "\n  ".join(errors))
    for w in warnings:
        print(f"  note: {w}")
    return rows[:limit] if limit else rows


def cited_pages(answer: str) -> set[int]:
    return {int(n) for cite in CITATION.findall(answer) for nums in CITED_PAGES.findall(cite)
            for n in re.findall(r"\d+", nums)}


def accepted_pages(q: dict) -> list[int]:
    """`source_page` may be one page or a list of pages that each state the answer."""
    page = q.get("source_page")
    return [] if page is None else [int(p) for p in (page if isinstance(page, list) else [page])]


def expected_keys(q: dict) -> set[str] | None:
    """"<document>#p<page>" for each accepted page when the question names its document, else None."""
    doc = q.get("document")
    return {f"{doc}#p{p}" for p in accepted_pages(q)} if doc and accepted_pages(q) else None


def page_checks(q: dict, retrieved: list[int], keys: list[str], cited: set[int]) -> dict:
    """Retrieval hit, recall and citation hit. With a document named, a page counts only when retrieved
    from that document; answers cite page numbers only, so a cited page counts when it is an expected
    page that was retrieved from the expected document."""
    pages, want = accepted_pages(q), expected_keys(q)
    if want is None:
        return {"retrieval_hit": bool(set(pages) & set(retrieved)), "recall_at_k": recall_at_k(pages, retrieved),
                "citation_hit": bool(set(pages) & cited)}
    found = want & set(keys)
    return {"retrieval_hit": bool(found), "recall_at_k": round(len(found) / len(want), 3),
            "citation_hit": any(f"{q['document']}#p{p}" in found for p in cited)}


# How a client model says the pages lack the answer, in excerpts mode ("The documents don't state…").
CLIENT_REFUSAL = re.compile(
    r"\b(?:don't|do not|doesn't|does not|didn't|did not)\s+(?:\w+\s+)?"
    r"(?:cover|contain|state|mention|specify|include|provide|say|list|give)\b"
    r"|\bnot (?:\w+ )?(?:covered|stated|mentioned|specified|provided|included|listed|given)\b"
    r"|\bno (?:information|mention)\b",
    re.IGNORECASE)


def is_refusal(answer: str, mode: str = "local") -> bool:
    if mode == "excerpts":
        return bool(CLIENT_REFUSAL.search(answer.replace("\u2019", "'")))
    return NO_ANSWER.rstrip(".").lower() in answer.lower()


@functools.cache
def mcp_server():
    """mcp_server/server.py, loaded as a module so excerpts mode uses the server's own page selection."""
    path = settings.PROJECT_ROOT / "mcp_server" / "server.py"
    spec = importlib.util.spec_from_file_location("citewise_mcp_server", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def excerpts_stream(question: str, model: str) -> StreamingAnswer:
    """The MCP server's excerpts-only mode, with `model` standing in for the client that answers."""
    server = mcp_server()
    result = server._excerpts(search(question))
    sources = [Source(source=e.file, page=e.page, score=e.score, text=e.text) for e in result.excerpts]
    if result.status == "not_covered":
        return StreamingAnswer(tokens=iter([NO_ANSWER]), sources=sources)
    from llama_index.core.llms import ChatMessage

    messages = [
        ChatMessage(role="system", content=server.INSTRUCTIONS["excerpts"]),
        ChatMessage(role="user", content=(
            f"{question}\n\n(You called the ask_documents tool with this question. It returned:)\n"
            f"{result.model_dump_json(indent=2)}")),
    ]
    tokens = (r.delta for r in _llm(model).stream_chat(messages) if r.delta)
    return StreamingAnswer(tokens=tokens, sources=sources)


def recall_at_k(expected: list[int], retrieved: list[int]) -> float | None:
    """Share of the expected pages among the retrieved ones (Recall@K, K = pages retrieved)."""
    return round(len(set(expected) & set(retrieved)) / len(set(expected)), 3) if expected else None


def citations_valid(cited: set[int] | list[int], retrieved: list[int]) -> bool | None:
    """Whether every page the answer cites was actually given to the model; a cited page that wasn't
    is an invented reference. None when the answer cites nothing."""
    return set(cited) <= set(retrieved) if cited else None


def answer_all(questions: list[dict], model: str, mode: str = "local") -> list[dict]:
    """Phase 1: the model under test answers every question, streamed and timed."""
    results = []
    for i, q in enumerate(questions, start=1):
        checkpoint()  # app jobs can pause here, between questions
        start, first_token, text, sources = time.perf_counter(), None, "", []
        try:
            a = excerpts_stream(q["question"], model) if mode == "excerpts" else stream(q["question"], model=model)
            sources = a.sources
            for piece in a.tokens:
                if first_token is None:
                    first_token = time.perf_counter() - start
                text += piece
            text = text.strip()
            error = None
        except Exception as e:  # e.g. a model still thinking at the request timeout
            text, error = "", f"{type(e).__name__}: {e}"[:200]
            print(f"    answer failed: {error}")
        seconds = time.perf_counter() - start
        pages = accepted_pages(q)
        retrieved = [s.page for s in sources]
        cited = cited_pages(text)
        keys = [f"{s.source}#p{s.page}" for s in sources]
        results.append({
            "question": q["question"],
            "expected_answer": q.get("expected_answer"),
            "source_pages": pages,
            "source_document": q.get("document") if pages else None,
            "answerable": bool(pages),
            "error": error,
            "answer": text,
            "seconds": round(seconds, 1),
            "first_token_seconds": None if first_token is None else round(first_token, 1),
            "retrieved_pages": retrieved,
            "retrieved_keys": keys,  # lets eval/rejudge.py rebuild contexts
            "cited_pages": sorted(cited),
            **page_checks(q, retrieved, keys, cited),
            "citations_valid": citations_valid(cited, retrieved),
            "refused": is_refusal(text, mode),
            "contexts": [s.text for s in sources],
        })
        print(f"  [{i}/{len(questions)}] {seconds:5.1f}s  {q['question'][:70]}")
    return results


def judge_copy(model: str) -> str:
    """A local Ollama copy of `model` with a JUDGE_CONTEXT-token context.

    Ollama's OpenAI-compatible endpoint (which RAGAS uses) can't set the
    context size per request, so it is baked into a derived model instead.
    The copy shares the original's weights: it costs no extra disk space.
    """
    import ollama

    name = f"judge-{re.sub(r'[^A-Za-z0-9.-]', '-', model)}:ctx{JUDGE_CONTEXT // 1024}k"
    client = ollama.Client(host=settings.LLM_BASE_URL)
    try:
        client.show(name)
    except ollama.ResponseError:
        client.create(model=name, from_=model, parameters={"num_ctx": JUDGE_CONTEXT})
    return name


async def judge_all(results: list[dict], judge_model: str = settings.JUDGE_MODEL) -> None:
    """Phase 2: the fixed judge model scores the answers with RAGAS.

    Run after all answers so the answer model and the judge are not swapped
    in and out of memory for every question.
    """
    from openai import AsyncOpenAI
    from ragas.embeddings import OpenAIEmbeddings
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (AnswerRelevancy, ContextPrecisionWithReference, FactualCorrectness,
                                           Faithfulness)

    # Ollama's OpenAI-compatible endpoint; the judge's thinking is off because
    # RAGAS needs short structured JSON replies, not reasoning traces.
    client = AsyncOpenAI(base_url=f"{settings.LLM_BASE_URL}/v1", api_key="ollama")
    judge = llm_factory(judge_copy(judge_model), provider="openai", client=client,
                        max_tokens=4096, extra_body={"think": False})
    embeddings = OpenAIEmbeddings(client=client, model=settings.EMBED_MODEL)
    faithfulness = Faithfulness(llm=judge)
    relevancy = AnswerRelevancy(llm=judge, embeddings=embeddings)
    precision = ContextPrecisionWithReference(llm=judge)
    # Answer correctness: the share of the expected answer's facts that the answer states ("recall"
    # mode). Extra true detail beyond the short expected answer isn't penalised; claims the pages
    # don't support are what faithfulness catches.
    correctness = FactualCorrectness(llm=judge, mode="recall")

    async def score(r, metric, **kwargs):
        try:
            value = float((await metric.ascore(**kwargs)).value)
            if math.isnan(value):  # e.g. faithfulness when the judge finds no claims to check
                raise ValueError("judge returned no score (NaN)")
            return round(value, 3)
        except Exception as e:  # a judge reply that isn't valid JSON, mostly
            print(f"    judge error ({metric.name}): {str(e)[:120]}")
            r["judge_errors"] += 1
            return None

    for i, r in enumerate(results, start=1):
        checkpoint()
        r["faithfulness"] = r["answer_relevancy"] = r["context_precision"] = r["answer_correctness"] = None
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
            # A refusal of an answerable question states none of the expected facts.
            r["answer_correctness"] = 0.0 if r["refused"] else await score(
                r, correctness, response=r["answer"], reference=r["expected_answer"])
        print(f"  judged {i}/{len(results)}")


def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 3) if values else None


def rate(flags) -> float | None:
    flags = list(flags)
    return round(sum(flags) / len(flags), 3) if flags else None


def quantile(values, q: float) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return round(statistics.quantiles(values, n=100, method="inclusive")[int(q * 100) - 1], 1) \
        if len(values) > 1 else round(values[0], 1)


def hallucination_rate(results: list[dict]) -> float | None:
    """Share of answers containing something not backed by the pages: an answerable question's answer
    with any claim the grader couldn't find in the pages (faithfulness below 1), or any answer at all
    to a question the documents don't cover. Refusals of answerable questions are left out."""
    flags = [r["faithfulness"] < 1 for r in results if r["answerable"] and r.get("faithfulness") is not None]
    flags += [not r["refused"] for r in results if not r["answerable"] and not r.get("error")]
    return rate(flags)


def summarize(results: list[dict]) -> dict:
    ans = [r for r in results if r["answerable"]]
    unans = [r for r in results if not r["answerable"]]
    for r in results:  # runs saved before these fields existed
        if "recall_at_k" not in r:
            r["recall_at_k"] = recall_at_k(r["source_pages"], r["retrieved_pages"])
        if "citations_valid" not in r:
            r["citations_valid"] = citations_valid(r["cited_pages"], r["retrieved_pages"])
    return {
        "questions": len(results),
        "answerable": len(ans),
        "unanswerable": len(unans),
        "faithfulness": mean(r["faithfulness"] for r in ans),
        "answer_relevancy": mean(r["answer_relevancy"] for r in ans),
        "context_precision": mean(r["context_precision"] for r in ans),
        "answer_correctness": mean(r.get("answer_correctness") for r in ans),
        "retrieval_hit_rate": rate(r["retrieval_hit"] for r in ans),
        "recall_at_k": mean(r["recall_at_k"] for r in ans),
        "citation_hit_rate": rate(r["citation_hit"] for r in ans),
        "citation_validity": rate(r["citations_valid"] for r in results if r["citations_valid"] is not None),
        "hallucination_rate": hallucination_rate(results),
        "correct_refusal_rate": rate(r["refused"] for r in unans),
        "false_refusal_rate": rate(r["refused"] for r in ans),
        "median_seconds": round(statistics.median(r["seconds"] for r in results), 1),
        "p90_seconds": quantile((r["seconds"] for r in results), 0.9),
        "median_first_token_seconds": quantile((r.get("first_token_seconds") for r in results), 0.5),
        "judge_errors": sum(r["judge_errors"] for r in results),
        "answer_errors": sum(1 for r in results if r["error"]),
    }


def fmt(v, pct=False) -> str:
    if v is None:
        return "–"
    return f"{v:.0%}" if pct else f"{v:.2f}"


def secs(v) -> str:
    return "–" if v is None else f"{v} s"


def pages(r: dict, key: str = "source_pages") -> str:
    text = ", ".join(str(p) for p in r[key])
    return f"{text} of {r['source_document']}" if key == "source_pages" and r.get("source_document") else text


def judge_context(meta: dict) -> int:
    """Runs from before JUDGE_CONTEXT existed used Ollama's default, 4,096 tokens."""
    return meta.get("judge_context", 4096)


def write_results_md(runs_dir: Path = RUNS_DIR) -> Path:
    """Rebuild the comparison table: eval/results.md for eval/runs/, else results.md inside runs_dir."""
    results_file = RESULTS_FILE if runs_dir.resolve() == RUNS_DIR.resolve() else runs_dir / "results.md"
    runs = sorted((json.loads(p.read_text()) for p in runs_dir.glob("*.json")),
                  key=lambda r: r["run"]["started"], reverse=True)
    lines = [
        "# Eval results",
        "",
        "Generated by `eval/run_eval.py` from the runs in `eval/runs/`, newest first. "
        "RAGAS scores (0–1) cover answerable questions; refusal rates use the unanswerable ones. "
        "Answer correctness: share of the expected answer's facts the answer states. Recall@K: share of "
        "the expected pages retrieved. Valid citations: answers whose cited pages were all retrieved. "
        "Hallucination: answers with a claim the pages don't back, or any answer to an unanswerable "
        "question. First token: median wait until the answer starts appearing.",
        "",
        "| Run | Answer model | Mode | Thinking | Judge (context) | Questions | Faithfulness | Answer relevancy "
        "| Context precision | Answer correctness | Retrieval hit | Recall@K | Citation hit | Valid citations "
        "| Hallucination | Correct refusals | False refusals | Median time | p90 time | First token |",
        "|" + " --- |" * 20,
    ]
    for run in runs:
        m, s = run["run"], run["summary"]
        lines.append(
            f"| {m['started'][:16].replace('T', ' ')} | `{m['model']}` | {m.get('mode', 'local')} "
            f"| {'on' if m['thinking'] else 'off'} "
            f"| `{m['judge']}` ({judge_context(m) // 1024}k) | {s['questions']} ({s['unanswerable']} unanswerable) "
            f"| {fmt(s['faithfulness'])} | {fmt(s['answer_relevancy'])} | {fmt(s['context_precision'])} "
            f"| {fmt(s.get('answer_correctness'))} "
            f"| {fmt(s['retrieval_hit_rate'], True)} | {fmt(s.get('recall_at_k'), True)} "
            f"| {fmt(s['citation_hit_rate'], True)} | {fmt(s.get('citation_validity'), True)} "
            f"| {fmt(s.get('hallucination_rate'), True)} "
            f"| {fmt(s['correct_refusal_rate'], True)} | {fmt(s['false_refusal_rate'], True)} "
            f"| {s['median_seconds']} s | {secs(s.get('p90_seconds'))} | {secs(s.get('median_first_token_seconds'))} |"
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
        lines += ["", f"## Misses in the latest run ({latest['run']['model']}, {latest['run'].get('mode', 'local')} mode)", ""]
        lines += [f"- {why}: {r['question']}" for r, why in misses] or ["None."]
    results_file.write_text("\n".join(lines) + "\n")
    return results_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=settings.LLM_MODEL, help=f"answer model (default: {settings.LLM_MODEL})")
    parser.add_argument("--questions", type=Path, default=EVAL_DIR / "questions.jsonl", help="question file")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--mode", choices=["local", "excerpts"], default="local",
                        help="local: citewise answers (default); excerpts: the MCP server's excerpts-only "
                             "mode, with --model as the client answering from the pages")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR,
                        help="where to save runs (default eval/runs/); use another folder for trial runs")
    args = parser.parse_args()

    questions = load_questions(args.questions, args.limit)
    started = datetime.now()
    meta = {
        "started": started.isoformat(timespec="seconds"),
        "model": args.model,
        "mode": args.mode,
        "thinking": uses_thinking(args.model),
        "judge": settings.JUDGE_MODEL,
        "judge_context": JUDGE_CONTEXT,
        "embed_model": settings.EMBED_MODEL,
        "rerank_model": settings.RERANK_MODEL,
        "top_k": TOP_K,
        # Relative to the project when inside it: an absolute path would put the user's folder names in the run file.
        "questions_file": str(path.relative_to(settings.PROJECT_ROOT)
                              if (path := args.questions.resolve()).is_relative_to(settings.PROJECT_ROOT) else path),
    }
    print(f"Answering {len(questions)} questions with {args.model} (thinking {'on' if meta['thinking'] else 'off'}"
          f"{', excerpts mode' if args.mode == 'excerpts' else ''})")
    def work_time() -> float:  # wall time minus pauses
        return time.time() - jobs.paused_seconds

    t = work_time()
    results = answer_all(questions, args.model, args.mode)
    if lmstudio.is_lmstudio(args.model):
        lmstudio.unload(args.model)  # free its memory for the grader, which runs in Ollama
    print(f"Judging with {settings.JUDGE_MODEL}")
    t, meta["answering_seconds"] = work_time(), round(work_time() - t)
    asyncio.run(judge_all(results))
    meta["judging_seconds"] = round(work_time() - t)  # the app's time estimates learn from these

    summary = summarize(results)
    for r in results:
        r.pop("contexts")  # full page text; too bulky to keep in the run file
    args.runs_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_excerpts" if args.mode == "excerpts" else ""
    run_file = args.runs_dir / f"{started:%Y%m%d-%H%M%S}_{re.sub(r'[^A-Za-z0-9.-]', '_', args.model)}{suffix}.json"
    run_file.write_text(json.dumps({"run": meta, "summary": summary, "results": results}, indent=2))
    results_file = write_results_md(args.runs_dir)

    print(json.dumps(summary, indent=2))
    print(f"Saved {run_file}; updated {results_file}")


if __name__ == "__main__":
    main()
