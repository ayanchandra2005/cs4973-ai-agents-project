"""Minimal LLM client (stdlib only). Two backends:

- ollama  : native Ollama /api/chat (optional local model, as in the Week 8 starter).
- openai  : OpenAI or any compatible endpoint (default; model gpt-6.2-sol).

Environment variables (never commit keys):
  LLM_BACKEND   openai | ollama                  (default openai)
  LLM_BASE_URL  e.g. http://host.docker.internal:11434  or https://api.openai.com/v1
  LLM_MODEL     default gpt-6.2-sol
  LLM_API_KEY   only for openai-compatible endpoints
  LLM_THINK     0/1  (ollama: enable thinking; default 0 for CPU speed)
  LLM_MAX_TOKENS default 2500
  LLM_TEMPERATURE default 0.7 (only sent if the model accepts it; gpt-6.2-sol rejects temperature)
  LLM_OPENAI_API  responses | chat   (openai backend only; default responses). gpt-6.2-sol refuses
                  function tools on /v1/chat/completions, so the Responses API is the default.
  LLM_STORE       0/1  (Responses API: keep the response on OpenAI's side; default 0 = store false)
"""
import json, os, time, urllib.request, urllib.error


def _default_base(backend):
    if backend == "openai":
        return "https://api.openai.com/v1"
    in_docker = os.path.exists("/.dockerenv")
    return "http://host.docker.internal:11434" if in_docker else "http://127.0.0.1:11434"


