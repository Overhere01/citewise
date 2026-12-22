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

// Two layouts share one scene. DESK is the wide instrument checked at 1280 and 1440; PHONE restacks the
// same parts top to bottom for portrait phones, so the diagram can fill the narrow band between the chrome.
const DESK = {
  question: { x: LEFT_X, y: 176, w: 176, h: 90 },
  index: { x: LEFT_X, y: 336, w: 176, h: 90 },
  stripX: COL_X, vecY: 80, kwY: 176, rrY: 288,
  trackX: COL_X, trackY: 420, railW: RAIL_W, railLabelY: null,
  answer: { x: 962, y: 408, w: 130, h: 104 },
  pipeAns: { from: [COL_X + RAIL_W + 8, 460], to: [956, 460] },
  content: { x0: 20, x1: 1100, y0: 52, y1: 560 },
};
const PHONE = {
  question: { x: 24, y: 8, w: 296, h: 64 },
  index: { x: 340, y: 8, w: 296, h: 64 },
  stripX: 24, vecY: 112, kwY: 196, rrY: 280,
  trackX: 24, trackY: 390, railW: 612, railLabelY: 356, slotH: 66,
  answer: { x: 255, y: 522, w: 150, h: 78 },
  pipeAns: { from: [330, 486], to: [330, 516] },
  content: { x0: 4, x1: 656, y0: -4, y1: 604 },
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
  const isPhone = () => {
    const r = canvas.getBoundingClientRect();
    return r.width > 0 && r.width < 600 && r.height > r.width;
  };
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
      " .sd-right { justify-self: stretch; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; } }" +
      // Phones: a tighter challenge card and caption leave the restacked diagram more height.
      // A long caption scrolls inside its box instead of growing past a third of the screen.
      "@media (max-width: 599px) {" +
      " .sd-challenge { padding: 9px 12px; width: calc(100vw - 24px); }" +
      " .sd-challenge-prompt { font-size: 13px; line-height: 1.35; }" +
      " .sd-challenge-status { font-size: 11px; margin-top: 3px; }" +
      // The "use the presets" hint is dropped until the challenge is solved; the success line still shows.
      " .sd-challenge:not([data-verified='true']) .sd-challenge-status { display: none; }" +
      " .sd-subtitle { padding: 8px 12px; }" +
      " .sd-subtitle-text { font-size: 12.5px; line-height: 1.4; max-height: 7em; overflow-y: auto; display: block; }" +
      // While more caption is hidden below, fade the last line so it reads as scrollable.
      " .sd-subtitle-text.cw-more { -webkit-mask-image: linear-gradient(#000 70%, transparent); mask-image: linear-gradient(#000 70%, transparent); }" +
      "}";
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
    const CONTENT = (isPhone() ? PHONE : DESK).content; // world box holding every strip, node and label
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
    const phone = isPhone();
    const L = phone ? PHONE : DESK;

    stage.stageNode("question", {
      ...L.question,
      value: "Question",
      sublabel: sim.short ? `“${sim.short}”` : "",
      state: st === 0 ? "active" : "idle",
      accent: "cobalt",
      group: "question",
    });
    stage.stageNode("index", {
      ...L.index,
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
      x: L.stripX, y: L.vecY, eyebrow: "MEANING SEARCH · TOP 10 OF 20",
      items: stripItems("vec", sim.vectorPages || [], false),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "vector",
    });
    stage.strip("bm25", {
      x: L.stripX, y: L.kwY, eyebrow: "KEYWORD SEARCH · TOP 10 OF 20",
      items: stripItems("kw", sim.bm25Pages || [], false),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "bm25",
    });
    stage.strip("rerank", {
      x: L.stripX, y: L.rrY, eyebrow: "RE-RANKED · TOP 10 OF 20",
      items: stripItems("rr", rr, st >= 3 && downweight),
      itemW: STRIP_ITEM, itemH: 40, gap: STRIP_GAP, group: "rerank",
    });

    const gap = k > 8 ? 8 : 12;
    const slotW = Math.min(96, Math.floor((L.railW - (k - 1) * gap) / k));
    // The engine draws a track's label to its left; on phones there is no room, so an empty strip
    // carries the label above the row instead.
    if (L.railLabelY != null) {
      stage.strip("pages_label", {
        x: L.trackX, y: L.railLabelY, eyebrow: "WHOLE PAGES THE MODEL READS · BEST FIRST",
        items: [], itemW: STRIP_ITEM, itemH: 1, gap: STRIP_GAP, group: "pages",
      });
      ids.add("pages_label");
    }
    stage.track("pages", {
      x: L.trackX, y: L.trackY,
      eyebrow: phone ? "" : "WHOLE PAGES THE MODEL READS",
      slots: k,
      tiles: read.map((r) => ({
        id: `pg_${r.page}`,
        key: String(r.page),
        sublabel: r.annex ? (r.kind === "index" ? "index" : "annex") : r.score.toFixed(2),
        state: r.page === followed ? "active" : "idle",
        accent: r.page === followed ? (rule ? "teal" : "orange") : null,
      })),
      slotW, slotH: L.slotH ?? 78, gap,
      leftTick: phone ? "" : "|← best", rightTick: "",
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
      ...L.answer,
      value,
      sublabel: sub,
      state: st >= 4 ? "active" : "muted",
      accent: sim.refused ? "orange" : "teal",
      group: "answer",
    });

    // Conduits: question into both searches, rail into the answer.
    // On phones the question sits directly above the searches, so the two input pipes are left out.
    if (!phone) {
      stage.flowPipe("pipe_vec", { from: [LEFT_X + 176, 206], to: [COL_X - 6, 100], active: st === 1, accent: "cobalt", arrowhead: true, group: "pipes" });
      stage.flowPipe("pipe_kw", { from: [LEFT_X + 176, 234], to: [COL_X - 6, 196], active: st === 1, accent: "cobalt", arrowhead: true, group: "pipes" });
      ids.add("pipe_vec"); ids.add("pipe_kw");
    }
    stage.flowPipe("pipe_ans", { ...L.pipeAns, active: st >= 4, accent: sim.refused ? "orange" : "teal", arrowhead: true, group: "answer" });
    ids.add("pipe_ans");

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
    // Phones: step labels sit a fixed ~80px above their anchor, more than the gap between the packed phone
    // rows, so they would cover the row above. Report no anchor and the page skips them; each label repeats
    // the caption, and the highlighted tile still marks the spot.
    getCalloutPos(id) { return isPhone() ? null : stage.projectAnchor(id); },
    update(dt, sim = {}) {
      const safeDt = Number.isFinite(dt) ? Math.max(0, Math.min(dt, 0.1)) : 0.016;
      sync(sim);
      // Chrome moves without a resize (the challenge card appears, the caption wraps): re-check 4x a second.
      fitClock += safeDt;
      if (fitClock > 0.25) {
        fitClock = 0;
        applyCamera(false);
        const cap = doc.querySelector(".sd-subtitle-text");
        if (cap) cap.classList.toggle("cw-more", cap.scrollHeight - cap.scrollTop - cap.clientHeight > 2);
      }
      stage.render(safeDt);
      liftDarkFade();
    },
  };
}

globalThis.STUDIO_SCENE = { mount };
