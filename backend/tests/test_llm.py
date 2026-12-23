import pytest
import requests

from app.config import settings
from app.services import llm


class _Resp:
    def __init__(self, data, status=200):
        self._data, self.status_code = data, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._data


def test_chat_returns_content_and_sends_schema(monkeypatch):
    sent = {}

    def fake_post(url, json, timeout):
        sent.update(url=url, body=json)
        return _Resp({"message": {"content": "hello"}})

    monkeypatch.setattr(requests, "post", fake_post)
    out = llm.chat(model="m", system="s", messages=[{"role": "user", "content": "x"}],
                   schema={"type": "object"})
    assert out == "hello"
    assert sent["body"]["format"] == {"type": "object"}
    assert sent["body"]["messages"][0] == {"role": "system", "content": "s"}
    assert sent["body"]["options"]["num_ctx"] > 0


def test_connection_error_becomes_llmerror(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "post", boom)
    with pytest.raises(llm.LLMError):
        llm.chat(model="m", system="s", messages=[])


def test_bad_payload_becomes_llmerror(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp({"unexpected": 1}))
    with pytest.raises(llm.LLMError):
        llm.chat(model="m", system="s", messages=[])

def test_timeout_defaults_to_the_setting_and_can_be_shortened(monkeypatch):
    seen = []

    def fake_post(url, json, timeout):
        seen.append(timeout)
        raise requests.ConnectionError("down")

    monkeypatch.setattr(llm.requests, "post", fake_post)
    for kwargs in ({}, {"timeout": 8.0}):
        with pytest.raises(llm.LLMError):
            llm.chat(model="m", system="s", messages=[], **kwargs)
    assert seen == [settings.llm_timeout, 8.0]
