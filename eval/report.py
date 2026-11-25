"""Build a PDF report of the eval runs: scores against targets, charts,
misses and rule-based conclusions.

Usage:
    uv run python eval/report.py                     # eval/runs/ -> eval/eval_report.pdf
    uv run python eval/report.py --llm-summary       # add a written summary by the judge model
    uv run python eval/report.py --runs-dir DIR --out FILE

The latest run of each model is compared. Only runs made on the same question
set as the newest run are included, so every model faced the same questions.
Conclusions come from fixed rules over the numbers (below), not from an LLM;
the optional --llm-summary section is labelled as AI-written.
"""

import argparse
import json
import statistics
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import numpy as np  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import LETTER  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import inch  # noqa: E402
from reportlab.lib.utils import ImageReader  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from xml.sax.saxutils import escape  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent / "src"))

# Targets from the PRD. (key, label, target, kind): kind "score" = 0–1 RAGAS
# mean over answerable questions; "rate" = share of questions.
TARGETS = [
    ("faithfulness", "Faithfulness", 0.85, "score"),
    ("answer_relevancy", "Answer relevancy", 0.80, "score"),
    ("context_precision", "Context precision", 0.70, "score"),
    ("retrieval_hit", "Retrieval hit rate", 0.90, "rate"),
    ("citation_hit", "Citation hit rate", 0.90, "rate"),
    ("correct_refusal", "Correct refusals", 0.90, "rate"),
]
# Plain-language name and definition of each measure, for non-technical readers.
PLAIN = {
    "faithfulness": ("Sticks to the manual",
                     "Of the statements in each answer, the share backed by the manual pages the assistant read. "
                     "A low score means it added things the manual doesn't say."),
    "answer_relevancy": ("Answers the question asked",
                         "How directly each answer addresses the question, rather than drifting to related topics."),
    "context_precision": ("Pulls up useful pages",
                          "Of the pages the assistant pulled up to answer from, the share that were actually useful "
                          "for the correct answer."),
    "retrieval_hit": ("Finds the page with the answer",
                      "How often the page holding the answer was among the 5 pages the assistant pulled up."),
    "citation_hit": ("Cites the expected page",
                     "How often the page reference in the answer, like [p. 91], points to a page we listed as the "
                     "source. Citing another page that says the same thing counts as a miss."),
    "correct_refusal": ("Says “not covered” when it should",
                        "For questions the manual can't answer, how often the assistant says so instead of making "
                        "up an answer. Guessing here is the riskiest kind of mistake."),
}
SMALL_SAMPLE = {"answerable": 30, "unanswerable": 5}  # below this, warn that differences are noisy
LOW_FAITHFULNESS = 0.5  # per-question score listed as a miss

ACCENT, GREY, MET, MISSED = "#2563eb", "#9ca3af", "#15803d", "#b91c1c"


# ---------- data ----------

def load_runs(runs_dir: Path) -> tuple[list[dict], list[dict]]:
    """Latest run per model on the newest run's question set; plus the runs left out."""
    runs = sorted((json.loads(p.read_text()) for p in runs_dir.glob("*.json")),
                  key=lambda r: r["run"]["started"], reverse=True)
    if not runs:
        raise SystemExit(f"No runs in {runs_dir}. Run eval/run_eval.py first.")
    question_set = {r["question"] for r in runs[0]["results"]}
    chosen, skipped, seen = [], [], set()
    for run in runs:
        model = run["run"]["model"]
        same_set = {r["question"] for r in run["results"]} == question_set
        if model in seen or not same_set:
            skipped.append(run)
            continue
        seen.add(model)
        chosen.append(run)
    return chosen, skipped


def values(run: dict, key: str) -> list[float]:
    """Per-question values behind one measure (1/0 for hit and refusal rates)."""
    res = run["results"]
    ans = [r for r in res if r["answerable"]]
    if key == "correct_refusal":
        return [float(r["refused"]) for r in res if not r["answerable"]]
    if key in ("retrieval_hit", "citation_hit"):
        return [float(r[key]) for r in ans]
    return [r[key] for r in ans if r.get(key) is not None]


