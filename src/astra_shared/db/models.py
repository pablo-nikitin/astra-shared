import uuid as uuid_lib
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Identity, Index, Integer, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy import Date as SqlDate
from sqlalchemy import Time as SqlTime
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


RAFFLE_WRITE_LOCK = 1746032091


class RaffleSeason(Base):
    __tablename__ = "raffle_seasons"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    results_title: Mapped[str] = mapped_column(Text)
    rules_url: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime, unique=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    draw_at: Mapped[datetime] = mapped_column(DateTime)
    drawn_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_tickets: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    referral_stars: Mapped[int] = mapped_column(Integer, server_default=text("30"))
    referral_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    last_ledger_id: Mapped[int | None] = mapped_column(BigInteger)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime)


class RafflePrize(Base):
    __tablename__ = "raffle_prizes"

    season_id: Mapped[str] = mapped_column(ForeignKey("raffle_seasons.id", ondelete="CASCADE"), primary_key=True)
    place_from: Mapped[int] = mapped_column(Integer, primary_key=True)
    place_to: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(Text)
    is_main: Mapped[bool] = mapped_column(Boolean)


class RaffleEntry(Base):
    __tablename__ = "raffle_entries"

    season_id: Mapped[str] = mapped_column(ForeignKey("raffle_seasons.id", ondelete="CASCADE"), primary_key=True)
    user_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), primary_key=True)
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    source_key: Mapped[str] = mapped_column(Text, unique=True)
    ledger_id: Mapped[int] = mapped_column(BigInteger)
    friend_uuid: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="SET NULL"))
    friend_name: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(8))
    hundredths: Mapped[int] = mapped_column(BigInteger)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)


class RaffleParticipant(Base):
    __tablename__ = "raffle_participants"

    season_id: Mapped[str] = mapped_column(ForeignKey("raffle_seasons.id", ondelete="CASCADE"), primary_key=True)
    user_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), primary_key=True)
    seen_through: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    final_tickets: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class RaffleWinner(Base):
    __tablename__ = "raffle_winners"

    season_id: Mapped[str] = mapped_column(ForeignKey("raffle_seasons.id", ondelete="CASCADE"), primary_key=True)
    place: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_uuid: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="SET NULL"))
    masked_name: Mapped[str] = mapped_column(Text)
    ticket_number: Mapped[int] = mapped_column(BigInteger)
    prize_title: Mapped[str] = mapped_column(Text)


def utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class User(Base):
    # Отражение только тех колонок `users`, что нужны потребителям пакета —
    # DDL и полный набор колонок остаются у astra (docs/architecture.md §1.1).
    __tablename__ = "users"

    uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pending_name_change_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    mail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    birthday: Mapped[date | None] = mapped_column(SqlDate, nullable=True)
    birth_time: Mapped[time | None] = mapped_column(SqlTime, nullable=True)
    token: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    payment_currency: Mapped[str] = mapped_column(String(3), server_default=text("'RUB'"))
    payment_currency_paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    referral_code: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True)
    referred_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    onboarding: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    birth_place_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("cities.id", ondelete="SET NULL"), nullable=True
    )
    residence_place_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("cities.id", ondelete="SET NULL"), nullable=True
    )
    # female / male / unknown (см. astra_shared.gender); NULL — ещё не определяли.
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # IANA-пояс пользователя: по нему «сегодня» и календарные дни.
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default=text("'Europe/Moscow'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now_naive,
        server_default=text("(CURRENT_TIMESTAMP AT TIME ZONE 'UTC')"),
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128))
    user_uuid: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(String)
    input_type: Mapped[str] = mapped_column(String(16), server_default=text("'text'"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class UserIdentity(Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_user_identities_provider_external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class TokenTransaction(Base):
    __tablename__ = "token_transactions"
    __table_args__ = (
        UniqueConstraint(
            "user_uuid", "reason_type", "reference_type", "reference_id",
            name="uq_token_transactions_reference",
        ),
        Index("ix_token_transactions_user_created", "user_uuid", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="applied")
    reason_type: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, nullable=False)


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    user_uuid: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="SET NULL"), nullable=True, index=True
    )
    user_identity_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("user_identities.id", ondelete="SET NULL"), nullable=True
    )
    source_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="telegram")
    payment_provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default="yookassa", server_default=text("'yookassa'")
    )
    provider_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="RUB", server_default=text("'RUB'")
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    confirmation_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TokenTariff(Base):
    # DDL — у astra (общий каталог цен с ботом, не только у мини-аппа).
    __tablename__ = "token_tariffs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'RUB'"))
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    old_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_percent: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_best_offer: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)


