"""Streamlit chat UI for the SOP Assistant.

Usage:
    uv run streamlit run app.py

Each question is answered on its own from the ingested documents; earlier
messages in the chat are not used as context.
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import settings  # noqa: E402  (first: puts Hugging Face in offline mode)

import ollama  # noqa: E402
from query import IndexMissingError, ask, uses_thinking  # noqa: E402


@st.cache_data(ttl=60)
def installed_chat_models() -> list[str]:
    """Ollama models that can answer questions (embedding-only models left out)."""
    client = ollama.Client(host=settings.LLM_BASE_URL)
    try:
        names = [m.model for m in client.list().models]
    except Exception:  # Ollama not running: fall back to the configured model
        names = []
    chat = []
    for name in names:
        try:  # one model Ollama can't describe must not hide the others
            if "completion" in (client.show(name).capabilities or []):
                chat.append(name)
        except Exception:
            pass
    return sorted(set(chat) | {settings.LLM_MODEL})


st.set_page_config(page_title="SOP Assistant", page_icon="📘")
st.title("SOP Assistant")
st.caption("Answers come only from your documents, with page citations. Everything runs locally.")

with st.sidebar:
    st.subheader("Documents")
    pdfs = sorted(p.name for p in settings.RAW_DIR.glob("*.pdf"))
    if pdfs:
        for name in pdfs:
            st.write(f"- {name}")
    else:
        st.write("No PDFs in data/raw/.")
    st.subheader("Models")
    choices = installed_chat_models()
    model = st.selectbox(
        "Answer model",
        choices,
        index=choices.index(settings.LLM_MODEL) if settings.LLM_MODEL in choices else 0,
        help="Any chat model installed in Ollama. The first question after a switch loads the model.",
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

if question := st.chat_input("Ask a question about your SOPs"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Searching the documents..."):
                result = ask(question, model=model)
        except IndexMissingError as e:
            st.error(str(e))
            st.stop()
        except Exception as e:  # most often Ollama not running
            st.error(f"Couldn't get an answer: {e}\n\nIs Ollama running at {settings.LLM_BASE_URL}?")
            st.stop()

        sources = [vars(s) for s in result.sources]
        st.markdown(result.text)
        st.caption(f"Answered by {model}")
        show_sources(sources)

    st.session_state.messages.append({"role": "assistant", "content": result.text, "sources": sources, "model": model})