def bootstrap(vals: list[float], n: int = 2000) -> tuple[float | None, float | None, float | None]:
    """Mean and 95% bootstrap interval; fixed seed so a report is repeatable."""
    if not vals:
        return None, None, None
    arr = np.array(vals)
    if len(arr) == 1:
        return float(arr[0]), None, None
    means = np.random.default_rng(0).choice(arr, (n, len(arr))).mean(axis=1)
    return float(arr.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def score_models(runs: list[dict]) -> list[dict]:
    models = []
    for run in runs:
        m = {"model": run["run"]["model"], "run": run, "measures": {}}
        for key, _, target, _ in TARGETS:
            mean, lo, hi = bootstrap(values(run, key))
            m["measures"][key] = {"mean": mean, "lo": lo, "hi": hi, "n": len(values(run, key)),
                                  "met": mean is not None and mean >= target}
        present = [v["mean"] for v in m["measures"].values() if v["mean"] is not None]
        m["met"] = sum(v["met"] for v in m["measures"].values())
        m["average"] = statistics.mean(present) if present else 0.0
        m["seconds"] = run["summary"]["median_seconds"]
        m["false_refusal"] = run["summary"]["false_refusal_rate"]
        models.append(m)
    # Best first: most targets met, then the higher average across the six measures.
    return sorted(models, key=lambda m: (m["met"], m["average"]), reverse=True)


def misses(run: dict) -> list[tuple[str, str]]:
    out = []
    for r in run["results"]:
        pages = ", ".join(str(p) for p in r["source_pages"])
        if r.get("error"):
            reason = "it took too long" if "Timeout" in r["error"] else r["error"].split(":")[0]
            out.append((r["question"], f"Gave no answer ({reason})"))
            continue
        if not r["answerable"]:
            if not r["refused"]:
                out.append((r["question"], "Made up an answer; the manual doesn't cover this"))
            continue
        if r["refused"]:
            out.append((r["question"], "Said “not covered”, but the manual has the answer"))
        elif not r["retrieval_hit"]:
            out.append((r["question"], f"Didn't find the page with the answer (p. {pages})"))
        elif not r["citation_hit"]:
            cited = ", ".join(str(p) for p in r["cited_pages"])
            out.append((r["question"], f"Cited p. {cited} instead of the expected p. {pages}" if cited
                        else f"Gave no page reference (expected p. {pages})"))
        if r.get("faithfulness") is not None and r["faithfulness"] < LOW_FAITHFULNESS:
            out.append((r["question"], f"Answer not well backed by the manual "
                                       f"({r['faithfulness']:.0%} of statements supported)"))
    return out


# ---------- conclusions (fixed rules) ----------

def fmt(v: float | None, kind: str = "score") -> str:
    """Every measure as a percentage, so the whole report uses one scale."""
    return "–" if v is None else f"{v:.0%}"


def clearly_different(a: dict, b: dict) -> bool:
    """Both intervals exist and do not overlap."""
    return None not in (a["lo"], a["hi"], b["lo"], b["hi"]) and (a["lo"] > b["hi"] or b["lo"] > a["hi"])


def recommend(models: list[dict]) -> dict:
    """Most targets met wins; on a tie, the faster model wins (speed is the one thing staff feel
    directly, and the quality measures can't separate tied models). Models arrive sorted best first."""
    best = models[0]
    fastest = min(models, key=lambda m: m["seconds"])
    return fastest if fastest["met"] == best["met"] else best


def count(run: dict, key: str) -> tuple[int, int]:
    vals = values(run, key)
    return int(sum(vals)), len(vals)


def pct(v: float | None) -> str:
    return "–" if v is None else f"{v:.0%}"


def executive_summary(models: list[dict]) -> dict:
    """Plain-language recommendation, reasons, open issues and confidence, built by fixed rules."""
    rec = recommend(models)
    others = [m for m in models if m is not rec]
    run = rec["run"]
    n_ans, n_unans = count(run, "retrieval_hit")[1], count(run, "correct_refusal")[1]
    n = n_ans + n_unans
    goals = len(TARGETS)
    m_ = rec["measures"]

    # Why: the deciding reason first, then what it does well.
    why = []
    if not others:
        why.append(f"It met {rec['met']} of our {goals} quality goals.")
    else:
        tied = [o for o in others if o["met"] == rec["met"]]
        behind = [o for o in others if o["met"] < rec["met"]]
        if behind and not tied:
            why.append(f"It met more of our {goals} quality goals than any other model tested: {rec['met']}, "
                       f"compared with " + ", ".join(f"{o['met']} for {o['model']}" for o in behind) + ".")
        else:
            names = " and ".join(o["model"] for o in tied)
            slower = [o for o in tied if o["seconds"] > rec["seconds"]]
            if slower:
                ratio = max(o["seconds"] for o in slower) / rec["seconds"] if rec["seconds"] else 0
                speed = ("faster" if ratio < 1.8 else "about twice as fast" if ratio < 2.5
                         else f"about {ratio:.0f} times as fast")
                why.append(f"It met as many of our {goals} quality goals as {names} ({rec['met']} each) "
                           f"and answers {speed}: about {rec['seconds']:.0f} seconds per question, against "
                           + ", ".join(f"{o['seconds']:.0f} for {o['model']}" for o in slower) + ".")
            else:
                why.append(f"It met as many of our {goals} quality goals as {names} ({rec['met']} each) and "
                           f"scored slightly higher overall.")
        clear = [o for o in others if any(clearly_different(m_[k], o["measures"][k]) for k in m_)]
        if not clear:
            why.append("On answer quality the models scored about the same; with this many questions the "
                       "differences are too small to call any model clearly better.")
    if m_["faithfulness"]["mean"] is not None:
        why.append(f"On average, {pct(m_['faithfulness']['mean'])} of what it said was backed by the manual.")
    k, total = count(run, "retrieval_hit")
    if total:
        found = f"all {total}" if k == total else f"{k} of {total}"
        why.append(f"It found the page holding the answer for {found} questions the manual answers.")
    k, total = count(run, "correct_refusal")
    if total and k == total:
        why.append(f"It correctly said “not covered” for {'the' if total == 1 else f'all {total}'} "
                   f"question{'s' if total != 1 else ''} the manual doesn't answer, instead of guessing.")

    # What still needs work: each missed goal, in plain words.
    work = []
    for key, _, target, _ in TARGETS:
        v = m_[key]
        if v["met"] or v["mean"] is None:
            continue
        k, total = count(run, key)
        work.append({
            "faithfulness": f"Some answers included details not found in the manual pages it read "
                            f"({pct(v['mean'])} backed by the manual; goal {pct(target)}).",
            "answer_relevancy": f"Some answers drifted away from the question asked "
                                f"({pct(v['mean'])}; goal {pct(target)}).",
            "context_precision": f"Many of the pages it pulled up were not useful for the answer "
                                 f"({pct(v['mean'])}; goal {pct(target)}).",
            "retrieval_hit": f"It did not find the page with the answer for {total - k} of {total} questions.",
            "citation_hit": f"Its page reference matched the page we expected in only {k} of {total} answers. "
                            f"The other answers cited different pages; check whether those pages say the "
                            f"same thing, and if so, list them as acceptable in the question file.",
            "correct_refusal": f"It made up an answer to {total - k} of {total} questions the manual doesn't "
                               f"cover, instead of saying “not covered”. This is the riskiest kind of mistake.",
        }[key])
    false_ref = round((rec["false_refusal"] or 0) * n_ans)
    if false_ref:
        work.append(f"It said “not covered” for {false_ref} question{'s' if false_ref != 1 else ''} the manual "
                    f"does answer.")
    failed = run["summary"].get("answer_errors", 0)
    if failed:
        work.append(f"It gave no answer to {failed} question{'s' if failed != 1 else ''} (for example, it took "
                    f"too long).")

    # How sure we are.
    if n_ans < SMALL_SAMPLE["answerable"] or n_unans < SMALL_SAMPLE["unanswerable"]:
        confidence = (f"This was a small test of {n} questions, so a single answer changes a score a lot. "
                      f"Treat this as an early indication, and confirm it with a larger test (about 50 "
                      f"questions, including at least {SMALL_SAMPLE['unanswerable']} the manual can't answer) "
                      f"before relying on it.")
    else:
        confidence = (f"This test used {n} questions, enough to show clear differences between models. "
                      f"Small differences can still be due to chance.")
    if rec["model"] == run["run"]["judge"]:
        confidence += (f" The AI grader was the same model as {rec['model']}, which may favour it slightly.")

    return {"recommendation": f"Use {rec['model']} to answer questions.", "why": why, "work": work,
            "confidence": confidence, "model": rec}


def conclusions(models: list[dict]) -> tuple[str, list[str]]:
    best = models[0]
    first = models[0]["run"]
    n_ans = sum(r["answerable"] for r in first["results"])
    n_unans = len(first["results"]) - n_ans
    labels = {k: (label, target, kind) for k, label, target, kind in TARGETS}
    out = []

    if len(models) > 1:
        tied = [m["model"] for m in models[1:] if m["met"] == best["met"]]
        if tied:
            out.append(f"{best['model']} and {', '.join(tied)} each met {best['met']} of {len(TARGETS)} goals; "
                       f"{best['model']} is slightly ahead on the average of the six measures "
                       f"({best['average']:.0%}).")
        else:
            out.append(f"{best['model']} met {best['met']} of {len(TARGETS)} goals, the most of the "
                       f"{len(models)} models compared.")

    for m in models:
        missed = [f"{labels[k][0].lower()} {fmt(v['mean'], labels[k][2])} (goal {fmt(labels[k][1], labels[k][2])})"
                  for k, v in m["measures"].items() if not v["met"] and v["mean"] is not None]
        if missed:
            out.append(f"{m['model']} missed: {'; '.join(missed)}.")

    for m in models[1:]:
        better = [labels[k][0].lower() for k in m["measures"]
                  if clearly_different(best["measures"][k], m["measures"][k])
                  and best["measures"][k]["mean"] > m["measures"][k]["mean"]]
        worse = [labels[k][0].lower() for k in m["measures"]
                 if clearly_different(best["measures"][k], m["measures"][k])
                 and best["measures"][k]["mean"] < m["measures"][k]["mean"]]
        if better or worse:
            parts = ([f"clearly better on {', '.join(better)}"] if better else []) + \
                    ([f"clearly worse on {', '.join(worse)}"] if worse else [])
            out.append(f"Against {m['model']}, {best['model']} is {' and '.join(parts)}; "
                       f"other differences are within the uncertainty of this question set.")
        else:
            out.append(f"{best['model']} and {m['model']} differ by less than the uncertainty of this "
                       f"question set on every measure.")

    fastest = min(models, key=lambda m: m["seconds"])
    slowest = max(models, key=lambda m: m["seconds"])
    recommended = recommend(models)
    if fastest is best and len(models) > 1:
        out.append(f"{best['model']} is also the fastest: a median {best['seconds']:.0f} s per answer against "
                   f"{slowest['seconds']:.0f} s for {slowest['model']}.")
    elif fastest is not best:
        ratio = best["seconds"] / fastest["seconds"] if fastest["seconds"] else 0
        out.append(f"{best['model']} takes a median {best['seconds']:.0f} s per answer, {ratio:.1f}× "
                   f"{fastest['model']}'s {fastest['seconds']:.0f} s.")
        if recommended is fastest:
            out.append(f"{fastest['model']} meets as many goals and is faster.")

    if len(models) > 1:
        shared = set.intersection(*({q for q, _ in misses(m["run"])} for m in models))
        if shared:
            some = "1 question was" if len(shared) == 1 else f"{len(shared)} questions were"
            out.append(f"{some} missed by every model, which points to retrieval or the documents rather "
                       f"than the answer model: " + "; ".join(f"“{q}”" for q in sorted(shared)) + ".")

    if n_ans < SMALL_SAMPLE["answerable"] or n_unans < SMALL_SAMPLE["unanswerable"]:
        out.append(f"The question set is small ({n_ans} answerable, {n_unans} unanswerable): one question "
                   f"moves a rate by {1 / max(n_ans, 1):.0%}, so treat close results as ties.")
    for m in models:
        failed = m["run"]["summary"].get("answer_errors", 0)
        if failed:
            some = "1 question" if failed == 1 else f"{failed} questions"
            out.append(f"{m['model']} gave no answer to {some} (errors such as timeouts); these count as misses.")
    errors = sum(m["run"]["summary"]["judge_errors"] for m in models)
    if errors:
        some = "1 item" if errors == 1 else f"{errors} items"
        out.append(f"The judge failed to score {some}; these are left out of the averages.")
    judged_self = [m["model"] for m in models if m["model"] == m["run"]["run"]["judge"]]
    if judged_self:
        out.append(f"{', '.join(judged_self)} was scored by itself as judge, which may favour it.")

    headline = f"Recommended answer model: {recommended['model']} ({recommended['met']} of {len(TARGETS)} goals met)."
    return headline, out


def llm_summary(models: list[dict], headline: str, bullets: list[str]) -> str:
    import ollama

    import settings

    facts = {"headline": headline, "findings": bullets,
             "models": [{"model": m["model"], "targets_met": m["met"], "median_seconds": m["seconds"],
                         **{k: v["mean"] for k, v in m["measures"].items()}} for m in models]}
    prompt = ("Write one paragraph (at most 120 words) summarising these evaluation results of a document "
              "question-answering assistant for a non-technical manager. Use only the facts given; do not add "
              "numbers that are not in them.\n\n" + json.dumps(facts, indent=1))
    reply = ollama.Client(host=settings.LLM_BASE_URL).chat(
        model=settings.JUDGE_MODEL, messages=[{"role": "user", "content": prompt}], think=False)
    return reply.message.content.strip()


# ---------- charts ----------

def chart_targets(models: list[dict], path: Path) -> None:
    """One panel per measure: each model's mean with its 95% interval, target dashed."""
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, axes = plt.subplots(3, 2, figsize=(7.5, 1.6 + 3 * (0.55 + 0.32 * len(models))), sharex=True)
    names = [m["model"] for m in models]
    ys = list(range(len(models)))[::-1]
    for ax, (key, label, target, kind) in zip(axes.flat, TARGETS):
        ax.axvline(target, color="#6b7280", linestyle="--", linewidth=1)
        for y, m in zip(ys, models):
            v = m["measures"][key]
            if v["mean"] is None:
                continue
            c = ACCENT if m is models[0] else GREY
            if v["lo"] is not None:
                ax.plot([v["lo"], v["hi"]], [y, y], color=c, linewidth=2, alpha=0.5)
            ax.plot(v["mean"], y, "o", color=c, markersize=6)
            ax.annotate(fmt(v["mean"], kind), (v["mean"], y), xytext=(0, 7), textcoords="offset points",
                        ha="center", fontsize=8, color="#111827")
        ax.set_title(f"{PLAIN[key][0]}\ngoal: at least {fmt(target, kind)}", fontsize=9, loc="left",
                     linespacing=1.3)
        ax.set_yticks(ys, names, fontsize=8)
        ax.set_ylim(-0.7, len(models) - 0.3)
        ax.set_xlim(-0.02, 1.05)
        ax.grid(axis="x", color="#e5e7eb", linewidth=0.6)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    for ax in axes[-1]:
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    fig.suptitle(f"Scores against goals (dashed lines); {models[0]['model']} in blue, lines show the likely range",
                 x=0.02, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=200)
    plt.close(fig)


def chart_speed(models: list[dict], path: Path) -> None:
    """Average score against median answer time: up is better, left is faster."""
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    for m in models:
        c = ACCENT if m is models[0] else GREY
        ax.plot(m["seconds"], m["average"], "o", color=c, markersize=8)
        ax.annotate(f"{m['model']}\n{m['met']} of {len(TARGETS)} goals met", (m["seconds"], m["average"]),
                    xytext=(8, 0), textcoords="offset points", va="center", fontsize=8)
    ax.set_xlabel("Typical seconds per answer")
    ax.set_ylabel("Average score across the six measures")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    xs = [m["seconds"] for m in models]
    ax.set_xlim(0, max(xs) * 1.35 + 1)
    lo = min(m["average"] for m in models)
    ax.set_ylim(max(0, lo - 0.15), 1.02)
    ax.grid(color="#e5e7eb", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("Quality against speed: up is better, left is faster", loc="left", fontsize=10, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------- PDF ----------

def register_fonts() -> None:
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont("DejaVu", str(ttf / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(ttf / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold",
                                  italic="DejaVu", boldItalic="DejaVu-Bold")


def image(path: Path, width: float) -> Image:
    """Embed a chart at the given width, keeping its proportions."""
    w, h = ImageReader(str(path)).getSize()
    return Image(str(path), width=width, height=width * h / w)


def build_pdf(models: list[dict], skipped: list[dict], out: Path, summary_text: str | None) -> None:
    register_fonts()
    base = ParagraphStyle("base", fontName="DejaVu", fontSize=9.5, leading=13.5, alignment=TA_LEFT)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=10.5, textColor=colors.HexColor("#4b5563"))
    cell = ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11)
    h1 = ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=17, leading=21, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=12, leading=16, spaceBefore=12, spaceAfter=5)
    lead = ParagraphStyle("lead", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=15, spaceAfter=6)
    P = lambda text, style=base: Paragraph(escape(text), style)  # noqa: E731

    h3 = ParagraphStyle("h3", parent=base, fontName="DejaVu-Bold", fontSize=10, leading=14, spaceBefore=8, spaceAfter=3)
    callout = ParagraphStyle("callout", parent=base, fontName="DejaVu-Bold", fontSize=13, leading=18)
    bullets_of = lambda items: ListFlowable(  # noqa: E731
        [ListItem(P(b), leftIndent=10, value="•") for b in items], bulletType="bullet", start="•",
        leftIndent=12, bulletFontName="DejaVu")
    rule_table = lambda rows, widths: Table(rows, colWidths=widths, repeatRows=1, style=TableStyle([  # noqa: E731
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#111827")),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#e5e7eb")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))

    first = models[0]["run"]
    meta = first["run"]
    n = len(first["results"])
    n_ans = sum(r["answerable"] for r in first["results"])
    n_unans = n - n_ans
    headline, bullets = conclusions(models)
    ex = executive_summary(models)
    compared = (f"{len(models)} AI models compared" if len(models) > 1 else "1 AI model tested")

    # ----- Executive summary (non-technical) -----
    box = Table([[P(f"Recommendation: {ex['recommendation']}", callout)]], colWidths=[7.0 * inch],
                style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eff6ff")),
                                  ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(ACCENT)),
                                  ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 12)]))
    story = [
        P("SOP Assistant evaluation report", h1),
        P(f"{datetime.now():%B %-d, %Y} · {n} test questions · {compared}", small),
        Spacer(1, 6),
        P("Executive summary", h2),
        P("We tested which AI model should power the SOP Assistant, the tool that answers staff questions "
          "from the operations manual and shows the page each answer comes from."),
        Spacer(1, 8), box, Spacer(1, 4),
        P("Why we recommend it", h3), bullets_of(ex["why"]),
    ]
    if ex["work"]:
        story += [P("What still needs work", h3), bullets_of(ex["work"])]
    story += [P("How sure we are", h3), P(ex["confidence"])]

    # ----- How the evaluation works (non-technical) -----
    steps = [
        f"We wrote {n} test questions about the manual: {n_ans} that the manual answers, each with the correct "
        f"answer and the page it is on, and {n_unans} that the manual does not cover.",
        "Each AI model answered every question exactly the way staff use the assistant: same search, same "
        "manual pages, same instructions.",
        f"A separate AI model acting as a grader ({meta['judge']}) compared each answer with the manual pages "
        "to score the first three measures below. The others were counted automatically: which pages were "
        "found and cited, and whether the assistant said “not covered”.",
        "We compared each model's results with quality goals set before testing, and timed every answer.",
        "The recommended model is the one that meets the most goals. When models tie, the faster one is "
        "recommended, because the quality measures can't tell them apart and speed is what staff notice.",
    ]
    definitions = [[P("Measure", cell), P("What it means", cell), P("Goal", cell)]]
    for key, _, target, _ in TARGETS:
        name, meaning = PLAIN[key]
        definitions.append([Paragraph(f"<b>{escape(name)}</b>", cell), P(meaning, cell),
                            P(f"At least {pct(target)}", cell)])
    definitions.append([Paragraph("<b>Answer speed</b>", cell),
                        P("The typical (median) time from asking a question to getting the full answer.", cell),
                        P("No fixed goal", cell)])
    story += [
        P("How the evaluation works", h2),
        P("An evaluation is a test run: we ask the assistant questions whose answers we already know, and "
          "check how it does."),
        ListFlowable([ListItem(P(s), leftIndent=14) for s in steps], bulletType="1", leftIndent=16,
                     bulletFontName="DejaVu", bulletFontSize=9.5),
        KeepTogether([P("What we measured", h3),
                      rule_table(definitions, [1.75 * inch, 4.25 * inch, 1.0 * inch])]),
        P("How to read the results", h3),
        bullets_of([
            "Green means a goal was met; red means it was missed.",
            "The first three measures are average scores from the AI grader. The others are shares of the "
            "test questions.",
            "Ranges in brackets show how much a score could move by chance with this many questions. When two "
            "models' ranges overlap, treat them as tied.",
        ]),
    ]

    # ----- Detailed results (technical) -----
    story += [
        PageBreak(),
        P("Detailed results", h2),
        P("For technical readers. Each plain-language measure is followed by its technical name.", small),
        P("Findings", h3), bullets_of(bullets),
    ]
    if summary_text:
        story += [P(f"AI-written summary ({meta['judge']}; verify against the tables)", h3), P(summary_text)]

    # Results table: measures as rows, models as columns; green = goal met, red = missed.
    met_cell = ParagraphStyle("met", parent=cell, textColor=colors.HexColor(MET))
    missed_cell = ParagraphStyle("missed", parent=cell, textColor=colors.HexColor(MISSED))
    header = [P("Measure", cell)] + [Paragraph(f"<b>{escape(m['model'])}</b>", cell) for m in models]
    rows = [header]
    for key, label, target, kind in TARGETS:
        row = [Paragraph(f"{escape(PLAIN[key][0])}<br/><font size='7' color='#6b7280'>{escape(label.lower())}"
                         f" · goal ≥ {fmt(target, kind)}</font>", cell)]
        for m in models:
            v = m["measures"][key]
            ci = (f" ({fmt(v['lo'], kind)}–{fmt(v['hi'], kind)})"
                  if v["lo"] is not None and fmt(v["lo"], kind) != fmt(v["hi"], kind) else "")
            style = cell if v["mean"] is None else met_cell if v["met"] else missed_cell
            row.append(P(f"{fmt(v['mean'], kind)}{ci}", style))
        rows.append(row)
    rows.append([P("Goals met", cell)] + [P(f"{m['met']} of {len(TARGETS)}", cell) for m in models])
    rows.append([Paragraph("Said “not covered” wrongly<br/><font size='7' color='#6b7280'>false refusals</font>",
                           cell)] + [P(fmt(m["false_refusal"], "rate"), cell) for m in models])
    rows.append([P("Answer speed (median seconds)", cell)] + [P(f"{m['seconds']:.1f}", cell) for m in models])
    width = 7.0 * inch
    first_col = 2.5 * inch
    table = Table(rows, colWidths=[first_col] + [(width - first_col) / len(models)] * len(models), repeatRows=1)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#111827")),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#e5e7eb")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [P("Scores against goals", h3), table,
              P("Ranges in brackets are 95% bootstrap intervals over the questions. Green meets the goal, "
                "red misses it.", small)]

    with tempfile.TemporaryDirectory() as tmp:
        c1, c2 = Path(tmp) / "targets.png", Path(tmp) / "speed.png"
        chart_targets(models, c1)
        chart_speed(models, c2)
        story += [PageBreak(), P("Charts", h3), image(c1, 7.0 * inch), Spacer(1, 8), image(c2, 7.0 * inch)]

        section = [P("Questions each model got wrong", h3)]  # kept with the first model's block
        for m in models:
            found = misses(m["run"])
            if not found:
                story.append(KeepTogether(section + [P(f"{m['model']} (0)", lead), P("No misses.")]))
                section = []
                continue
            t = Table([[P("Question", cell), P("Problem", cell)]] +
                      [[P(q, cell), P(why, cell)] for q, why in found],
                      colWidths=[3.9 * inch, 3.1 * inch], repeatRows=1)
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#111827")),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#e5e7eb")),
                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(KeepTogether(section + [P(f"{m['model']} ({len(found)})", lead), t, Spacer(1, 10)]))
            section = []

        story += [
            P("Technical method", h3),
            P("Each model answered through the full pipeline (hybrid vector and BM25 search, cross-encoder "
              "re-ranking, full-page context). The judge scored answerable questions with RAGAS metrics: "
              "faithfulness, answer relevancy and context precision with reference. Retrieval and citation hit "
              "rates, refusals and timings are computed from the run records. Intervals are 95% bootstrap "
              "intervals over questions (2,000 resamples).", small),
            Spacer(1, 4),
            P(f"Settings: embeddings {meta['embed_model']}, re-ranker {meta['rerank_model']}, judge "
              f"{meta['judge']}. Runs compared: " + "; ".join(
                  f"{m['model']} ({m['run']['run']['started'].replace('T', ' ')[:16]}, thinking "
                  f"{'on' if m['run']['run']['thinking'] else 'off'})" for m in models) + ".", small),
        ]
        if skipped:
            story.append(P(f"Left out: {len(skipped)} older run(s) or run(s) on a different question set.", small))

        def footer(canvas, doc):
            canvas.setFont("DejaVu", 7.5)
            canvas.setFillColor(colors.HexColor("#6b7280"))
            canvas.drawString(0.75 * inch, 0.5 * inch, "SOP Assistant evaluation report")
            canvas.drawRightString(LETTER[0] - 0.75 * inch, 0.5 * inch, f"Page {doc.page}")

        doc = SimpleDocTemplate(str(out), pagesize=LETTER, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                                topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                                title="SOP Assistant evaluation report", author="eval/report.py")
        doc.build(story, onFirstPage=footer, onLaterPages=footer)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs-dir", type=Path, default=EVAL_DIR / "runs", help="folder of saved runs")
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "eval_report.pdf", help="PDF to write")
    parser.add_argument("--llm-summary", action="store_true",
                        help="add a short written summary by the judge model (labelled as AI-written)")
    args = parser.parse_args()

    runs, skipped = load_runs(args.runs_dir)
    models = score_models(runs)
    summary_text = None
    if args.llm_summary:
        headline, bullets = conclusions(models)
        summary_text = llm_summary(models, headline, bullets)
    build_pdf(models, skipped, args.out, summary_text)
    print(f"Wrote {args.out} ({len(models)} model(s), {len(skipped)} run(s) left out)")


if __name__ == "__main__":
    main()
