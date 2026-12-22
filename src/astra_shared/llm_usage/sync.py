import asyncio
import json
import logging
import threading
from contextlib import contextmanager
from contextvars import ContextVar, copy_context

from .context import Request, context, current, operation
from .enums import Action, Feature, RequestType
from .tracker import Attempt

logger = logging.getLogger(__name__)
_loop = ContextVar("llm_loop", default=None)


def in_executor(loop, executor, func):
    ctx = copy_context()
    ctx.run(_loop.set, loop)
    return loop.run_in_executor(executor, ctx.run, func)


class SyncClientMixin:
    """Синхронный SDK внутри сериализованной операции mem0, включая вложенные потоки."""

    def __init__(self, tracker, provider, **kwargs):
        self.tracker = tracker
        self.provider = provider
        self.active = None
        self.local = threading.local()
        super().__init__(**kwargs)

    @contextmanager
    def activate(self):
        self.active = (_loop.get(), context.get() or {})
        try:
            yield
        finally:
            self.active = None

    def send(self, request, **kwargs):
        if not self.active or not self.active[0] or request.method != "POST":
            return super().send(request, **kwargs)
        loop, fields = self.active
        embedding = request.url.path.endswith("/embeddings")
        kind = RequestType.EMBEDDING if embedding else RequestType.CHAT
        attempt = Attempt(self.tracker, self.provider)
        if request.headers.get("x-stainless-retry-count", "0") == "0" or not hasattr(self.local, "state"):
            self.local.state = Request()

        async def start():
            token = current.set(state)
            try:
                params = {
                    **fields,
                    "feature": Feature.MEMORY,
                    "action": Action.EMBEDDING if embedding else Action.EXTRACT,
                }
                with operation(**params):
                    await attempt.start(json.loads(request.content), kind)
            finally:
                current.reset(token)

        def submit(coro):
            try:
                future = asyncio.run_coroutine_threadsafe(coro, loop)
            except RuntimeError:
                coro.close()
                return
            try:
                future.result(timeout=2)
            except Exception:
                future.cancel()
                logger.exception("LLM worker tracking failed")

        state = self.local.state
        submit(start())
        try:
            response = super().send(request, **kwargs)
            attempt.read(response)
        except BaseException as exc:
            submit(attempt.finish(exc))
            raise
        attempt.values.setdefault("result_used", True)
        submit(attempt.finish())
        return response
