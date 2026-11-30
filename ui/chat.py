"""Ask page: chat with the documents. Each question is answered on its own;
earlier messages in the chat are not used as context."""

import itertools

import streamlit as st

import jobs
import lmstudio
import settings
from common import installed_chat_models, refresh_index_if_changed
from query import IndexMissingError, stream, uses_thinking

st.title("Citewise")
st.caption("Answers come only from your documents, with page citations. Everything runs locally.")

refresh_index_if_changed()
job = jobs.running()
reindexing = job is not None and job.kind == "ingest"
if reindexing:
    st.warning("The documents are being re-indexed. Questions can be asked again when it finishes "
               "(see the Documents page).")

with st.sidebar:
    st.subheader("Documents")
    pdfs = sorted(p.name for p in settings.RAW_DIR.glob("*.pdf"))
    if pdfs:
        for name in pdfs:
            st.write(f"- {name}")
    else:
        st.write("No PDFs yet. Add them on the Documents page.")
    st.subheader("Models")
    choices = installed_chat_models()
    model = st.selectbox(
        "Answer model",
        choices,
        index=choices.index(settings.LLM_MODEL) if settings.LLM_MODEL in choices else 0,
        help="Chat models in Ollama, then LM Studio's (lmstudio:…, listed while LM Studio's server is on). "
             "The first question after a switch loads the model.",
    )
    st.caption("Thinking: on" if uses_thinking(model) else "Thinking: off (not supported or disabled)")
    st.write(f"Embeddings: `{settings.EMBED_MODEL}`")
    st.caption("Page numbers are positions in the PDF file, not printed page labels.")
    if st.button("Clear chat"):
        st.session_state.messages = []


def show_sources(sources: list[dict]) -> None:
    with st.expander(f"Sources ({len(sources)} excerpts)"):
        for s in sources:
            st.markdown(f"**{s['source']} — p. {s['page']}** · similarity {s['score']:.2f}")
            st.text(" ".join(s["text"].split())[:500])


if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("model"):
            st.caption(f"Answered by {msg['model']}")
        if msg.get("sources"):
            show_sources(msg["sources"])

if question := st.chat_input("Ask a question about your SOPs", disabled=reindexing):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Searching the documents..."):
                result = stream(question, model=model)
            with st.spinner("Writing the answer..."):  # covers a thinking model's pause before the first words
                first = next(result.tokens, "")
        except IndexMissingError as e:
            st.error(f"{e}\n\nAdd documents and build the index on the Documents page.")
            st.stop()
        except Exception as e:  # most often Ollama not running
            server = (f"LM Studio's server running at {settings.LMSTUDIO_BASE_URL}" if lmstudio.is_lmstudio(model)
                      else f"Ollama running at {settings.LLM_BASE_URL}")
            st.error(f"Couldn't get an answer: {e}\n\nIs {server}?")
            st.stop()

        sources = [vars(s) for s in result.sources]
        text = st.write_stream(itertools.chain([first], result.tokens)).strip()
        st.caption(f"Answered by {model}")
        show_sources(sources)

    st.session_state.messages.append({"role": "assistant", "content": text, "sources": sources, "model": model})
