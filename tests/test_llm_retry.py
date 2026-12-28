from __future__ import annotations

import httpx

from occsift.llm import clients


class _FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.responses = list(responses)
        self.calls = 0

    def post(self, url: str, headers: dict[str, str], json: dict[str, object]) -> httpx.Response:
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _response(status: int) -> httpx.Response:
    return httpx.Response(status, request=httpx.Request("POST", "https://example.com/chat"))


def test_retry_on_server_error(monkeypatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(clients.time, "sleep", sleeps.append)
    client = _FakeClient([_response(503), _response(200)])
    response = clients._post_with_retry(client, "https://example.com/chat", {}, {}, max_retries=2)
    assert response.status_code == 200
    assert client.calls == 2
    assert sleeps == [1.0]


def test_retry_on_timeout(monkeypatch) -> None:
    monkeypatch.setattr(clients.time, "sleep", lambda _: None)
    client = _FakeClient([httpx.ReadTimeout("timeout"), _response(200)])
    response = clients._post_with_retry(client, "https://example.com/chat", {}, {}, max_retries=1)
    assert response.status_code == 200
    assert client.calls == 2


def test_no_retry_on_client_error(monkeypatch) -> None:
    monkeypatch.setattr(clients.time, "sleep", lambda _: None)
    client = _FakeClient([_response(400)])
    response = clients._post_with_retry(client, "https://example.com/chat", {}, {}, max_retries=2)
    assert response.status_code == 400
    assert client.calls == 1


def test_reasoning_effort_is_sent_to_openai_compatible_api(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_post(client, url, headers, payload, max_retries):
        captured.update(payload)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{\"records\": []}"}}], "usage": {}},
            request=httpx.Request("POST", "https://example.com/chat"),
        )

    monkeypatch.setattr(clients, "_post_with_retry", fake_post)
    client = clients.OpenAICompatibleClient(
        base_url="https://example.com/v1",
        model="step-5",
        reasoning_effort="low",
    )
    assert client.complete_json("system", "user") == "{\"records\": []}"
    assert captured["reasoning_effort"] == "low"


def test_openai_compatible_sse_streaming_emits_tokens_and_usage(monkeypatch) -> None:
    class _FakeStreamResp:
        status_code = 200
        headers = {"content-type": "text/event-stream; charset=utf-8"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def raise_for_status(self):
            return None

        def iter_lines(self):
            return iter(
                [
                    'data: {"id":"r1","model":"step-5","choices":[{"delta":{"content":"{\\"d\\": "}}]}',
                    'data: {"choices":[{"delta":{"content":"[]}"}}]}',
                    'data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":5,"total_tokens":17}}',
                    "data: [DONE]",
                ]
            )

    class _FakeHttpxClient:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method, url, headers, json):
            assert json["stream"] is True
            assert json["stream_options"] == {"include_usage": True}
            return _FakeStreamResp()

    monkeypatch.setattr(clients.httpx, "Client", _FakeHttpxClient)
    tokens: list[str] = []
    client = clients.OpenAICompatibleClient(
        base_url="https://example.com/v1",
        model="step-5",
        on_token=tokens.append,
    )
    out = client.complete_json("sys", "usr")
    assert out == '{"d": []}'
    assert tokens == ['{"d": ', "[]}"]
    assert client.last_usage == {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}