class LLM:
    def __init__(self, prefix="LLM"):
        g = lambda k, d=None: os.environ.get(f"{prefix}_{k}", os.environ.get(f"LLM_{k}", d))
        self.backend = g("BACKEND", "openai")
        self.base = g("BASE_URL", _default_base(self.backend)).rstrip("/")
        self.model = g("MODEL", "gpt-6.2-sol")
        self.key = g("API_KEY", "")
        self.think = g("THINK", "0") == "1"
        self.max_tokens = int(g("MAX_TOKENS", "2500"))
        self.temperature = float(g("TEMPERATURE", "0.7"))
        self.openai_api = g("OPENAI_API", "responses")
        self.store = g("STORE", "0") == "1"
        self.dropped_params = set()   # parameters the model rejected (e.g. temperature); retried without them
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0,
                      "reasoning_tokens": 0, "seconds": 0.0, "rate_limit_waits": 0}

    def describe(self):
        info = {"backend": self.backend, "base_url": self.base, "model": self.model,
                "think": self.think, "max_tokens": self.max_tokens, "temperature": self.temperature}
        if self.backend == "openai":
            info["openai_api"] = self.openai_api
            if "temperature" in self.dropped_params:
                info["temperature"] = "not sent (rejected by this model; model default = 1)"
        if self.backend == "ollama":
            try:
                with urllib.request.urlopen(self.base + "/api/tags", timeout=5) as r:
                    for m in json.load(r).get("models", []):
                        if m.get("name") in (self.model, self.model + ":latest"):
                            info["ollama_digest"] = m.get("digest")
                            info["ollama_details"] = m.get("details")
                with urllib.request.urlopen(self.base + "/api/version", timeout=5) as r:
                    info["ollama_version"] = json.load(r).get("version")
            except Exception as e:
                info["ollama_lookup_error"] = str(e)
        return info

    def _post(self, url, body, headers):
        """POST JSON with retries: transient network errors, 5xx, and 429 rate limits (honours Retry-After).
        If the model rejects an optional parameter (temperature), drop it and retry."""
        last = None
        attempt = 0
        while attempt < 12:
            req = urllib.request.Request(url, json.dumps(body).encode(), headers)
            try:
                with urllib.request.urlopen(req, timeout=1800) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                try: detail = e.read().decode()[:1000]
                except Exception: detail = ""
                if e.code == 400 and "temperature" in detail and "temperature" in body:
                    body.pop("temperature"); self.dropped_params.add("temperature"); continue
                if e.code == 429 and "insufficient_quota" in detail:
                    raise RuntimeError(f"LLM request failed: HTTP 429 quota/credits: {detail}")
                if e.code == 429 or e.code >= 500:
                    wait = e.headers.get("retry-after") if e.headers else None
                    try: wait = float(wait)
                    except (TypeError, ValueError): wait = min(60, 5 * (attempt + 1))
                    self.usage["rate_limit_waits"] += int(e.code == 429)
                    last = f"HTTP {e.code}: {detail}"
                    time.sleep(wait + 1)
                    attempt += 1
                    continue
                raise RuntimeError(f"LLM request failed: HTTP {e.code}: {detail}")
            except (urllib.error.URLError, TimeoutError) as e:
                last = e
                time.sleep(3 * (attempt + 1))
                attempt += 1
        raise RuntimeError(f"LLM request failed after retries: {last}")

    def chat(self, messages, tools=None, max_tokens=None):
        """messages: OpenAI-style list. Returns dict(content, tool_calls=[{id,name,arguments}])."""
        t0 = time.time()
        mt = max_tokens or self.max_tokens
        if self.backend == "ollama":
            msgs = []
            for m in messages:
                m2 = {"role": m["role"], "content": m.get("content") or ""}
                if m.get("tool_calls"):
                    m2["tool_calls"] = [{"function": {"name": c["name"], "arguments": c["arguments"]}}
                                        for c in m["tool_calls"]]
                if m["role"] == "tool":
                    m2["tool_name"] = m.get("name")
                msgs.append(m2)
            body = {"model": self.model, "messages": msgs, "stream": False, "think": self.think,
                    "options": {"temperature": self.temperature, "num_predict": mt}}
            if tools:
                body["tools"] = tools
            r = self._post(self.base + "/api/chat", body, {"Content-Type": "application/json"})
            msg = r.get("message", {})
            calls = []
            for k, c in enumerate(msg.get("tool_calls") or []):
                f = c.get("function", {})
                args = f.get("arguments")
                if isinstance(args, str):
                    try: args = json.loads(args)
                    except Exception: args = {"_raw": args}
                calls.append({"id": c.get("id") or f"call_{int(time.time()*1000)}_{k}", "name": f.get("name"), "arguments": args or {}})
            self.usage["input_tokens"] += r.get("prompt_eval_count", 0) or 0
            self.usage["output_tokens"] += r.get("eval_count", 0) or 0
            out = {"content": msg.get("content") or "", "tool_calls": calls, "thinking": msg.get("thinking")}
        elif self.openai_api == "responses":
            out = self._chat_responses(messages, tools, mt)
        else:
            out = self._chat_completions(messages, tools, mt)
        self.usage["calls"] += 1
        self.usage["seconds"] += round(time.time() - t0, 2)
        return out

    def _headers(self):
        return {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"}

    def _chat_completions(self, messages, tools, mt):
        msgs = []
        for m in messages:
            m2 = {"role": m["role"], "content": m.get("content") or ""}
            if m.get("tool_calls"):
                m2["tool_calls"] = [{"id": c["id"], "type": "function",
                                     "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                    for c in m["tool_calls"]]
            if m["role"] == "tool":
                m2["tool_call_id"] = m.get("tool_call_id")
            msgs.append(m2)
        body = {"model": self.model, "messages": msgs, "max_completion_tokens": mt}
        if "temperature" not in self.dropped_params:
            body["temperature"] = self.temperature
        if tools:
            body["tools"] = tools
        r = self._post(self.base + "/chat/completions", body, self._headers())
        msg = r["choices"][0]["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            try: args = json.loads(c["function"].get("arguments") or "{}")
            except Exception: args = {"_raw": c["function"].get("arguments")}
            calls.append({"id": c["id"], "name": c["function"]["name"], "arguments": args})
        u = r.get("usage", {})
        self.usage["input_tokens"] += u.get("prompt_tokens", 0)
        self.usage["output_tokens"] += u.get("completion_tokens", 0)
        return {"content": msg.get("content") or "", "tool_calls": calls, "thinking": None}

    def _chat_responses(self, messages, tools, mt):
        """OpenAI Responses API (/v1/responses), converted to/from the chat-style message list."""
        items = []
        for m in messages:
            if m["role"] == "tool":
                items.append({"type": "function_call_output", "call_id": m.get("tool_call_id"),
                              "output": m.get("content") or ""})
                continue
            if m.get("content") or not m.get("tool_calls"):
                items.append({"role": m["role"], "content": m.get("content") or ""})
            for c in m.get("tool_calls") or []:
                items.append({"type": "function_call", "call_id": c["id"], "name": c["name"],
                              "arguments": json.dumps(c["arguments"])})
        body = {"model": self.model, "input": items, "max_output_tokens": mt, "store": self.store}
        if "temperature" not in self.dropped_params:
            body["temperature"] = self.temperature
        if tools:
            body["tools"] = [{"type": "function", "name": t["function"]["name"],
                              "description": t["function"].get("description", ""),
                              "parameters": t["function"].get("parameters", {"type": "object", "properties": {}}),
                              "strict": False} for t in tools]
        r = self._post(self.base + "/responses", body, self._headers())
        texts, calls = [], []
        for o in r.get("output", []):
            if o.get("type") == "function_call":
                try: args = json.loads(o.get("arguments") or "{}")
                except Exception: args = {"_raw": o.get("arguments")}
                calls.append({"id": o.get("call_id"), "name": o.get("name"), "arguments": args})
            elif o.get("type") == "message":
                for part in o.get("content") or []:
                    if part.get("type") == "output_text":
                        texts.append(part.get("text") or "")
        u = r.get("usage", {}) or {}
        self.usage["input_tokens"] += u.get("input_tokens", 0)
        self.usage["output_tokens"] += u.get("output_tokens", 0)
        self.usage["cached_input_tokens"] += (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
        self.usage["reasoning_tokens"] += (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0) or 0
        return {"content": "\n".join(texts), "tool_calls": calls, "thinking": None}
