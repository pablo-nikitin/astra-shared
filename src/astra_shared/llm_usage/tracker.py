import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager

import httpx

from astra_shared.db.models import utc_now_naive

from .context import Request, current, operation
from .enums import RequestType, Status
from .parser import collect, request_fields

logger = logging.getLogger(__name__)


class Attempt:
    def __init__(self, tracker, provider):
        self.tracker = tracker
        self.provider = provider
        self.row_id = None
        self.state = None
        self.kind = None
        self.values = {}
        self.started = time.monotonic()
        self.finished = False

    async def start(self, payload, kind):
        self.kind = kind
        try:
            self.state = current.get() or Request()
            self.row_id = await self.tracker.start(self.state, self.provider, request_fields(payload, kind))
        except Exception:
            logger.exception("LLM usage start failed")
        self.started = time.monotonic()

    def headers(self, response):
        self.values["http_status"] = response.status_code
        for key, name in (("x-request-id", "provider_request_id"), ("x-trace-id", "provider_trace_id")):
            if response.headers.get(key):
                self.values[name] = response.headers[key][:128]
        if response.is_error:
            self.values.update(
                status=Status.ERROR,
                result_used=False,
                error_type="HTTPStatusError",
                error_message=f"HTTP {response.status_code}",
            )

    def capture(self, data):
        try:
            if isinstance(data, dict):
                collect(self.values, self.provider, data)
        except Exception:
            logger.exception("LLM usage parsing failed")

    def read(self, response):
        self.headers(response)
        try:
            data = response.json()
        except (ValueError, UnicodeError):
            if not response.is_error:
                self.values.update(status=Status.ERROR, result_used=False, error_type="InvalidJSON")
        else:
            self.capture(data)
            if (
                not response.is_error
                and self.kind == RequestType.CHAT
                and (not isinstance(data, dict) or not data.get("choices"))
            ):
                self.values.update(status=Status.ERROR, result_used=False)
                self.values.setdefault("error_type", "MissingChoices")

    async def finish(self, exc=None):
        if self.finished:
            return
        if exc is None and self.values.get("finish_reason") == "tool_calls" and self.state:
            self.state.tool_call = True
            self.values.setdefault("result_used", True)
        self.finished = True
        values = self.values
        values.setdefault("status", Status.SUCCESS)
        if exc is not None:
            status = Status.ERROR
            if isinstance(exc, (asyncio.CancelledError, GeneratorExit)):
                status = Status.CANCELLED
            elif isinstance(exc, (TimeoutError, httpx.TimeoutException)):
                status = Status.TIMEOUT
            # Тексты исключений могут содержать запрос, ключ или ответ.
            values.update(status=status, result_used=False, error_type=type(exc).__name__[:128])
            values.setdefault("error_message", type(exc).__name__[:128])
        if self.state is not None:
            self.state.successful = values["status"] == Status.SUCCESS
        if self.row_id is None:
            return
        values.update(completed_at=utc_now_naive(), duration_ms=int((time.monotonic() - self.started) * 1000))
        try:
            await self.tracker.update(self.row_id, **values)
        except Exception:
            logger.exception("LLM usage finalization failed")


@asynccontextmanager
async def track(tracker, provider, payload, kind=RequestType.CHAT):
    attempt = Attempt(tracker, provider)
    await attempt.start(payload, kind)
    try:
        yield attempt
    except BaseException as exc:
        await attempt.finish(exc)
        raise
    else:
        await attempt.finish()


class _Stream(httpx.AsyncByteStream):
    def __init__(self, stream, attempt):
        self.stream = stream
        self.attempt = attempt
        self.done = False

    async def __aiter__(self):
        pending = b""
        try:
            async for chunk in self.stream:
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    if line.startswith(b"data:"):
                        data = line[5:].strip()
                        if data == b"[DONE]":
                            self.done = True
                        else:
                            try:
                                self.attempt.capture(json.loads(data))
                            except ValueError:
                                pass
                yield chunk
            self.done = True
        except BaseException as exc:
            await self.attempt.finish(exc)
            raise

    async def aclose(self):
        try:
            await self.stream.aclose()
        finally:
            await self.attempt.finish(None if self.done else GeneratorExit())


class TrackedClientMixin:
    # Перехват send видит и повторы, сделанные самим SDK.
    def usage_context(self, payload):
        return {}

    async def send(self, request, **kwargs):
        if request.method != "POST":
            return await super().send(request, **kwargs)
        try:
            payload = json.loads(request.content)
        except (ValueError, httpx.RequestNotRead):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        if payload.get("stream"):
            request.headers["accept-encoding"] = "identity"
        attempt = Attempt(self.tracker, self.provider)
        fields = self.usage_context(payload)
        if fields:
            with operation(**fields):
                await attempt.start(payload, self.kind)
        else:
            await attempt.start(payload, self.kind)
        del payload
        try:
            response = await super().send(request, **kwargs)
            if kwargs.get("stream") and "text/event-stream" in response.headers.get("content-type", ""):
                attempt.headers(response)
                response.stream = _Stream(response.stream, attempt)
                return response
            if kwargs.get("stream"):
                await response.aread()
            attempt.read(response)
        except BaseException as exc:
            await attempt.finish(exc)
            raise
        await attempt.finish()
        return response

    def __init__(self, tracker, provider, *, kind=RequestType.CHAT, **kwargs):
        self.tracker = tracker
        self.provider = provider
        self.kind = kind
        super().__init__(**kwargs)


class TrackedClient(TrackedClientMixin, httpx.AsyncClient):
    pass
