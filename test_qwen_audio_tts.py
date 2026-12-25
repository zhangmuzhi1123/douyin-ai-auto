"""One-request, isolated Qwen Audio 3.1 TTS audition. No fallback or automatic retries."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

MODEL = "qwen-audio-3.1-tts-next"
TEXT = "一骑红尘妃子笑，无人知是荔枝来。杨贵妃吃的荔枝，究竟从哪里运来？"
PROMPT = (
    "生成约10秒的纯人声中文历史纪录片解说。原创虚构的成年男性声音，"
    "标准中国大陆普通话，中低音，清晰自然，真实讲述，诗句略有韵律，"
    "后半句带一点悬念与提问语气。正常语速，切勿吟唱，"
    "不要配乐、音效、环境声、附加台词或旁白以外的任何声音。"
    "只说以下文字，一遍且不增删：" + TEXT
)
OUT = Path("qwen_tts_test_output") / "modian_qwen_tts_audition.wav"
MAX_BYTES = 24 * 1024 * 1024

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def endpoint(workspace):
    if workspace:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,100}", workspace):
            raise ValueError("Invalid workspace ID.")
        base = f"https://{workspace}.cn-beijing.maas.aliyuncs.com/api/v1"
    else:
        base = "https://dashscope.aliyuncs.com/api/v1"
    return base + "/services/audio/tts/SpeechSynthesizer"

def payload():
    return {"model": MODEL, "input": {
        "text_prompt": PROMPT, "format": "wav", "sample_rate": 24000,
        "channels": 1, "volume": 50, "rate": 1.0,
    }}

def safe_code(value):
    s = str(value or "")
    return s if re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", s) else "unknown"

def request_audio(key, workspace):
    req = Request(endpoint(workspace),
        data=json.dumps(payload(), ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "X-DashScope-SSE": "disable"}, method="POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=240) as response:
            raw = response.read(2 * 1024 * 1024)
        data = json.loads(raw)
    except HTTPError as exc:
        try:
            err = json.loads(exc.read(65536))
        except (ValueError, OSError):
            err = {}
        raise RuntimeError(
            f"HTTP {exc.code}; API code={safe_code(err.get('code'))}; "
            f"request_id={safe_code(err.get('request_id'))}. No retry."
        ) from None
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        raise RuntimeError("Generation response failed or was uncertain. No retry.") from None
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected response. No retry.")
    if data.get("code") not in (None, "", 0, "0", "Success"):
        raise RuntimeError(f"API code={safe_code(data.get('code'))}; "
                           f"request_id={safe_code(data.get('request_id'))}. No retry.")
    output = data.get("output") or {}
    audio = output.get("audio") or {}
    url = audio.get("url")
    if not isinstance(url, str) or urlsplit(url).scheme != "https":
        raise RuntimeError("No HTTPS audio URL received. No retry.")
    print("Generation returned audio; request_id=" + safe_code(data.get("request_id")))
    return url

def save_audio(url, target):
    # The signed result URL is downloaded without forwarding the API key.
    try:
        with build_opener(NoRedirect()).open(Request(url, method="GET"), timeout=90) as response:
            blob = response.read(MAX_BYTES + 1)
    except (HTTPError, URLError, OSError, TimeoutError):
        raise RuntimeError("Audio download failed. Do not resubmit generation automatically.") from None
    if len(blob) < 44 or len(blob) > MAX_BYTES or blob[:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise RuntimeError("Unexpected or oversized WAV payload. No regeneration.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    print(f"Saved WAV: {len(blob)} bytes")

def main():
    key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    workspace = os.environ.get("DASHSCOPE_WORKSPACE_ID", "").strip()
    if not key:
        raise RuntimeError("DASHSCOPE_API_KEY secret is not configured.")
    print("Model:", MODEL)
    print("Region: China mainland; endpoint:", "workspace" if workspace else "standard")
    print("One generation request only; no automatic fallback, polling, or retry.")
    save_audio(request_audio(key, workspace), OUT)

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
