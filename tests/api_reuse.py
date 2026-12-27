"""Real OpenAI-client cache-use and isolation checks against a loopback test service."""

import argparse
import json
from urllib.request import Request, urlopen

from openai import OpenAI


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=18471)
    args = p.parse_args()
    host = f"http://127.0.0.1:{args.port}"

    def state():
        with urlopen(host + "/api/state", timeout=4) as res:
            return json.load(res)

    data = state()
    assert not data["active"]
    template = (
        "Technical note. " + "Each instrument was carefully calibrated before the next trial. " * 18
    )
    first = template + "Respond with the number seven in English."
    second = template + "Respond with the number eight in English."

    def release():
        payload = Request(
            host + "/api/release", data=b"{}", headers={"Content-Type": "application/json"}
        )
        with urlopen(payload, timeout=10) as r:
            assert json.load(r)["ok"]
        assert not state()["resident"]

    release()
    with OpenAI(api_key="local-only", base_url=host + "/v1", timeout=120, max_retries=0) as client:

        def chat(text, scope=None, stream=False):
            extra = {"mlx_hud": {"mode": "reuse", "cache_scope": scope}} if scope else {}
            response = client.chat.completions.create(
                model="Qwen3-0.6B-4bit",
                temperature=0,
                max_tokens=48,
                stream=stream,
                stream_options={"include_usage": True} if stream else None,
                messages=[{"role": "user", "content": text}],
                extra_body=extra,
            )
            if stream:
                frames = list(response)
                usage = frames[-1].usage
                text = "".join(c.choices[0].delta.content or "" for c in frames if c.choices)
            else:
                usage = response.usage
                text = response.choices[0].message.content
            row = state()["last"]
            assert usage.prompt_tokens == row["input_tokens"]
            assert usage.total_tokens == row["input_tokens"] + row["tokens"]
            reused = usage.prompt_tokens_details.cached_tokens if usage.prompt_tokens_details else 0
            assert reused == row.get("reused_tokens", 0)
            print(
                "new inputs",
                usage.prompt_tokens - reused,
                "reused",
                reused,
                "stream",
                stream,
                flush=True,
            )
            return reused, text

        label = "local-ui-smoke-scope"
        assert chat(first, label)[0] == 0
        partial, updated = chat(second, label, True)
        assert 16 < partial < state()["last"]["input_tokens"] - 1
        reused, repeated = chat(second, label)
        assert reused == state()["last"]["input_tokens"] - 1
        cold, reference = chat(second, "different-session", True)
        assert cold == 0 and reference == repeated == updated
        assert chat(first)[0] == 0
        assert not state()["resident"].get("prefix_tokens")
        assert chat(second, label)[0] == 0
        with urlopen(host + "/api/export.json", timeout=5) as res:
            exported = res.read().decode()
            for pattern in (
                label,
                "different-session",
                "Each instrument was carefully calibrated",
                "cache_scope",
            ):
                assert pattern not in exported
    release()
    print("PASS. Cold, partial, full, independent, standard and fresh after reset.")


if __name__ == "__main__":
    main()
