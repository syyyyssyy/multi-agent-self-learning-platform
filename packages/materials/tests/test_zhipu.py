from base64 import b64decode
from io import BytesIO
import json
from urllib.error import HTTPError

from multimodal_plugin import GLMFlashAnalyzer, ImageContext, Recognition
from multimodal_plugin.vision import VisualEvidence


def test_glm_flash_request_and_error_keep_ocr(monkeypatch, tmp_path):
    monkeypatch.setenv("ZHIPUAI_API_KEY", "test-key")
    monkeypatch.setattr(
        "multimodal_plugin.vision.recognize_text", lambda png: (Recognition(text="A"),)
    )
    analyzer = GLMFlashAnalyzer()
    png = b"fixture image"
    context = ImageContext("course", "slides", "embedded", page=2)

    def open_request(request, *, timeout):
        assert request.get_method() == "POST"
        assert (
            request.full_url == "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        )
        assert request.get_header("Authorization") == "Bearer test-key"
        assert timeout == 30
        payload = json.loads(request.data)
        assert payload["model"] == "glm-4.6v-flash"
        assert payload["thinking"] == {"type": "disabled"}
        assert (
            b64decode(payload["messages"][0]["content"][0]["image_url"]["url"]) == png
        )
        return BytesIO(
            json.dumps({"choices": [{"message": {"content": "箭头从左到右"}}]}).encode()
        )

    monkeypatch.setattr(analyzer._opener, "open", open_request)
    evidence = VisualEvidence(tmp_path, analyzer)
    _, rows = evidence.analyze(png, context)
    assert [(method, row.model) for method, row in rows] == [
        ("ocr", None),
        ("visual", "glm-4.6v-flash"),
    ]

    def rate_limit(request, *, timeout):
        raise HTTPError(request.full_url, 429, "rate limited", None, BytesIO())

    monkeypatch.setattr(analyzer._opener, "open", rate_limit)
    _, rows = evidence.analyze(png, context)
    assert [method for method, _ in rows] == ["ocr"]
    assert evidence.issues[-1].code == "visual_rate_limited"
    assert evidence.issues[-1].page == 2


def test_qwen_uses_its_own_endpoint_and_key(monkeypatch):
    analyzer = GLMFlashAnalyzer("image-key", provider="qwen")
    def send(request, timeout):
        assert request.full_url == "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
        assert request.get_header("Authorization") == "Bearer image-key"
        body = json.loads(request.data)
        assert body["messages"][0]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
        assert "thinking" not in body
        return BytesIO(b'{"choices":[{"message":{"content":"diagram"}}]}')
    monkeypatch.setattr(analyzer._opener, "open", send)
    assert analyzer(b"png", None).model == "qwen-vl-plus"
