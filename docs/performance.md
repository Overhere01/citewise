# Citewise performance by stage

As of November 26, 2026

## Summary

On this Mac, indexing the 732-page Food Code takes about 4 minutes. A question takes about 17 seconds with the recommended model. A full eval of one model takes 2–2.5 hours, almost all of it spent grading.

| Stage | Time on the Food Code | What drives it | Quality |
| --- | --- | --- | --- |
| Conversion and indexing | ~4 min to rebuild from cache; ~3.5 min if every page is converted again | Page count (load or convert), chunk count (embed) | 1,259 chunks; the expected page is retrieved for 35 of 40 test questions (87%) |
| Evals | 2 h 10 min – 2 h 40 min per model; ~7.2 h for all three | Grading: 160–232 s per answerable question with gemma3:27b | qwen3:8b meets 5 of 7 goals and is recommended |
| Queries | 16.9 s median with qwen3:8b (4.3 s with gemma4:e2b) | The answer model; retrieval adds under 0.5 s | 93% faithfulness, 100% citation validity (qwen3:8b) |

Times are wall-clock on an Apple M5 Pro with 64 GB of memory. They will differ on other machines and documents.

## Setup measured

All numbers come from one Mac, one document and the settings below. Everything runs locally through Ollama.

| Item | Value |
| --- | --- |
| Hardware | Apple M5 Pro, 64 GB memory |
| Document | FDA Food Code 2026: 732 PDF pages, 5 MB |
| Parser | Docling (output cached as JSON in data/processed/) |
| Chunks | 512 tokens with 64 overlap; 1,259 chunks (1.72 per page) |
| Embeddings | nomic-embed-text |
| Retrieval | Vector search + BM25, 20 candidates each, fused, then re-ranked by BAAI/bge-reranker-base to 8 pages |
| Answer models tested | qwen3:8b (thinking on), qwen2.5:32b, gemma4:e2b |
| Grader | gemma3:27b, 16k context |
| Test set | 50 questions: 40 the document answers, 10 it does not |

## Conversion and indexing

A full rebuild of the Food Code index takes about 4.5 minutes. Reading the cached Docling output is the largest step, at 0.28 s per page. Every rebuild re-reads and re-embeds every PDF in the library, so adding one small file still costs the full rebuild time.

| Step | Rate | Food Code (732 pages) |
| --- | --- | --- |
| Start-up (imports, models) | ~20 s once | 20 s |
| Convert a new PDF with Docling | 0.17 s per page, plus ~3 s to load Docling's models | ~2 min |
| Load cached Docling output | 0.28 s per page | ~3.4 min |
| Split into chunks | 1.72 chunks per page | seconds |
| Embed chunks (nomic-embed-text) | 0.031–0.042 s per chunk | 40–53 s for 1,259 chunks |
| **Rebuild, all cached** | | **~4.5 min** |
| **Rebuild, converting every page** | | **~3.5 min** |

- **Docling is faster than its own cache here.** Converting measured 0.17 s per page on a 40-page slice (pages 101–140, mostly text). That is quicker than loading the cached JSON, which probably spends its time rebuilding per-page text. Scanned pages, many tables or OCR will be slower.
- **The app's first estimate for a new PDF is too high.** Until ingest saves a timed conversion, the Documents page assumes 1.2 s per page, about seven times the measured rate. After the first upload, estimates use the measured rate saved in chroma_db/timings.json.
- **Questions can't be asked during a rebuild.** The index is deleted and rebuilt, so the Ask page waits until it finishes. Pausing is possible between documents and between batches of 100 chunks.

## Evals

One model's eval takes 2 h 10 min to 2 h 40 min, and most of that is the grader scoring answers. Testing all three models takes about 7.2 hours, plus 90 s for the PDF report.

![Grading takes most of each model's eval: qwen3:8b 2 h 23 min (90% grading), qwen2.5:32b 2 h 10 min (82%), gemma4:e2b 2 h 39 min (97%)](images/eval-time-split.png)

*Source: eval/runs/, final runs of 25–26 Nov 2026. Grading for qwen3:8b and gemma4:e2b = run time minus answer time; qwen2.5:32b from its timed run.*

- **Grading costs 160–232 s per answerable question.** gemma3:27b scores each of the 40 answerable answers on several measures. The 10 questions the document doesn't answer only need a refusal check.
- **Estimates learn from past runs.** The Evaluation page predicts each model's time from its last run with the same grader. The job runs in the background and can pause between questions.
- **Result:** qwen3:8b and qwen2.5:32b each meet 5 of 7 goals, and gemma4:e2b meets 4. qwen3:8b is recommended because it is the faster of the two leaders.

## Queries

A question takes a median of 16.9 s with qwen3:8b, and 97% of that is the answer model. Finding and re-ranking the right pages takes under half a second.

| Query step | Median time |
| --- | --- |
| First question after the app starts: load index, BM25 and re-ranker | 5.5 s, once |
| Embed the question + vector search | 0.02 s |
| BM25 keyword search + fusion | under 0.01 s |
| Re-rank 40 candidates to 8 pages (bge-reranker-base) | 0.38 s |
| Answer model writes the answer | the rest (below) |

Answer models compared on the same 50 questions:

| Model | Median answer | Slowest 10% over | First words appear | Faithfulness | Relevancy | Cites the expected page | Citation validity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3:8b (recommended) | 16.9 s | 22.4 s | 15.6 s | 93% | 91% | 65% | 100% |
| qwen2.5:32b | 26.6 s | 32.7 s | 23.0 s | 91% | 87% | 72% | 100% |
| gemma4:e2b | 4.3 s | 7.0 s | 3.8 s | 93% | 81% | 35% | 84% |

- **Retrieval is the ceiling on accuracy.** The expected page is among the 8 retrieved for 35 of 40 questions (87%), whichever model answers. Context precision is 83% for all three.
- **qwen3:8b's first words take 15.6 s because it thinks first.** Turning thinking off (LLM_THINKING in .env) should cut that, but hasn't been measured for quality.
- **gemma4:e2b is four times faster but cites the wrong or unread pages more often.** That is why it isn't recommended despite its speed.

## Speed-ups and open questions

The biggest wins are a faster grader for evals and adding new documents without rebuilding everything.

| Stage | Change | Expected effect | Cost |
| --- | --- | --- | --- |
| Evals | Grade with a smaller judge than gemma3:27b | Grading time could drop by more than half | Scores may not compare with earlier runs; grade a sample with both first |
| Evals | Run only the models you need | Each model left out saves 2–2.5 h | None |
| Indexing | Add new documents to the index instead of rebuilding it | A new 50-page PDF in ~30 s, not ~4.5 min | Code change in ingest.py; removed files still need a rebuild |
| Indexing | Find out why loading the cache is slower than converting | Could cut ~1.5 min from each rebuild | Investigation |
| Queries | Turn off thinking for qwen3:8b | First words sooner than 15.6 s | Quality unmeasured; rerun the eval |
| Queries | Use gemma4:e2b for quick lookups | ~4 s answers | Cites the expected page half as often |

Not measured yet:

- Docling on scanned PDFs, table-heavy pages or OCR. Today's rate comes from 40 mostly-text pages.
- A library with many documents. Retrieval quality and BM25 load time may change as the index grows.
- Answer time while an eval or rebuild is running. Both compete for the same GPU.
- Machines other than this M5 Pro.
