"""Re-score saved eval runs with another judge, without answering again.

Usage:
    uv run python eval/rejudge.py --judge gemma3:27b                 # latest run of each model
    uv run python eval/rejudge.py --judge gemma3:27b eval/runs/X.json  # specific runs
    uv run python eval/rejudge.py --judge gemma3:27b --limit 2       # quick check (saved elsewhere)

The answers, times, retrieval and citation results are copied unchanged; only
faithfulness, answer relevancy and context precision are scored again. The
pages each answer was given are rebuilt from chroma_db/pages.json, so re-run
this before re-ingesting changed documents. Each re-judged run is saved as a
new file next to the original, with the original's name in "rejudged_from".
"""

import argparse
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))
sys.path.insert(0, str(EVAL_DIR.parent / "src"))

import settings  # noqa: E402
from run_eval import JUDGE_CONTEXT, RUNS_DIR, judge_all, summarize, write_results_md  # noqa: E402


def latest_runs(runs_dir: Path) -> list[Path]:
    """Newest original (not re-judged) run of each answer model."""
    newest: dict[str, tuple[str, Path]] = {}
    for p in runs_dir.glob("*.json"):
        meta = json.loads(p.read_text())["run"]
        if meta.get("rejudged_from"):
            continue
        if meta["model"] not in newest or meta["started"] > newest[meta["model"]][0]:
            newest[meta["model"]] = (meta["started"], p)
    return [p for _, p in sorted(newest.values())]


def contexts(r: dict, pages: dict[str, str]) -> list[str]:
    """The full pages the answer model was given, in rank order."""
    keys = r.get("retrieved_keys")
    if keys is None:  # runs saved before retrieved_keys existed hold page numbers only
        sources = {k.rsplit("#p", 1)[0] for k in pages}
        if len(sources) != 1:
            raise SystemExit("This run predates retrieved_keys and the index holds several documents; "
                             "can't tell which document each page came from.")
        source = sources.pop()
        keys = [f"{source}#p{p}" for p in r["retrieved_pages"]]
    missing = [k for k in keys if k not in pages]
    if missing:
        raise SystemExit(f"Pages not in the index (re-ingested since the run?): {', '.join(missing)}")
    return [pages[k] for k in keys]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="*", type=Path, help="run files (default: latest run of each model)")
    parser.add_argument("--judge", default=settings.JUDGE_MODEL, help=f"judge model (default: {settings.JUDGE_MODEL})")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR, help="where runs are read and saved")
    parser.add_argument("--limit", type=int, help="only the first N questions; saved to --out-dir")
    parser.add_argument("--out-dir", type=Path, help="save here instead of next to the original run")
    args = parser.parse_args()

    if args.limit and not args.out_dir:
        raise SystemExit("--limit needs --out-dir, so a partial run doesn't replace a full one in the report.")
    run_files = args.runs or latest_runs(args.runs_dir)
    if not run_files:
        raise SystemExit(f"No runs in {args.runs_dir}.")
    pages = json.loads(settings.PAGES_FILE.read_text())
    out_dir = args.out_dir or args.runs_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    for path in run_files:
        run = json.loads(path.read_text())
        results = run["results"][: args.limit] if args.limit else run["results"]
        for r in results:
            r["contexts"] = contexts(r, pages)
        judged = datetime.now()
        print(f"Re-judging {path.name} ({run['run']['model']}, {len(results)} questions) with {args.judge}")
        asyncio.run(judge_all(results, args.judge))
        for r in results:
            r.pop("contexts")
        meta = run["run"] | {
            "judge": args.judge,
            "judge_context": JUDGE_CONTEXT,
            "judged": judged.isoformat(timespec="seconds"),
            "rejudged_from": path.name,
        }
        summary = summarize(results)
        name = f"{path.stem}_judged-{re.sub(r'[^A-Za-z0-9.-]', '_', args.judge)}.json"
        (out_dir / name).write_text(json.dumps({"run": meta, "summary": summary, "results": results}, indent=2))
        print(json.dumps(summary, indent=2))
        print(f"Saved {out_dir / name}")
    print(f"Updated {write_results_md(out_dir)}")


if __name__ == "__main__":
    main()
