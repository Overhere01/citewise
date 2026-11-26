"""Background jobs for the app: re-indexing documents and eval runs.

Each job is a shell pipeline started as its own process group, logging to
.jobs/<id>.log, so it keeps running if the browser tab is closed or the page
reloads. Only one job runs at a time, because re-indexing replaces the index
that an eval run reads from.

Pausing is cooperative: pause() leaves a flag file, and the job's scripts call
checkpoint() at safe points (between questions, PDFs and embedding batches),
where they wait until resume() removes it. Stopping the process mid-request
instead would make in-flight model calls time out when it continued.

Usage (status from the command line):
    uv run python src/jobs.py
"""

import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import settings

JOBS_DIR = settings.PROJECT_ROOT / ".jobs"
EXIT_MARK = "__JOB_EXIT__"
PAUSED_MARK = "__JOB_PAUSED__"
RESUMED_MARK = "__JOB_RESUMED__"
PAUSE_ENV = "SOP_JOB_PAUSE_FILE"  # set for jobs started by start(); unset when scripts run by hand


paused_seconds = 0.0  # time this process has spent waiting in checkpoint(), for timing its own work


def checkpoint() -> None:
    """A safe place to pause: if the user asked for a pause, wait here until they resume."""
    global paused_seconds
    flag = os.environ.get(PAUSE_ENV)
    if not flag or not os.path.exists(flag):
        return
    since = time.time()
    print(f"{PAUSED_MARK} {since:.0f}", flush=True)
    while os.path.exists(flag):
        time.sleep(1)
    print(f"{RESUMED_MARK} {time.time():.0f}", flush=True)
    paused_seconds += time.time() - since


@dataclass
class Job:
    id: str
    kind: str  # "ingest" or "eval"
    label: str
    pid: int
    log: str
    started: float
    outputs: dict = field(default_factory=dict)  # e.g. {"report": "eval/eval_report.pdf"}
    estimate: float | None = None  # expected seconds of work, worked out before it started

    @property
    def pause_file(self) -> Path:
        return JOBS_DIR / f"{self.id}.pause"

    @property
    def log_path(self) -> Path:
        return Path(self.log)

    def log_text(self) -> str:
        try:
            return self.log_path.read_text(errors="replace")
        except FileNotFoundError:
            return ""

    def running(self) -> bool:
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        # A finished child that nobody waited for lingers as a zombie: reap it.
        try:
            done, _ = os.waitpid(self.pid, os.WNOHANG)
            return done == 0
        except ChildProcessError:  # not our child (started by an earlier app process)
            return EXIT_MARK not in self.log_text()

    def exit_code(self) -> int | None:
        """The pipeline's exit code once it has finished; None while running or if it was stopped."""
        for line in reversed(self.log_text().splitlines()):
            if line.startswith(EXIT_MARK):
                return int(line.split()[1])
        return None

    def pauses(self) -> tuple[float, float | None]:
        """Seconds spent paused so far, and when the current pause began (None if not paused)."""
        total, since = 0.0, None
        for line in self.log_text().splitlines():
            if line.startswith(PAUSED_MARK):
                since = float(line.split()[1])
            elif line.startswith(RESUMED_MARK) and since is not None:
                total, since = total + float(line.split()[1]) - since, None
        return total, since

    def state(self) -> str:
        """running, pausing (asked, waiting for a safe point), paused, resuming, or done."""
        if not self.running():
            return "done"
        paused = self.pauses()[1] is not None
        if self.pause_file.exists():
            return "paused" if paused else "pausing"
        return "resuming" if paused else "running"

    def elapsed(self) -> float:
        """Working time so far, not counting time spent paused."""
        if self.running():
            end = time.time()
        else:
            try:
                end = self.log_path.stat().st_mtime
            except FileNotFoundError:
                end = time.time()
        total, since = self.pauses()
        return max(0.0, end - self.started - total - (end - since if since is not None else 0.0))


def python(*args: str) -> list[str]:
    """A command that runs a project script with the app's own Python (the uv environment)."""
    return [sys.executable, *args]


def start(kind: str, label: str, commands: list[list[str]], outputs: dict | None = None,
          estimate: float | None = None) -> Job:
    """Run commands one after another (stopping at the first failure) in the background."""
    if (job := current()) and job.running():
        raise RuntimeError(f"Another job is still running: {job.label}")
    JOBS_DIR.mkdir(exist_ok=True)
    job_id = time.strftime("%Y%m%d-%H%M%S") + f"_{kind}"
    log = JOBS_DIR / f"{job_id}.log"
    script = " && ".join(shlex.join(c) for c in commands)
    script = f"( {script} ); echo \"{EXIT_MARK} $?\""
    cmd = ["/bin/zsh", "-c", script]
    if shutil.which("caffeinate"):  # keep the Mac awake for long runs (macOS)
        cmd = ["caffeinate", "-i", *cmd]
    # The app loaded .env into its environment when it started. Drop those values so the job reads
    # the current .env itself (e.g. a JUDGE_MODEL changed since the app started).
    from dotenv import dotenv_values

    stale = dotenv_values(settings.PROJECT_ROOT / ".env").keys()
    env = {k: v for k, v in os.environ.items() if k not in stale and k != "HF_HUB_OFFLINE"}
    env["PYTHONUNBUFFERED"] = "1"  # progress lines reach the log as they happen
    env[PAUSE_ENV] = str(JOBS_DIR / f"{job_id}.pause")
    with open(log, "w") as out:
        proc = subprocess.Popen(cmd, cwd=settings.PROJECT_ROOT, stdout=out, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True, env=env)
    job = Job(id=job_id, kind=kind, label=label, pid=proc.pid, log=str(log), started=time.time(),
              outputs=outputs or {}, estimate=estimate)
    (JOBS_DIR / f"{job_id}.json").write_text(json.dumps(asdict(job)))
    return job


def jobs() -> list[Job]:
    """All recorded jobs, newest first."""
    if not JOBS_DIR.exists():
        return []
    found = []
    for p in JOBS_DIR.glob("*.json"):
        try:
            found.append(Job(**json.loads(p.read_text())))
        except (json.JSONDecodeError, TypeError):
            continue
    return sorted(found, key=lambda j: j.started, reverse=True)


def current(kind: str | None = None) -> Job | None:
    """The newest job (of this kind), running or not."""
    return next((j for j in jobs() if kind is None or j.kind == kind), None)


def running() -> Job | None:
    job = current()
    return job if job and job.running() else None


def pause(job: Job) -> None:
    """Ask the job to pause at its next safe point."""
    job.pause_file.touch()


def resume(job: Job) -> None:
    job.pause_file.unlink(missing_ok=True)


def stop(job: Job) -> None:
    job.pause_file.unlink(missing_ok=True)
    try:
        os.killpg(job.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    with open(job.log_path, "a") as out:
        out.write("\nStopped by the user.\n")


if __name__ == "__main__":
    job = current()
    if job is None:
        print("No jobs yet.")
    else:
        mins = lambda s: f"{s / 60:.0f} min"  # noqa: E731
        state = job.state()
        if state == "done":
            code = job.exit_code()
            state = "finished" if code == 0 else "stopped" if code is None else f"failed (exit code {code})"
        print(f"{job.label}: {state}, {mins(job.elapsed())} of work"
              + (f" (estimated {mins(job.estimate)})" if job.estimate else ""))
        lines = [ln for ln in job.log_text().replace("\r", "\n").splitlines()
                 if ln.strip() and not ln.startswith("__JOB_") and "it/s]" not in ln]
        print("\n".join(lines[-5:]))
        print(f"Log: {job.log}")
