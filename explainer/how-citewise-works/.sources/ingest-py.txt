"""Parse SOP PDFs with Docling, split them into page-tagged chunks, embed them
with Ollama and store them in Chroma.

Usage:
    uv run python src/ingest.py            # ingest every PDF in data/raw/
    uv run python src/ingest.py --reparse  # ignore cached Docling output

Each run rebuilds the Chroma collection from scratch, so re-running never
creates duplicate chunks. It saves how long each step took per page and per
chunk (chroma_db/timings.json), which the app uses to estimate the next run.
"""

import argparse
import json
import time
from collections.abc import Iterator
from pathlib import Path

from docling_core.types.doc import DoclingDocument
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore

import jobs
import settings
from jobs import checkpoint

CHUNK_SIZE = 512  # tokens
CHUNK_OVERLAP = 64
EMBED_BATCH = 100  # chunks embedded between pause points
TIMINGS_FILE = settings.CHROMA_PATH / "timings.json"


def load_or_convert(pdf: Path, reparse: bool) -> DoclingDocument:
    """Return the Docling document for a PDF, converting it only when needed.

    Conversion is slow (minutes for a long manual), so the result is cached
    as JSON in data/processed/. A Markdown copy is written next to it for
    reading by eye.
    """
    cache = settings.PROCESSED_DIR / f"{pdf.stem}.json"
    if cache.exists() and not reparse:
        print(f"  using cached {cache.relative_to(settings.PROJECT_ROOT)}")
        return DoclingDocument.load_from_json(cache)

    from docling.document_converter import DocumentConverter  # slow import

    print("  converting with Docling (this can take a few minutes)...")
    doc = DocumentConverter().convert(pdf).document
    settings.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    doc.save_as_json(cache)
    (settings.PROCESSED_DIR / f"{pdf.stem}.md").write_text(doc.export_to_markdown())
    return doc


def page_documents(doc: DoclingDocument, source: str) -> Iterator[Document]:
    """Yield one LlamaIndex Document per PDF page, tagged with its page number.

    Splitting by page first means every chunk maps to exactly one page, which
    is what makes page citations possible. Page numbers are PDF page indexes
    (1 = first page of the file), not the printed page labels.
    """
    for page_no in sorted(doc.pages):
        text = doc.export_to_markdown(page_no=page_no).strip()
        if not text:
            continue
        yield Document(
            text=text,
            id_=f"{source}#p{page_no}",
            metadata={"source": source, "page": page_no},
            # The LLM sees "source" and "page" so it can cite them; they are
            # left out of the embedding so they don't skew similarity.
            excluded_embed_metadata_keys=["source", "page"],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reparse", action="store_true", help="re-run Docling even if cached output exists")
    args = parser.parse_args()

    pdfs = sorted(settings.RAW_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found in {settings.RAW_DIR}")

    def work_time() -> float:  # wall time minus pauses
        return time.time() - jobs.paused_seconds

    timings = {"convert": [0.0, 0], "load": [0.0, 0], "embed": [0.0, 0]}  # step -> [seconds, pages or chunks]
    documents: list[Document] = []
    for i, pdf in enumerate(pdfs, start=1):
        checkpoint()  # app jobs can pause here, between PDFs
        print(f"[{i}/{len(pdfs)}] {pdf.name}")
        step = "load" if (settings.PROCESSED_DIR / f"{pdf.stem}.json").exists() and not args.reparse else "convert"
        t = work_time()
        doc = load_or_convert(pdf, args.reparse)
        pages = list(page_documents(doc, pdf.name))
        timings[step][0] += work_time() - t
        timings[step][1] += len(doc.pages)
        print(f"  {len(pages)} pages with text")
        documents.extend(pages)

    splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    nodes = splitter.get_nodes_from_documents(documents, show_progress=True)
    print(f"{len(nodes)} chunks")

    client = settings.chroma_client()
    if settings.COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(settings.COLLECTION)
    collection = client.create_collection(
        settings.COLLECTION, configuration={"hnsw": {"space": "cosine"}}
    )
    storage = StorageContext.from_defaults(vector_store=ChromaVectorStore(chroma_collection=collection))

    # Full page text, keyed like the Document ids. query.py swaps each
    # retrieved chunk for its whole page so rules split across chunks reach
    # the LLM intact.
    settings.PAGES_FILE.write_text(json.dumps({d.id_: d.text for d in documents}))

    print(f"Embedding with {settings.EMBED_MODEL}...")
    index = VectorStoreIndex([], storage_context=storage, embed_model=settings.embed_model())
    t = work_time()
    for k in range(0, len(nodes), EMBED_BATCH):
        checkpoint()  # and between embedding batches
        index.insert_nodes(nodes[k:k + EMBED_BATCH])
        print(f"  embedded {min(k + EMBED_BATCH, len(nodes))}/{len(nodes)} chunks")
    timings["embed"] = [work_time() - t, len(nodes)]
    where = settings.CHROMA_PATH
    if where.is_relative_to(settings.PROJECT_ROOT):
        where = where.relative_to(settings.PROJECT_ROOT)
    print(f"Stored {collection.count()} chunks in {where}/")

    # Seconds per page (convert, load) and per chunk (embed), plus chunks per page, for the app's estimates.
    try:
        saved = json.loads(TIMINGS_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        saved = {}
    for name, (secs, count) in timings.items():
        if count:
            saved[f"{name}_seconds"] = round(secs / count, 4)
    saved["chunks_per_page"] = round(len(nodes) / max(1, sum(timings[s][1] for s in ("convert", "load"))), 3)
    TIMINGS_FILE.write_text(json.dumps(saved, indent=2))


if __name__ == "__main__":
    main()
