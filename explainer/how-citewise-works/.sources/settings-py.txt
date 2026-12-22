"""Shared settings for ingest and query, read from .env (see .env.example).

Import this module before any Hugging Face library: it switches Hugging Face
to offline mode, which those libraries read once when they are imported.
"""

import os
import re
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:8b")  # an Ollama model, or "lmstudio:<name>" for LM Studio
LMSTUDIO_BASE_URL = os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234")  # LM Studio's local server
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen3:8b")  # scores eval answers; keep fixed across runs
LLM_THINKING = os.getenv("LLM_THINKING", "true").lower() in ("1", "true", "yes")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base")


def _hf_cached(repo_id: str) -> bool:
    hub = Path(os.getenv("HF_HUB_CACHE") or Path(os.getenv("HF_HOME", Path.home() / ".cache/huggingface")) / "hub")
    return (hub / f"models--{repo_id.replace('/', '--')}" / "snapshots").is_dir()


# The re-ranker loads only from the local Hugging Face cache, never checking
# online, so answers work with Wi-Fi off. If RERANK_MODEL is changed to a
# model not downloaded yet, offline mode stays off so the first run can fetch it.
if _hf_cached(RERANK_MODEL):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

import chromadb  # noqa: E402
from llama_index.embeddings.ollama import OllamaEmbedding  # noqa: E402

CHROMA_PATH = PROJECT_ROOT / os.getenv("CHROMA_PATH", "./chroma_db")
COLLECTION = "sop_docs"
PAGES_FILE = CHROMA_PATH / "pages.json"  # full page text, written by ingest.py

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REMOVED_DIR = PROJECT_ROOT / "data" / "removed"  # documents removed in the app, kept so they can be restored


def library_name(name: str) -> str:
    """The file name a PDF gets in data/raw/ when uploaded in the app: no folders, and only letters,
    digits, spaces, dots, dashes and underscores (anything else, such as an em dash, becomes "_")."""
    stem = re.sub(r"[^A-Za-z0-9 ._-]", "_", Path(name).stem).strip(" .") or "document"
    return f"{stem}.pdf"


def embed_model() -> OllamaEmbedding:
    # nomic-embed-text is trained with these task prefixes; using them
    # noticeably improves retrieval over embedding raw text.
    return OllamaEmbedding(
        model_name=EMBED_MODEL,
        base_url=LLM_BASE_URL,
        text_instruction="search_document:",
        query_instruction="search_query:",
        embed_batch_size=64,
    )


def chroma_client() -> chromadb.ClientAPI:
    # Telemetry off so nothing leaves the machine.
    return chromadb.PersistentClient(
        path=str(CHROMA_PATH),
        settings=chromadb.Settings(anonymized_telemetry=False),
    )
