"""Answer models served by LM Studio, alongside the Ollama ones.

An LM Studio model is named with a "lmstudio:" prefix, e.g.
"lmstudio:google/gemma-4-31b", anywhere a model name is used (LLM_MODEL in
.env, the Ask page, the Evaluation page, --model on the command line). LM
Studio must be running with its local server on (Developer tab, or
`lms server start`) at LMSTUDIO_BASE_URL.

Only answering goes through LM Studio. Embeddings, the eval grader and the
report summary stay on Ollama, so the search index and grades don't change
with the answer model.
"""

import functools

import httpx

import settings

PREFIX = "lmstudio:"
TIMEOUT = httpx.Timeout(5.0, read=300.0)  # loading a large model can take a minute or more


def is_lmstudio(model: str) -> bool:
    return model.startswith(PREFIX)


def key(model: str) -> str:
    """LM Studio's own name for the model, without the prefix."""
    return model.removeprefix(PREFIX)


def api_base() -> str:
    """The OpenAI-compatible endpoint answers are requested from."""
    return f"{settings.LMSTUDIO_BASE_URL}/v1"


def _models() -> list[dict]:
    """LM Studio's native model list: type, capabilities and loaded instances for each download."""
    r = httpx.get(f"{settings.LMSTUDIO_BASE_URL}/api/v1/models", timeout=2.0)
    r.raise_for_status()
    return r.json()["models"]


def chat_models() -> list[str]:
    """Downloaded LM Studio chat models, prefixed; empty if LM Studio's server isn't running."""
    try:
        return sorted(PREFIX + m["key"] for m in _models() if m.get("type") == "llm")
    except (httpx.HTTPError, KeyError, ValueError):
        return []


def _model(model: str) -> dict:
    for m in _models():
        if m.get("key") == key(model):
            return m
    raise LookupError(f"LM Studio has no model {key(model)!r}. Download it in LM Studio, or check the name.")


@functools.cache
def reasoning_options(model: str) -> tuple[list[str], str | None]:
    """The reasoning settings the model accepts (e.g. off/on, or low..xhigh) and its default."""
    r = (_model(model).get("capabilities") or {}).get("reasoning") or {}
    return list(r.get("allowed_options") or []), r.get("default")


def supports_thinking(model: str) -> bool:
    try:
        options, _ = reasoning_options(model)
    except (httpx.HTTPError, LookupError):
        return False
    return any(o not in ("off", "none") for o in options)


def reasoning_effort(model: str, thinking: bool) -> str | None:
    """The reasoning_effort to send: None keeps the model's default (thinking on); otherwise the
    lightest setting it accepts. LM Studio returns the reasoning apart from the answer."""
    try:
        options, _ = reasoning_options(model)
    except (httpx.HTTPError, LookupError):
        return None
    if thinking or not options:
        return None
    return "none" if "off" in options or "none" in options else options[0]


def ensure_loaded(model: str, context: int) -> None:
    """Load the model with at least `context` tokens of context, unless it already is.

    LM Studio would otherwise load it on first request with its own default context, often too
    small for the eight full pages each question sends.
    """
    m = _model(model)
    if any((i.get("config") or {}).get("context_length", 0) >= context for i in m.get("loaded_instances") or []):
        return
    for i in m.get("loaded_instances") or []:  # loaded with too small a context: replace it
        httpx.post(f"{settings.LMSTUDIO_BASE_URL}/api/v1/models/unload", json={"instance_id": i["id"]},
                   timeout=TIMEOUT).raise_for_status()
    httpx.post(f"{settings.LMSTUDIO_BASE_URL}/api/v1/models/load",
               json={"model": key(model), "context_length": context}, timeout=TIMEOUT).raise_for_status()


def unload(model: str) -> None:
    """Free the model's memory, e.g. before the eval grader loads in Ollama."""
    try:
        for i in _model(model).get("loaded_instances") or []:
            httpx.post(f"{settings.LMSTUDIO_BASE_URL}/api/v1/models/unload", json={"instance_id": i["id"]},
                       timeout=TIMEOUT)
    except (httpx.HTTPError, LookupError):
        pass
