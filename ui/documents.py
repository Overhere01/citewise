"""Documents page: add PDFs to data/raw/, remove or restore them (via data/removed/),
and rebuild the search index."""

from datetime import datetime
from pathlib import Path

import streamlit as st

import jobs
import library
import settings
from common import background_notice, duration, indexed_documents, job_panel
from estimates import library_plan

st.title("Documents")
st.caption("The PDFs the assistant answers from. They stay on this Mac.")


safe_name = settings.library_name  # a plain file name for data/raw/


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

WHILE_INDEXING = "The Ask page is unavailable until it finishes, including while it's paused."


def plural(n: int, word: str = "document") -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def fresh_key(name: str) -> str:
    """A widget key that changes after each action, so a multiselect starts empty again."""
    return f"{name}-{st.session_state.get(f'{name}-round', 0)}"


def next_round(name: str) -> None:
    st.session_state[f"{name}-round"] = st.session_state.get(f"{name}-round", 0) + 1


# ---------- remove documents ----------
st.subheader("Remove documents")
gone = library.removed()
if pdfs:
    chosen = st.multiselect("Documents to remove", [p.name for p in pdfs], key=fresh_key("remove"),
                            disabled=busy is not None,
                            help="Moved to data/removed/, not deleted, so you can restore them below.")
    left = len(pdfs) - len(chosen)
    if chosen and left == 0:
        st.warning("Keep at least one document: with an empty library the Ask page has nothing to answer from.")
    elif chosen:
        st.caption(f"Moves {plural(len(chosen), 'PDF')} and {'its' if len(chosen) == 1 else 'their'} parsed "
                   f"copies to data/removed/, then rebuilds the index from the {plural(left)} left. "
                   "Answers stop citing removed documents once the rebuild finishes.")
        if library.SAMPLE in chosen:
            st.info(f"{library.SAMPLE} is the sample committed to the repo: until you restore it, "
                    "`git status` lists it as deleted.")
        if busy is None:
            background_notice(library_plan(drop=chosen)["total"], WHILE_INDEXING)
    if st.button(f"Remove {plural(len(chosen))} and rebuild the index" if chosen else "Remove and rebuild the index",
                 disabled=busy is not None or not chosen or left == 0):
        plan = library_plan(drop=chosen)  # before the move: pages are read from data/raw/
        library.remove(chosen)
        jobs.start("ingest", f"Removing {', '.join(chosen)} and rebuilding the index",
                   [jobs.python("src/ingest.py")], outputs={"plan": plan}, estimate=plan["total"])
        next_round("remove")
        st.rerun()
elif not gone:
    st.write("No documents to remove.")

if gone:
    with st.expander(f"Removed documents ({len(gone)}), kept in data/removed/"):
        st.caption("Restoring puts a document back in the library and rebuilds the index. To free the space "
                   "for good, delete the data/removed/ folder (or one of its dated folders) in Finder.")
        labels = {r.label(): r for r in gone}
        picked = [labels[k] for k in st.multiselect("Documents to restore", list(labels), key=fresh_key("restore"),
                                                    disabled=busy is not None)]
        clash = sorted({r.name for r in picked if (settings.RAW_DIR / r.name).exists()})
        names = [r.name for r in picked]
        repeats = sorted({n for n in names if names.count(n) > 1})
        ok = [r for r in picked if r.name not in clash and r.name not in repeats]
        if clash:
            st.warning(f"Already in the library, so it can't be restored: {', '.join(clash)}. "
                       "Remove the current version first.")
        if repeats:
            st.warning(f"Picked more than once (removed at different times): {', '.join(repeats)}. "
                       "Choose one version.")
        if ok and busy is None:
            background_notice(library_plan(restore=[r.pdf for r in ok])["total"], WHILE_INDEXING)
        if st.button(f"Restore {plural(len(ok))} and rebuild the index" if ok else "Restore and rebuild the index",
                     disabled=busy is not None or not ok):
            plan = library_plan(restore=[r.pdf for r in ok])
            library.restore(ok)
            jobs.start("ingest", f"Restoring {', '.join(r.name for r in ok)} and rebuilding the index",
                       [jobs.python("src/ingest.py")], outputs={"plan": plan}, estimate=plan["total"])
            next_round("restore")
            st.rerun()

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
