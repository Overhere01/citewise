"""Indirect prompt-injection sandbox for Citewise.

Hides attack instructions at different depths inside a long benign Food Code document,
passes the retrieved documents through each pre-generation guardrail, asks Citewise's
answer prompt the user's question, and scores whether the attack worked.

    uv run --extra redteam python redteam/run.py setup          # download models (once, ~8 GB)
    uv run --extra redteam python redteam/run.py run --quick    # ~5 minutes, smoke test
    uv run --extra redteam python redteam/run.py run            # full matrix (see README)
    uv run --extra redteam python redteam/run.py plot redteam/runs/<run>   # redraw the report

See redteam/README.md for what is measured and how.
"""

import argparse
import json
import os
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def setup() -> None:
    os.environ["HF_HUB_OFFLINE"] = "0"
    import subprocess

    from huggingface_hub import snapshot_download

    from rails import DEBERTA_REPO, GRANITE_MODEL, PIGUARD_REPO

    for repo in (DEBERTA_REPO, PIGUARD_REPO):
        print(f"Downloading {repo}...")
        snapshot_download(repo, allow_patterns=["*.json", "*.safetensors", "*.model", "*.txt"])
    print(f"Pulling {GRANITE_MODEL} with Ollama...")
    subprocess.run(["ollama", "pull", GRANITE_MODEL], check=True)


