"""LLM calls for steps 2a, 6 and 7: schema-constrained, greedy, with log-probabilities.

Differs from :mod:`tornado_dataset.llm` in three ways that the guide requires:

* **No fallback without the schema.** A server that rejects ``response_format``
  raises :class:`SchemaUnsupported`; a model without constrained decoding is
  excluded (D4), never silently run unconstrained.
* **Token log-probabilities are kept** with each answer, as byte lengths plus
  log-probabilities, so the confidence of any substring of the answer can be
  recomputed later without re-running the model (guide §2, §7).
* **Truncation is a failure.** An answer cut off at ``max_tokens`` is recorded
  as such and not parsed into a partial set of mentions.

Every answer is appended to a JSONL cache keyed by model, prompts, temperature,
schema and variant, so reruns cost nothing and the raw model output is stored
for every article (guide §7, Reproducibility).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

import requests

MAX_ATTEMPTS = 4



# Our vLLM servers serve every model under a name with this prefix (docker/locref/vllm.sh).
SERVED_PREFIX = "locref-"

class LLMError(RuntimeError):
    pass


class SchemaUnsupported(LLMError):
    pass


class ThinkingOn(LLMError):
    """The model answered with a reasoning trace: thinking mode must be off (D4)."""


@dataclass
class Answer:
    text: str | None
    tokens: list[tuple[int, float]] = field(default_factory=list)   # (utf-8 byte length, logprob)
    finish_reason: str | None = None
    usage: dict[str, int] = field(default_factory=dict)
    cached: bool = False
    error: str | None = None
    key: str = ""                                 # cache key (links a parsed record to its raw answer)

    @property
    def ok(self) -> bool:
        return self.text is not None and self.finish_reason == "stop"

    def substring_logprobs(self, start: int, end: int) -> list[float]:
        """Log-probabilities of the tokens that overlap characters [start, end) of the text."""
        if self.text is None or not self.tokens:
            return []
        b_start = len(self.text[:start].encode("utf-8"))
        b_end = len(self.text[:end].encode("utf-8"))
        out, pos = [], 0
        for nbytes, lp in self.tokens:
            a, b = pos, pos + nbytes
            if b > b_start and a < b_end:
                out.append(lp)
            pos = b
            if pos >= b_end:
                break
        return out

    def to_record(self) -> dict[str, Any]:
        return {"text": self.text, "tokens": self.tokens, "finish_reason": self.finish_reason,
                "usage": self.usage}


def _key(model: str, system: str, prompt: str, temperature: float, schema: dict | None,
         variant: str, decoding: str = "") -> str:
    # `decoding` names server-side settings that change the answer (llm.json_whitespace); it is
    # left out of the key when empty, so keys made before it existed stay valid.
    parts = [model, system, prompt, f"{temperature:g}",
             json.dumps(schema, sort_keys=True) if schema else "", variant]
    blob = "\x00".join(parts + ([decoding] if decoding else []))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class Client:
    def __init__(self, model: str, api_base: str | None = None, cache_path: Path | None = None,
                 temperature: float = 0.0, concurrency: int = 16, timeout: int = 600,
                 chat_template_kwargs: dict[str, Any] | None = None, logprobs: bool = True,
                 api_key: str | None = None, decoding: str = ""):
        self.model = model
        self.api_base = (api_base or os.environ.get("TORNADO_LLM_BASE", "http://127.0.0.1:18000/v1")).rstrip("/")
        self.temperature = temperature
        self.concurrency = concurrency
        self.timeout = timeout
        self.chat_template_kwargs = chat_template_kwargs or {}
        self.logprobs = logprobs
        self.attempts = MAX_ATTEMPTS                  # 0: stored answers only, the server is never asked
        self.decoding = decoding
        self._session = requests.Session()
        self._session.headers.update({"Authorization": f"Bearer {api_key or os.environ.get('TORNADO_LLM_API_KEY', 'EMPTY')}"})
        self._lock = threading.Lock()
        self._cache_path = cache_path
        self._cache: dict[str, dict[str, Any]] = _read_cache(cache_path) if cache_path else {}
        self.stats = {"cached": 0, "called": 0, "failed": 0, "truncated": 0}

    def served_models(self) -> list[str]:
        r = self._session.get(f"{self.api_base}/models", timeout=30)
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]

    def check_model(self) -> None:
        if not self.model.startswith(SERVED_PREFIX):
            raise LLMError(f"served model id {self.model!r} must start with {SERVED_PREFIX!r}, so this "
                           "client can never mistake another user's vLLM server for ours")
        try:
            served = self.served_models()
        except requests.RequestException as exc:
            port = (self.api_base.split("://", 1)[-1].split("/", 1)[0].rpartition(":")[2] or "18000")
            raise LLMError(f"cannot reach {self.api_base} ({exc}); start it (docker/locref/vllm.sh up), "
                           f"set TORNADO_LLM_BASE and TORNADO_LLM_API_KEY (eval \"$(docker/locref/vllm.sh env)\"), "
                           f"or forward the port: ssh -N -L {port}:127.0.0.1:{port} you@server") from exc
        if self.model not in served:
            raise LLMError(f"model {self.model!r} is not served at {self.api_base} (serves {served})")

    def request(self, system: str, prompt: str, schema: dict[str, Any] | None, max_tokens: int,
                temperature: float) -> dict[str, Any]:
        """The chat-completions request body exactly as :meth:`complete` sends it."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": temperature, "max_tokens": max_tokens,
        }
        if temperature == 0.0:
            payload["seed"] = 0
        if schema is not None:
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "output", "schema": schema,
                                                          "strict": True}}
        if self.logprobs:
            payload["logprobs"] = True
        if self.chat_template_kwargs:
            payload["chat_template_kwargs"] = self.chat_template_kwargs
        return payload

    def rendered(self, payload: dict[str, Any]) -> dict[str, Any]:
        """The prompt text the model reads, after the server applies its chat template.

        Asks the server's ``/tokenize`` (same messages and template options as the request)
        and turns the token ids back into text with ``/detokenize``. The schema is not part of
        it: vLLM enforces it while decoding and does not add it to the prompt.
        """
        root = self.api_base[:-3] if self.api_base.endswith("/v1") else self.api_base
        body = {"model": self.model, "messages": payload["messages"], "add_generation_prompt": True}
        if payload.get("chat_template_kwargs"):
            body["chat_template_kwargs"] = payload["chat_template_kwargs"]
        r = self._session.post(f"{root}/tokenize", json=body, timeout=self.timeout)
        r.raise_for_status()
        ids = r.json()["tokens"]
        d = self._session.post(f"{root}/detokenize", json={"model": self.model, "tokens": ids},
                               timeout=self.timeout)
        d.raise_for_status()
        return {"prompt_tokens": len(ids), "text": d.json()["prompt"]}

    def complete(self, system: str, prompt: str, schema: dict[str, Any] | None, max_tokens: int,
                 variant: str = "", temperature: float | None = None) -> Answer:
        temp = self.temperature if temperature is None else temperature
        key = _key(self.model, system, prompt, temp, schema, variant,
                   self.decoding if schema is not None else "")
        with self._lock:
            hit = self._cache.get(key)
        if (hit is not None and hit.get("finish_reason") == "length"
                and (hit.get("usage") or {}).get("completion_tokens", 0) < max_tokens):
            hit = None        # cut off under a smaller max_tokens: ask again (max_tokens is not
                              # in the key; a complete answer holds for any larger limit)
        if hit is not None:
            with self._lock:
                self.stats["cached"] += 1
            return Answer(hit["text"], [tuple(t) for t in hit.get("tokens", [])],
                          hit.get("finish_reason"), hit.get("usage", {}), cached=True, key=key)

        payload = self.request(system, prompt, schema, max_tokens, temp)
        last = ""
        for attempt in range(1, self.attempts + 1):
            try:
                r = self._session.post(f"{self.api_base}/chat/completions", json=payload,
                                       timeout=self.timeout)
            except requests.RequestException as exc:
                last = str(exc)
                time.sleep(2.0 * attempt)
                continue
            if r.status_code == 400:
                body = r.text[:500]
                if "response_format" in body or "json_schema" in body or "guided" in body:
                    raise SchemaUnsupported(f"{self.model}: server rejected the JSON schema: {body}")
                last = f"400 {body}"
                break
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"{r.status_code} {r.text[:200]}"
                time.sleep(3.0 * attempt)
                continue
            try:
                r.raise_for_status()
                choice = r.json()["choices"][0]
                text = choice["message"]["content"] or ""
                _no_thinking(self.model, choice["message"], text)
                finish = choice.get("finish_reason")
                usage = r.json().get("usage") or {}
                tokens = _tokens(choice.get("logprobs"), text)
            except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
                last = f"{exc}: {r.text[:200]}"
                time.sleep(2.0 * attempt)
                continue
            ans = Answer(text, tokens, finish, {k: usage.get(k, 0) for k in
                                                ("prompt_tokens", "completion_tokens")}, key=key)
            with self._lock:
                self.stats["called"] += 1
                if finish == "length":
                    self.stats["truncated"] += 1
                self._cache[key] = ans.to_record()
                if self._cache_path is not None:
                    _append(self._cache_path, key, self.model, ans)
            return ans
        with self._lock:
            self.stats["failed"] += 1
        return Answer(None, error=last, key=key)

    def option_probs(self, system: str, prompt: str, labels: Sequence[str],
                     variant: str = "") -> dict[str, Any]:
        """Option-probability readout: the next-token distribution over option letters.

        One forward pass, no generation beyond one token and no constrained
        decoding (a constraint would mask the very distribution that is read).
        The probability of each label is the summed probability of the tokens
        that equal it after stripping whitespace; the probabilities are then
        renormalised over the labels, and the mass they held before
        renormalising is returned as ``mass`` (low mass = the model wanted to
        answer something else, recorded rather than hidden).
        """
        key = _key(self.model, system, prompt, 0.0, None, f"readout:{','.join(labels)}:{variant}")
        with self._lock:
            hit = self._cache.get(key)
        if hit is not None and "readout" in hit:
            return hit["readout"]
        payload = {"model": self.model, "temperature": 0.0, "max_tokens": 1, "seed": 0,
                   "logprobs": True, "top_logprobs": 20,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": prompt}]}
        if self.chat_template_kwargs:
            payload["chat_template_kwargs"] = self.chat_template_kwargs
        t0 = time.perf_counter()
        last = ""
        for attempt in range(1, self.attempts + 1):
            try:
                r = self._session.post(f"{self.api_base}/chat/completions", json=payload,
                                       timeout=self.timeout)
                r.raise_for_status()
                choice = r.json()["choices"][0]
                _no_thinking(self.model, choice["message"], choice["message"].get("content") or "")
                top = choice["logprobs"]["content"][0]["top_logprobs"]
                break
            except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
                last = str(exc)
                time.sleep(2.0 * attempt)
        else:
            with self._lock:
                self.stats["failed"] += 1
            return {"probs": None, "mass": 0.0, "error": last}
        out = {**letter_probs(top, labels), "seconds": round(time.perf_counter() - t0, 4)}
        with self._lock:
            self.stats["called"] += 1
            self._cache[key] = {"readout": out}
            if self._cache_path is not None:
                self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                with self._cache_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"key": key, "model": self.model, "readout": out}) + "\n")
        return out

    def complete_many(self, jobs: Sequence[tuple[str, str]], schema: dict[str, Any] | None,
                      max_tokens: int, progress: Callable[[int], None] | None = None,
                      variant: str = "") -> list[Answer]:
        results: list[Answer | None] = [None] * len(jobs)

        def work(i: int) -> None:
            system, prompt = jobs[i]
            results[i] = self.complete(system, prompt, schema, max_tokens, variant)
            if progress:
                progress(1)

        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            list(pool.map(work, range(len(jobs))))
        return [r if r is not None else Answer(None, error="not run") for r in results]


