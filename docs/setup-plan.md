# Setup Plan: SOP Assistant on MacBook Pro

Nov 24, 2026

## Summary

Required cost is $0. Everything for this project is free, open-source software that runs locally on the M5 Pro, and a free GitHub account hosts the public repo. The only paid items are optional: Ollama Pro at $20/month for cloud models, or a paid API if you want a stronger judge model for evaluation.

- **What you end up with:** a local model server (Ollama), a Python project managed by uv, PDF parsing (Docling), a vector store (Chroma), a RAG framework (LlamaIndex), evaluation (RAGAS) and a Streamlit UI, all in one GitHub repo.
- **Setup time:** about 1–2 hours, most of it model downloads. This is my estimate, not a sourced figure.
- **Privacy:** after the models are downloaded, everything runs offline, so you can test with real documents without sending them anywhere.

## Tools and costs

Prices checked 2026-11-24. Licences are listed only where a source confirmed them.

| Tool or service | Purpose | Cost (USD) | Licence | Needed? |
| --- | --- | --- | --- | --- |
| Xcode Command Line Tools | Compilers and git, needed by Homebrew | $0 | Apple | Required |
| [Homebrew](https://brew.sh/) | macOS package manager | $0 | Open source | Required |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python versions, virtual env, dependencies | $0 | Open source | Required |
| [Ollama](https://ollama.com/pricing) | Runs the LLM and embedding models locally | $0 for local use | [MIT](https://en.wikipedia.org/wiki/Ollama) | Required |
| Open-weight LLM and embedding models (via Ollama) | Answer generation and embeddings | $0 | Varies by model; check each model's licence ([note](https://www.lilachbullock.com/is-ollama-free/)) | Required |
| [Docling](https://arxiv.org/html/2408.09869v1) | Converts SOP PDFs to Markdown/JSON with layout and tables | $0 | MIT | Required |
| [Chroma](https://www.trychroma.com/products/chromadb) | Local vector store | $0 self-hosted | Apache 2.0 | Required |
| LlamaIndex | RAG pipeline: chunking, retrieval, citations | $0 | Open source | Required |
| [RAGAS](https://security.snyk.io/package/pip/ragas) | Scores faithfulness, answer relevance, context precision | $0 (uses your local judge model) | Apache 2.0 | Required |
| Streamlit | Chat UI for the demo | $0 | Open source | Required |
| [GitHub Free](https://docs.github.com/en/get-started/learning-about-github/githubs-plans) | Public repo hosting | $0 | — | Required |
| VS Code or another editor | Editing | $0 | — | Required (any editor) |
| [Langflow](https://github.com/langflow-ai/langflow) | Visual, drag-and-drop builder for prototyping RAG flows before coding them | $0 self-hosted | MIT | Optional |
| [Flowise](https://github.com/FlowiseAI/Flowise) | Visual builder for RAG chatbots and agents (JS/TS), with an embeddable chat widget | $0 self-hosted | Apache 2.0 | Optional |
| [n8n](https://github.com/n8n-io/n8n) | Workflow automation around the assistant, e.g. re-indexing when a new SOP is uploaded | $0 self-hosted | [Sustainable Use License](https://docs.n8n.io/sustainable-use-license/) (limits commercial use) | Optional |
| [Ollama Pro](https://ollama.com/blog/transparent-pricing) | Larger cloud-hosted models, e.g. a stronger judge for evals | $20/month, includes $60 of monthly usage | — | Optional |
| Paid LLM API (OpenAI, Anthropic, etc.) | Alternative cloud judge model | Per-token; not priced here | — | Optional |

**Total required: $0.** Optional upgrades start at $20/month and can be cancelled anytime ([Ollama pricing](https://ollama.com/pricing)).

### AI coding tools you already have

You already pay for these, so they add $0 to this project.

| Tool | Use it for | Keep it away from |
| --- | --- | --- |
| Claude Code (terminal, in the repo) | Scaffolding `ingest.py`, `query.py`, `app.py` and `run_eval.py`; debugging install errors; drafting the README; a `CLAUDE.md` file recording repo conventions (uv, `.env` settings, no private documents) | Writing the eval questions and expected answers |
| GitHub Copilot (VS Code) | Inline completions while you edit, and commit and PR descriptions | Writing the eval questions and expected answers |

Write the 50 eval questions yourself. If an AI tool writes the test set, the scores partly measure the tool rather than your assistant. Add a short "How this was built" note to the README saying which AI tools you used. Make sure you can explain every file in an interview.

## Installation steps

Run these in Terminal, in order.

1. **Install Xcode Command Line Tools** (also gives you git):

   ```bash
   xcode-select --install
   ```
2. **Install Homebrew**, using the official command from [brew.sh](https://brew.sh/). The installer asks for your admin password; run `brew doctor` afterwards to check it.

   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
3. **Install uv and GitHub CLI**:

   ```bash
   brew install uv gh
   uv python install 3.12
   gh auth login
   ```
4. **Install Ollama.** Download the macOS app from [ollama.com](https://ollama.com), or run `brew install ollama`, then start it.
5. **Pull models.** You need one instruct model for answers and judging, and one embedding model. The tags below are examples; check [ollama.com/library](https://ollama.com/library) for current names and licences.

   ```bash
   ollama pull qwen3:8b          # answer + judge model (example)
   ollama pull nomic-embed-text  # embeddings
   ollama run qwen3:8b "Say hello"  # smoke test
   ```
6. **Create the project and install Python packages**:

   ```bash
   mkdir sop-assistant && cd sop-assistant
   git init
   uv init --python 3.12
   uv add llama-index llama-index-llms-ollama llama-index-embeddings-ollama \
          llama-index-vector-stores-chroma chromadb docling ragas \
          streamlit python-dotenv
   ```
7. **Pin and record the environment.** uv writes `pyproject.toml` and `uv.lock`; commit both so anyone can reproduce your setup with `uv sync`.
8. **Create the GitHub repo**:

   ```bash
   gh repo create sop-assistant --public --source=. --push
   ```

## Project setup

**Repo layout**

```
sop-assistant/
├── data/raw/          # source PDFs (public documents only)
├── data/processed/    # Docling Markdown output
├── src/ingest.py      # parse, chunk, embed, store in Chroma
├── src/query.py       # retrieve + answer with page citations
├── eval/questions.jsonl  # test set: question, expected answer, source page
├── eval/run_eval.py   # RAGAS scoring, writes eval/results.md
├── app.py             # Streamlit chat UI
├── .env.example       # model and endpoint settings
└── README.md
```

**Config (`.env`)** keeps the hardware choice out of the code, so the optional cloud path is a settings change:

```
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=qwen3:8b
EMBED_MODEL=nomic-embed-text
CHROMA_PATH=./chroma_db
```

**Test corpus:** use a public document you can publish alongside the repo. The [FDA Food Code](https://www.fda.gov/food/retail-food-protection/fda-food-code) is a long, structured, operations-style manual. Don't use work or customer documents in a public repo.

**Eval set:** write 50 questions by hand, each with the expected answer and source page. Include about 10 that the manual cannot answer, so you can measure whether the assistant correctly refuses.

**Add to `.gitignore`:** `.env`, `chroma_db/`, `.venv/`.

## Optional: computer vision environment

Added Dec 17, 2026. SOP Assistant doesn't need this. It's a shared Python environment for computer vision experiments, scripts and notebooks, kept outside any one project.

**How it's organised**

- **Shared venv at `~/.venvs/cv`** (Python 3.12) for experiments and one-off scripts. Python 3.12 because PyTorch, TensorFlow, ONNX Runtime and MLX had no builds for Homebrew's Python 3.15 when this was set up.
- **Per-project dependencies with `uv add`**, once a project actually imports a library. uv reuses packages it has already downloaded, so this is quick even for PyTorch.

**Set it up**

```bash
uv venv --python 3.12 ~/.venvs/cv
uv pip install --python ~/.venvs/cv/bin/python \
    opencv-python torch torchvision ultralytics scikit-image transformers \
    opencv-contrib-python timm kornia albumentations mediapipe easyocr \
    pytesseract rapidocr-onnxruntime python-doctr onnxruntime coremltools \
    mlx mlx-vlm open3d trimesh supervision rembg insightface deepface \
    paddleocr paddlepaddle tensorflow "pyvips[binary]" av moviepy docling
brew install libusb tesseract tesseract-lang
```

`libusb` is needed for open3d to import. `tesseract` is the OCR program that pytesseract calls, and `tesseract-lang` adds 160 or so languages on top of English (686 MB).

**Shortcut:** `~/.zshrc` has `alias cv-venv='source ~/.venvs/cv/bin/activate'`. Run `cv-venv` to switch to it and `deactivate` to leave it. In an editor or Jupyter, choose `~/.venvs/cv/bin/python` as the interpreter.

**What's in it**

| Area | Libraries |
| --- | --- |
| Image processing | OpenCV (with contrib modules), scikit-image, Pillow, pyvips |
| Deep learning | PyTorch and torchvision (GPU via Metal), TensorFlow, transformers, timm, kornia, ONNX Runtime |
| Apple-native | MLX, mlx-vlm, coremltools |
| Detection and segmentation | ultralytics (YOLO), supervision, rembg |
| OCR and documents | Tesseract via pytesseract, EasyOCR, RapidOCR, docTR, PaddleOCR, Docling |
| Faces and poses | MediaPipe, InsightFace, DeepFace |
| 3D | open3d, trimesh |
| Video | PyAV, moviepy, ffmpeg (Homebrew) |
| Augmentation | albumentations |

About 4.4 GB. Not included because they had no ready-made Apple Silicon builds: sam2, dlib, face-recognition and decord.

**OpenCV conflict:** different libraries ask for four different OpenCV packages, which all write to the same `cv2` folder. If `cv2` is missing functions after an install, reinstall the full build so its files win:

```bash
uv pip install --python ~/.venvs/cv/bin/python \
    --reinstall-package opencv-contrib-python opencv-contrib-python
```

**Check it works**

```bash
~/.venvs/cv/bin/python -c "import cv2, torch; print(cv2.__version__, torch.backends.mps.is_available())"
```

This should print the OpenCV version and `True` (PyTorch can use the GPU).

**Vision model: Gemma 4 31B in LM Studio**

`google/gemma-4-31b` in LM Studio reads images as well as text. The installed build is `lmstudio-community/gemma-4-31B-it-MLX-4bit`: 31B parameters, 18 GB on disk, running on Apple's MLX. LM Studio lists it with `"vision": true`, and a test on Dec 17, 2026 described a generated image correctly (shapes, colours, positions and the text in it) in about 14 seconds once loaded.

Start the server and load the model (about 17 GB of memory):

```bash
lms server start
lms load google/gemma-4-31b --yes
```

On this Mac the server runs on port **1235**, not LM Studio's default of 1234. Send an image through its OpenAI-compatible API as a base64 data URL:

```bash
IMG=$(base64 -i photo.png)
curl -s http://localhost:1235/v1/chat/completions -H "Content-Type: application/json" -d @- <<EOF
{"model": "google/gemma-4-31b", "messages": [{"role": "user", "content": [
  {"type": "text", "text": "Describe this image."},
  {"type": "image_url", "image_url": {"url": "data:image/png;base64,$IMG"}}]}]}
EOF
```

Free the memory when you're done:

```bash
lms unload google/gemma-4-31b
lms server stop
```

**Vision models in Ollama**

Six installed Ollama models read images; `ollama show <model>` lists `vision` under Capabilities for each. On Dec 17, 2026 each was sent the same generated image (a red circle on the left, a blue square on the right, and the text "CV TEST 42") and asked to describe it. Times include loading the model.

| Model | Size | Parameters | Result | Time |
| --- | --- | --- | --- | --- |
| `qwen4:latest` | 35 GB | 56.8B (mixture of experts) | Correct | 10 s |
| `gemma3:27b` | 17 GB | 27B | Shapes and text correct; added a black border that isn't there | 9 s |
| `judge-gemma3-27b:ctx16k` | 17 GB | 27B | Same as `gemma3:27b` | 8 s |
| `mistral-small3.2:latest` | 15 GB | 24B | Correct, including the text's position | 7 s |
| `mistral-small3.2:ctx16k` | 15 GB | 24B | Same as `mistral-small3.2:latest` | 5 s |
| `gemma4:e2b` | 7.5 GB | 5.2B | Text correct; called the circle a square | 3 s |

`judge-gemma3-27b:ctx16k` and `mistral-small3.2:ctx16k` are local variants of the models above them, with the same weights and the context window set to 16,384 tokens (`PARAMETER num_ctx 16384`). `judge-gemma3-27b:ctx16k` is the evaluation grader. For image questions, `mistral-small3.2` was the most accurate for its size; `gemma4:e2b` is fast but misses details.

Ask about an image from the command line by putting its path in the prompt:

```bash
ollama run mistral-small3.2 "Describe this image: ./photo.png"
```

Or through the API (port 11434), with the image as base64:

```bash
curl -s http://localhost:11434/api/chat -d "{\"model\": \"mistral-small3.2\", \"stream\": false,
  \"messages\": [{\"role\": \"user\", \"content\": \"Describe this image.\",
  \"images\": [\"$(base64 -i photo.png)\"]}]}"
```

## Verification checklist

- [ ] `brew doctor` reports no blocking errors
- [ ] `uv --version` and `uv run python --version` (3.12) both work
- [ ] `ollama list` shows the LLM and embedding model
- [ ] `curl http://localhost:11434/api/tags` returns JSON (local API is up)
- [ ] `uv run python -c "import docling, chromadb, llama_index, ragas, streamlit"` runs with no errors
- [ ] Docling converts one PDF from `data/raw/` to Markdown
- [ ] Ingest creates a populated `chroma_db/` folder
- [ ] One test question returns an answer with a page citation
- [ ] With Wi-Fi off, the test question still works (confirms fully local)
- [ ] `gh repo view` shows the public repo with `pyproject.toml` and `uv.lock` committed

## Sources

- [Homebrew](https://brew.sh/): install command and supported macOS versions
- [uv installation docs (Astral)](https://docs.astral.sh/uv/getting-started/installation/)
- [Ollama pricing](https://ollama.com/pricing) and [Ollama transparent pricing announcement, 2026-08-31](https://ollama.com/blog/transparent-pricing)
- [Ollama on Wikipedia](https://en.wikipedia.org/wiki/Ollama): MIT licence
- [Is Ollama free? (Lilach Bullock)](https://www.lilachbullock.com/is-ollama-free/): model licences differ from Ollama's
- [Docling Technical Report, IBM Research](https://arxiv.org/html/2408.09869v1): MIT licence, runs locally
- [Chroma product page](https://www.trychroma.com/products/chromadb): Apache 2.0
- [RAGAS on Snyk](https://security.snyk.io/package/pip/ragas): Apache 2.0
- [About GitHub's plans](https://docs.github.com/en/get-started/learning-about-github/githubs-plans): GitHub Free
- [FDA Food Code](https://www.fda.gov/food/retail-food-protection/fda-food-code): suggested test corpus

Licences for LlamaIndex, Streamlit and VS Code were not confirmed in this session; check each project's repository before publishing.
