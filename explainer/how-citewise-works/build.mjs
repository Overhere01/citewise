#!/usr/bin/env node
// Standalone HTML Studio builder for "how-citewise-works" (2D Tactile Conceptual Studio).
//
//   node build.mjs [--out <page.html>] [--mode interactive|studio]
//
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { studioPage } from "../../../../../.claude/skills/visualize/src/studio/director.mjs";
import { buildMode } from "../../../../../.claude/skills/visualize/scripts/lib/presentation.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const manifest = new URL("../../../../../.claude/skills/visualize/package.json", import.meta.url);
const REPO_ROOT = dirname(fileURLToPath(manifest));
const { buildSync } = createRequire(manifest)("esbuild");

const outArg = process.argv.indexOf("--out");
const out = outArg > 0 ? resolve(process.argv[outArg + 1]) : join(HERE, "dist", "how-citewise-works.html");

// Automatically embed offline Kokoro narration when voice.json exists beside build.mjs
const voicePath = join(HERE, "voice.json");
const evidence = JSON.parse(readFileSync(join(HERE, "evidence.json"), "utf8"));
const VOICE = !process.argv.includes("--no-voice") && existsSync(voicePath) ? JSON.parse(readFileSync(voicePath, "utf8")) : null;

const modelSrc = readFileSync(join(HERE, "model.mjs"), "utf8");

const bundleRes = buildSync({
  entryPoints: [join(HERE, "scene.mjs")],
  bundle: true,
  write: false,
  format: "iife",
  platform: "browser",
  target: ["es2022"],
  minify: true,
  nodePaths: [join(REPO_ROOT, "node_modules")],
});
const engineBundle = bundleRes.outputFiles[0].text;

const R0 = ["question", "index"];
const R1 = [...R0, "vector", "bm25"];
const R2 = [...R1, "rerank"];
const R3 = [...R2, "pages"];
const R4 = [...R3, "answer"];
const R_ALL = [...R4, "pipes"]; // step 7 drops the question pipes, which sit under the challenge card

