from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from astra_shared.db.models import Base

from . import enums


def _enum(cls, name):
    return ENUM(cls, name=name, values_callable=lambda items: [x.value for x in items], create_type=False)


class LlmUsage(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    operation_id: Mapped[UUID] = mapped_column()
    request_id: Mapped[UUID] = mapped_column()
    attempt: Mapped[int] = mapped_column(SmallInteger)
    attempt_reason: Mapped[enums.AttemptReason] = mapped_column(
        _enum(enums.AttemptReason, "llm_attempt_reason")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    service: Mapped[enums.Service] = mapped_column(_enum(enums.Service, "llm_service"))
    channel: Mapped[enums.Channel | None] = mapped_column(_enum(enums.Channel, "llm_channel"))
    feature: Mapped[int] = mapped_column(SmallInteger)
    action: Mapped[int] = mapped_column(SmallInteger)
    engine: Mapped[enums.Engine | None] = mapped_column(_enum(enums.Engine, "llm_engine"))
    release: Mapped[str | None] = mapped_column(String(64))
    is_background: Mapped[bool] = mapped_column(Boolean)
    user_uuid: Mapped[UUID | None] = mapped_column()
    user_identity_id: Mapped[int | None] = mapped_column(Integer)
    conversation_id: Mapped[UUID | None] = mapped_column()
    thread_id: Mapped[str | None] = mapped_column(String(128))
    entity_id: Mapped[str | None] = mapped_column(String(128))
    provider: Mapped[enums.Provider] = mapped_column(_enum(enums.Provider, "llm_provider"))
    subprovider: Mapped[str | None] = mapped_column(String(128))
    requested_model: Mapped[str | None] = mapped_column(String(128))
    actual_model: Mapped[str | None] = mapped_column(String(128))
    request_type: Mapped[enums.RequestType] = mapped_column(_enum(enums.RequestType, "llm_request_type"))
    generation_id: Mapped[str | None] = mapped_column(String(128))
    provider_request_id: Mapped[str | None] = mapped_column(String(128))
    provider_trace_id: Mapped[str | None] = mapped_column(String(128))
    is_stream: Mapped[bool] = mapped_column(Boolean)
    routing: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cached_input_tokens: Mapped[int | None] = mapped_column(Integer)
    cache_write_tokens: Mapped[int | None] = mapped_column(Integer)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    usage_raw: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    cost: Mapped[Decimal | None] = mapped_column(Numeric(20, 10))
    currency: Mapped[enums.Currency | None] = mapped_column(_enum(enums.Currency, "llm_currency"))
    billing_status: Mapped[enums.BillingStatus] = mapped_column(
        _enum(enums.BillingStatus, "llm_billing_status")
    )
    billing_source: Mapped[enums.BillingSource | None] = mapped_column(
        _enum(enums.BillingSource, "llm_billing_source")
    )
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[enums.Status] = mapped_column(_enum(enums.Status, "llm_status"))
    http_status: Mapped[int | None] = mapped_column(SmallInteger)
    error_type: Mapped[str | None] = mapped_column(String(128))
    error_code: Mapped[str | None] = mapped_column(String(128))
    error_message: Mapped[str | None] = mapped_column(Text)
    finish_reason: Mapped[str | None] = mapped_column(String(64))
    result_used: Mapped[bool | None] = mapped_column(Boolean)
    messages_count: Mapped[int | None] = mapped_column(Integer)
    input_chars: Mapped[int | None] = mapped_column(Integer)
    output_chars: Mapped[int | None] = mapped_column(Integer)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer)
    parameters: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
