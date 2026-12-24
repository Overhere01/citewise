"""Measure retrieval alone (no answer model, no judge): for each answerable
question, where does the expected page rank at each stage of the pipeline?

Usage:
    uv run python eval/retrieval_check.py                 # summary
    uv run python eval/retrieval_check.py --misses        # also list each miss and its stage ranks

Stages: vector search and BM25 (CANDIDATES each), their fusion, and the
re-ranker's TOP_K. A page counts as found at a stage if any of its chunks is
in that stage's list. Takes about a minute, so retrieval changes can be
compared before spending an hour on a full eval.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "eval")]

import settings  # noqa: E402,F401  (first)
from llama_index.core import QueryBundle  # noqa: E402

import query  # noqa: E402
from run_eval import expected_keys, load_questions  # noqa: E402


def pages_of(nodes, with_doc: bool = False) -> list:
    """Distinct pages in rank order: page numbers, or "<document>#p<page>" keys when with_doc."""
    out = []
    for n in nodes:
        p = int(n.node.metadata["page"])
        key = f"{n.node.metadata['source']}#p{p}" if with_doc else p
        if key not in out:
            out.append(key)
    return out


def rank(expected: set, pages: list) -> int | None:
    """1-based rank of the first expected page, or None."""
    return next((i for i, p in enumerate(pages, 1) if p in expected), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", default=str(ROOT / "eval" / "questions.jsonl"))
    parser.add_argument("--misses", action="store_true", help="list each question whose page misses the final top-k")
    args = parser.parse_args()

    retriever, (rerank, expand) = query._retrieval()
    vector, bm25 = retriever._retrievers
    rows = [r for r in load_questions(Path(args.questions), None) if r.get("source_page") is not None]
    stages = ["vector", "bm25", "fused", "final"]
    found = {s: 0 for s in stages}
    misses = []
    for r in rows:
        keys = expected_keys(r)  # set when the question names its document
        expected = keys or set(r["source_page"] if isinstance(r["source_page"], list) else [r["source_page"]])
        qb = QueryBundle(r["question"])
        v, b = vector.retrieve(qb), bm25.retrieve(qb)
        fused = retriever.retrieve(qb)
        final = expand.postprocess_nodes(rerank.postprocess_nodes(fused, qb), qb)
        ranks = {s: rank(expected, pages_of(n, keys is not None)) for s, n in zip(stages, [v, b, fused, final], strict=True)}
        for s in stages:
            found[s] += ranks[s] is not None
        if ranks["final"] is None:
            misses.append((r["question"], sorted(expected), ranks, pages_of(final, keys is not None)))

    n = len(rows)
    print(f"{n} answerable questions; expected page found in:")
    for s in stages:
        print(f"  {s:7s} {found[s]:3d}/{n}  ({found[s] / n:.0%})")
    if args.misses:
        print("\nMisses (rank of the expected page per stage; - = absent):")
        for q, exp, ranks, got in misses:
            rs = "  ".join(f"{s}={ranks[s] or '-'}" for s in stages[:3])
            print(f"- {q}\n    expected p.{exp}  {rs}  final pages {got}")


if __name__ == "__main__":
    main()
