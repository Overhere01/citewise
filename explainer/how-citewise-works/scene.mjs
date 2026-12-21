import { createEditorialStage } from "../../../../../.claude/skills/visualize/src/studio/engine-c.ts";

/**
 * How Citewise answers a question — Engine C instrument.
 *
 *   left column : the question tile and the index tile (727 pages, 1,302 chunks)
 *   three strips: meaning search, keyword search, re-ranked excerpts (page numbers, top 10 of 20)
 *   rail        : the whole pages the model reads (k slots), best first
 *   right tile  : the recorded answer, or "not recorded" away from the shipped settings
 * One pulsing thread follows the rule page (p. 91) — or, with no rule page, the best match —
 * from search to rail to answer.
 */

const W = 1120;
const H = 640;
const LEFT_X = 36;
const COL_X = 292;
const STRIP_ITEM = 54;
const STRIP_GAP = 8;
const RAIL_W = 640;

const CAMERA_PRESETS = {
  overview: { x: 560, y: 318, zoom: 1.0 },
  search: { x: 560, y: 250, zoom: 1.06 },
  pages: { x: 600, y: 390, zoom: 1.04 },
};

const ANNEX_FROM = 195; // first supplementary page: the index (195-246), then the annexes (247 on)

export function mount(canvas, ctx = {}) {
  const stage = createEditorialStage(canvas, {
    width: W,
    height: H,
    grid: 16,
    theme: ctx.theme === "dark" ? "dark" : "light",
    cameraPresets: CAMERA_PRESETS,
    initialCamera: "overview",
  });

  // Dark mode: the engine fades unfocused parts to 0.28 opacity, which turns ivory tiles muddy grey on
  // obsidian. After each render, lift that faded band to 0.6 so numbers and lane labels stay legible.
  // Light mode keeps the engine's own fade. Fully hidden (0) and fully shown (1) parts are untouched.
  let theme = ctx.theme === "dark" ? "dark" : "light";
  const svgLayer = () => {
    const kids = canvas.parentElement ? [...canvas.parentElement.children] : [];
    return kids.reverse().find((el) => el.tagName && el.tagName.toLowerCase() === "svg") || null;
  };
  function liftDarkFade() {
    if (theme !== "dark") return;
    const svg = svgLayer();
    if (!svg) return;
    for (const el of svg.querySelectorAll("[opacity]")) {
      const op = Number(el.getAttribute("opacity"));
      if (op >= 0.2 && op <= 0.34) el.setAttribute("opacity", Math.min(0.6, (op / 0.28) * 0.6).toFixed(3));
    }
  }

  // Narrow screens (under 1024px wide): the page's fixed chrome (top bar, the challenge card, the caption
  // and the dock) can cover the centred diagram. Fit the diagram's content box into the free band between
  // them instead. Wider screens keep the plain step cameras, which were checked at 1280 and 1440.
  const NARROW = 1024;
  const CONTENT = { x0: 20, x1: 1100, y0: 52, y1: 560 }; // world box holding every strip, node and label
  let stepCam = { preset: "overview", zoom: undefined };
  let fitKey = "";
  let fitClock = 0;
  const doc = canvas.ownerDocument || document;
  // Tablet widths (701-920px): the engine's header puts the title and the long readout bar side by side,
  // which squeezes the title onto five lines. Stack them instead; the challenge card reads the header's height.
  if (!doc.getElementById("cw-header-fix")) {
    const st = doc.createElement("style");
    st.id = "cw-header-fix";
    st.textContent = "@media (min-width: 701px) and (max-width: 920px) {" +
      " .sd-top { grid-template-columns: 1fr; }" +
      " .sd-right { justify-self: stretch; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; } }";
    doc.head.appendChild(st);
  }
  function shown(el) {
    if (!el || el.hidden) return null;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 ? r : null;
  }
  function fitCamera() {
    const box = canvas.getBoundingClientRect();
    const vw = box.width, vh = box.height;
    if (!(vw > 0 && vh > 0) || vw >= NARROW) return null;
    let top = box.top + 8;
    for (const sel of [".sd-top", ".sd-challenge"]) {
      const r = shown(doc.querySelector(sel));
      if (r) top = Math.max(top, r.bottom + 10);
    }
    let bottom = box.bottom - 8;
    for (const sel of [".sd-subtitle-wrap", ".sd-tune", ".sd-dock"]) {
      const r = shown(doc.querySelector(sel));
      if (r && r.top > top) bottom = Math.min(bottom, r.top - 10);
    }
    const avail = bottom - top;
    if (avail < 80) return null;
    const cw = CONTENT.x1 - CONTENT.x0, ch = CONTENT.y1 - CONTENT.y0;
    const base = Math.min(vw / W, vh / H);
    const scale = Math.min((vw - 16) / cw, avail / ch);
    const mid = (top + bottom) / 2 - box.top;
    return {
      x: (CONTENT.x0 + CONTENT.x1) / 2,
      y: (CONTENT.y0 + CONTENT.y1) / 2 - (mid - vh / 2) / scale,
      zoom: scale / base,
    };
  }
  function applyCamera(force) {
    const fit = fitCamera();
    const key = fit ? `${fit.x.toFixed(1)},${fit.y.toFixed(1)},${fit.zoom.toFixed(3)}` : `step:${stepCam.preset}:${stepCam.zoom}`;
    if (!force && key === fitKey) return;
    fitKey = key;
    if (fit) stage.goToCamera({ x: fit.x, y: fit.y, zoom: fit.zoom });
    else stage.goToCamera(stepCam.preset, stepCam.zoom);
  }

  function sync(sim = {}) {
    const st = Number(sim.stage ?? 0);
    const rule = sim.rulePage ?? null;
    const read = Array.isArray(sim.read) ? sim.read : [];
    const k = Number(sim.pagesRead ?? 8);
    const downweight = Number(sim.annexDownweight ?? 1) === 1;
    const rr = sim.rerankPages || [];
    const followed = rule ?? rr[0] ?? null; // the page the thread follows
    const ids = new Set(["question", "index", "vector", "bm25", "rerank", "pages", "answer"]);

    stage.stageNode("question", {
      x: LEFT_X, y: 176, w: 176, h: 90,
      value: "Question",
      sublabel: sim.short ? `“${sim.short}”` : "",
      state: st === 0 ? "active" : "idle",
      accent: "cobalt",
      group: "question",
    });
    stage.stageNode("index", {
      x: LEFT_X, y: 336, w: 176, h: 90,
      value: "727 pages",
      sublabel: "1259 excerpts",
      state: "idle",
      group: "index",
    });

    const stripItems = (prefix, pages, dimAnnex) =>
      pages.map((p) => ({
        id: `${prefix}_${p}`,
        key: String(p),
        occupied: true,
        active: p === followed,
        dimmed: dimAnnex && p >= ANNEX_FROM && p !== followed,
        accent: p === followed ? (rule ? "teal" : "orange") : null,
      }));

    stage.strip("vector", {
      x: COL_X, y: 80, eyebrow: "MEANING SEARCH · TOP 10 OF 20",
      items: stripItems("vec", sim.vectorPages || [], false),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "vector",
    });
    stage.strip("bm25", {
      x: COL_X, y: 176, eyebrow: "KEYWORD SEARCH · TOP 10 OF 20",
      items: stripItems("kw", sim.bm25Pages || [], false),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "bm25",
    });
    stage.strip("rerank", {
      x: COL_X, y: 288, eyebrow: "RE-RANKED · TOP 10 OF 20",
      items: stripItems("rr", rr, st >= 3 && downweight),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "rerank",
    });

    const gap = k > 8 ? 8 : 12;
    const slotW = Math.min(96, Math.floor((RAIL_W - (k - 1) * gap) / k));
    stage.track("pages", {
      x: COL_X, y: 420,
      eyebrow: "WHOLE PAGES THE MODEL READS",
      slots: k,
      tiles: read.map((r) => ({
        id: `pg_${r.page}`,
        key: String(r.page),
        sublabel: r.annex ? (r.kind === "index" ? "index" : "annex") : r.score.toFixed(2),
        state: r.page === followed ? "active" : "idle",
        accent: r.page === followed ? (rule ? "teal" : "orange") : null,
      })),
      slotW, slotH: 78, gap,
      leftTick: "|← best", rightTick: "",
      evictEdge: false, showLinks: false,
      group: "pages",
    });

    let value = "…";
    let sub = "";
    if (st >= 4) {
      if (!sim.production) { value = "?"; sub = "not recorded"; }
      else if (sim.refused) { value = "Refused"; sub = "not covered"; }
      else { value = (sim.cites || []).map((p) => `p. ${p}`).join(", "); sub = "cited"; }
    }
    stage.stageNode("answer", {
      x: 962, y: 408, w: 130, h: 104,
      value,
      sublabel: sub,
      state: st >= 4 ? "active" : "muted",
      accent: sim.refused ? "orange" : "teal",
      group: "answer",
    });

    // Conduits: question into both searches, rail into the answer.
    stage.flowPipe("pipe_vec", { from: [LEFT_X + 176, 206], to: [COL_X - 6, 100], active: st === 1, accent: "cobalt", arrowhead: true, group: "pipes" });
    stage.flowPipe("pipe_kw", { from: [LEFT_X + 176, 234], to: [COL_X - 6, 196], active: st === 1, accent: "cobalt", arrowhead: true, group: "pipes" });
    stage.flowPipe("pipe_ans", { from: [COL_X + RAIL_W + 8, 460], to: [956, 460], active: st >= 4, accent: sim.refused ? "orange" : "teal", arrowhead: true, group: "answer" });
    ids.add("pipe_vec"); ids.add("pipe_kw"); ids.add("pipe_ans");

    // The followed page's thread: re-rank -> rail. (Search -> re-rank is shown by the teal tile in
    // each strip, not a line, so no thread crosses the keyword row.)
    if (followed != null && rr.includes(followed) && read.some((r) => r.page === followed)) {
      stage.arcLink("thread_pg", { from: `rr_${followed}`, to: `pg_${followed}`, active: st === 3, pulse: st === 3, accent: rule ? "teal" : "orange", group: "pages" });
      ids.add("thread_pg");
    }

    stage.removeMissing(ids);
  }

  return {
    engineKind: "C",
    getRegisteredIds() { return stage.getRegisteredIds(); },
    getCameraPresets() { return stage.getCameraPresets(); },
    setFocus(ids, accents) { stage.setFocus(ids ?? null, accents || undefined); },
    setReveal(ids) { stage.setReveal(ids ?? null); },
    setCamera(preset, zoom) { stepCam = { preset: preset || "overview", zoom }; applyCamera(true); },
    resetCamera() { fitKey = ""; if (fitCamera()) applyCamera(true); else stage.resetCamera(); },
    setTheme(t) { theme = t === "dark" ? "dark" : "light"; stage.setTheme(theme); },
    resize() { stage.resize(); applyCamera(false); },
    getCalloutPos(id) { return stage.projectAnchor(id); },
    update(dt, sim = {}) {
      const safeDt = Number.isFinite(dt) ? Math.max(0, Math.min(dt, 0.1)) : 0.016;
      sync(sim);
      // Chrome moves without a resize (the challenge card appears, the caption wraps): re-check 4x a second.
      fitClock += safeDt;
      if (fitClock > 0.25) { fitClock = 0; applyCamera(false); }
      stage.render(safeDt);
      liftDarkFade();
    },
  };
}

globalThis.STUDIO_SCENE = { mount };
