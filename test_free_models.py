#!/usr/bin/env python3
"""Offline tests for free_models.py and its generate.py integration.

No network, no real keys: urllib.request.urlopen is mocked throughout.
Run: python -m unittest test_free_models -v
"""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import free_models


class FakeResponse:
    def __init__(self, body, content_type="application/json"):
        self._body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.headers = {"Content-Type": content_type}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def chat_body(text, model="glm-4.7-flash"):
    return json.dumps(
        {
            "model": model,
            "choices": [
                {"message": {"content": text}, "finish_reason": "stop"}
            ],
        }
    )


def http_error(code, body=b"error"):
    return urllib.error.HTTPError("https://example.invalid", code, "err", {}, io.BytesIO(body))


MESSAGES = [{"role": "user", "content": "写一段旁白"}]
CLEAN_ENV = {
    k: ""
    for k in (
        "ZHIPU_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY",
        "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "DOUBAO_API_KEY",
        "TEXT_PROVIDER_ORDER",
    )
}


class FreeModelsTest(unittest.TestCase):
    def setUp(self):
        free_models.reset_quota_state()

    def env(self, **extra):
        merged = dict(CLEAN_ENV)
        merged.update(extra)
        return patch.dict(os.environ, merged)

    def test_no_keys_no_candidates(self):
        with self.env():
            self.assertEqual(free_models.available_text_providers(), [])
            self.assertEqual(list(free_models.chat_candidates(MESSAGES)), [])
            self.assertEqual(free_models.chat(MESSAGES), (None, ""))

    def test_zhipu_first_and_payload_shape(self):
        seen = {}

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["payload"] = json.loads(req.data.decode("utf-8"))
            seen["auth"] = req.headers.get("Authorization")
            return FakeResponse(chat_body("这是一段足够长的中文旁白。" * 10))

        with self.env(ZHIPU_API_KEY="zk", OPENROUTER_API_KEY="ok"):
            with patch("urllib.request.urlopen", fake_urlopen):
                provider, text = free_models.chat(MESSAGES, temperature=1.8)
        self.assertEqual(provider, "zhipu")
        self.assertIn("中文旁白", text)
        self.assertEqual(
            seen["url"], "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        )
        self.assertEqual(seen["payload"]["model"], "glm-4.7-flash")
        # GLM temperature ceiling is 1.0, thinking disabled for copywriting.
        self.assertEqual(seen["payload"]["temperature"], 1.0)
        self.assertEqual(seen["payload"]["thinking"], {"type": "disabled"})
        self.assertEqual(seen["auth"], "Bearer zk")

    def test_429_falls_through_to_openrouter_free_router(self):
        urls = []

        def fake_urlopen(req, timeout=None):
            urls.append(req.full_url)
            if "bigmodel" in req.full_url:
                raise http_error(429, b"rate limited")
            payload = json.loads(req.data.decode("utf-8"))
            self.assertEqual(payload["model"], "openrouter/free")
            return FakeResponse(chat_body("备用通道的中文旁白。" * 10, "some/free-model"))

        with self.env(ZHIPU_API_KEY="zk", OPENROUTER_API_KEY="ok"):
            with patch("urllib.request.urlopen", fake_urlopen):
                provider, text = free_models.chat(MESSAGES)
                # Zhipu is now exhausted for this run: second call skips it.
                provider2, _ = free_models.chat(MESSAGES)
        self.assertEqual(provider, "openrouter")
        self.assertEqual(provider2, "openrouter")
        # 429 now gets two backoff retries before falling through.
        self.assertEqual(sum("bigmodel" in u for u in urls), 3)

    def test_per_run_cap(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            calls.append(req.full_url)
            return FakeResponse(chat_body("中文旁白内容。" * 10))

        with self.env(OPENROUTER_API_KEY="ok", OPENROUTER_LIMIT="2"):
            with patch("urllib.request.urlopen", fake_urlopen):
                results = [free_models.chat(MESSAGES)[0] for _ in range(3)]
        self.assertEqual(results, ["openrouter", "openrouter", None])
        self.assertEqual(len(calls), 2)

    def test_provider_order_env(self):
        def fake_urlopen(req, timeout=None):
            return FakeResponse(chat_body("豆包旁白。" * 10, "doubao"))

        with self.env(
            ZHIPU_API_KEY="zk", DOUBAO_API_KEY="dk",
            TEXT_PROVIDER_ORDER="doubao,zhipu",
        ):
            with patch("urllib.request.urlopen", fake_urlopen):
                provider, _ = free_models.chat(MESSAGES)
        self.assertEqual(provider, "doubao")

    def test_zhipu_image_downloads_url(self):
        def fake_urlopen(req, timeout=None):
            if req.get_method() == "POST":
                payload = json.loads(req.data.decode("utf-8"))
                self.assertEqual(payload["model"], "cogview-3-flash")
                self.assertEqual(payload["size"], "768x1344")
                return FakeResponse(
                    json.dumps({"data": [{"url": "https://img.example/x.jpg"}]})
                )
            return FakeResponse(b"\xff\xd8" + b"x" * 20000, "image/jpeg")

        with self.env(ZHIPU_API_KEY="zk"):
            with patch("urllib.request.urlopen", fake_urlopen):
                raw = free_models.zhipu_image("deep sea jellyfish")
        self.assertTrue(raw.startswith(b"\xff\xd8"))

    def test_zhipu_image_no_key(self):
        with self.env():
            self.assertIsNone(free_models.zhipu_image("anything"))

    def test_zhipu_video_submit_poll_download(self):
        polls = {"n": 0}

        def fake_urlopen(req, timeout=None):
            if req.full_url.endswith("/videos/generations"):
                payload = json.loads(req.data.decode("utf-8"))
                self.assertEqual(payload["model"], "cogvideox-flash")
                self.assertEqual(payload["size"], "1080x1920")
                self.assertNotIn("duration", payload)  # flash has no duration
                return FakeResponse(json.dumps({"id": "task-1", "task_status": "PROCESSING"}))
            if "/async-result/" in req.full_url:
                polls["n"] += 1
                if polls["n"] < 2:
                    return FakeResponse(json.dumps({"task_status": "PROCESSING"}))
                return FakeResponse(
                    json.dumps(
                        {
                            "task_status": "SUCCESS",
                            "video_result": [{"url": "https://vid.example/x.mp4"}],
                        }
                    )
                )
            return FakeResponse(b"\x00" * 60000, "video/mp4")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "clip.mp4"
            with self.env(ZHIPU_API_KEY="zk", AI_VIDEO_POLL_SECONDS="2"):
                with patch("urllib.request.urlopen", fake_urlopen), patch(
                    "free_models.time.sleep", lambda s: None
                ):
                    ok = free_models.zhipu_video("jellyfish drifting", out)
            self.assertTrue(ok)
            self.assertEqual(out.stat().st_size, 60000)

    def test_zhipu_video_failure_returns_false(self):
        def fake_urlopen(req, timeout=None):
            if req.full_url.endswith("/videos/generations"):
                return FakeResponse(json.dumps({"id": "task-2"}))
            return FakeResponse(json.dumps({"task_status": "FAIL"}))

        with tempfile.TemporaryDirectory() as tmp:
            with self.env(ZHIPU_API_KEY="zk", AI_VIDEO_POLL_SECONDS="2"):
                with patch("urllib.request.urlopen", fake_urlopen), patch(
                    "free_models.time.sleep", lambda s: None
                ):
                    ok = free_models.zhipu_video("x", Path(tmp) / "c.mp4")
        self.assertFalse(ok)


class MakeStoryIntegrationTest(unittest.TestCase):
    def setUp(self):
        free_models.reset_quota_state()

    def test_unusable_candidate_falls_to_next_provider(self):
        import generate

        good = "在漆黑的深海里，有些生命不需要阳光，也能点亮自己的身体。" * 4
        fake_candidates = iter([("zhipu", "too short"), ("groq", good)])
        with patch.object(
            generate.free_models, "chat_candidates", lambda m, temperature=0.65: fake_candidates
        ), patch.object(
            generate.free_models, "available_text_providers", lambda: ["zhipu", "groq"]
        ):
            script = generate.make_story("深海发光生物")
        self.assertGreaterEqual(len(script), 100)
        self.assertIn("深海", script)

    def test_no_providers_uses_curated_fallback(self):
        import generate

        with patch.object(
            generate.free_models, "chat_candidates", lambda m, temperature=0.65: iter(())
        ), patch.object(
            generate.free_models, "available_text_providers", lambda: []
        ):
            script = generate.make_story("宇宙深空探索")
        self.assertEqual(script, generate.FALLBACKS["宇宙深空探索"])


if __name__ == "__main__":
    unittest.main()
