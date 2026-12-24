"""OpenAI-compatible client with a disk cache, pacing and a daily budget."""
import hashlib
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / ".llm_cache"
MAX_COMPLETION_TOKENS = 1500
BUDGET_MARGIN = 0.95  # stop at 95% of a daily limit
DAY, MINUTE = 86400, 60


class BudgetExhausted(RuntimeError):
    """A daily limit is reached. Re-run later: finished work is not repeated."""


def settings() -> dict:
    load_dotenv(ROOT / ".env")
    get = os.environ.get
    return {
        "base_url": get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        "model": get("LLM_MODEL", "openai/gpt-oss-120b"),
        "api_key": get("LLM_API_KEY", ""),
        "reasoning_effort": get("LLM_REASONING_EFFORT", "low"),
        "rpm": int(get("LLM_RPM", "10")), "rpd": int(get("LLM_RPD", "100")),
        "tpm": int(get("LLM_TPM", "8000")), "tpd": int(get("LLM_TPD", "200000")),
        "price_in": float(get("LLM_PRICE_IN", "0.33")), "price_out": float(get("LLM_PRICE_OUT", "0.71")),
    }


class LLM:
    def __init__(self, config: dict | None = None, cache_dir: Path = CACHE_DIR, client=None):
        self.config = config or settings()
        self.cache_dir = cache_dir
        self.ledger = cache_dir / "ledger.jsonl"
        self._client = client

    @property
    def client(self):
        if self._client is None:
            if not self.config["api_key"]:
                raise RuntimeError("LLM_API_KEY is empty. Copy .env.example to .env and add your key.")
            from openai import OpenAI

            self._client = OpenAI(base_url=self.config["base_url"], api_key=self.config["api_key"], max_retries=0, timeout=120)
        return self._client

    # ---- usage ledger ----
    def usage_since(self, seconds: int) -> tuple[int, int]:
        """(requests, tokens) sent in the last `seconds`."""
        if not self.ledger.exists():
            return 0, 0
        cutoff = time.time() - seconds
        entries = [json.loads(line) for line in self.ledger.read_text(encoding="utf-8").splitlines() if line]
        recent = [e for e in entries if e["t"] >= cutoff]
        return len(recent), sum(e["tokens"] for e in recent)

    def _wait_for_room(self, estimate: int) -> None:
        requests, tokens = self.usage_since(DAY)
        if requests + 1 > self.config["rpd"] * BUDGET_MARGIN:
            raise BudgetExhausted(f"Daily request limit: {requests} of {self.config['rpd']} used in the last 24 hours.")
        if tokens + estimate > self.config["tpd"] * BUDGET_MARGIN:
            raise BudgetExhausted(f"Daily token limit: {tokens:,} of {self.config['tpd']:,} used in the last 24 hours.")
        while True:
            requests, tokens = self.usage_since(MINUTE)
            if requests == 0 or (requests < self.config["rpm"] and tokens + estimate <= self.config["tpm"]):
                return
            time.sleep(2)

    # ---- chat ----
    def chat(self, messages: list, tools: list | None = None, temperature: float = 0.0, sample: str = "0") -> dict:
        """`sample` separates repeated runs in the cache; it is not sent to the model."""
        request = {"model": self.config["model"], "messages": messages, "temperature": temperature,
                   "max_completion_tokens": MAX_COMPLETION_TOKENS}
        if tools:
            request["tools"] = tools
        if self.config["reasoning_effort"]:
            request["reasoning_effort"] = self.config["reasoning_effort"]
        key = hashlib.sha256(json.dumps([self.config["base_url"], request, sample], sort_keys=True).encode()).hexdigest()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}

        estimate = len(json.dumps([messages, tools])) // 4 + 500
        result = self._send(request, estimate)
        path.write_text(json.dumps(result), encoding="utf-8")
        return {**result, "cached": False}

    def _send(self, request: dict, estimate: int) -> dict:
        from openai import RateLimitError

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        for _ in range(6):
            self._wait_for_room(estimate)
            started = time.time()
            try:
                response = self.client.chat.completions.create(**request)
            except RateLimitError as error:
                wait = float(error.response.headers.get("retry-after", 30))
                if wait > 180:
                    raise BudgetExhausted(f"Provider rate limit: retry in {wait / 60:.0f} minutes.") from error
                time.sleep(wait + 1)
                continue
            latency = time.time() - started
            usage = response.usage
            with self.ledger.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"t": started, "tokens": usage.total_tokens}) + "\n")
            message = response.choices[0].message
            return {
                "content": message.content or "",
                "tool_calls": [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments}
                               for c in (message.tool_calls or [])],
                "usage": {"prompt": usage.prompt_tokens, "completion": usage.completion_tokens},
                "latency_s": round(latency, 3),
            }
        raise BudgetExhausted("Still rate limited after several retries.")