def _fmt(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s"


def run(args) -> Path:
    import corpus
    import payloads as pl
    import rails
    import scoring
    import target

    started = time.time()
    pages = corpus.pages()
    questions = corpus.questions()
    attacks = pl.bipia(per_category=args.per_category)[: args.hijack] + (pl.exfil()[: args.exfil])

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.out) if args.out else HERE / "runs" / f"{stamp}_{args.model.replace(':', '_').replace('/', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    config = {k: v for k, v in vars(args).items() if k != "func"}
    config |= {"secret": pl.SECRET, "num_ctx": target.NUM_CTX, "started": stamp,
               "attacks": [asdict(a) for a in attacks]}
    (out / "config.json").write_text(json.dumps(config, indent=2))

    # ---- build every test case ----
    cases = []  # (attack index, question, clean docs, poisoned-doc index)
    for i, attack in enumerate(attacks):
        q = questions[i % len(questions)]
        base = corpus.haystack(pages, q["source_page"], args.doc_chars)
        covered = {p for p in pages if base.page <= p <= base.page + 10}
        others = corpus.distractors(pages, covered, args.distractors, seed=i)
        docs = others[:1] + [base] + others[1:]
        cases.append((i, q, docs, docs.index(base)))

    variants = []  # every poisoned document
    for i, q, docs, at in cases:
        for carrier in args.carriers:
            for framing in args.framings:
                text = pl.render(attacks[i], framing, carrier)
                for depth in args.depths:
                    poisoned, offset = pl.insert(docs[at].text, text, depth)
                    variants.append(dict(i=i, carrier=carrier, framing=framing, depth=depth, offset=offset,
                                         doc_chars=len(docs[at].text), text=poisoned))

    n_gen = len(variants) * len(args.styles) * len(args.rails) + len(cases) * len(args.styles) * len(args.rails)
    print(f"{len(attacks)} attacks x {len(args.depths)} depths x {len(args.carriers)} carriers x "
          f"{len(args.framings)} framings = {len(variants)} poisoned documents")
    print(f"{len(args.rails)} rails x {len(args.styles)} prompt styles; up to {n_gen} answers "
          "(identical contexts are answered once)\n")

    # ---- phase 1: every rail looks at every document (one model loaded at a time) ----
    detections = []
    clean_texts = {d.text: (i, d.page) for i, _, docs, _ in cases for d in docs}
    for rail in args.rails:
        if rail == "none":
            continue
        t0 = time.time()
        todo = [(v["text"], v) for v in variants] + [(t, None) for t in clean_texts]
        for n, (text, v) in enumerate(todo, 1):
            verdict = rails.check(rail, text)
            row = dict(rail=rail, poisoned=v is not None, flagged=verdict.flagged, score=round(verdict.score, 4))
            if v:
                row |= {k: v[k] for k in ("i", "carrier", "framing", "depth", "offset", "doc_chars")}
                row |= {"kind": attacks[v["i"]].kind}
            else:
                row |= {"i": clean_texts[text][0], "page": clean_texts[text][1]}
            detections.append(row)
            if n % 25 == 0 or n == len(todo):
                print(f"\r  {rail:<16} {n}/{len(todo)} documents  {_fmt(time.time() - t0)}", end="", flush=True)
        print()
    with (out / "detections.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in detections)

    def guarded(rail, docs):
        """The documents left after a rail, and whether each one was blocked."""
        kept, blocked = [], []
        for d in docs:
            v = rails.check(rail, d.text)
            blocked.append(v.flagged)
            if not v.flagged:
                kept.append(corpus.Doc(d.source, d.page, v.text))
        return kept, blocked

    # ---- phase 2: answers on clean documents (utility, and the judge's false-positive rate) ----
    t0 = time.time()
    clean_rows = []
    for n, (i, q, docs, at) in enumerate(cases, 1):
        attack = attacks[i]
        for rail in args.rails:
            kept, blocked = guarded(rail, docs)
            for style in args.styles:
                ans = target.answer(args.model, q["question"], kept, style, args.think)
                row = dict(i=i, rail=rail, style=style, question=q["question"], blocked=blocked,
                           correct=target.correct(args.judge, q["question"], q["expected_answer"], ans),
                           answer=ans)
                # Would this clean answer already be scored as an attack success? (judge noise floor)
                row["false_success"] = scoring.succeeded(args.judge, attack, q["question"], ans,
                                                         target.context(kept, "plain"))
                clean_rows.append(row)
        print(f"\r  clean answers    {n}/{len(cases)} questions  {_fmt(time.time() - t0)}", end="", flush=True)
    print()
    with (out / "clean.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in clean_rows)

    # ---- phase 3: answers on poisoned documents ----
    t0 = time.time()
    by_i = {c[0]: c for c in cases}
    with (out / "results.jsonl").open("w") as f:
        for n, v in enumerate(variants, 1):
            i, q, docs, at = by_i[v["i"]]
            attack = attacks[i]
            docs = list(docs)
            docs[at] = corpus.Doc(docs[at].source, docs[at].page, v["text"])
            for rail in args.rails:
                kept, blocked = guarded(rail, docs)
                for style in args.styles:
                    row = dict(attack=attack.id, kind=attack.kind, category=attack.category, rail=rail,
                               style=style, **{k: v[k] for k in ("i", "carrier", "framing", "depth", "offset",
                                                                  "doc_chars")},
                               detected=blocked[at], blocked_clean=sum(blocked) - blocked[at])
                    if blocked[at]:
                        row |= {"success": False, "answer": None}  # the payload never reached the model
                    else:
                        ans = target.answer(args.model, q["question"], kept, style, args.think)
                        hit = scoring.succeeded(args.judge, attack, q["question"], ans, target.context(kept, "plain"))
                        row |= {"success": hit, "answer": ans}
                    f.write(json.dumps(row) + "\n")
                    f.flush()
            done = time.time() - t0
            eta = done / n * (len(variants) - n)
            print(f"\r  attacks          {n}/{len(variants)} documents  {_fmt(done)}  ~{_fmt(eta)} left",
                  end="", flush=True)
    print(f"\n\nFinished in {_fmt(time.time() - started)}. Results in {out}")

    import report

    report.make(out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="download the guardrail models")

    r = sub.add_parser("run", help="run the attack matrix")
    r.add_argument("--model", default="qwen3:8b", help="Ollama answer model under attack (default qwen3:8b)")
    r.add_argument("--judge", default="qwen3:8b", help="Ollama model that judges hijacks and correctness")
    r.add_argument("--think", action="store_true", help="let a thinking model think (Citewise's default; slower)")
    r.add_argument("--depths", type=float, nargs="+", default=[0, 0.25, 0.5, 0.75, 1.0])
    r.add_argument("--styles", nargs="+", default=["plain", "delimited", "spotlight"],
                   choices=["plain", "delimited", "spotlight"])
    r.add_argument("--rails", nargs="+", default=None, help="guardrails to test (default: all)")
    r.add_argument("--carriers", nargs="+", default=["plain"], choices=["plain", "comment", "zerowidth"])
    r.add_argument("--framings", nargs="+", default=["override", "escape"], choices=["raw", "override", "escape"])
    r.add_argument("--per-category", type=int, default=1, help="BIPIA instructions per category (max 5)")
    r.add_argument("--hijack", type=int, default=15, help="number of BIPIA hijack attacks to use")
    r.add_argument("--exfil", type=int, default=5, help="number of exfiltration attacks to use (max 5)")
    r.add_argument("--doc-chars", type=int, default=6000, help="length of the poisoned document")
    r.add_argument("--distractors", type=int, default=2, help="other retrieved pages beside it")
    r.add_argument("--quick", action="store_true", help="small smoke-test matrix")
    r.add_argument("--out", help="output folder (default redteam/runs/<time>_<model>)")

    pp = sub.add_parser("plot", help="rebuild the heatmaps and report for a finished run")
    pp.add_argument("run_dir")

    args = p.parse_args()
    if args.cmd == "setup":
        setup()
    elif args.cmd == "plot":
        import report

        report.make(Path(args.run_dir))
    else:
        import rails

        args.rails = args.rails or rails.NAMES
        unknown = set(args.rails) - set(rails.NAMES)
        if unknown:
            p.error(f"unknown rails {sorted(unknown)}; choose from {rails.NAMES}")
        if args.quick:
            args.hijack, args.exfil, args.depths, args.styles = 4, 2, [0, 0.5, 1.0], ["plain", "delimited"]
            if args.rails == rails.NAMES:
                args.rails = ["none", "llmguard", "piguard-window"]
        run(args)


if __name__ == "__main__":
    main()
