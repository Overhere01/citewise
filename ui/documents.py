"""Documents page: add PDFs to data/raw/ and rebuild the search index."""

import re
from datetime import datetime
from pathlib import Path

import streamlit as st

import jobs
import settings
from common import background_notice, duration, indexed_documents, job_panel
from estimates import library_plan

st.title("Documents")
st.caption("The PDFs the assistant answers from. They stay on this Mac.")


def safe_name(name: str) -> str:
    """A plain file name for data/raw/: no folders, only letters, digits, spaces, dots, dashes, underscores."""
    stem = re.sub(r"[^A-Za-z0-9 ._-]", "_", Path(name).stem).strip(" .") or "document"
    return f"{stem}.pdf"


busy = jobs.running()
indexed = indexed_documents()
pdfs = sorted(settings.RAW_DIR.glob("*.pdf"))

# ---------- current documents ----------
st.subheader("In the library")
if pdfs:
    rows = []
    for p in pdfs:
        rows.append({
            "Document": p.name,
            "Size": f"{p.stat().st_size / 1e6:.1f} MB",
            "Added": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d"),
            "Searchable": f"yes, {indexed[p.name]} pages" if p.name in indexed else "not yet: rebuild the index",
        })
    st.dataframe(rows, hide_index=True, width="stretch")
else:
    st.write("No documents yet.")
stale = [name for name in indexed if not (settings.RAW_DIR / name).exists()]
if stale:
    st.caption(f"Still in the index but no longer in data/raw/: {', '.join(stale)}. Rebuild the index to drop them.")
st.caption("To remove a document, delete it from the data/raw/ folder, then rebuild the index.")

# ---------- add documents ----------
st.subheader("Add documents")
files = st.file_uploader("PDF files", type=["pdf"], accept_multiple_files=True, disabled=busy is not None,
                         help="Text PDFs work best. Pages that are only scanned images may come through empty.")
problems, new, replacing = [], [], []
for f in files or []:
    data = f.getvalue()
    if not data.startswith(b"%PDF"):
        problems.append(f"{f.name}: not a PDF file.")
        continue
    name = safe_name(f.name)
    (replacing if (settings.RAW_DIR / name).exists() else new).append((name, data))
for msg in problems:
    st.error(msg)
replace_ok = True
if replacing:
    replace_ok = st.checkbox(
        f"Replace the existing {', '.join(n for n, _ in replacing)} with the uploaded version",
        help="The old file is overwritten and the new one is read again from scratch.")

WHILE_INDEXING = "The Ask page is unavailable until it finishes, including while it's paused."

if files and (new or replacing):
    count = len(new) + (len(replacing) if replace_ok else 0)
    plan = library_plan(dict(new + (replacing if replace_ok else [])))
    converting = [p for p in plan["pdfs"] if p["step"] == "convert"]
    if converting and busy is None:
        st.caption(f"{sum(p['pages'] for p in converting)} new pages to read with Docling (the slow step), then "
                   f"the whole index of {sum(p['pages'] for p in plan['pdfs'])} pages is rebuilt.")
    if busy is None and count:
        background_notice(plan["total"], WHILE_INDEXING)
    if st.button(f"Add {count} document{'s' if count != 1 else ''} and rebuild the index", type="primary",
                 disabled=busy is not None or count == 0):
        settings.RAW_DIR.mkdir(parents=True, exist_ok=True)
        for name, data in new + (replacing if replace_ok else []):
            (settings.RAW_DIR / name).write_bytes(data)
            if (name, data) in replacing:  # cached Docling output belongs to the old version
                for ext in (".json", ".md"):
                    (settings.PROCESSED_DIR / f"{Path(name).stem}{ext}").unlink(missing_ok=True)
        jobs.start("ingest", f"Adding {count} document{'s' if count != 1 else ''} and rebuilding the index",
                   [jobs.python("src/ingest.py")], outputs={"plan": plan}, estimate=plan["total"])
        st.rerun()

# ---------- rebuild ----------
st.subheader("Search index")
st.write("Rebuild after adding or deleting files in data/raw/ yourself, or after changing the embedding model.")
if pdfs and busy is None and not files:
    rebuild = library_plan()
    with st.expander(f"Time to rebuild: about {duration(rebuild['total'])}"):
        background_notice(rebuild["total"], WHILE_INDEXING)
if st.button("Rebuild the index", disabled=busy is not None or not pdfs):
    rebuild = library_plan()
    jobs.start("ingest", "Rebuilding the index", [jobs.python("src/ingest.py")], outputs={"plan": rebuild},
               estimate=rebuild["total"])
    st.rerun()
if busy is not None and busy.kind != "ingest":
    st.caption(f"Unavailable while another job runs: {busy.label}.")

job_panel("ingest")
