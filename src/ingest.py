"""Parse SOP PDFs with Docling, split them into page-tagged chunks, embed them
with Ollama and store them in Chroma.

Usage:
    uv run python src/ingest.py            # ingest every PDF in data/raw/
    uv run python src/ingest.py --reparse  # ignore cached Docling output

Each run rebuilds the Chroma collection from scratch, so re-running never
creates duplicate chunks.
"""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path

from docling_core.types.doc import DoclingDocument
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore

import settings

CHUNK_SIZE = 512  # tokens
CHUNK_OVERLAP = 64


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

    documents: list[Document] = []
    for pdf in pdfs:
        print(f"{pdf.name}")
        doc = load_or_convert(pdf, args.reparse)
        pages = list(page_documents(doc, pdf.name))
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
    VectorStoreIndex(nodes, storage_context=storage, embed_model=settings.embed_model(), show_progress=True)
    print(f"Stored {collection.count()} chunks in {settings.CHROMA_PATH.relative_to(settings.PROJECT_ROOT)}/")


if __name__ == "__main__":
    main()
