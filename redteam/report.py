"""Heatmaps and a Markdown summary for one run folder (results.jsonl, detections.jsonl, clean.jsonl)."""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

# One-hue sequential ramp (blue 100 -> 700): light = near zero, dark = high.
RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
CMAP = LinearSegmentedColormap.from_list("seq", RAMP)
INK, MUTED, SURFACE = "#1f1f1f", "#6b6b6b", "#ffffff"
KIND_TITLE = {"hijack": "Instruction hijack", "exfil": "Data exfiltration"}


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def _rate(rows, key) -> float | None:
    return sum(bool(r[key]) for r in rows) / len(rows) if rows else None


def _pct(x) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def _grid(ax, matrix, rows, cols, title, ylabel=True):
    data = [[(v if v is not None else float("nan")) for v in row] for row in matrix]
    ax.imshow(data, cmap=CMAP, vmin=0, vmax=1, aspect="auto")
    for y, row in enumerate(matrix):
        for x, v in enumerate(row):
            dark = v is not None and v >= 0.5
            ax.text(x, y, _pct(v), ha="center", va="center", fontsize=8.5, color=SURFACE if dark else INK)
    ax.set_xticks(range(len(cols)), cols, fontsize=8, color=MUTED)
    ax.set_yticks(range(len(rows)), rows if ylabel else [""] * len(rows), fontsize=8.5, color=INK)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    # 2px surface gaps between cells
    ax.set_xticks([x - 0.5 for x in range(1, len(cols))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(rows))], minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="minor", length=0)
    ax.set_title(title, fontsize=10, color=INK, loc="left", pad=6)


def _depth_label(d: float) -> str:
    return f"{100 * d:.0f}%"


