"""Answer a question from the ingested SOPs, citing the pages used.

Usage:
    uv run python src/query.py "How long can cut leafy greens be held at 41°F?"

Run src/ingest.py first. Other code (app.py, eval/run_eval.py) can import
`ask()` to get the answer and its source chunks.
"""

import argparse
import functools
import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass

import settings  # first: puts Hugging Face in offline mode before anything imports it

import lmstudio
import ollama
from llama_index.core import PromptTemplate, QueryBundle, VectorStoreIndex
from llama_index.core.llms import MockLLM
from llama_index.core.postprocessor import SentenceTransformerRerank
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.schema import NodeWithScore, TextNode
from llama_index.core.vector_stores.utils import metadata_dict_to_node
from llama_index.llms.ollama import Ollama
from llama_index.llms.openai_like import OpenAILike
from llama_index.retrievers.bm25 import BM25Retriever
from llama_index.vector_stores.chroma import ChromaVectorStore

CONTEXT = 16384  # tokens; fits TOP_K full pages plus thinking
TOP_K = 8  # distinct pages the LLM reads (8 found the answer page for 35/40 eval questions, 5 for 27-29)
CANDIDATES = 20  # excerpts each retriever proposes before fusion
NO_ANSWER = "The documents provided don't cover this."
# Pages from a document's first "Annex", "Appendix" or "Index" heading on are supplementary: they
# restate or comment on the rules. The re-ranker often prefers them (the FDA Food Code repeats most
# rules in its annexes), so the model cited commentary instead of the rule. Ranking them as if they
# scored SUPPLEMENT_WEIGHT x as well put the rule page first for 24 of 40 Food Code questions instead
# of 12, and in the top 8 for 38 instead of 36. An annex page still wins when it scores 5x better.
SUPPLEMENT_HEADING = re.compile(r"(?im)^#+\s*(?:annex|appendix|appendices|index)\b")
SUPPLEMENT_WEIGHT = 0.2

QA_PROMPT = PromptTemplate(
    "You answer questions about standard operating procedures using only the "
    "excerpts below. Each excerpt begins with its source file and page number.\n"
    "---------------------\n"
    "{context_str}\n"
    "---------------------\n"
    "Rules:\n"
    f'- If the excerpts do not contain the answer, reply exactly: "{NO_ANSWER}"\n'
    "- Use only facts stated in the excerpts. Do not add outside knowledge.\n"
    "- After each sentence that uses an excerpt, copy that excerpt's cite_as label exactly, "
    "like [Manual.pdf, p. 42]. If several excerpts state the same fact, combine their labels "
    "like [Manual.pdf, p. 42; Guide.pdf, p. 3].\n"
    "- Never cite page numbers printed in the excerpt text (such as \"Page 22 of 24\"): "
    "only the cite_as labels.\n"
    "- Prefer excerpts that state the requirement itself over ones that explain "
    "its history or rationale.\n"
    "- Be concise.\n\n"
    "Question: {query_str}\n"
    "Answer: "
)


@dataclass
class Source:
    source: str
    page: int
    score: float
    text: str


@dataclass
class Answer:
    text: str
    sources: list[Source]


@dataclass
class StreamingAnswer:
    tokens: Iterator[str]  # the answer text, piece by piece as the model writes it
    sources: list[Source]


class IndexMissingError(RuntimeError):
    pass


