#!/usr/bin/env python3
"""Ask Gemini what card is in a picture. Returns {"name":..., "number":...}.

Optional cloud helper. The main identification pipeline uses spoken names and
artwork fingerprints. Without a key this helper returns None for local fallback.
Cloud calls require your own account and may incur charges outside provider quotas.
"""
import base64, io, json, os, pathlib, subprocess, time

HERE = pathlib.Path(__file__).parent
CACHE = HERE / "vision_cache.json"
MODEL = "gemini-2.5-flash-lite"
URL = (f"https://generativelanguage.googleapis.com/v1beta/models/"
       f"{MODEL}:generateContent")

PROMPT = (
    "This is a Pokemon trading card, possibly upside down or blurry. "
    "Reply with ONLY a JSON object, no markdown fence:\n"
    '{"name": "<the card name printed at the top, exactly>", '
    '"number": "<the collector number printed at the bottom, like 121/202>"}\n'
    'Use null for anything you genuinely cannot read. Do not guess.')


def key():
    """Read an optional key from the process environment."""
    return os.environ.get("GEMINI_KEY") or None


def _cache():
    return json.loads(CACHE.read_text()) if CACHE.exists() else {}


def _post(k, b64):
    body = json.dumps({
        "contents": [{"parts": [{"text": PROMPT},
                                {"inline_data": {"mime_type": "image/jpeg",
                                                 "data": b64}}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    })
    # curl, like build_ref.py: it is already proven here and handles TLS quirks.
    # 429/503 are normal on the free tier under load, so back off and retry.
    for attempt in range(5):
        r = subprocess.run(
            ["curl", "-s", "--max-time", "90", "-X", "POST", URL,
             "-H", "content-type: application/json",
             "-H", f"x-goog-api-key: {k}", "-d", "@-"],
            input=body.encode(), capture_output=True)
        try:
            out = json.loads(r.stdout)
        except json.JSONDecodeError:
            time.sleep(2 ** attempt)
            continue
        if "candidates" in out:
            return out["candidates"][0]["content"]["parts"][0]["text"]
        time.sleep(2 ** attempt)      # rate limited or overloaded
    return ""      # "" = the call failed. None would look like "unreadable".


def read(img, fp):
    """img: PIL image of one card. fp: its dHash, used as the cache key."""
    c = _cache()
    hit = c.get(str(fp))
    if hit is not None:
        return hit

    k = key()
    if not k:
        return None                   # caller falls back to OCR

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=85)
    txt = _post(k, base64.b64encode(buf.getvalue()).decode())
    if txt == "":
        return None    # API failure, NOT an answer. Caching it would bake in
                       # a quota blip as a permanent "cannot read this card".
    try:
        got = json.loads(txt)
        ans = {"name": got.get("name"), "number": got.get("number")}
    except (json.JSONDecodeError, TypeError, AttributeError):
        ans = {"name": None, "number": None}

    c[str(fp)] = ans
    CACHE.write_text(json.dumps(c, indent=1))
    return ans
