"""Helpers shared by the app's pages."""

import re
import time

import ollama
import streamlit as st

import jobs
import lmstudio
import query
import settings

NOISE = re.compile(r"W11\d\d|Redirects|Could not reach the Hub|warnings\.warn|Deprecat|^\s*$|it/s\]|s/it\]")


@st.cache_data(ttl=60)
def installed_chat_models() -> list[str]:
    """Models that can answer questions: Ollama's (embedding-only models and judge copies left out),
    then LM Studio's, prefixed "lmstudio:", when its server is running."""
    client = ollama.Client(host=settings.LLM_BASE_URL)
    try:
        names = [m.model for m in client.list().models]
    except Exception:  # Ollama not running: fall back to the configured model
        names = []
    chat = []
    for name in names:
        if name.startswith("judge-"):  # 16k-context copies made for the eval judge
            continue
        try:  # one model Ollama can't describe must not hide the others
            if "completion" in (client.show(name).capabilities or []):
                chat.append(name)
        except Exception:
            pass
    studio = lmstudio.chat_models()
    # The configured model stays selectable even while Ollama or LM Studio is off.
    (studio if lmstudio.is_lmstudio(settings.LLM_MODEL) else chat).append(settings.LLM_MODEL)
    return sorted(set(chat)) + sorted(set(studio))


@st.cache_resource
def _index_state() -> dict:
    return {"mtime": None}


def refresh_index_if_changed() -> None:
    """Drop the cached search index when ingest has rebuilt it (from the app or the command line)."""
    try:
        mtime = settings.PAGES_FILE.stat().st_mtime
    except FileNotFoundError:
        mtime = None
    state = _index_state()
    if state["mtime"] is not None and mtime != state["mtime"]:
        query._retrieval.cache_clear()
        query._query_engine.cache_clear()
    state["mtime"] = mtime


def indexed_documents() -> dict[str, int]:
    """Document name -> pages with text, from the current index."""
    import json

    try:
        keys = json.loads(settings.PAGES_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    counts: dict[str, int] = {}
    for key in keys:
        name = key.rsplit("#p", 1)[0]
        counts[name] = counts.get(name, 0) + 1
    return counts


def duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return f"{int(seconds)} s"
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d} min"


def clock(seconds_from_now: float) -> str:
    """Wall-clock time that far ahead, e.g. "14:35" or "Thu 06:10"."""
    from datetime import datetime, timedelta

    at = datetime.now() + timedelta(seconds=seconds_from_now)
    return at.strftime("%H:%M" if at.date() == datetime.now().date() else "%a %H:%M")


def background_notice(estimate: float, while_running: str) -> None:
    """Shown before a long job starts: how long it should take, and that it runs in the background."""
    st.info(f"**Estimated time: about {duration(estimate)}** (done around {clock(estimate)} if started now).\n\n"
            "It runs in the background: you can leave this page or close the browser and it keeps going. "
            "Check on it here or in the sidebar, and pause, resume or stop it at any time. "
            f"{while_running}")


def time_left(job: jobs.Job, fraction: float | None) -> float | None:
    """Seconds of work left: the up-front estimate at first, then more and more the observed pace."""
    done = job.elapsed()
    planned = max(job.estimate - done, 0.0) if job.estimate else None
    if fraction is None or fraction <= 0.01 or done < 30:
        return planned
    observed = done / fraction - done
    if planned is None:
        return observed
    w = min(1.0, fraction * 2)  # trust the observed pace fully from halfway
    return (1 - w) * max(planned, job.estimate * (1 - fraction)) + w * observed


def clean_log(text: str, lines: int = 12) -> str:
    """The last few meaningful log lines (progress bars and library warnings dropped)."""
    from datetime import datetime

    keep = []
    for line in text.replace("\r", "\n").splitlines():
        if NOISE.search(line) or line.startswith(jobs.EXIT_MARK):
            continue
        for mark, word in ((jobs.PAUSED_MARK, "Paused"), (jobs.RESUMED_MARK, "Resumed")):
            if line.startswith(mark):
                line = f"-- {word} at {datetime.fromtimestamp(float(line.split()[1])):%H:%M:%S} --"
        keep.append(line)
    return "\n".join(keep[-lines:])


def _status(job: jobs.Job) -> tuple[str, float | None, str | None, float | None]:
    """(state, progress fraction, progress caption, seconds left) for a job that hasn't finished."""
    from estimates import PROGRESS

    p = PROGRESS[job.kind](job) if job.kind in PROGRESS else None
    fraction = min(max(p[0], 0.0), 1.0) if p else None
    return job.state(), fraction, p[1] if p else None, time_left(job, fraction)