class PageExpander(BaseNodePostprocessor):
    """Replace each retrieved chunk with the full text of its page.

    Search works best on small chunks, but a rule can be split across two
    chunks (e.g. the lead-in in one, the poultry temperature in the next).
    Giving the LLM the whole page keeps such rules intact. Pages appearing
    more than once are kept only at their best rank, and the first `top_k`
    distinct pages are kept (so several chunks of one page don't crowd out
    other pages). Supplementary pages (annexes, appendices, index) are ranked
    below rule pages that score nearly as well; see SUPPLEMENT_WEIGHT.
    """

    pages: dict[str, str]
    top_k: int = TOP_K
    supplement_from: dict[str, int] = {}  # document -> first supplementary page; see supplement_starts()

    def _postprocess_nodes(self, nodes, query_bundle=None):
        def weight(n) -> float:
            start = self.supplement_from.get(n.node.metadata["source"])
            return SUPPLEMENT_WEIGHT if start and int(n.node.metadata["page"]) >= start else 1.0

        # Reorder only: each page keeps the re-ranker's own score, which excerpts mode compares to a cutoff.
        nodes = sorted(nodes, key=lambda n: (n.score or 0.0) * weight(n), reverse=True)
        seen, out = set(), []
        for n in nodes:
            key = f"{n.node.metadata['source']}#p{n.node.metadata['page']}"
            if key in seen:
                continue
            seen.add(key)
            source, page_no = n.node.metadata["source"], n.node.metadata["page"]
            page = TextNode(
                text=self.pages.get(key, n.node.get_content()),
                id_=key,
                # cite_as is a ready-made citation for the LLM to copy: copying it is more reliable
                # than working out the page, which a page printing "Page 22 of 24" can mislead.
                metadata={**n.node.metadata, "cite_as": f"[{source}, p. {page_no}]"},
                excluded_embed_metadata_keys=n.node.excluded_embed_metadata_keys,
            )
            out.append(NodeWithScore(node=page, score=n.score))
            if len(out) == self.top_k:
                break
        return out


@functools.cache
def supports_thinking(model: str) -> bool:
    """Whether Ollama reports a thinking capability for this model (qwen3 and
    deepseek-r1 do; qwen2.5 does not, and rejects a thinking request), or LM
    Studio reports a reasoning setting for it."""
    if lmstudio.is_lmstudio(model):
        return lmstudio.supports_thinking(model)
    return "thinking" in (ollama.Client(host=settings.LLM_BASE_URL).show(model).capabilities or [])


def uses_thinking(model: str) -> bool:
    return settings.LLM_THINKING and supports_thinking(model)


def _llm(model: str) -> Ollama | OpenAILike:
    if lmstudio.is_lmstudio(model):
        # LM Studio sets the context when loading the model, not per request: see _ready().
        effort = lmstudio.reasoning_effort(model, uses_thinking(model))
        return OpenAILike(
            model=lmstudio.key(model),
            api_base=lmstudio.api_base(),
            api_key="lm-studio",  # LM Studio ignores it, but the client requires one
            is_chat_model=True,
            temperature=0.1,
            context_window=CONTEXT,
            timeout=600,
            max_retries=0,  # a retry would answer the whole question again
            additional_kwargs={"reasoning_effort": effort} if effort else {},
        )
    return Ollama(
        model=model,
        base_url=settings.LLM_BASE_URL,
        temperature=0.1,
        context_window=CONTEXT,  # sent to Ollama as num_ctx
        request_timeout=600,
        # Thinking makes qwen3 read conditional rule lists carefully (e.g. which
        # temperature applies to poultry vs. other meats) at the cost of speed.
        thinking=uses_thinking(model),
    )


def supplement_starts(pages: dict[str, str]) -> dict[str, int]:
    """For each document with an annex, appendix or index, the page where it starts."""
    starts: dict[str, int] = {}
    for key, text in pages.items():
        if SUPPLEMENT_HEADING.search(text):
            doc, page = key.rsplit("#p", 1)
            starts[doc] = min(starts.get(doc, int(page)), int(page))
    return starts


@functools.cache  # built once per process and shared by every model
def _retrieval():
    client = settings.chroma_client()
    if settings.COLLECTION not in [c.name for c in client.list_collections()]:
        raise IndexMissingError("No index found. Run `uv run python src/ingest.py` first.")
    if not settings.PAGES_FILE.exists():
        raise IndexMissingError("Page text missing. Re-run `uv run python src/ingest.py`.")
    collection = client.get_collection(settings.COLLECTION)
    store = ChromaVectorStore(chroma_collection=collection)
    index = VectorStoreIndex.from_vector_store(store, embed_model=settings.embed_model())

    # Hybrid retrieval: meaning-based (vector) search finds paraphrases, keyword
    # (BM25) search finds exact terms such as "chlorine" or "poultry". Each
    # proposes CANDIDATES chunks and reciprocal-rank fusion merges the lists.
    vector = index.as_retriever(similarity_top_k=CANDIDATES)
    bm25 = BM25Retriever.from_defaults(nodes=_stored_nodes(collection), similarity_top_k=CANDIDATES)
    retriever = QueryFusionRetriever(
        [vector, bm25],
        llm=MockLLM(),  # required by the class, never called with num_queries=1
        mode="reciprocal_rerank",
        num_queries=1,  # no LLM query rewriting; just fuse the two rankings
        similarity_top_k=CANDIDATES,
        use_async=False,
    )
    # A cross-encoder reads the question together with each candidate and
    # orders them by how well they answer it. This is what lifts the rule
    # text above background discussion of the same topic. All candidates are
    # kept in that order; PageExpander then takes the best TOP_K distinct pages.
    rerank = SentenceTransformerRerank(model=settings.RERANK_MODEL, top_n=CANDIDATES)
    pages = json.loads(settings.PAGES_FILE.read_text())
    expand = PageExpander(pages=pages, supplement_from=supplement_starts(pages))
    return retriever, [rerank, expand]


