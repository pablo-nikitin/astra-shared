from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from .enums import Action, AttemptReason, Feature


@dataclass
class Request:
    operation_id: UUID = field(default_factory=uuid4)
    id: UUID = field(default_factory=uuid4)
    attempt: int = 0
    provider: str | None = None
    model: str | None = None
    last_id: int | None = None
    regenerate: bool = False
    tool_call: bool = False
    successful: bool = False

    def next_step(self):
        self.id = uuid4()
        self.attempt = 0
        self.last_id = None
        self.tool_call = False

    def next_attempt(self, provider, model):
        reason = AttemptReason.INITIAL
        if self.attempt:
            if self.provider != provider:
                reason = AttemptReason.PROVIDER_FALLBACK
            elif self.model != model:
                reason = AttemptReason.MODEL_FALLBACK
            elif self.regenerate:
                reason = AttemptReason.REGENERATION
            else:
                reason = AttemptReason.RETRY
        self.attempt += 1
        self.last_id = None
        self.successful = False
        self.provider, self.model, self.regenerate = provider, model, False
        return {"request_id": self.id, "attempt": self.attempt, "attempt_reason": reason}


context = ContextVar[dict | None]("llm_context", default=None)
current = ContextVar[Request | None]("llm_request", default=None)


def bind(**fields):
    # Не передаём legacy Telegram ID в UUID-колонки.
    data = (context.get() or {}).copy()
    if "operation_id" not in data:
        data["operation_id"] = uuid4()
    for key, value in fields.items():
        if value is None:
            continue
        if key in ("user_uuid", "conversation_id"):
            if str(value).isdigit():
                continue
            try:
                value = UUID(str(value))
            except ValueError:
                continue
        elif key == "channel":
            value = "http" if value == "api" else value
            if value not in ("telegram", "vk", "max", "http", "web"):
                continue
        elif key in ("thread_id", "entity_id"):
            value = str(value)[:128]
        data[key] = value
    context.set(data)


@contextmanager
def operation(**fields):
    token = context.set(context.get())
    try:
        bind(**fields)
        yield
    finally:
        context.reset(token)


@asynccontextmanager
async def scope(feature: Feature | None = None, action: Action | None = None, **fields):
    with operation(feature=feature, action=action, **fields):
        yield


@asynccontextmanager
async def request(*, reuse=False, state: Request | None = None):
    existing = current.get()
    if reuse and existing is not None:
        yield existing
        return
    state = state or Request()
    token = current.set(state)
    try:
        yield state
    finally:
        current.reset(token)