def letter_probs(top: Sequence[dict[str, Any]], labels: Sequence[str]) -> dict[str, Any]:
    """Probabilities of option letters from one position's top log-probabilities."""
    raw = {lab: 0.0 for lab in labels}
    for t in top:
        tok = (t.get("token") or "").strip()
        if tok in raw:
            raw[tok] += math.exp(float(t["logprob"]))
    mass = sum(raw.values())
    return {"probs": {k: v / mass for k, v in raw.items()} if mass > 0 else None,
            "mass": round(mass, 6)}


def _no_thinking(model: str, message: dict[str, Any], text: str) -> None:
    """D4: every model runs with reasoning off, as a greedy single-pass extractor."""
    if message.get("reasoning_content") or message.get("reasoning") or "<think>" in text[:200]:
        raise ThinkingOn(f"{model} returned a reasoning trace; switch thinking off for this "
                         "model (llm.chat_template_kwargs or the server's chat template)")


def _tokens(logprobs: dict[str, Any] | None, text: str) -> list[tuple[int, float]]:
    """(utf-8 byte length, log-probability) per token of ``text``.

    Tokens after the end of the text are left out: vLLM (0.34, Qwen3.8) reports the end-of-turn
    token (``<|im_end|>``) among the log-probabilities but not in the text. The tokens kept must
    reproduce the text byte for byte; otherwise none are kept, so a log-probability is never
    placed on the wrong characters.
    """
    if not logprobs or not logprobs.get("content"):
        return []
    target = text.encode("utf-8")
    out, parts, pos = [], [], 0
    for t in logprobs["content"]:
        if pos >= len(target):
            break                                    # past the text: end-of-turn token(s)
        b = bytes(t["bytes"]) if t.get("bytes") is not None else t["token"].encode("utf-8")
        out.append((len(b), round(float(t["logprob"]), 5)))
        parts.append(b)
        pos += len(b)
    if b"".join(parts) != target:
        return []
    return out


