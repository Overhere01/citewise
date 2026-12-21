import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { simModel, VARIANT_NAMES } from "./model.mjs";

// Pages Citewise's own PageExpander returned on 21 Dec 2026 for each question,
// page count and annex weighting (key: variant|pagesRead|annexDownweight).
// Recorded by running src/query.py's retrieval, independently of this model.
const REAL = {"poultry|3|1": [91, 98, 135], "poultry|3|0": [91, 692, 643], "poultry|5|1": [91, 98, 135, 692, 643], "poultry|5|0": [91, 692, 643, 457, 98], "poultry|8|1": [91, 98, 135, 692, 643, 457, 459, 43], "poultry|8|0": [91, 692, 643, 457, 98, 459, 135, 456], "poultry|12|1": [91, 98, 135, 692, 643, 457, 459, 43, 456, 305, 656, 473], "poultry|12|0": [91, 692, 643, 457, 98, 459, 135, 456, 43, 305, 656, 473], "chicken|3|1": [581, 337, 587], "chicken|3|0": [581, 337, 587], "chicken|5|1": [581, 337, 587, 711, 582], "chicken|5|0": [581, 337, 587, 711, 582], "chicken|8|1": [581, 337, 587, 711, 582, 588, 691, 692], "chicken|8|0": [581, 337, 587, 711, 582, 588, 691, 692], "chicken|12|1": [581, 337, 587, 711, 582, 588, 691, 692, 457, 643, 624, 459], "chicken|12|0": [581, 337, 587, 711, 582, 588, 691, 692, 457, 643, 624, 459], "wage|3|1": [673, 330, 661], "wage|3|0": [673, 330, 661], "wage|5|1": [673, 330, 661, 5, 371], "wage|5|0": [673, 330, 661, 371, 439], "wage|8|1": [673, 330, 661, 5, 371, 439, 581, 415], "wage|8|0": [673, 330, 661, 371, 439, 581, 415, 668], "wage|12|1": [673, 330, 661, 5, 371, 439, 581, 415, 668, 236, 358, 437], "wage|12|0": [673, 330, 661, 371, 439, 581, 415, 668, 5, 236, 358, 437]};

describe("Citewise retrieval replay", () => {
  it("reproduces the real pages read for every question and setting", () => {
    for (const [key, pages] of Object.entries(REAL)) {
      const [v, k, w] = key.split("|");
      const sim = simModel({ pagesRead: Number(k), annexDownweight: Number(w), stage: 3 }, v);
      assert.deepEqual(sim.readList, pages, key);
    }
  });

  it("finds p. 91 first for poultry at the shipped settings", () => {
    const s = simModel({ pagesRead: 8, annexDownweight: 1, stage: 4 }, "poultry");
    assert.equal(s.ruleRank, 1);
    assert.equal(s.recorded, "cites p. 91");
  });

  it("never reads p. 91 for the chicken wording at any setting", () => {
    for (const k of [3, 5, 8, 12]) for (const w of [0, 1]) {
      assert.equal(simModel({ pagesRead: k, annexDownweight: w }, "chicken").ruleRead, false);
    }
  });

  it("only reports a recorded outcome at the shipped settings", () => {
    assert.equal(simModel({ pagesRead: 8, annexDownweight: 1, stage: 4 }, "wage").recorded, "refused");
    assert.equal(simModel({ pagesRead: 5, annexDownweight: 1, stage: 4 }, "wage").recorded, "not recorded");
    assert.equal(simModel({ pagesRead: 8, annexDownweight: 0, stage: 4 }, "chicken").recorded, "not recorded");
  });

  it("challenge: only poultry at 3 pages with down-weighting reads no annex pages", () => {
    const pass = [];
    for (const v of VARIANT_NAMES) for (const k of [3, 5, 8, 12]) for (const w of [0, 1]) {
      if (simModel({ pagesRead: k, annexDownweight: w }, v).annexRead === 0) pass.push(`${v}|${k}|${w}`);
    }
    assert.deepEqual(pass, ["poultry|3|1"]);
  });

  it("is deterministic and safe on bad input", () => {
    assert.deepEqual(simModel({}, "poultry"), simModel({}, "poultry"));
    const bad = simModel({ pagesRead: NaN, annexDownweight: 7, stage: -3 }, "nope");
    assert.equal(bad.pagesRead, 8);
    assert.equal(bad.annexDownweight, 1);
    assert.equal(bad.stage, 0);
    for (const [k, v] of Object.entries(bad)) if (typeof v === "number") assert.ok(Number.isFinite(v), k);
  });
});
