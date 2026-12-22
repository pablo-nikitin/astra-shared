import re
from decimal import Decimal, InvalidOperation

from .enums import BillingSource, BillingStatus, Currency, Provider, RequestType, Status


def _safe(value):
    if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9._:/@+ -]{1,128}", value):
        return value
    return None


def _count(*values):
    for value in values:
        if isinstance(value, int) and 0 <= value <= 2147483647:
            return value
    return None


def _chars(content):
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(str(part.get("text") or "")) for part in content if isinstance(part, dict))
    return 0


def request_fields(payload, kind):
    messages = payload.get("messages")
    params = {
        k: payload[k]
        for k in (
            "temperature",
            "top_p",
            "frequency_penalty",
            "presence_penalty",
            "reasoning_effort",
            "models",
            "provider",
            "seed",
        )
        if k in payload
    }
    if isinstance(payload.get("reasoning"), dict):
        params["reasoning"] = {
            k: payload["reasoning"][k]
            for k in ("effort", "max_tokens", "exclude", "enabled")
            if k in payload["reasoning"]
        }
    chars = None
    if isinstance(messages, list):
        chars = sum(_chars(m.get("content")) for m in messages if isinstance(m, dict))
    elif kind == RequestType.EMBEDDING:
        value = payload.get("input")
        if isinstance(value, str):
            chars = len(value)
        elif isinstance(value, list) and all(isinstance(s, str) for s in value):
            chars = sum(map(len, value))
    elif kind == RequestType.IMAGE:
        chars = _chars((payload.get("input") or {}).get("prompt"))
    return {
        "request_type": kind,
        "requested_model": _safe(payload.get("model")),
        "is_stream": bool(payload.get("stream")),
        "parameters": params or None,
        "max_output_tokens": _count(payload.get("max_completion_tokens"), payload.get("max_tokens")),
        "messages_count": len(messages) if isinstance(messages, list) else None,
        "input_chars": chars,
    }


def billing(provider, price, source):
    if price is None:
        return {}
    try:
        amount = Decimal(str(price))
    except InvalidOperation:
        return {}
    if not amount.is_finite() or amount < 0 or amount >= 10**10:
        return {}
    return {
        "cost": amount,
        "currency": Currency.RUB if provider == Provider.POLZA else Currency.USD,
        "billing_source": source,
        "billing_status": BillingStatus.CHARGED if amount else BillingStatus.NOT_CHARGED,
    }


def usage_fields(usage):
    if not isinstance(usage, dict) or not usage:
        return {}
    inputs = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    outputs = usage.get("completion_tokens_details") or usage.get("output_tokens_details") or {}
    fields = {
        "input_tokens": _count(
            usage.get("prompt_tokens"),
            usage.get("input_tokens"),
            usage.get("inputTokens"),
            usage.get("promptTokens"),
        ),
        "output_tokens": _count(
            usage.get("completion_tokens"),
            usage.get("output_tokens"),
            usage.get("outputTokens"),
            usage.get("completionTokens"),
        ),
        "cached_input_tokens": _count(
            inputs.get("cached_tokens"),
            usage.get("cache_read_input_tokens"),
            usage.get("cacheReadTokens"),
            usage.get("cachedTokens"),
            usage.get("cached_tokens"),
        ),
        "cache_write_tokens": _count(
            inputs.get("cache_write_tokens"),
            usage.get("cache_creation_input_tokens"),
            usage.get("cacheWriteTokens"),
        ),
        "reasoning_tokens": _count(
            outputs.get("reasoning_tokens"), usage.get("reasoning_tokens"), usage.get("reasoningTokens")
        ),
        "total_tokens": _count(usage.get("total_tokens"), usage.get("totalTokens")),
        "usage_raw": usage,
    }
    return {k: v for k, v in fields.items() if v is not None}


def _provider_error_message(error, data):
    # Не сохраняем тело ответа, metadata.raw и вложенные данные валидации.
    details = error if isinstance(error, dict) else {}
    for value in (details.get("message"), error, data.get("message"), data.get("detail")):
        if not isinstance(value, str):
            continue
        message = " ".join(value[:2048].split())
        message = "".join(c for c in message if c.isprintable())
        # Провайдер может процитировать ключ, запрос или конкретное неверное значение.
        message = re.sub(
            r"""(["'\x60])(input|model|dimensions|encoding_format|messages|content|max_tokens)\1""",
            r"\2",
            message,
        )
        message = re.sub(
            r"(?i)\b(?:authorization|bearer|basic|api[_ -]?key|password|secret|(?:access[_ -]?)?token|"
            r"input_value|prompt|messages?|input|content|text|value|received|got)\s*[:=].*"
            r"|\b(?:bearer|basic|received|got|api[_ -]?key provided)\s+.*|[<{].*",
            "[redacted]",
            message,
        )
        message = re.sub(r"""(["«“\x60]|(?<!\w)').*?(?:\1|»|”|$)""", "[redacted]", message)
        message = re.sub(
            r"(?i)https?://\S+|\S+@\S+|\b(?:sk-|pk-|eyJ)\S+|[\w/-]{32,}|\+?\d(?:[ ().-]*\d){6,}",
            "[redacted]",
            message,
        )
        if message:
            return message[:512]
    return None


def collect(fields, provider, data):
    error = data.get("error")
    details = error if isinstance(error, dict) else {}
    ids = {
        "generation_id": data.get("id") if not fields.get("generation_id") else None,
        "actual_model": data.get("model"),
        "provider_trace_id": data.get("trace_id") or details.get("trace_id"),
        "provider_request_id": data.get("request_id"),
        "subprovider": data.get("provider"),
    }
    for key, value in ids.items():
        if _safe(value) and (
            key != "subprovider" or value.lower() not in (provider, "polza.ai", "openrouter.ai")
        ):
            fields[key] = value
    if error or data.get("status") == "failed":
        fields.update(
            status=Status.ERROR,
            error_type="ProviderError",
            result_used=False,
            error_code=_safe(details.get("code")),
            error_message=_provider_error_message(error, data) or "Provider returned an error",
        )
    elif fields.get("error_type") == "HTTPStatusError":
        if message := _provider_error_message(error, data):
            fields["error_message"] = message
    usage = data.get("usage") or {}
    fields.update(usage_fields(usage))
    cost = usage.get("cost_rub") if provider == Provider.POLZA else None
    if cost is None and provider == Provider.POLZA:
        cost = data.get("cost_rub")
    fields.update(billing(provider, cost if cost is not None else usage.get("cost"), BillingSource.RESPONSE))
    for choice in data.get("choices") or []:
        if choice.get("finish_reason"):
            fields["finish_reason"] = str(choice["finish_reason"])[:64]
        message = choice.get("message") or choice.get("delta") or {}
        fields["output_chars"] = fields.get("output_chars", 0) + _chars(message.get("content"))
    if isinstance(data.get("text"), str):
        fields["output_chars"] = len(data["text"])
