#!/usr/bin/env python3
"""Free-model provider layer for douyin-ai-auto.

One small stdlib-only module that routes text / image / video generation
through free-tier APIs, in priority order, skipping any provider whose
API key is not configured:

  text : Zhipu GLM-4.7-Flash -> OpenRouter free router -> Groq
         -> Cloudflare Workers AI -> Doubao (Volcengine Ark, existing)
  image: Zhipu CogView-3-Flash (Cloudflare Flux stays in generate.py)
  video: Zhipu CogVideoX-Flash (async submit + poll, 1080x1920)

Keys come from environment variables only (GitHub Actions Secrets in CI).
Nothing here logs a key. Per-run call caps keep a single Actions run from
burning a whole day of free quota; a provider that answers 429 is marked
exhausted for the rest of the run and the chain moves on.

API shapes verified against official docs on 2026-12-24:
  Zhipu      https://docs.bigmodel.cn  (model ids are lowercase)
  OpenRouter https://openrouter.ai/docs (free models: 20/min, 50/day
             before any credit purchase; "openrouter/free" router)
  Groq       https://console.groq.com/docs (OpenAI-compatible)
  Cloudflare https://developers.cloudflare.com/workers-ai
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "DouyinAIAuto/free-models"


def log(msg):
    print(f"[free-models] {msg}", flush=True)


def _env(name, default=""):
    return (os.getenv(name) or default).strip()


def _env_int(name, default):
    try:
        return int(_env(name) or default)
    except ValueError:
        return default


# --------------------------------------------------------------------------
# Per-run quota guard
# --------------------------------------------------------------------------
_calls = {}
_exhausted = set()


def reset_quota_state():
    """Clear per-run counters (used by tests)."""
    _calls.clear()
    _exhausted.clear()


def _quota_ok(provider, cap):
    if provider in _exhausted:
        return False
    return _calls.get(provider, 0) < cap


def _quota_use(provider):
    _calls[provider] = _calls.get(provider, 0) + 1


# --------------------------------------------------------------------------
# HTTP helpers (stdlib only; tests mock urllib.request.urlopen)
# --------------------------------------------------------------------------
def _request_json(url, payload=None, headers=None, timeout=85):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": UA, **(headers or {})},
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


class ProviderError(Exception):
    def __init__(self, provider, message, status=None):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status = status


def _call_with_retry(provider, fn):
    """Run fn(); retry on 5xx/network errors and transient 429s.

    Free tiers (esp. Zhipu) return 429 under load even with quota left,
    so 429 gets two backoff retries before the provider is marked
    exhausted for this run (free quota protection).
    """
    for attempt in range(3):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "ignore")[:300]
            except Exception:
                pass
            if e.code == 429:
                if attempt < 2:
                    wait = 20 * (attempt + 1)
                    log(f"{provider} HTTP 429 (attempt {attempt + 1}/3), retry in {wait}s: {body}")
                    time.sleep(wait)
                    continue
                _exhausted.add(provider)
                raise ProviderError(provider, f"HTTP 429 rate/quota limit: {body}", 429)
            if e.code in (400, 401, 403, 404):
                raise ProviderError(provider, f"HTTP {e.code}: {body}", e.code)
            log(f"{provider} HTTP {e.code} (attempt {attempt + 1}/3): {body}")
            if attempt == 2:
                raise ProviderError(provider, f"HTTP {e.code}: {body}", e.code)
        except ProviderError:
            raise
        except Exception as e:  # network, timeout, bad JSON, ...
            log(f"{provider} {type(e).__name__}: {e} (attempt {attempt + 1}/3)")
            if attempt == 2:
                raise ProviderError(provider, f"{type(e).__name__}: {e}")
        time.sleep(3)


# --------------------------------------------------------------------------
# Text providers (all OpenAI-shaped chat/completions)
# --------------------------------------------------------------------------
def _text_providers():
    """Build provider specs from the current environment.

    A provider with no key is returned with key='' and skipped by callers,
    so registering one platform at a time works.
    """
    cf_account = _env("CLOUDFLARE_ACCOUNT_ID")
    return {
        "bailian": {
            "key": _env("DASHSCOPE_API_KEY"),
            "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            # Alibaba Bailian free quota: 1M tokens per model, free-tier-only
            # stop prevents billing. DeepSeek flash for routine copy.
            "model": _env("BAILIAN_TEXT_MODEL", "deepseek-v4.1-flash"),
            "max_tokens": _env_int("BAILIAN_MAX_TOKENS", 2048),
            "cap": _env_int("BAILIAN_LIMIT", 100),
            "temperature_max": 2.0,
            "extra": {},
        },
        "zhipu": {
            "key": _env("ZHIPU_API_KEY"),
            "url": _env("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
            + "/chat/completions",
            "model": _env("ZHIPU_TEXT_MODEL", "glm-4.7-flash"),
            "max_tokens": _env_int("ZHIPU_TEXT_MAX_TOKENS", 2048),
            "cap": _env_int("ZHIPU_TEXT_LIMIT", 100),
            # GLM temperature range is [0, 1]; thinking off for copywriting.
            "temperature_max": 1.0,
            "extra": {"thinking": {"type": "disabled"}},
        },
        "openrouter": {
            "key": _env("OPENROUTER_API_KEY"),
            "url": "https://openrouter.ai/api/v1/chat/completions",
            # Free Models Router: picks a currently-available :free model,
            # so the pipeline survives free-model rotation. Never put paid
            # models in a fallback list here or a 429 could start billing.
            "model": _env("OPENROUTER_MODEL", "openrouter/free"),
            "max_tokens": _env_int("OPENROUTER_MAX_TOKENS", 2048),
            # Free tier is 50 requests/day before any credit purchase.
            "cap": _env_int("OPENROUTER_LIMIT", 45),
            "temperature_max": 2.0,
            "extra": {},
            "headers": {"X-Title": "DouyinAIAuto"},
        },
        "groq": {
            "key": _env("GROQ_API_KEY"),
            "url": "https://api.groq.com/openai/v1/chat/completions",
            "model": _env("GROQ_MODEL", "openai/gpt-oss-120b"),
            "max_tokens": _env_int("GROQ_MAX_TOKENS", 2048),
            # Conservative cap; exact free-tier limits were not fully
            # verifiable from public docs (see FREE_MODELS.md).
            "cap": _env_int("GROQ_LIMIT", 90),
            "temperature_max": 2.0,
            "extra": {},
        },
        "cloudflare": {
            "key": _env("CLOUDFLARE_API_TOKEN") if cf_account else "",
            "url": (
                f"https://api.cloudflare.com/client/v4/accounts/{cf_account}"
                "/ai/v1/chat/completions"
            ),
            "model": _env("CF_TEXT_MODEL", "@cf/meta/llama-3.1-8b-instruct-fast"),
            "max_tokens": _env_int("CF_TEXT_MAX_TOKENS", 1024),
            "cap": _env_int("CF_TEXT_LIMIT", 50),
            "temperature_max": 2.0,
            "extra": {},
        },
        "doubao": {
            "key": _env("DOUBAO_API_KEY"),
            "url": _env(
                "DOUBAO_BASE_URL",
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
            ),
            "model": _env("DOUBAO_MODEL", "doubao-seed-2-2-turbo-261215"),
            # Reasoning model: needs a large budget or content comes back
            # empty with finish_reason=length (observed in generate.py).
            "max_tokens": _env_int("DOUBAO_MAX_TOKENS", 5000),
            "cap": _env_int("DOUBAO_LIMIT", 20),
            "temperature_max": 2.0,
            "extra": {},
        },
    }


def text_provider_order():
    raw = _env("TEXT_PROVIDER_ORDER", "bailian,zhipu,openrouter,groq,cloudflare,doubao")
    return [name.strip() for name in raw.split(",") if name.strip()]


def available_text_providers():
    specs = _text_providers()
    return [name for name in text_provider_order() if specs.get(name, {}).get("key")]


def _extract_content(data):
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    if isinstance(content, list):
        content = "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        )
    if not isinstance(content, str):
        raise ValueError("unexpected content type")
    return content.strip(), choice.get("finish_reason")


def chat_candidates(messages, temperature=0.65):
    """Yield (provider, text) for each configured provider that answers.

    Providers are tried in TEXT_PROVIDER_ORDER; missing keys, quota caps
    and failures are logged and skipped. The caller validates the text
    (length, language, ...) and stops at the first acceptable candidate;
    if the caller keeps iterating, the next provider is tried.
    """
    specs = _text_providers()
    for name in text_provider_order():
        spec = specs.get(name)
        if not spec:
            log(f"unknown text provider in TEXT_PROVIDER_ORDER: {name}")
            continue
        if not spec["key"]:
            log(f"{name}: no API key configured, skip")
            continue
        if not _quota_ok(name, spec["cap"]):
            log(f"{name}: per-run cap {spec['cap']} reached or exhausted, skip")
            continue
        payload = {
            "model": spec["model"],
            "messages": messages,
            "temperature": max(0.0, min(temperature, spec["temperature_max"])),
            "max_tokens": spec["max_tokens"],
            **spec["extra"],
        }
        headers = {"Authorization": "Bearer " + spec["key"], **spec.get("headers", {})}
        started = time.time()
        try:
            _quota_use(name)
            data = _call_with_retry(
                name,
                lambda: _request_json(spec["url"], payload, headers, timeout=85),
            )
            text, finish = _extract_content(data)
            if not text:
                raise ProviderError(name, f"empty content, finish_reason={finish}")
            log(
                f"{name} text ok in {time.time() - started:.1f}s "
                f"model={data.get('model', spec['model'])} chars={len(text)}"
            )
            yield name, text
        except ProviderError as e:
            log(f"{name} text failed: {e}")


def chat(messages, temperature=0.65):
    """First successful text response as (provider, text), or (None, '')."""
    for provider, text in chat_candidates(messages, temperature):
        return provider, text
    return None, ""


# --------------------------------------------------------------------------
# Zhipu image generation (CogView-3-Flash, free)
# --------------------------------------------------------------------------
def zhipu_available():
    return bool(_env("ZHIPU_API_KEY"))


def zhipu_image(prompt):
    """Generate one image with CogView-3-Flash; return bytes or None."""
    key = _env("ZHIPU_API_KEY")
    if not key:
        return None
    cap = _env_int("ZHIPU_IMAGE_LIMIT", 20)
    if not _quota_ok("zhipu-image", cap):
        log("zhipu-image: per-run cap reached or exhausted, skip")
        return None
    payload = {
        "model": _env("ZHIPU_IMAGE_MODEL", "cogview-3-flash"),
        "prompt": prompt,
        # Vertical sizes supported: 768x1344 / 720x1440 (no 1080x1920);
        # generate.py scales/crops to 1080x1920 with FFmpeg.
        "size": _env("ZHIPU_IMAGE_SIZE", "768x1344"),
        "quality": "standard",
    }
    url = _env("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4") + "/images/generations"
    try:
        _quota_use("zhipu-image")
        data = _call_with_retry(
            "zhipu-image",
            lambda: _request_json(
                url, payload, {"Authorization": "Bearer " + key}, timeout=120
            ),
        )
        image_url = ((data.get("data") or [{}])[0]).get("url")
        if not image_url:
            raise ProviderError("zhipu-image", f"no image url in response: {str(data)[:200]}")
        raw = _download(image_url, timeout=120)
        if len(raw) < 10000:
            raise ProviderError("zhipu-image", f"image too small: {len(raw)} bytes")
        log(f"zhipu-image ok: {len(raw)} bytes")
        return raw
    except ProviderError as e:
        log(f"zhipu-image failed: {e}")
        return None


# --------------------------------------------------------------------------
# Zhipu video generation (CogVideoX-Flash, free, async)
# --------------------------------------------------------------------------
def zhipu_video(prompt, out_path):
    """Generate one vertical clip with CogVideoX-Flash.

    Submits the async task, polls until SUCCESS/FAIL/timeout and writes
    the mp4 to out_path. Returns True on success. Note: the flash model
    has no duration parameter; output length is whatever the API returns
    and generate.py loops/trims it to the scene length.
    """
    key = _env("ZHIPU_API_KEY")
    if not key:
        return False
    cap = _env_int("ZHIPU_VIDEO_LIMIT", 7)
    if not _quota_ok("zhipu-video", cap):
        log("zhipu-video: per-run cap reached or exhausted, skip")
        return False
    base = _env("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
    payload = {
        "model": _env("ZHIPU_VIDEO_MODEL", "cogvideox-flash"),
        "prompt": prompt[:500],
        "size": _env("ZHIPU_VIDEO_SIZE", "1080x1920"),
        "fps": 30,
        "quality": "speed",
        "with_audio": False,
    }
    headers = {"Authorization": "Bearer " + key}
    try:
        _quota_use("zhipu-video")
        submitted = _call_with_retry(
            "zhipu-video",
            lambda: _request_json(base + "/videos/generations", payload, headers, timeout=60),
        )
        task_id = submitted.get("id")
        if not task_id:
            raise ProviderError("zhipu-video", f"no task id: {str(submitted)[:200]}")
        log(f"zhipu-video task submitted: {task_id}")
        timeout = _env_int("AI_VIDEO_TIMEOUT", 600)
        interval = max(2, _env_int("AI_VIDEO_POLL_SECONDS", 10))
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(interval)
            result = _request_json(
                f"{base}/async-result/{task_id}", None, headers, timeout=60
            )
            status = result.get("task_status")
            if status == "SUCCESS":
                video_url = ((result.get("video_result") or [{}])[0]).get("url")
                if not video_url:
                    raise ProviderError("zhipu-video", "SUCCESS but no video url")
                raw = _download(video_url, timeout=300)
                if len(raw) < 50000:
                    raise ProviderError("zhipu-video", f"video too small: {len(raw)} bytes")
                Path(out_path).write_bytes(raw)
                log(f"zhipu-video ok: {len(raw)} bytes -> {out_path}")
                return True
            if status == "FAIL":
                raise ProviderError("zhipu-video", f"task failed: {str(result)[:300]}")
            log(f"zhipu-video task {task_id}: {status}")
        raise ProviderError("zhipu-video", f"poll timeout after {timeout}s")
    except ProviderError as e:
        log(f"zhipu-video failed: {e}")
        return False