class Dream(Base):
    # DDL — у astra. Сонник (astra-app) хранит сны в общей базе, как и
    # остальные данные пользователя.
    __tablename__ = "dreams"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    dream_text: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'draft'"))
    interpreted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, onupdate=utc_now_naive)


class TarotSpread(Base):
    # DDL — у astra. Расклады Таро (astra-app) в общей базе, как и сны.
    __tablename__ = "tarot_spreads"
    __table_args__ = (
        UniqueConstraint("user_uuid", "idempotency_key", name="uq_tarot_spreads_user_uuid_idempotency_key"),
        Index("ix_tarot_spreads_user_uuid_created_at", "user_uuid", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    question: Mapped[str | None] = mapped_column(Text, nullable=True)
    cards: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    answer: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    interpretation: Mapped[str] = mapped_column(Text, nullable=False)
    discuss_group_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class NatalChart(Base):
    # DDL — у astra. Натальные карты мини-аппа: своя (is_own) и построенные для других.
    # Входные данные рождения и снимок координат/пояса хранятся, чтобы карту
    # можно было пересчитать; chart — снимок расчёта, на который опирается interpretation.
    __tablename__ = "natal_charts"
    __table_args__ = (Index("ix_natal_charts_user_uuid_is_own_created_at", "user_uuid", "is_own", "created_at"),)

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    is_own: Mapped[bool] = mapped_column(Boolean, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    birth_date: Mapped[date] = mapped_column(SqlDate, nullable=False)
    birth_time: Mapped[time] = mapped_column(SqlTime, nullable=False)
    birth_place_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    house_system: Mapped[str] = mapped_column(String(32), nullable=False)
    engine_version: Mapped[int] = mapped_column(Integer, nullable=False)
    chart: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'calculated'"))
    interpretation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    discuss_group_uuid: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    interpreted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class AstrocartographyMap(Base):
    __tablename__ = "astrocartography_maps"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4()))
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    is_own: Mapped[bool] = mapped_column(Boolean, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    birth_date: Mapped[date] = mapped_column(SqlDate, nullable=False)
    birth_time: Mapped[time] = mapped_column(SqlTime, nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    birth_place_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), nullable=False)
    engine_version: Mapped[int] = mapped_column(Integer, nullable=False)
    calculation: Mapped[dict] = mapped_column(JSONB, nullable=False)
    interpretation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'calculated'"))
    discuss_group_uuid: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    interpreted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now_naive, server_default=text("(CURRENT_TIMESTAMP AT TIME ZONE 'UTC')")
    )


class HoroscopeDay(Base):
    # DDL — у astra. Открытый (купленный) день гороскопа мини-аппа: снимок
    # посчитанного дня, чтобы купленный текст не менялся при правке шаблонов.
    # Факт оплаты — строка token_transactions (HOROSCOPE_DAY_UNLOCK_*), не эта таблица.
    __tablename__ = "horoscope_days"
    __table_args__ = (UniqueConstraint("user_uuid", "date", name="uq_horoscope_days_user_uuid_date"),)

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(SqlDate, nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_version: Mapped[str] = mapped_column(String(32), nullable=False)
    discuss_group_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class MoonDay(Base):
    # DDL — у astra. Лунный день мини-аппа: снимок разбора дня на момент первого
    # просмотра вместе с группой обсуждения — повторный просмотр его не пересчитывает.
    __tablename__ = "moon_days"
    __table_args__ = (UniqueConstraint("user_uuid", "date", name="uq_moon_days_user_uuid_date"),)

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4())
    )
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(SqlDate, nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_version: Mapped[str] = mapped_column(String(32), nullable=False)
    discuss_group_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class FutureForecast(Base):
    __tablename__ = "future_forecasts"
    __table_args__ = (
        UniqueConstraint("user_uuid", "category", "period_start", name="uq_future_forecasts_user_category_start"),
    )

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid_lib.uuid4()))
    user_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    period_start: Mapped[date] = mapped_column(SqlDate, nullable=False)
    period_end: Mapped[date] = mapped_column(SqlDate, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    discuss_group_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class FutureForecastGeneration(Base):
    __tablename__ = "future_forecast_generations"

    user_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), primary_key=True)
    lease_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class UserEntitlement(Base):
    __tablename__ = "user_entitlements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("users.uuid", ondelete="CASCADE"), nullable=False
    )
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    uses_left: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class City(Base):
    # DDL — у astra, не у astra-app: `users.birth_place_id` ссылается на эту
    # таблицу, а `users` мигрирует astra (docs/architecture.md §3.3).
    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str] = mapped_column(String(255), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    # Не строго население — просто ранжирующий ключ для сортировки
    # автокомплита/списка по умолчанию; удобно заполнять населением при
    # сидинге, но допускает и ручную курировку.
    sorting: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    region: Mapped[str | None] = mapped_column(String(255), nullable=True)
