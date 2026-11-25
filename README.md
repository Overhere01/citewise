# SOP Assistant

Ask questions about standard operating procedure (SOP) manuals and get answers
that cite the page they came from. Everything runs locally on a Mac with free,
open-source software: no documents or questions leave the machine, and it
works offline once set up.

The test corpus is the public [FDA Food Code 2026](https://www.fda.gov/food/retail-food-protection/fda-food-code)
(727 pages with text).

```
Q: What temperature does poultry need to be cooked to?
A: Poultry must be cooked to 74°C (165°F) or above for less than 1 second
   (instantaneous) [p. 91].
```

## Features

- **Page citations.** Every answer cites the PDF pages it used, like `[p. 91]`,
  and the chat shows the excerpts behind each answer.
- **Refuses instead of guessing.** If the documents don't cover a question, it
  replies "The documents provided don't cover this."
- **Hybrid search.** Meaning-based vector search finds paraphrases; keyword
  (BM25) search finds exact terms such as "chlorine" or "poultry". The two
  rankings are fused.
- **Re-ranking.** A small cross-encoder (`ms-marco-MiniLM-L-6-v2`) reads the
  question with each of the top 20 candidates and keeps the best 5. On a
  10-question check, this raised how often the page holding the governing
  rule was retrieved from 8 to 10 out of 10.
- **Whole pages to the model.** Search runs on small chunks, but the model
  reads each match's full page, so a rule split across two chunks still
  arrives intact.
- **Model picker.** Choose any chat model installed in Ollama from the app's
  sidebar (or `--model` on the command line). "Thinking" is turned on only for
  models that support it, such as `qwen3`.
- **Desktop launcher.** Double-click `SOP Assistant.command` to start Ollama,
  start the app and open it in your browser.
- **Evaluation.** `eval/run_eval.py` scores any model on a hand-written question
  set with RAGAS and compares runs side by side.

## How it works

**Ingest** (`src/ingest.py`, run when documents change):

1. Docling converts each PDF in `data/raw/` and caches the result as JSON in
   `data/processed/`.
2. Each page is split into chunks of about 512 tokens, tagged with file and page.
3. `nomic-embed-text` (through Ollama) embeds the chunks into a local Chroma
   index in `chroma_db/`, alongside the full text of each page.

**Query** (`src/query.py`, run for each question):

1. Hybrid search proposes 20 candidate chunks.
2. The re-ranker keeps the best 5.
3. Each chunk is swapped for its whole page.
4. The answer model (default `qwen3:8b`) answers from those pages only, with
   citations, or refuses.

## Requirements

- A Mac with Apple Silicon (built on an M5 Pro with 64 GB of memory; the
  default models need far less)
- [Homebrew](https://brew.sh/), with `uv` installed through it (`brew install uv`)
- [Ollama](https://ollama.com/)

## Setup

```bash
git clone <this repo> sop-assistant
cd sop-assistant
uv sync
ollama pull qwen3:8b
ollama pull nomic-embed-text
cp .env.example .env
uv run python src/ingest.py
```

Ingest takes about 4 minutes for the Food Code. It reuses the Docling output
committed in `data/processed/`, so only the embedding step runs. The first
question downloads the re-ranker (about 90 MB) from Hugging Face; after that,
Hugging Face models load from the local cache only.

## Usage

**Desktop launcher:** double-click `SOP Assistant.command`. A Terminal window
opens (keep it open; close it to stop the app) and the app opens at
http://localhost:8501. To put it on your Desktop:

```bash
ln -s "$PWD/SOP Assistant.command" ~/Desktop/
```

**From Terminal:**

```bash
uv run streamlit run app.py
```

**Command line, one question:**

```bash
uv run python src/query.py "How long can ready-to-eat food be held after opening?"
uv run python src/query.py --model qwen2.5:32b "What temperature must leftovers be reheated to?"
```

Answers take about 15–50 seconds with `qwen3:8b` and thinking on. Each question
is answered on its own: follow-up questions don't remember earlier ones.

**Adding documents:** put PDFs in `data/raw/` and run `uv run python src/ingest.py`
again. Add `--reparse` if you replace a PDF with a new version under the same name.

## Configuration

Settings live in `.env` (copy `.env.example`):

| Setting | Default | Purpose |
| --- | --- | --- |
| `LLM_MODEL` | `qwen3:8b` | Default answer model (the app's picker overrides it) |
| `LLM_THINKING` | `true` | Use thinking for models that support it; slower, more careful |
| `EMBED_MODEL` | `nomic-embed-text` | Embedding model; changing it needs a re-ingest |
| `RERANK_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Re-ranker |
| `JUDGE_MODEL` | `qwen3:8b` | Model that scores eval answers; keep it fixed across runs |
| `LLM_BASE_URL` | `http://localhost:11434` | Ollama address |
| `CHROMA_PATH` | `./chroma_db` | Where the index is stored |

## Evaluation

Write questions in `eval/questions.jsonl`, one JSON object per line:

```json
{"question": "What temperature must hot-held food be kept at?", "expected_answer": "57°C (135°F) or above", "source_page": 100}
{"question": "What is the federal minimum wage?", "expected_answer": null, "source_page": null}
```

`source_page` can be a list when several pages state the answer. Set both
fields to `null` for questions the documents can't answer.

```bash
uv run python eval/run_eval.py                       # default model
uv run python eval/run_eval.py --model qwen2.5:32b   # compare another model
uv run python eval/run_eval.py --limit 5             # quick check
```

Each run is saved in `eval/runs/`, and `eval/results.md` compares all runs:
RAGAS faithfulness, answer relevancy and context precision, retrieval and
citation hit rates, refusal accuracy and answer time. A 50-question run takes
about 35–45 minutes with `qwen3:8b`. Add `--runs-dir <folder>` to keep trial
runs out of `eval/runs/`.

**PDF report:** turn the saved runs into `eval/eval_report.pdf`:

```bash
uv run python eval/report.py                  # latest run of each model
uv run python eval/report.py --llm-summary    # plus a short AI-written summary
```

The report compares the latest run of each model on the same question set.
It opens with a plain-language executive summary (the recommended model, why,
what still needs work and how far to trust the result) and a non-technical
explanation of how the evaluation works, with a definition of each measure.
Detailed results follow for technical readers: each measure against its goal
with 95% uncertainty ranges, charts of scores and of quality against speed,
and the questions each model got wrong. All conclusions come from fixed rules
over the numbers; the optional summary is written by the judge model and
labelled as such.

| Measure | Target |
| --- | --- |
| Faithfulness | ≥ 0.85 |
| Answer relevancy | ≥ 0.80 |
| Context precision | ≥ 0.70 |
| Retrieval hit rate | ≥ 90% |
| Citation hit rate | ≥ 90% |
| Correct refusals | ≥ 90% |

Targets are set in `TARGETS` at the top of `eval/report.py`.

## Project layout

```
├── SOP Assistant.command   # double-click launcher
├── app.py                  # Streamlit chat UI
├── src/
│   ├── settings.py         # .env settings, shared by everything
│   ├── ingest.py           # parse, chunk, embed, store
│   └── query.py            # hybrid search, re-rank, answer with citations
├── eval/run_eval.py        # RAGAS scoring and run comparison
├── eval/report.py          # PDF report with charts and conclusions
├── data/raw/               # source PDFs (public documents only)
├── data/processed/         # Docling output (JSON + Markdown)
└── docs/setup-plan.md      # original setup plan and tool costs
```

## Limitations

- Citations are PDF page positions (1 = first page of the file), not the page
  numbers printed in the manual.
- Answers sometimes cite explanatory pages (such as the Food Code's Annex)
  alongside, or instead of, the page with the rule itself.
- PDF only. Image-only pages may come through empty.

## How this was built

Built with [Claude Code](https://claude.com/claude-code), which helped with
environment setup, the ingest, query, app and eval scripts, retrieval tuning
and this README. The eval questions are written by hand, so the scores measure
the assistant rather than the AI tool that helped build it.
