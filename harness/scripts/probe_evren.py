"""EVREN API probe (notes/12 §6 step 1). Reads EVREN_BASE_URL and EVREN_API_KEY from env; never prints the key.

    harness/.venv/bin/python harness/scripts/probe_evren.py <probe> [--direct] [--bearer]
    probes: models wait thinking sampling nothink preserve cache affinity growth limit longcall speed

Every call appends one JSON line (payload without messages, status, latency, usage, reasoning size, x-ratelimit-*
headers, model id) to jobs/evren-probe/<UTC date>.jsonl. `models` also saves the /models snapshot as
models-<UTC date>T<HHMM>.json; `wait` polls /models until the model is listed again.
--direct ignores HTTP(S)_PROXY; --bearer sends `Authorization: Bearer` instead of `X-API-Key`.
"""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.model import evren_slot  # noqa: E402  (shares the trials' EVREN request slots)

MODEL = "qwen3.8-flash-next"
SAMPLING = {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "presence_penalty": 0.0}  # model card, thinking mode
NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}
OUT = Path(__file__).resolve().parents[2] / "jobs" / "evren-probe"
BASH_TOOL = {"type": "function", "function": {"name": "bash", "description": "Execute a bash command", "parameters": {
    "type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}

base = os.environ["EVREN_BASE_URL"].rstrip("/")
session = requests.Session()
session.trust_env = "--direct" not in sys.argv
key = os.environ["EVREN_API_KEY"]
session.headers.update({"Authorization": f"Bearer {key}"} if "--bearer" in sys.argv else {"X-API-Key": key})
del key


def log(rec: dict) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{datetime.now(timezone.utc):%Y-%m-%d}.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def ratelimit(r) -> dict:
    return {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}


def chat(probe: str, messages: list, **params) -> dict:
    """One non-streamed call. Returns the logged record (with `content` and `reasoning` text added, not logged)."""
    payload = {"model": MODEL, "messages": messages, **params}
    try:
        with evren_slot() as waited:
            t0 = time.time()
            r = session.post(f"{base}/chat/completions", json=payload, timeout=1800)
    except requests.RequestException as e:
        return log({"probe": probe, "t": t0, "status": None, "latency_s": round(time.time() - t0, 2), "error": str(e)[:500],
                    "params": {k: v for k, v in payload.items() if k != "messages"}})
    rec = {"probe": probe, "t": t0, "status": r.status_code, "latency_s": round(time.time() - t0, 2),
           "slot_wait_s": round(waited, 1), "params": {k: v for k, v in payload.items() if k != "messages"}, "prompt_chars": len(json.dumps(messages)),
           "ratelimit": ratelimit(r)}
    if r.status_code != 200:
        return log(rec | {"error": r.text[:1000]})
    body = r.json()
    choice = (body.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    reasoning_key = next((k for k in ("reasoning_content", "reasoning") if msg.get(k)), None)
    rec |= {"model": body.get("model"), "usage": body.get("usage"), "finish_reason": choice.get("finish_reason"),
            "message_keys": sorted(k for k, v in msg.items() if v), "reasoning_key": reasoning_key,
            "reasoning_chars": len(msg.get(reasoning_key) or "") if reasoning_key else 0,
            "content_chars": len(msg.get("content") or ""), "think_tag_in_content": "<think>" in (msg.get("content") or ""),
            "content_head": (msg.get("content") or "")[:200], "tool_calls": msg.get("tool_calls")}
    log(rec)
    return rec | {"content": msg.get("content") or "", "reasoning": msg.get(reasoning_key) if reasoning_key else ""}


def stream(probe: str, messages: list, **params) -> dict:
    """One streamed call: time to first token (reasoning or content) and decode tok/s from the final usage chunk."""
    payload = {"model": MODEL, "messages": messages, "stream": True, "stream_options": {"include_usage": True}, **params}
    t0, first, last, usage, finish, model, chunks = time.time(), None, None, None, None, None, 0
    rec = {"probe": probe, "t": t0, "params": {k: v for k, v in payload.items() if k != "messages"}}
    try:
        with session.post(f"{base}/chat/completions", json=payload, stream=True, timeout=600) as r:
            rec |= {"status": r.status_code, "ratelimit": ratelimit(r)}
            if r.status_code != 200:
                return log(rec | {"error": r.text[:1000], "latency_s": round(time.time() - t0, 2)})
            r.encoding = "utf-8"
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:") or line[5:].strip() == "[DONE]":
                    continue
                chunk = json.loads(line[5:])
                model, usage = chunk.get("model") or model, chunk.get("usage") or usage
                for ch in chunk.get("choices") or []:
                    d = ch.get("delta") or {}
                    if d.get("content") or d.get("reasoning_content") or d.get("reasoning") or d.get("tool_calls"):
                        last = time.time()
                        first, chunks = first or last, chunks + 1
                    finish = ch.get("finish_reason") or finish
    except requests.RequestException as e:
        return log(rec | {"error": str(e)[:500], "latency_s": round(time.time() - t0, 2)})
    n = (usage or {}).get("completion_tokens") or 0
    decode = (last - first) if first and last else 0
    return log(rec | {"model": model, "usage": usage, "finish_reason": finish, "chunks": chunks,
                      "latency_s": round(time.time() - t0, 2), "ttft_s": round(first - t0, 2) if first else None,
                      "decode_s": round(decode, 2), "tok_s": round((n - 1) / decode, 2) if decode > 0 and n > 1 else None,
                      "hour_tsi": (datetime.now(timezone.utc).hour + 3) % 24})


def show(rec: dict, *fields):
    print(json.dumps({k: rec.get(k) for k in ("probe", "status", "latency_s", *fields)}, ensure_ascii=False))


def user(text: str) -> list:
    return [{"role": "user", "content": text}]


def models():
    for path in ("/models", f"/models/{MODEL}"):
        t0 = time.time()
        r = session.get(f"{base}{path}", timeout=60)
        rec = log({"probe": "models", "t": t0, "path": path, "status": r.status_code,
                   "latency_s": round(time.time() - t0, 2), "ratelimit": ratelimit(r), "trust_env": session.trust_env})
        show(rec, "path", "ratelimit")
        if r.status_code == 200 and path == "/models":
            (OUT / f"models-{datetime.now(timezone.utc):%Y-%m-%dT%H%M}.json").write_text(r.text)  # UTC
            print("ids:", [m.get("id") for m in r.json().get("data", [])])
        elif r.status_code == 200:
            print(json.dumps(r.json(), indent=1, ensure_ascii=False)[:3000])
        else:
            print(r.text[:500])


def wait():
    """Poll /models every 5 min (no quota) until MODEL is listed again, then snapshot it. 11-03: it went offline."""
    while True:
        try:
            r = session.get(f"{base}/models", timeout=60)
            listed = r.status_code == 200 and MODEL in [m.get("id") for m in r.json().get("data", [])]
            log({"probe": "wait", "t": time.time(), "status": r.status_code, "listed": listed})
        except requests.RequestException as e:
            log({"probe": "wait", "t": time.time(), "status": None, "error": str(e)[:300]})
            listed = False
        if listed:
            return models()
        time.sleep(300)


def thinking():
    q = user("What is 17 * 23? Reply with just the number.")
    for name, extra in [("default", {}), ("effort_low", {"reasoning_effort": "low"}),
                        ("effort_medium", {"reasoning_effort": "medium"}), ("effort_high", {"reasoning_effort": "high"}),
                        ("effort_xhigh", {"reasoning_effort": "xhigh"}), ("enable_thinking_false", NO_THINK)]:
        rec = chat(f"thinking:{name}", q, max_tokens=8192, **SAMPLING, **extra)
        show(rec, "usage", "reasoning_key", "reasoning_chars", "content_head", "finish_reason", "message_keys")


def sampling():
    q = user("Write one random sentence of exactly eight words about a cat. Output only the sentence.")
    rec = chat("sampling:card+seed", q, max_tokens=48, seed=1, **SAMPLING, **NO_THINK)
    show(rec, "usage", "content_head", "model")
    for name, params, n in [("card", SAMPLING, 3), ("top_k=1", SAMPLING | {"top_k": 1}, 3),
                            ("top_p=0.001", SAMPLING | {"top_p": 0.001}, 3), ("temperature=0", SAMPLING | {"temperature": 0.0}, 3),
                            ("seed=42", SAMPLING | {"seed": 42}, 2), ("seed=43", SAMPLING | {"seed": 43}, 1)]:
        outs = [chat(f"sampling:{name}", q, max_tokens=48, **params, **NO_THINK).get("content", "").strip() for _ in range(n)]
        print(json.dumps({"variant": name, "distinct": len(set(outs)), "outputs": outs}, ensure_ascii=False))


def sampling2():
    """Sharper than `sampling`: the first token of a random integer. Greedy settings should agree; the card should not."""
    q = user("Pick a random integer between 1 and 100. Output only the number.")
    for name, params, n in [("card", SAMPLING, 8), ("top_k=1", SAMPLING | {"top_k": 1}, 8),
                            ("top_p=0.001", SAMPLING | {"top_p": 0.001}, 8), ("temperature=0", SAMPLING | {"temperature": 0.0}, 8),
                            ("wide:t=1.5,top_k=-1,top_p=1", SAMPLING | {"temperature": 1.5, "top_k": -1, "top_p": 1.0}, 8),
                            ("seed=7", SAMPLING | {"seed": 7}, 4), ("seed=8", SAMPLING | {"seed": 8}, 4)]:
        outs = [chat(f"sampling2:{name}", q, max_tokens=8, **params, **NO_THINK).get("content", "").strip() for _ in range(n)]
        print(json.dumps({"variant": name, "distinct": len(set(outs)), "outputs": outs}))


def nothink():
    """Tuning R2 (notes/12 §11): the agent's non-thinking sampling is accepted and thinking stays off. Each parameter
    also gets an out-of-range value: HTTP 400 means it reaches the engine instead of being dropped by the gateway.
    (A behavioral check was inconclusive: "cat" x30 came back 30/30 at presence_penalty 0 and 1.5 alike.)"""
    from harness.agent import NO_THINK_SAMPLING
    q = user("Name three colors. Output only the names.")
    show(chat("nothink:card", q, max_tokens=48, **NO_THINK_SAMPLING, **NO_THINK), "usage", "reasoning_chars", "content_head", "model")
    for k, bad in (("presence_penalty", 5.0), ("min_p", 2.0), ("repetition_penalty", 0.0), ("top_k", -5)):
        show(chat(f"nothink:{k}={bad}", q, max_tokens=8, **(NO_THINK_SAMPLING | {k: bad}), **NO_THINK), "error")


def effort():
    q = user("How many positive integers below 1000 are divisible by 3 or 5 but not by 15? Reply with just the number.")
    for level in ("low", "medium", "xhigh"):
        rec = chat(f"effort:{level}", q, max_tokens=8192, reasoning_effort=level, **SAMPLING)
        show(rec, "usage", "reasoning_chars", "content_head", "finish_reason")


def preserve():
    filler = "Let me think about this carefully, step by step, before I answer. " * 40  # ~560 tokens
    chat_msgs = lambda r_key: [{"role": "user", "content": "Remember the number 7."},
                               {"role": "assistant", "content": "OK.", **({r_key: filler} if r_key else {})},
                               {"role": "user", "content": "Which number? Reply with just the number."}]
    call = {"id": "call_1", "type": "function", "function": {"name": "bash", "arguments": json.dumps({"command": "echo 7"})}}
    tool_msgs = lambda r_key: [{"role": "user", "content": "Run `echo 7` with the bash tool, then tell me the number."},
                               {"role": "assistant", "content": "", "tool_calls": [call], **({r_key: filler} if r_key else {})},
                               {"role": "tool", "tool_call_id": "call_1", "content": "7"}]
    for shape, build, extra in [("chat", chat_msgs, {}), ("tool_loop", tool_msgs, {"tools": [BASH_TOOL]})]:
        for r_key in (None, "reasoning_content", "reasoning"):
            for preserve_flag in (None, False, True):
                kw = {"enable_thinking": False} | ({"preserve_thinking": preserve_flag} if preserve_flag is not None else {})
                rec = chat(f"preserve:{shape}:{r_key}:{preserve_flag}", build(r_key), max_tokens=16,
                           chat_template_kwargs=kw, **SAMPLING, **extra)
                print(json.dumps({"shape": shape, "reasoning_field": r_key, "preserve_thinking": preserve_flag,
                                  "status": rec.get("status"), "prompt_tokens": (rec.get("usage") or {}).get("prompt_tokens"),
                                  "error": rec.get("error", "")[:200]}))


def cache():
    filler = "\n".join(f"Line {i}: the quick brown fox jumps over the lazy dog, checksum {i * 7919 % 10007}." for i in range(1100))
    q = user(filler + "\n\nWhat is the checksum on line 1000? Reply with just the number.")
    time.sleep((62 - time.time() % 60) % 60)  # x-ratelimit-* count per minute: keep all three calls in one window
    show(chat("cache:warmup-tiny", user("Say OK."), max_tokens=4, **SAMPLING, **NO_THINK), "usage", "ratelimit")
    for i in (1, 2):
        show(chat(f"cache:call{i}", q, max_tokens=8, **SAMPLING, **NO_THINK), "usage", "ratelimit", "content_head")


def affinity(grow: bool = False, budget: float = 1.5e6):
    """Cache-affinity probe (notes/12 §10 fix 1). Per variant: one synthetic ~30K-token prompt (never task content),
    re-sent at ~2 s gaps; `cached_tokens` shows which calls hit the prefix cache. Variants: none (cookies dropped, as
    EvrenModel does), a stable `user` field, the portal's headers (a fresh X-Request-ID per request; its bearer token
    is a login session we don't have), cookies kept, and 8 concurrent streams. Every response header is logged
    (set-cookie values hashed) to look for a replica id. Stops before `budget` quota tokens.
    grow=True (`growth`): agent-like, each stream's conversation grows ~1.5K tokens per call from ~20K; 4 streams of
    `none` and 4 of `user` at once. For the 14-16 TSİ peak, when the pilot missed."""
    import hashlib
    import random
    import uuid
    from concurrent.futures import ThreadPoolExecutor

    spent, nonce, tag = [0.0], f"{time.time():.0f}", "growth" if grow else "affinity"

    def prompt(name: str, n: int = 1000) -> list:
        rng = random.Random(name + nonce)
        words = "alpha beta gamma delta harbor river stone cloud maple ember quartz signal vector lantern orbit".split()
        lines = [f"{i}: " + " ".join(rng.choice(words) for _ in range(16)) + f" #{rng.randrange(10**6)}" for i in range(n)]
        return user(f"[{name} {nonce}]\n" + "\n".join(lines) + "\n\nWhich word ends line 500? Reply with one word.")

    def call(s, variant: str, stream_id: int, i: int, messages: list) -> dict:
        if spent[0] + 3.2e4 > budget:
            return {}
        if variant != "cookies":
            s.cookies.clear()
        payload = {"model": MODEL, "messages": messages, "max_tokens": 1, **SAMPLING, **NO_THINK}
        payload |= {"user": f"cmpe586-affinity-{stream_id}"} if variant == "user" else {}
        headers = {"X-Request-ID": str(uuid.uuid4())} if variant == "portal" else {}
        try:
            with evren_slot() as waited:
                t0 = time.time()
                r = s.post(f"{base}/chat/completions", json=payload, headers=headers, timeout=600)
        except requests.RequestException as e:
            return log({"probe": f"{tag}:{variant}", "stream": stream_id, "i": i, "t": t0, "error": str(e)[:300]})
        hdrs = {k.lower(): (hashlib.sha256(v.encode()).hexdigest()[:12] if k.lower() == "set-cookie" else v)
                for k, v in r.headers.items()}
        rec = {"probe": f"{tag}:{variant}", "stream": stream_id, "i": i, "t": t0, "status": r.status_code,
               "latency_s": round(time.time() - t0, 2), "slot_wait_s": round(waited, 1), "headers": hdrs}
        if r.status_code != 200:
            return log(rec | {"error": r.text[:500]})
        usage = r.json().get("usage") or {}
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        quota = usage.get("prompt_tokens", 0) - cached + usage.get("completion_tokens", 0) + 0.03 * cached
        spent[0] += quota
        return log(rec | {"prompt_tokens": usage.get("prompt_tokens"), "cached_tokens": cached, "quota": round(quota),
                          "evren": usage.get("evren"), "model": r.json().get("model")})

    def run(variant: str, stream_id: int, n: int) -> list:
        s = requests.Session()
        s.headers.update(session.headers)
        s.trust_env = session.trust_env
        messages, recs = prompt(f"{variant}-{stream_id}", 700 if grow else 1000), []
        for i in range(n):
            recs.append(call(s, variant, stream_id, i, messages))
            if grow:  # like the agent: the reply and a new observation are appended, the prefix stays
                messages = [*messages, {"role": "assistant", "content": f"Noted part {i}."},
                            *prompt(f"{variant}-{stream_id}-{i}", 55)]
            time.sleep(2)
        return recs

    if grow:
        streams = [(v, k) for v in ("none", "user") for k in range(4)]
        with ThreadPoolExecutor(8) as pool:
            out = list(pool.map(lambda vk: run(*vk, 12), streams))
        results = {v: [r for (w, _), rs in zip(streams, out) if w == v for r in rs] for v in ("none", "user")}
    else:
        results = {v: run(v, 0, 10) for v in ("none", "user", "portal", "cookies")}
        with ThreadPoolExecutor(8) as pool:
            results["conc8"] = [r for rs in pool.map(lambda k: run("conc8", k, 4), range(8)) for r in rs]
    for variant, recs in results.items():
        ok = [r for r in recs if r.get("prompt_tokens")]
        repeats = [r for r in ok if r["i"] > 0]
        miss = [r for r in repeats if r["cached_tokens"] < 0.5 * r["prompt_tokens"]]
        print(json.dumps({"variant": variant, "calls": len(recs), "ok": len(ok), "repeat_misses": f"{len(miss)}/{len(repeats)}",
                          "cached_frac": [round(r["cached_tokens"] / r["prompt_tokens"], 2) for r in ok],
                          "latency_s": [r["latency_s"] for r in ok], "quota": round(sum(r["quota"] for r in ok)),
                          "errors": [r.get("error", "")[:120] for r in recs if r and "error" in r]}))
    every = [r for recs in results.values() for r in recs if r.get("headers")]
    varying = {k: sorted({r["headers"].get(k, "-") for r in every})[:12] for k in {k for r in every for k in r["headers"]}
               if len({r["headers"].get(k, "-") for r in every}) > 1 and k not in ("date", "x-request-id")}
    print(json.dumps({"header_names": sorted({k for r in every for k in r["headers"]}), "varying": varying,
                      "evren_usage_keys": sorted({k for r in every for k in (r.get("evren") or {})}),
                      "spent": round(spent[0])}, indent=1)[:6000])


def growth():
    affinity(grow=True, budget=0.95e6)  # the rest of the 1.5M probe budget (affinity used 0.51M on 11-03)


def limit():
    """Non-streamed on purpose: ~16-20K output tokens also test whether a ~15-minute request survives the gateway."""
    q = user("Count from 1 to 5000, one number per line. Output only the numbers.")
    show(chat("limit:max_tokens=20000", q, max_tokens=20000, **SAMPLING, **NO_THINK), "usage", "finish_reason", "error")


def longcall():
    q = user("Count from 1 to 1500, one number per line. Output only the numbers.")
    show(chat("longcall:non-streamed", q, max_tokens=8000, **SAMPLING, **NO_THINK), "usage", "finish_reason", "error")


def speed():
    q = user("Write a detailed essay of about 1500 words on the history of computing, from the abacus to cloud computing.")
    with evren_slot():
        show(stream("speed:essay", q, max_tokens=2500, **SAMPLING, **NO_THINK),
             "usage", "finish_reason", "ttft_s", "decode_s", "tok_s", "hour_tsi", "ratelimit", "error")


if __name__ == "__main__":
    globals()[sys.argv[1]]()