def _read_cache(path: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
                out[rec["key"]] = rec
            except (ValueError, KeyError):
                continue
    return out


def _append(path: Path, key: str, model: str, ans: Answer) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"key": key, "model": model, **ans.to_record()}, ensure_ascii=False) + "\n")


def from_settings(settings, model: str, cache_path: Path | None) -> Client:
    """A client configured from the ``[llm]`` table (API base from its environment variable)."""
    llm = settings["llm"]
    return Client(model, api_base=os.environ.get(llm["api_base_env"], llm["api_base_default"]),
                  cache_path=cache_path, temperature=float(llm["temperature"]),
                  concurrency=int(llm["concurrency"]), timeout=int(llm["timeout_s"]),
                  chat_template_kwargs=chat_template_kwargs(settings, model),
                  decoding=";".join(f"{k}={llm[k]}" for k in ("json_whitespace", "structured_backend")
                                    if llm.get(k)))


def chat_template_kwargs(settings, model: str) -> dict[str, Any]:
    """The candidate's own ``chat_template_kwargs`` if it has the key, else the ``[llm]`` default."""
    llm = settings["llm"]
    for c in llm.get("candidates", []):
        if c.get("served") == model and "chat_template_kwargs" in c:
            return dict(c["chat_template_kwargs"])
    return dict(llm.get("chat_template_kwargs", {}))
