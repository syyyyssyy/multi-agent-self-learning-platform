"""ChatECNU by default, with an explicit OpenAI-compatible override."""
import asyncio
import json
import os
from threading import BoundedSemaphore
from contextvars import ContextVar
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

ECNU_BASE = "https://chat.ecnu.edu.cn/open/api/v1"
_limit = BoundedSemaphore(max(1, int(os.getenv("STUDY_MODEL_CONCURRENCY", "4"))))
generation = ContextVar("generation", default=None)
PROVIDERS = {
    "ecnu-plus": ECNU_BASE, "ecnu-max": ECNU_BASE,
    "qwen-plus": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "glm-4-flash": "https://open.bigmodel.cn/api/paas/v4",
}


def settings():
    selected = generation.get()
    if selected is not None:
        model, key = selected["provider"], selected["key"]
        if model not in PROVIDERS or not key or not key.isascii() or not key.isprintable():
            raise ValueError("请检查生成模型配置")
        return PROVIDERS[model], model, key
    base = os.getenv("STUDY_BASE_URL", ECNU_BASE).strip().rstrip("/")
    model = os.getenv("STUDY_MODEL", "").strip()
    key = os.getenv("STUDY_API_KEY", "").strip()
    if base == ECNU_BASE:
        model = model or "ecnu-plus"
        if model not in ("ecnu-plus", "ecnu-max"):
            raise ValueError("教师对话请选择 ecnu-plus 或 ecnu-max")
        school_key = os.getenv("ECNU_CHAT_API_KEY", "").strip()
        key = (key if os.getenv("STUDY_BASE_URL") else "") or school_key
        if not key:
            raise ValueError("请设置 ECNU_CHAT_API_KEY，重新打开终端后再试")
    if not all((base, model, key)):
        raise ValueError("请设置 STUDY_BASE_URL、STUDY_MODEL、STUDY_API_KEY")
    url = urlsplit(base)
    if not url.hostname or url.username or url.query or url.fragment or not (
        url.scheme == "https" or
        (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))
    ):
        raise ValueError("请使用 HTTPS 模型服务或本地回环地址")
    return base, model, key


def request(system, context):
    import ssl
    from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    base, model, key = settings()
    payload = {"model": model, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)}
    ]}
    if base == ECNU_BASE or generation.get() is not None:
        payload["response_format"] = {"type": "json_object"}
        payload["max_tokens"] = 1600
    if base == ECNU_BASE:
        payload["thinking"] = {"type": "disabled"}
    req = Request(base + "/chat/completions", json.dumps(payload).encode(),
                  {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    # Keep certificate and hostname verification without writing TLS session keys.
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_default_certs()
    opener = build_opener(NoRedirect, HTTPSHandler(context=tls))
    try:
        with _limit, opener.open(req, timeout=150) as response:
            data = json.load(response)
    except HTTPError as exc:
        hints = {401: "请检查密钥", 403: "请检查模型权限",
                 429: "请求受限，请等待其他请求结束并检查配额后再试"}
        raise OSError(f"模型服务 HTTP {exc.code}，{hints.get(exc.code, '请检查接口与模型配置')}") from exc
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise TimeoutError("模型服务连接超时") from exc
        raise
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("模型响应缺少 choices[0].message.content") from exc
    usage = data.get("usage") or {}
    return (content,
            {"model": data.get("model", model), "requested_model": model,
             "input": usage.get("prompt_tokens"),
             "output": usage.get("completion_tokens")})


async def complete(system, context):
    return await asyncio.to_thread(request, system, context)