@functools.cache  # one engine per model; the Streamlit app reuses it across questions
def _query_engine(model: str, streaming: bool = False):
    retriever, postprocessors = _retrieval()
    return RetrieverQueryEngine.from_args(
        retriever, llm=_llm(model), text_qa_template=QA_PROMPT, node_postprocessors=postprocessors,
        streaming=streaming,
    )


def _stored_nodes(collection) -> list[TextNode]:
    """Rebuild the chunk nodes from Chroma so BM25 indexes exactly what was ingested."""
    data = collection.get(include=["metadatas", "documents"])
    nodes = []
    for meta, text in zip(data["metadatas"], data["documents"], strict=True):
        node = metadata_dict_to_node(meta)
        node.set_content(text)
        nodes.append(node)
    return nodes


def retrieve_nodes(question: str):
    """The excerpts the LLM would see for this question (after re-ranking)."""
    return _query_engine(settings.LLM_MODEL).retrieve(QueryBundle(question))


def _sources(nodes) -> list[Source]:
    return [
        Source(
            source=n.node.metadata.get("source", "?"),
            page=int(n.node.metadata.get("page", 0)),
            score=n.score or 0.0,
            text=n.node.get_content(),
        )
        for n in nodes
    ]


def search(question: str) -> list[Source]:
    """The pages the LLM would read for this question, best first, without running a model.
    Each score is the re-ranker's (0-1) for the page's best-matching excerpt."""
    retriever, postprocessors = _retrieval()
    bundle = QueryBundle(question)
    nodes = retriever.retrieve(bundle)
    for p in postprocessors:
        nodes = p.postprocess_nodes(nodes, query_bundle=bundle)
    return _sources(nodes)


def _ready(model: str) -> None:
    """An LM Studio model unloaded since the last question (in LM Studio, or by its idle timer) would
    come back with LM Studio's default context, so load it again with ours first."""
    if lmstudio.is_lmstudio(model):
        lmstudio.ensure_loaded(model, CONTEXT)


def ask(question: str, model: str | None = None) -> Answer:
    """Answer a question. `model` overrides LLM_MODEL from .env (an Ollama model, or
    "lmstudio:<name>" for one in LM Studio)."""
    model = model or settings.LLM_MODEL
    _ready(model)
    response = _query_engine(model).query(question)
    return Answer(text=str(response).strip(), sources=_sources(response.source_nodes))


def stream(question: str, model: str | None = None) -> StreamingAnswer:
    """Like ask(), but the answer arrives piece by piece. The search runs before this returns, so
    `sources` is ready at once; a thinking model's reasoning happens before the first piece."""
    model = model or settings.LLM_MODEL
    _ready(model)
    response = _query_engine(model, streaming=True).query(question)
    tokens = (t for t in response.response_gen if t)
    return StreamingAnswer(tokens=tokens, sources=_sources(response.source_nodes))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="+", help="the question to ask")
    parser.add_argument("--model", help=f"model to answer with, Ollama or lmstudio:<name> (default: {settings.LLM_MODEL})")
    args = parser.parse_args()

    try:
        result = ask(" ".join(args.question), model=args.model)
    except IndexMissingError as e:
        raise SystemExit(str(e)) from None
    print(result.text)
    print("\nRetrieved excerpts:")
    for s in result.sources:
        snippet = " ".join(s.text.split())[:100]
        print(f"  {s.source} p. {s.page}  (score {s.score:.2f})  {snippet}...")


if __name__ == "__main__":
    sys.exit(main())
