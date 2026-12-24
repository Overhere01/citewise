# Citewise

Ask questions about your own PDF documents (manuals, SOPs, policies,
regulations) and get answers that cite the page they came from. Everything
runs locally on a Mac with free, open-source software: no documents or
questions leave the machine, and it works offline once set up.

It also runs as an [MCP server](#mcp-server), so Claude Desktop, Claude Code or
any MCP client can ask the same documents and get the same cited answers.

The test corpus is the public [FDA Food Code 2026](https://www.fda.gov/food/retail-food-protection/fda-food-code)
(727 pages with text).

```
Q: What temperature does poultry need to be cooked to?
A: Poultry must be cooked to 74°C (165°F) or above for less than 1 second
   (instantaneous) [fda-food-code-2026.pdf, p. 91].
```

## Features

- **Page citations.** Every answer cites the file and PDF page it used, like
  `[fda-food-code-2026.pdf, p. 91]`, and the chat shows the excerpts behind
  each answer.
- **Refuses instead of guessing.** If the documents don't cover a question, it
  replies "The documents provided don't cover this."
- **Hybrid search.** Meaning-based vector search finds paraphrases; keyword
  (BM25) search finds exact terms such as "chlorine" or "poultry". The two
  rankings are fused.
- **Re-ranking.** A cross-encoder (`bge-reranker-base`) reads the question
  with each of the top 20 candidates and orders them by how well they answer
  it; the model gets the best 8 distinct pages. On the 40 answerable eval
  questions, this found the page holding the answer for 35, against 29 with
  the earlier setup (`ms-marco-MiniLM-L-6-v2`, best 5 chunks).
  `uv run python eval/retrieval_check.py` measures this in about a minute.
- **Whole pages to the model.** Search runs on small chunks, but the model
  reads each match's full page, so a rule split across two chunks still
  arrives intact.
- **Model picker.** Choose any chat model installed in Ollama, or downloaded
  in LM Studio, from the app's sidebar (or `--model` on the command line).
  "Thinking" is turned on only for models that support it, such as `qwen3`.
- **Desktop launcher.** Double-click `Citewise.command` to start Ollama,
  start the app and open it in your browser.
- **Manage documents in the app.** Upload, remove or restore PDFs on the
  Documents page; the index is rebuilt in the background.
- **Evaluation.** Score any models on a question set with RAGAS, from the app's
  Evaluation page or the command line, and get a PDF report that recommends one.
- **MCP server.** Ask your documents from Claude Desktop or another MCP client,
  with the same citations and refusals. See [MCP server](#mcp-server).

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
- Optional: [LM Studio](https://lmstudio.ai/), to answer with its models too
  (see [Answer models from LM Studio](#answer-models-from-lm-studio))

## Setup

```bash
git clone <this repo> sop-assistant
cd sop-assistant
uv sync
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama pull gemma3:27b        # only needed to run evaluations (the grader, 17 GB)
cp .env.example .env
uv run python src/ingest.py
```

Ingest takes about 4 minutes for the Food Code. It reuses the Docling output
committed in `data/processed/`, so only the embedding step runs. The first
question downloads the re-ranker (about 90 MB) from Hugging Face; after that,
Hugging Face models load from the local cache only.

If you change the Python code, `uv run ruff check` looks for likely bugs (rules in
`pyproject.toml`).

## Usage

**Desktop launcher:** double-click `Citewise.command`. A Terminal window
opens (keep it open; close it to stop the app) and the app opens at
http://localhost:8501. To put it on your Desktop:

```bash
ln -s "$PWD/Citewise.command" ~/Desktop/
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

The app has three pages, listed in the sidebar:

- **Ask:** the chat. Pick the answer model in the sidebar.
- **Documents:** see which PDFs are searchable, upload new ones (or a new
  version of an existing one), remove the ones you no longer want, and rebuild
  the index. Removed PDFs and their parsed copies move to `data/removed/`, not
  the Trash, so they can be restored from the same page; delete that folder in
  Finder to free the space for good. The Ask page is unavailable until
  rebuilding finishes.
- **Evaluation:** choose the built-in question set or upload your own, check
  it, pick the models to test, and start the run (about 3 hours per model for
  50 questions with the gemma3:27b grader). Download the PDF report when it
  finishes.

**Long jobs (indexing and evals) run in the background.** Before you start
one, the page shows how long it should take and when it should be done. While
it runs:

- the page shows its progress, time left and expected finish time, and the
  sidebar shows a short status on every page;
- it keeps going if you close the page or the browser;
- **Pause** stops it at the next safe point (after the current question,
  document or batch of chunks) so nothing is lost, and **Resume** continues
  from there. A PDF that Docling is converting can't pause partway through, so
  the pause waits until that document is finished. **Stop** ends the job, and
  its work so far isn't kept.

Estimates get better with use. Indexing times come from the last rebuild on
this Mac (`chroma_db/timings.json`, written by `ingest.py`). Eval times come
from earlier runs with the same grader. Time spent paused isn't counted. To
check a job from Terminal, run `uv run python src/jobs.py`.

Only one background job runs at a time. Uploaded documents and question sets
stay on your Mac: git ignores everything in `data/raw/` except the Food Code
sample, `data/removed/` and `eval/uploads/`.

**Adding documents from Terminal:** put PDFs in `data/raw/` and run
`uv run python src/ingest.py` again. Add `--reparse` if you replace a PDF with a
new version under the same name.

**Saving a web page as Markdown:** `src/crawl.py` loads a page with
[Crawl4AI](https://github.com/unclecode/crawl4ai) in a headless browser and
saves its main text, without menus, footers or cookie banners:

```bash
uv run python src/crawl.py https://example.com/some-article             # to data/raw/some-article.md
uv run python src/crawl.py https://example.com/some-article -o page.md  # to a file you name
uv run python src/crawl.py https://example.com/some-article --full      # the whole page, unfiltered
```

The file starts with the source URL, page title and crawl date. Web pages
aren't indexed yet: `ingest.py` reads only PDFs.

## Configuration

Settings live in `.env` (copy `.env.example`):

| Setting | Default | Purpose |
| --- | --- | --- |
| `LLM_MODEL` | `qwen3:8b` | Default answer model (the app's picker overrides it); `lmstudio:<name>` for an LM Studio model |
| `LLM_THINKING` | `true` | Use thinking for models that support it; slower, more careful |
| `EMBED_MODEL` | `nomic-embed-text` | Embedding model; changing it needs a re-ingest |
| `RERANK_MODEL` | `BAAI/bge-reranker-base` | Re-ranker |
| `JUDGE_MODEL` | `gemma3:27b` | Model that grades eval answers; keep it fixed across runs |
| `LLM_BASE_URL` | `http://localhost:11434` | Ollama address |
| `LMSTUDIO_BASE_URL` | `http://localhost:1234` | LM Studio's local server address |
| `CHROMA_PATH` | `./chroma_db` | Where the index is stored |

### Answer models from LM Studio

Models downloaded in LM Studio can answer questions as well, including MLX
models, which Ollama can't load. Turn on LM Studio's local server (the
Developer tab, or `lms server start`) and set `LMSTUDIO_BASE_URL` to the
address it reports. Its chat models then appear in the Ask and Evaluation
pickers as `lmstudio:<name>`, for example `lmstudio:google/gemma-4-31b`, after
the Ollama ones. The list refreshes within a minute.

- Citewise loads the model in LM Studio with a 16,384-token context, the same
  as for Ollama models, since LM Studio's own default is often too small for
  the eight pages each question sends. A model already loaded with a smaller
  context is reloaded.
- `LLM_THINKING` applies too. Off sends the lightest reasoning setting the
  model accepts; on keeps the model's default. Thinking can be slow: Gemma 4
  31B took about 2½–3½ minutes per answer with it on and 17 seconds with it off.
- Only answering uses LM Studio. Embeddings, the eval grader and the report
  summary stay on Ollama, so the index and grades don't depend on the answer
  model. An eval unloads the LM Studio model after answering, to free memory
  for the grader.

## Evaluation

Write questions in `eval/questions.jsonl`, one JSON object per line:

```json
{"question": "What temperature must hot-held food be kept at?", "expected_answer": "57°C (135°F) or above", "source_page": 100}
{"question": "What is the federal minimum wage?", "expected_answer": null, "source_page": null}
```

`source_page` can be a list when several pages state the answer. Set both
fields to `null` for questions the documents can't answer.

With several documents in the library, add `"document": "<file name>.pdf"`
so a page only counts when it comes from that document. Without it, page 2
of any document matches `"source_page": 2`. A cited page counts when it is an
expected page that was retrieved from that document.

```bash
uv run python eval/run_eval.py                       # default model
uv run python eval/run_eval.py --model qwen2.5:32b   # compare another model
uv run python eval/run_eval.py --limit 5             # quick check
uv run python eval/run_eval.py --mode excerpts       # the MCP server's excerpts-only mode
```

`--mode excerpts` tests the MCP server's excerpts-only mode: the server picks
the pages, and `--model` stands in for the MCP client answering from them.

Each run is saved in `eval/runs/`, and `eval/results.md` compares all runs:
RAGAS faithfulness, answer relevancy, context precision and answer correctness
(the share of the expected answer's facts the answer states); retrieval hit
rate and Recall@K; citation hit rate and citation validity (every cited page
was actually retrieved); hallucination rate; refusal accuracy; and median,
90th-percentile and first-token answer times. A 50-question run takes about
3 hours per model with the gemma3:27b grader, mostly grading. Add `--runs-dir <folder>` to keep trial
runs out of `eval/runs/`.

**The grader.** A separate model (`JUDGE_MODEL`, default `gemma3:27b`) grades
faithfulness, relevancy, context precision and correctness for every model, so scores are
comparable. It shouldn't be one of the models being compared, since a model
tends to favour answers like its own. The grader reads eight full pages per
question, more than Ollama's default 4,096-token context, so the eval runs it
as a local copy with a 16,384-token context (`judge-<model>:ctx16k`, created
automatically; it shares the original's files).

**Re-grading without re-answering:** to grade saved runs with another judge,

```bash
uv run python eval/rejudge.py --judge gemma3:27b     # latest run of each model
```

The answers, timings and page results are kept; only the three graded
measures are scored again, into a new run file next to the original.

**PDF report:** turn the saved runs into `eval/eval_report.pdf`:

```bash
uv run python eval/report.py                  # latest run of each model
uv run python eval/report.py --llm-summary    # plus a short AI-written summary
```

The report compares the latest run of each model on the same question set,
all graded by the same judge (the most recently used one, or `--judge`). If the
same answers were also graded by another judge, a "grading check" section
compares the two.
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
| Citation validity (every cited page was retrieved) | ≥ 95% |
| Correct refusals | ≥ 90% |

Targets are set in `TARGETS` at the top of `eval/report.py`. The report also
shows answer correctness, Recall@K, hallucination rate,
90th-percentile latency and time to first token, without goals (`EXTRA` in the
same file); they don't affect the recommendation until given a target there.
Citation validity is a goal because a reference to a page the assistant never
read is invented: staff who check it won't find the answer. Without it, the
Food Code eval recommended gemma4:e2b for its speed, even though 16% of its
answers with page references cited pages it never read.

**Checking the grading against people:** [llm-jury](https://github.com/Overhere01/llm-jury)
grades citewise's `qwen3:8b` answers to these 50 questions with a panel of
three local models from different families instead of one judge. Their
disagreements go to a person to review, and it measures how closely the panel
agrees with hand labels.

## MCP server

`mcp_server/server.py` serves citewise to MCP clients over stdio. Setup,
tools and limits are in [mcp_server/README.md](mcp_server/README.md).

- **`ask_documents(question)`** answers with file-and-page citations, or
  returns `not_covered`. Each citation links to the cited page as an MCP
  resource, so the client can check it.
- **`list_documents()`** lists the indexed PDFs; **`add_document(path)`** adds a
  PDF from one allowed folder (`MCP_ADD_FOLDER`) and rebuilds the index.
- **Two answer modes** (`MCP_ANSWER_MODE`): `local` (default), where your local
  model writes the answer, or `excerpts`, where the client's model answers from
  the best-matching pages and no local language model runs.

The documents and the index stay on your Mac, but what a tool returns goes to
the client's model, which may be a cloud model such as Claude: the answer and
short excerpts in local mode, or about two full pages a question in excerpts
mode.

On a 32-question set of four SOPs, with qwen3:8b and thinking off, local mode
cited the expected page for 96% of answerable questions and excerpts mode for
100%. Both refused all 7 questions the documents don't cover and no answerable
one. The median answer took 4.0 s in local mode and 2.0 s in excerpts mode.

## Project layout

```
├── Citewise.command        # double-click launcher
├── app.py                  # Streamlit app: page navigation
├── ui/
│   ├── chat.py             # Ask page
│   ├── documents.py        # Documents page: upload, remove, restore PDFs; rebuild the index
│   ├── library.py          # move documents to and from data/removed/
│   ├── evaluation.py       # Evaluation page: question sets, runs, reports
│   ├── estimates.py        # time estimates and progress for background jobs
│   └── common.py           # shared helpers (model list, job status panel)
├── src/
│   ├── settings.py         # .env settings, shared by everything
│   ├── ingest.py           # parse, chunk, embed, store
│   ├── query.py            # hybrid search, re-rank, answer with citations
│   ├── lmstudio.py         # answer models served by LM Studio
│   ├── crawl.py            # save a web page as Markdown (Crawl4AI)
│   └── jobs.py             # background jobs: start, pause, resume, stop
├── mcp_server/             # MCP server (see mcp_server/README.md)
├── eval/run_eval.py        # RAGAS scoring and run comparison
├── eval/rejudge.py         # re-grade saved runs with another judge
├── eval/retrieval_check.py # retrieval hit rate per pipeline stage, no LLM
├── eval/report.py          # PDF report with charts and conclusions
├── data/raw/               # source PDFs (public documents only)
├── data/processed/         # Docling output (JSON + Markdown)
├── data/removed/           # documents removed in the app (not committed)
└── docs/setup-plan.md      # original setup plan and tool costs
```

## Limitations

- Citations are PDF page positions (1 = first page of the file), not the page
  numbers printed in the manual. The model is told to cite these positions,
  never printed page labels such as "Page 22 of 24".
- Answers sometimes cite explanatory pages (such as the Food Code's Annex)
  alongside, or instead of, the page with the rule itself.
- PDF only. Image-only pages may come through empty.

## How this was built

Built with [Claude Code](https://claude.com/claude-code), which helped with
environment setup, the ingest, query, app and eval scripts, retrieval tuning
and this README. The 50 eval questions in `eval/questions.jsonl` were drafted by
Claude Code from the Food Code text, with every expected answer and page
checked against the page itself, then reviewed and approved by the project's
author ([eval/questions-review.md](eval/questions-review.md)). Because an AI
drafted them, the scores partly reflect how that AI chose to test the
assistant. Eight questions are close to ones used to tune retrieval and are
marked in the review file.

## License

MIT, see [LICENSE](LICENSE). The FDA Food Code in `data/` is a US government
work and is in the public domain.
