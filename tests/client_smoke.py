"""Device-only integration check against a running test instance. Requires the OpenAI client."""

import argparse
import json
from time import monotonic, sleep
from urllib.request import Request, urlopen

from openai import OpenAI


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=18471)
    p.add_argument("--idle-check", action="store_true")
    args = p.parse_args()
    root = f"http://127.0.0.1:{args.port}"

    def state():
        with urlopen(root + "/api/state", timeout=3) as res:
            return json.load(res)

    with OpenAI(api_key="local-only", base_url=root + "/v1", timeout=120, max_retries=0) as client:
        models = [m.id for m in client.models.list().data]
        small = "Qwen3-0.6B-4bit"
        assert small in models and not state()["active"]
        messages = [{"role": "user", "content": "Reply with exactly one word: cobalt"}]
        response = client.chat.completions.create(
            model=small, messages=messages, temperature=0, max_tokens=12
        )
        assert response.choices[0].message.content
        stream = client.chat.completions.create(
            model=small,
            messages=messages,
            temperature=0,
            max_tokens=12,
            stream=True,
            stream_options={"include_usage": True},
        )
        chunks = list(stream)
        text = "".join(ch.choices[0].delta.content or "" for ch in chunks if ch.choices)
        assert text == response.choices[0].message.content
        assert chunks[-1].usage.total_tokens == response.usage.total_tokens
        raw = client.completions.create(
            model=small, prompt="The boiling point of water", max_tokens=14
        )
        assert raw.choices[0].text and raw.usage.completion_tokens > 0
        snap = state()
        assert snap["last"]["tokens"] == raw.usage.completion_tokens
        assert snap["last"]["source"] == "api"
        assert "cobalt" not in json.dumps(snap).lower()
        print("Model catalog, text, streaming chat, usage and privacy passed", flush=True)
    if args.idle_check:
        assert 0 < snap["idle"] < 60
        deadline = monotonic() + snap["idle"] + 6
        while state()["resident"] and monotonic() < deadline:
            sleep(1)
        assert not state()["resident"]
        print("Idle release verified")
    else:
        req = Request(
            root + "/api/release", data=b"{}", headers={"Content-Type": "application/json"}
        )
        with urlopen(req) as res:
            assert json.load(res)["ok"]


if __name__ == "__main__":
    main()
