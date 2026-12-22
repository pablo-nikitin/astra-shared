import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from urllib.parse import quote

import httpx
from sqlalchemy import func, or_, select, update

from astra_shared.db.models import utc_now_naive

from .enums import BillingSource, Provider, Status
from .models import LlmUsage as Row
from .parser import _safe, billing, usage_fields

logger = logging.getLogger(__name__)


def _route(data):
    # В ответах могут быть тексты запросов и сырые ошибки. Сохраняем только маршрут.
    trace = data.get("routingTrace") or {}
    route = {}
    for key in ("chain", "rejected"):
        if trace.get(key):
            route[key] = [
                {k: item[k] for k in ("provider", "endpoint", "reason") if k in item} for item in trace[key]
            ]
    if data.get("attempts"):
        route["attempts"] = [
            {
                k: item[k]
                for k in ("id", "endpointSlug", "status", "httpStatus", "errorCode", "wasBilled")
                if k in item
            }
            for item in data["attempts"]
        ]
        for item, step in zip(route.get("chain", []), trace.get("chain", [])):
            item["attempts"] = [a.get("id") for a in step.get("attempts", [])]
    return route or None


async def _lookup(client, row, key):
    headers = {"Authorization": f"Bearer {key}"}
    if row.provider == Provider.POLZA:
        response = await client.get(
            "https://polza.ai/api/v1/history/generations/" + quote(row.generation_id, safe=""),
            headers=headers,
        )
    else:
        response = await client.get(
            "https://openrouter.ai/api/v1/generation", params={"id": row.generation_id}, headers=headers
        )
    if response.status_code == 404:
        return {}
    response.raise_for_status()
    data = response.json()
    if row.provider == Provider.OPENROUTER:
        data = data["data"]
    if data.get("id") != row.generation_id or data.get("status") in ("pending", "processing"):
        return {}
    fields = billing(
        row.provider,
        data.get("clientCost") if row.provider == Provider.POLZA else data.get("total_cost"),
        BillingSource.PROVIDER_HISTORY,
    )
    provider = _safe(data.get("finalEndpointSlug") or data.get("provider_name"))
    if provider:
        fields["subprovider"] = provider
    if not row.actual_model and _safe(data.get("model")):
        fields["actual_model"] = data["model"]
    route = _route(data)
    if route:
        fields["routing"] = route
    usage = data.get("usage")
    if row.provider == Provider.OPENROUTER:
        usage = {
            k: v
            for k, v in {
                "prompt_tokens": data.get("native_tokens_prompt"),
                "completion_tokens": data.get("native_tokens_completion"),
                "reasoning_tokens": data.get("native_tokens_reasoning"),
                "cached_tokens": data.get("native_tokens_cached"),
            }.items()
            if v is not None
        }
    for name, value in usage_fields(usage).items():
        if getattr(row, name) is None:
            fields[name] = value
    if fields:
        fields["reconciled_at"] = utc_now_naive()
    return fields


async def _batch(tracker, keys, client, cursor):
    # Короткая выборка по PK, без сканирования всей истории при каждом проходе.
    async with tracker.factory() as session:
        ceiling = await session.scalar(select(func.max(Row.id))) or 0
        floor = max(0, ceiling - 200000, cursor)
        rows = (
            await session.scalars(
                select(Row)
                .where(
                    Row.id > floor,
                    Row.id <= ceiling,
                    Row.service == tracker.service,
                    Row.provider.in_(keys),
                    Row.generation_id.is_not(None),
                    Row.reconciled_at.is_(None),
                    Row.status != Status.PENDING,
                    Row.completed_at < utc_now_naive() - timedelta(minutes=2),
                    or_(
                        Row.cost.is_(None),
                        Row.subprovider.is_(None),
                        Row.status != Status.SUCCESS,
                        (Row.request_type == "chat")
                        & (Row.output_tokens.is_(None) | Row.input_tokens.is_(None)),
                    ),
                )
                .order_by(Row.id)
                .limit(100)
            )
        ).all()
    for row in rows:
        try:
            # Не держим транзакцию на весь пакет. Одну генерацию обрабатывает один воркер.
            async with tracker.factory() as session, session.begin():
                eligible = await session.scalar(
                    select(Row.id)
                    .where(Row.id == row.id, Row.reconciled_at.is_(None))
                    .with_for_update(skip_locked=True)
                )
                if eligible is None:
                    continue
                async with asyncio.timeout(10):
                    values = await _lookup(client, row, keys[row.provider])
                if values:
                    await session.execute(update(Row).where(Row.id == row.id).values(**values))
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403, 429):
                raise
            logger.exception("LLM history HTTP error")
        except Exception:
            logger.exception("LLM history lookup failed")
        await asyncio.sleep(0.25)
    return rows[-1].id if len(rows) == 100 else 0


async def _run(tracker, keys):
    cursor = 0
    async with httpx.AsyncClient(timeout=10) as client:
        while True:
            await asyncio.sleep(1 if cursor else 60)
            try:
                cursor = await _batch(tracker, keys, client, cursor)
            except Exception:
                logger.exception("LLM history reconciliation failed")
                cursor = 0


@asynccontextmanager
async def reconciliation(tracker, keys):
    keys = {provider: key for provider, key in keys.items() if key}
    task = asyncio.create_task(_run(tracker, keys)) if keys else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