def _set(action, job: jobs.Job) -> None:
    action(job)
    time.sleep(0.3)


def job_panel(kind: str) -> None:
    """Live status of the newest job of this kind, with pause, resume and stop; refreshes itself while
    the job runs."""
    from datetime import datetime

    from estimates import PAUSE_POINT

    job = jobs.current(kind)
    if job is None:
        return

    was_running = job.running()

    def panel():
        live = jobs.current(kind)
        if live is None or live.id != job.id or (was_running and not live.running()):
            st.rerun()  # whole page: new job, or finished (stop refreshing, show results)
        text = live.log_text()
        if live.running():
            state, fraction, caption, left = _status(live)
            started = datetime.fromtimestamp(live.started).strftime("%H:%M")
            work = f"Started {started}, {duration(live.elapsed())} of work so far"
            ahead = None if left is None else "under a minute left" if left < 60 else f"about {duration(left)} left"
            if state == "paused":
                since = live.pauses()[1] or time.time()
                st.warning(f"**{live.label}** — paused for {duration(time.time() - since)}. Nothing is being "
                           f"processed until you resume{f' ({ahead} after that)' if ahead else ''}. {work}.")
            elif state == "pausing":
                st.warning(f"**{live.label}** — pausing once {PAUSE_POINT.get(kind, 'the current step')} "
                           "is done…")
            else:
                when = f", done around {clock(left)}" if left is not None else ""
                st.info(f"**{live.label}** — {'resuming' if state == 'resuming' else 'running'} in the "
                        f"background. {work}{f'; {ahead}{when}' if ahead else ''}. You can close this page; "
                        "it keeps going.")
            if fraction is not None:
                st.progress(fraction, text=f"{fraction:.0%} · {caption}")
            c1, c2, _ = st.columns([1, 1, 4])
            if state in ("running", "resuming"):
                c1.button("Pause", key=f"pause-{live.id}", on_click=_set, args=(jobs.pause, live),
                          help=f"Pauses once {PAUSE_POINT.get(kind, 'the current step')} is done, so nothing "
                               "is lost. Resume picks up from there.")
            else:
                c1.button("Resume", key=f"resume-{live.id}", type="primary", on_click=_set,
                          args=(jobs.resume, live))
            c2.button("Stop", key=f"stop-{live.id}", on_click=_set, args=(jobs.stop, live),
                      help="Ends the job. Work done so far isn't kept; starting again begins from scratch."
                           + (" The search index stays incomplete until it's rebuilt." if kind == "ingest" else ""))
        else:
            code = live.exit_code()
            took = f" in {duration(live.elapsed())}" + (
                f" (estimated {duration(live.estimate)})" if live.estimate else "")
            if code == 0:
                st.success(f"**{live.label}** — finished{took}.")
            elif code is None:
                st.warning(f"**{live.label}** — stopped before it finished.")
            else:
                st.error(f"**{live.label}** — failed (exit code {code}). The log below shows why.")
        with st.expander("Log", expanded=live.running() or (live.exit_code() not in (0, None))):
            st.code(clean_log(text, 25) or "(nothing yet)", language=None)

    st.fragment(panel, run_every=3 if was_running else None)()


def sidebar_status(pages: dict) -> None:
    """A small status box in the sidebar, on every page, while a background job runs.

    `pages` maps a job kind to the app page that controls it.
    """
    job = jobs.running()
    if job is None:
        return

    def box():
        live = jobs.running()
        if live is None or live.id != job.id:
            st.rerun()  # finished or replaced: redraw the whole page (and drop this box)
        state, fraction, caption, left = _status(live)
        label = {"running": "Running", "pausing": "Pausing…", "paused": "Paused",
                 "resuming": "Resuming…"}.get(state, "Running")
        st.caption("BACKGROUND JOB")
        st.markdown(f"**{live.label}**")
        bits = [label] + ([f"{fraction:.0%}"] if fraction is not None else [])
        if left is not None and state != "paused":
            bits.append("<1 min left" if left < 60 else f"~{duration(left)} left")
        st.progress(fraction or 0.0, text=" · ".join(bits))
        if caption and state != "paused":
            st.caption(caption)
        if live.kind in pages:
            st.page_link(pages[live.kind], label="Details, pause or stop", icon="⏯️")

    with st.sidebar:
        st.fragment(box, run_every=5)()