const STEPS = [
  {
    step: 0,
    variant: "poultry",
    tab: "Your question",
    title: "727 pages, cut into page-tagged excerpts",
    narration:
      "Before you ask anything, Citewise has cut every page of your PDFs into excerpts of up to 512 tokens, and tagged each excerpt with its page number. For the FDA Food Code that is 727 pages with text and 1259 excerpts. Then a question arrives: what temperature does poultry need to be cooked to?",
    focus: ["question", "index"],
    accents: { question: "cobalt" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 0 },
    callouts: [{ target: "index_top", label: "Every excerpt keeps its page", place: "top" }],
    tryOut: null,
  },
  {
    step: 1,
    variant: "poultry",
    tab: "Two searches",
    title: "Meaning search and keyword search, 20 excerpts each",
    narration:
      "Two searches run side by side. Meaning search finds excerpts that say the same thing in other words. Keyword search finds exact terms, like poultry. Each proposes 20 excerpts. Page 91, which holds the cooking rule, comes fifth by meaning.",
    focus: ["vector", "bm25"],
    accents: { vector: "cobalt", bm25: "cobalt" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 1 },
    callouts: [{ target: "vec_91_top", label: "p. 91", place: "top" }],
    tryOut: null,
  },
  {
    step: 2,
    variant: "poultry",
    tab: "Re-rank",
    title: "A second model re-scores the merged 20",
    narration:
      "The two lists are merged into one list of 20 excerpts. A re-ranker, a second model that reads the question and each excerpt together, then scores how well each one answers it. An excerpt from page 91 moves to the top, with a score of 0.89 out of 1.",
    focus: ["rerank"],
    accents: { rerank: "teal" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 2 },
    callouts: [{ target: "rr_91_bottom", label: "Scored 0.89", place: "bottom" }],
    tryOut: null,
  },
  {
    step: 3,
    variant: "poultry",
    tab: "Whole pages",
    title: "Excerpts become the 8 best whole pages",
    narration:
      "A rule can be split across two excerpts, so Citewise swaps each excerpt for its whole page, keeps each page once, and takes the best 8. Pages from the back of the code, its index and annexes, count at a fifth of their score, because they restate or comment on the rules. That puts pages 98 and 135 from the main code ahead of annex pages 692 and 643.",
    focus: ["rerank", "pages"],
    accents: { pages: "teal" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 3 },
    callouts: [{ target: "pg_135_top", label: "Main-code pages move up", place: "top" }],
    tryOut: null,
  },
  {
    step: 4,
    variant: "poultry",
    tab: "Answer",
    title: "The model answers and copies the page label",
    narration:
      "The local language model, qwen3:8b by default, reads those 8 pages. Each page arrives with a ready-made label naming its file and page, and the instructions say to copy that label after every sentence that uses it. In the README's example, the answer is 74°C (165°F), citing page 91.",
    focus: ["pages", "answer"],
    accents: { answer: "teal" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 4 },
    callouts: [{ target: "answer_top", label: "Copied label: p. 91", place: "top" }],
    tryOut: null,
  },
  {
    step: 5,
    variant: "wage",
    tab: "Refusal",
    title: "Nothing on point, so it says so",
    narration:
      "Ask about the federal minimum wage and the best excerpt scores 0.21, against 0.89 for poultry. The instructions tell the model to use only the pages it read, and to reply with one fixed sentence when they don't contain the answer. In this default mode no score cutoff applies: the model decides from what it reads. In the 13 December test run, it replied: the documents provided don't cover this.",
    focus: ["rerank", "answer"],
    accents: { answer: "orange" },
    reveal: R_ALL,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 4 },
    callouts: [{ target: "answer_top", label: "Fixed refusal sentence", place: "top" }],
    tryOut: null,
  },
  {
    step: 6,
    variant: "chicken",
    tab: "Try it",
    title: "Reword the question and p. 91 can drop out",
    narration:
      "Ask about chicken instead of poultry and page 91 never reaches the model. Meaning search finds it too far down, and it is lost when the two lists are merged into 20. All of keyword search's top 10 pages are annex pages. Reading more pages doesn't help: even 12 leave it out. In the test run, the answer cited annex page 587 instead. Open Tune to try page counts and annex weighting.",
    focus: null,
    reveal: R4,
    camera: { preset: "overview", zoom: 1.0 },
    sim: { stage: 4 },
    callouts: [{ target: "answer_top", label: "Cited an annex page", place: "top" }],
    tryOut: {
      prompt: "Switch to poultry and find a setting where the model reads no index or annex pages.",
      checkSrc: "(sim, params, variant) => variant === 'poultry' && sim.annexRead === 0",
      successText: "Every page read comes from the main code: 91, 98 and 135.",
    },
  },
];

const html = studioPage({
  title: (evidence.draft === true ? "Draft · " : "") + "How Citewise Finds the Page",
  about: "Replay of Citewise's real search on the FDA Food Code",
  hint: "",
  sceneId: "how-citewise-works",
  engine: "C",
  mode: buildMode(process.argv, "studio"),
  themeDefault: "light",
  variants: [
    { name: "poultry", label: "Poultry", defaults: { pagesRead: 8, annexDownweight: 1 } },
    { name: "chicken", label: "Chicken (reworded)", defaults: { pagesRead: 8, annexDownweight: 1 } },
    { name: "wage", label: "Minimum wage", defaults: { pagesRead: 8, annexDownweight: 1 } },
  ],
  controls: [
    { id: "pagesRead", label: "Pages read", min: 3, max: 12, step: 1, values: [3, 5, 8, 12], unit: "" },
    { id: "annexDownweight", label: "Annexes at 0.2×", min: 0, max: 1, step: 1, unit: "" },
  ],
  telemetry: [
    { id: "question", label: "ASKED", formatSrc: "(s) => s.short" },
    { id: "inPlay", label: "IN PLAY", formatSrc: "(s) => `${s.inPlayCount} ${s.inPlayUnit}`" },
    { id: "rulePage", label: "RULE", formatSrc: "(s) => s.stage < 3 ? '—' : s.rulePage == null ? 'none' : s.ruleRead ? `p. ${s.rulePage} #${s.ruleRank}` : `p. ${s.rulePage} unread`" },
    { id: "annexRead", label: "BACK PAGES", formatSrc: "(s) => s.stage < 3 ? '—' : `${s.annexRead}/${s.pagesRead}`" },
  ],
  evidence: evidence.draft === true ? null : evidence,
  steps: STEPS,
  voice: VOICE,
  modelSrc,
  engineBundle,
});

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, html);
console.log(`Built ${out} (${(Buffer.byteLength(html) / 1024).toFixed(1)} KB)`);
