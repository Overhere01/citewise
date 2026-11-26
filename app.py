"""Streamlit app for the SOP Assistant.

Usage:
    uv run streamlit run app.py

Pages (in ui/):
    Ask         chat with the documents, with page citations
    Documents   add PDFs and rebuild the search index
    Evaluation  upload a question set, run the eval on chosen models, download the PDF report
"""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "eval"), str(ROOT / "ui")]

import settings  # noqa: E402,F401  (first: puts Hugging Face in offline mode)

from common import sidebar_status  # noqa: E402

st.set_page_config(page_title="SOP Assistant", page_icon="📘")
documents = st.Page(ROOT / "ui" / "documents.py", title="Documents", icon="📄")
evaluation = st.Page(ROOT / "ui" / "evaluation.py", title="Evaluation", icon="📊")
page = st.navigation([st.Page(ROOT / "ui" / "chat.py", title="Ask", icon="💬", default=True), documents, evaluation])
sidebar_status({"ingest": documents, "eval": evaluation})  # progress of a background job, on every page
page.run()
