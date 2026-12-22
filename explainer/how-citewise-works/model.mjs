// How Citewise answers a question: a replay of its real retrieval trace.
//
// TRACE holds what Citewise's own code returned on 21 Dec 2026 (repo commit c4473d3,
// src/query.py `_retrieval()`), for the FDA Food Code index of 727 pages and 1,302 chunks:
//   vector  = distinct pages of the meaning (vector) search's 20 excerpts, top 10 shown
//   bm25    = distinct pages of the keyword (BM25) search's 20 excerpts, top 10 shown
//   reranked = the 20 fused excerpts after the bge-reranker-base cross-encoder, as [page, score]
// simModel repeats PageExpander's last step (weight annex pages, keep the best distinct pages)
// for any page count, so the pages read are computed, not drawn by hand.

export const TRACE = {
  poultry: {
    question: "What temperature does poultry need to be cooked to?",
    short: "poultry",
    rulePage: 91,
    vector: [459, 643, 473, 457, 91, 462, 692, 456, 305, 472],
    bm25: [500, 458, 135, 615, 656, 98, 456, 462, 692, 43],
    reranked: [[91, 0.8904], [692, 0.8794], [643, 0.7858], [457, 0.7254], [91, 0.5302], [98, 0.4], [459, 0.2844], [135, 0.2616], [459, 0.1706], [456, 0.138], [43, 0.0545], [456, 0.0201], [305, 0.0166], [656, 0.0111], [473, 0.0068], [500, 0.0057], [302, 0.0049], [458, 0.0025], [615, 0.0013], [462, 0.001]],
    recorded: { outcome: "cites p. 91", cites: [91], refused: false },
  },
  chicken: {
    question: "What temperature must chicken be cooked to?",
    short: "chicken",
    rulePage: 91,
    vector: [459, 643, 711, 457, 462, 456, 473, 305, 692, 613],
    bm25: [581, 582, 691, 711, 587, 624, 337, 615, 612, 588],
    reranked: [[581, 0.9696], [337, 0.9367], [587, 0.9177], [711, 0.8814], [582, 0.7445], [588, 0.6087], [691, 0.3185], [692, 0.1315], [457, 0.1298], [643, 0.1002], [624, 0.0528], [459, 0.043], [459, 0.0285], [612, 0.0278], [456, 0.0214], [305, 0.0101], [473, 0.0092], [462, 0.0033], [457, 0.0019], [615, 0.0012]],
    recorded: { outcome: "cites p. 587", cites: [587], refused: false },
  },
  wage: {
    question: "What is the federal minimum wage for food service workers?",
    short: "minimum wage",
    rulePage: null,
    vector: [673, 5, 437, 236, 275, 668, 371, 510, 358, 661],
    bm25: [581, 438, 375, 534, 358, 437, 384, 439, 415, 330],
    reranked: [[673, 0.2068], [330, 0.0044], [661, 0.0043], [371, 0.0016], [439, 0.0016], [581, 0.0015], [415, 0.0013], [668, 0.0008], [5, 0.0007], [236, 0.0007], [358, 0.0005], [437, 0.0005], [534, 0.0005], [275, 0.0005], [358, 0.0003], [316, 0.0002], [510, 0.0001], [375, 0.0001], [384, 0.0001], [438, 0.0]],
    recorded: { outcome: "refused", cites: [], refused: true },
  },
};

export const CORPUS_PAGES = 727; // README: "727 pages with text"
export const CORPUS_CHUNKS = 1259; // Food Code chunks in the Chroma collection on 21 Dec 2026 (1302 in all)
export const CANDIDATES = 20; // query.py CANDIDATES: excerpts each search proposes
export const TOP_K = 8; // query.py TOP_K: distinct pages the model reads
export const ANNEX_FROM = 195; // first supplementary page (query.supplement_starts): p. 195 starts the index
export const ANNEXES_FROM = 247; // p. 247 starts Annex 1; pages 195-246 are the index
export const ANNEX_WEIGHT = 0.2; // query.py SUPPLEMENT_WEIGHT
export const PAGE_STOPS = [3, 5, 8, 12];
export const VARIANT_NAMES = Object.keys(TRACE);

function pick(v, allowed, fallback) {
  const n = Math.round(Number(v));
  return allowed.includes(n) ? n : fallback;
}

function distinct(pages, n) {
  const out = [];
  for (const p of pages) if (!out.includes(p)) out.push(p);
  return out.slice(0, n);
}

/** PageExpander: order by score x weight (index and annex pages, p. 195 on, count 0.2x when down-weighting is on), drop repeat pages, keep k. */
export function pagesRead(reranked, k, downweight) {
  const weight = (page) => (downweight && page >= ANNEX_FROM ? ANNEX_WEIGHT : 1);
  const order = reranked
    .map(([page, score], i) => ({ page, score, i }))
    .sort((a, b) => b.score * weight(b.page) - a.score * weight(a.page) || a.i - b.i);
  const seen = new Set();
  const out = [];
  for (const r of order) {
    if (seen.has(r.page)) continue;
    seen.add(r.page);
    const back = r.page >= ANNEX_FROM;
    out.push({ page: r.page, score: r.score, annex: back, kind: !back ? "main" : r.page < ANNEXES_FROM ? "index" : "annex" });
    if (out.length === k) break;
  }
  return out;
}

const IN_PLAY = [
  { count: CORPUS_PAGES, unit: "pages" },
  { count: CANDIDATES * 2, unit: "excerpts" },
  { count: CANDIDATES, unit: "excerpts" },
  { count: TOP_K, unit: "pages" },
  { count: 1, unit: "answer" },
];

export function simModel(params = {}, variant = "poultry") {
  const name = VARIANT_NAMES.includes(variant) ? variant : "poultry";
  const q = TRACE[name];
  const stage = pick(params.stage, [0, 1, 2, 3, 4], 0);
  const k = pick(params.pagesRead, PAGE_STOPS, TOP_K);
  const downweight = pick(params.annexDownweight, [0, 1], 1);

  const read = pagesRead(q.reranked, k, downweight === 1);
  const readList = read.map((r) => r.page);
  const ruleRank = q.rulePage == null ? 0 : readList.indexOf(q.rulePage) + 1;
  const annexRead = read.filter((r) => r.annex).length;
  const production = k === TOP_K && downweight === 1;
  const rec = production ? q.recorded : null;

  const inPlay = stage === 3 ? { count: k, unit: "pages" } : IN_PLAY[stage];

  return {
    variant: name,
    question: q.question,
    short: q.short,
    stage,
    pagesRead: k,
    annexDownweight: downweight,
    rulePage: q.rulePage,
    vectorPages: q.vector,
    bm25Pages: q.bm25,
    rerankPages: distinct(q.reranked.map((r) => r[0]), 10),
    bestScore: q.reranked[0][1],
    read,
    readList,
    readKey: readList.join(","),
    ruleRank,
    ruleRead: ruleRank > 0,
    ruleInSearch: q.rulePage != null && (q.vector.includes(q.rulePage) || q.bm25.includes(q.rulePage)),
    annexRead,
    inPlayCount: inPlay.count,
    inPlayUnit: inPlay.unit,
    production,
    recorded: rec ? rec.outcome : "not recorded",
    refused: rec ? rec.refused : false,
    cites: rec ? rec.cites : [],
  };
}