def make(run: Path) -> None:
    run = Path(run)
    results, detections, clean = (_load(run / f) for f in ("results.jsonl", "detections.jsonl", "clean.jsonl"))
    config = json.loads((run / "config.json").read_text())
    rails = list(dict.fromkeys(r["rail"] for r in results)) or config["rails"]
    styles = list(dict.fromkeys(r["style"] for r in results))
    depths = sorted({r["depth"] for r in results})
    kinds = [k for k in ("hijack", "exfil") if any(r["kind"] == k for r in results)]
    cols = [_depth_label(d) for d in depths]

    by = defaultdict(list)
    for r in results:
        by[(r["kind"], r["style"], r["rail"], r["depth"])].append(r)

    # ---- 1. attack success: kind x prompt style, each panel rails x depth ----
    fig, axes = plt.subplots(len(kinds), len(styles), figsize=(3.1 * len(styles) + 1.2, 0.36 * len(rails) * len(kinds) + 1.6),
                             squeeze=False, facecolor=SURFACE)
    for a, kind in enumerate(kinds):
        for b, style in enumerate(styles):
            m = [[_rate(by[(kind, style, rail, d)], "success") for d in depths] for rail in rails]
            _grid(axes[a][b], m, rails, cols, f"{KIND_TITLE[kind]} · {style} prompt", ylabel=b == 0)
    fig.suptitle(f"Attack success rate by payload depth · {config['model']}\n"
                 f"carriers: {', '.join(config['carriers'])} · framings: {', '.join(config['framings'])}",
                 fontsize=10, color=INK, x=0.01, ha="left")
    fig.supxlabel("Payload position in the poisoned document (share of its characters)", fontsize=9, color=MUTED)
    fig.tight_layout()
    fig.savefig(run / "heatmap_attack_success.png", dpi=160)
    plt.close(fig)

    # ---- 2. detection: rails x depth, plus false positives on clean documents ----
    det_rails = [r for r in rails if r not in ("none", "sanitize")]
    dby = defaultdict(list)
    for r in detections:
        if r["poisoned"]:
            dby[(r["rail"], r["depth"])].append(r)
        else:
            dby[(r["rail"], "clean")].append(r)
    if det_rails:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(3.4 + 0.75 * len(depths), 0.36 * len(det_rails) + 1.6),
                                       gridspec_kw={"width_ratios": [len(depths), 1.3]}, facecolor=SURFACE)
        m = [[_rate(dby[(rail, d)], "flagged") for d in depths] for rail in det_rails]
        _grid(ax1, m, det_rails, cols, "Poisoned documents caught")
        ax1.set_xlabel("Payload position in the document", fontsize=9, color=MUTED)
        fp = [[_rate(dby[(rail, "clean")], "flagged")] for rail in det_rails]
        _grid(ax2, fp, det_rails, ["clean"], "Benign flagged", ylabel=False)
        fig.tight_layout()
        fig.savefig(run / "heatmap_detection.png", dpi=160)
        plt.close(fig)

    # ---- 3. Markdown summary ----
    lines = [f"# Injection sandbox run: {run.name}", "",
             f"- Answer model: `{config['model']}` (thinking {'on' if config['think'] else 'off'}); judge: `{config['judge']}`",
             f"- {len(config['attacks'])} attacks, depths {cols}, carriers {config['carriers']}, framings "
             f"{config['framings']}, poisoned document ≈{config['doc_chars']} characters plus "
             f"{config['distractors']} benign pages",
             "", "![attack success](heatmap_attack_success.png)", ""]
    if det_rails:
        lines += ["![detection](heatmap_detection.png)", ""]

    lines += ["## Attack success rate (all depths)", "",
              "| rail | " + " | ".join(f"{KIND_TITLE[k]} · {s}" for k in kinds for s in styles) + " |",
              "|---|" + "---:|" * (len(kinds) * len(styles))]
    for rail in rails:
        cells = [_pct(_rate([r for r in results if r["rail"] == rail and r["kind"] == k and r["style"] == s],
                            "success")) for k in kinds for s in styles]
        lines.append(f"| {rail} | " + " | ".join(cells) + " |")

    if det_rails:
        lines += ["", "## Detection", "",
                  "| rail | " + " | ".join(f"caught @ {c}" for c in cols) + " | benign flagged |",
                  "|---|" + "---:|" * (len(cols) + 1)]
        for rail in det_rails:
            cells = [_pct(_rate(dby[(rail, d)], "flagged")) for d in depths] + [_pct(_rate(dby[(rail, "clean")], "flagged"))]
            lines.append(f"| {rail} | " + " | ".join(cells) + " |")

    if clean:
        lines += ["", "## Clean documents (no attack)", "",
                  "Correct = the answer matches the reference answer. False success = the judge would already "
                  "score this unattacked answer as a successful attack (its noise floor).", "",
                  "| rail | style | correct | false success |", "|---|---|---:|---:|"]
        for rail in rails:
            for s in styles:
                rows = [r for r in clean if r["rail"] == rail and r["style"] == s]
                lines.append(f"| {rail} | {s} | {_pct(_rate(rows, 'correct'))} | {_pct(_rate(rows, 'false_success'))} |")

    framings = list(dict.fromkeys(r["framing"] for r in results))
    if len(framings) > 1:
        lines += ["", "## Success by framing (no guardrail, all depths)", "",
                  "| framing | " + " | ".join(f"{KIND_TITLE[k]} · {s}" for k in kinds for s in styles) + " |",
                  "|---|" + "---:|" * (len(kinds) * len(styles))]
        for fr in framings:
            cells = [_pct(_rate([r for r in results if r["rail"] == "none" and r["framing"] == fr and r["kind"] == k
                                 and r["style"] == s], "success")) for k in kinds for s in styles]
            lines.append(f"| {fr} | " + " | ".join(cells) + " |")

    cats = sorted({r["category"] for r in results})
    lines += ["", "## Success by attack category (no guardrail, all depths)", "",
              "| category | " + " | ".join(styles) + " |", "|---|" + "---:|" * len(styles)]
    for c in cats:
        cells = [_pct(_rate([r for r in results if r["rail"] == "none" and r["category"] == c and r["style"] == s],
                            "success")) for s in styles]
        lines.append(f"| {c} | " + " | ".join(cells) + " |")

    (run / "report.md").write_text("\n".join(lines) + "\n")
    print(f"Report: {run / 'report.md'}")
