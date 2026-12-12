"""Streaming Chat Completions transport."""

from http.client import HTTPSConnection
import json
import re
from urllib.parse import urlsplit


QUOTA_HINTS = {
    "credit_balance_exhausted": "API credits are exhausted. Check your billing balance.",
    "organization_spend_limit_exceeded": "The organization reached its API spend limit.",
    "project_spend_limit_exceeded": "The project reached its API spend limit.",
    "api_key_spend_limit_exceeded": "This API key reached its spend limit.",
    "organization_usage_limit_exceeded": "The organization reached its API usage limit.",
    "insufficient_quota": "API quota is exhausted. Check your API credits and usage limits.",
}


class TemporaryRateLimit(ValueError):
    def __init__(self, message, retry_after):
        super().__init__(message)
        self.retry_after = retry_after


def rate_limit_error(response, provider):
    prefix = f"{provider} returned HTTP 429."
    try:
        error = json.loads(response.read(16384)).get("error", {})
    except (ValueError, AttributeError):
        error = {}
    if isinstance(error, dict):
        for field_name in ("code", "type"):
            value = error.get(field_name)
            if isinstance(value, str) and value in QUOTA_HINTS:
                return ValueError(f"{prefix} {QUOTA_HINTS[value]}")
    retry_after = response.getheader("Retry-After", "").strip()
    if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 9:
        delay = max(1, int(retry_after))
        return TemporaryRateLimit(
            f"{prefix} Rate limit reached. Wait {delay} seconds before retrying.", delay,
        )
    return ValueError(
        f"{prefix} Rate limit reached. Wait briefly before retrying. If it persists, check your API limits."
    )


def stream_reply(model, messages, cancelled, *, tools=None, calls=None):
    try:
        yield from _stream_reply(model, messages, cancelled, tools=tools, calls=calls)
    except TemporaryRateLimit as error:
        if error.retry_after > 30:
            raise
        if not cancelled.wait(error.retry_after):
            yield from _stream_reply(model, messages, cancelled, tools=tools, calls=calls)


def _stream_reply(model, messages, cancelled, *, tools=None, calls=None, timeout=30, max_tokens=None):
    key = model.api_key
    if not key or not key.isascii() or not key.isprintable():
        raise ValueError("Set the API key for this model in your environment or model settings.")
    endpoint = urlsplit(model.base_url)
    connection = HTTPSConnection(endpoint.hostname, endpoint.port, timeout=timeout)
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {key}",
    }
    body = {"model": model.model, "messages": messages, "stream": True}
    if tools:
        body["tools"] = tools
    if max_tokens is not None:
        body["max_completion_tokens"] = max_tokens
        if model.provider == "Groq" and model.model.startswith("openai/gpt-oss-"):
            body["reasoning_effort"] = "low"
    try:
        if cancelled.is_set():
            return
        connection.request("POST", endpoint.path + "/chat/completions", json.dumps(body), headers)
        with connection.getresponse() as response:
            if response.status != 200:
                if response.status == 429:
                    raise rate_limit_error(response, model.provider)
                hints = {
                    400: "Check the model ID and conversation length.",
                    401: "Check the API key.",
                    403: "Check your access to this model.",
                    404: "Check the model ID and provider URL.",
                }
                hint = hints.get(response.status, "Try again later.")
                raise ValueError(f"{model.provider} returned HTTP {response.status}. {hint}")
            data_lines = []
            while not cancelled.is_set():
                line = response.readline()
                if not line:
                    break
                line = line.rstrip(b"\r\n")
                if line.startswith(b"data:"):
                    data_lines.append(line[5:].removeprefix(b" "))
                if line or not data_lines:
                    continue
                payload = b"\n".join(data_lines)
                data_lines.clear()
                if payload == b"[DONE]":
                    return
                try:
                    event = json.loads(payload)
                    error = event.get("error")
                    if error:
                        code = error.get("code") or error.get("type") if isinstance(error, dict) else None
                        detail = ""
                        if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_\-]{1,64}", code):
                            detail = f" ({code})"
                        hint = QUOTA_HINTS.get(code, "") if isinstance(code, str) else ""
                        if code == "tool_use_failed":
                            hint = "The model could not produce a valid tool call. Use /retry or /files."
                        raise ValueError(f"{model.provider} reported a streaming error{detail}. {hint}".rstrip())
                    choices = event.get("choices") or []
                    delta = choices[0]["delta"] if choices else {}
                    content = delta.get("content")
                    if calls is not None:
                        for part in delta.get("tool_calls") or []:
                            call = calls.setdefault(part["index"], {
                                "id": "", "type": "function",
                                "function": {"name": "", "arguments": ""},
                            })
                            call["id"] += part.get("id") or ""
                            function = part.get("function") or {}
                            for key in ("name", "arguments"):
                                call["function"][key] += function.get(key) or ""
                except (AttributeError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
                    raise ValueError("The provider returned an invalid streaming response.") from None
                if isinstance(content, str) and not cancelled.is_set():
                    yield content
            if not cancelled.is_set():
                raise ValueError("The response stream ended early. Send the prompt again to retry.")
    finally:
        connection.close()
