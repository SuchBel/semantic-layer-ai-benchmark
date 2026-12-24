"""Cache, budget and retry behaviour with a fake client. No network."""
from types import SimpleNamespace

import pytest

from llm import LLM, BudgetExhausted

CONFIG = {"base_url": "x", "model": "m", "api_key": "k", "reasoning_effort": "low",
          "rpm": 1000, "rpd": 100, "tpm": 10**6, "tpd": 10**6, "price_in": 0, "price_out": 0}


class FakeClient:
    def __init__(self):
        self.sent = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.sent += 1
        message = SimpleNamespace(content="hi", tool_calls=None)
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def make(tmp_path, **overrides):
    client = FakeClient()
    return LLM({**CONFIG, **overrides}, cache_dir=tmp_path, client=client), client


def test_identical_requests_are_cached_and_samples_are_not_shared(tmp_path):
    llm, client = make(tmp_path)
    messages = [{"role": "user", "content": "q"}]
    assert not llm.chat(messages)["cached"]
    assert llm.chat(messages)["cached"]
    llm.chat(messages, sample="run1")
    assert client.sent == 2
    assert llm.usage_since(3600) == (2, 30)


def test_daily_request_limit_stops_before_sending(tmp_path):
    llm, client = make(tmp_path, rpd=2)
    llm.chat([{"role": "user", "content": "a"}])
    with pytest.raises(BudgetExhausted):
        llm.chat([{"role": "user", "content": "b"}])
    assert client.sent == 1


def test_daily_token_limit_stops_before_sending(tmp_path):
    llm, client = make(tmp_path, tpd=100)
    with pytest.raises(BudgetExhausted):
        llm.chat([{"role": "user", "content": "a"}])
    assert client.sent == 0
