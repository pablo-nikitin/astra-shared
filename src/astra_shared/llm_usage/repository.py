import asyncio
import logging
import os
from contextlib import asynccontextmanager

from sqlalchemy import insert, select, update

from astra_shared.db.models import UserIdentity, utc_now_naive

from .context import context, current, request
from .enums import Action, BillingStatus, Feature, Service, Status
from .models import LlmUsage

logger = logging.getLogger(__name__)


class Tracker:
    def __init__(self, service: Service, factory):
        self.service = service
        self.factory = factory
        self.release = (os.getenv("SENTRY_RELEASE") or os.getenv("GIT_SHA") or "")[:64] or None

    async def _write(self, stmt, *, returning=False):
        try:
            async with asyncio.timeout(1):
                async with self.factory() as session, session.begin():
                    result = await session.execute(stmt)
                    if returning:
                        return result.scalar_one()
        except Exception:
            logger.exception("LLM usage write failed")
        return None

    async def start(self, state, provider, fields):
        values = {"feature": Feature.UNKNOWN, "action": Action.UNKNOWN, "is_background": False}
        values.update(context.get() or {})
        values.setdefault("operation_id", state.operation_id)
        external_id = values.pop("external_id", None)
        if external_id and values.get("channel") and values.get("user_uuid"):
            values["user_identity_id"] = (
                select(UserIdentity.id)
                .where(
                    UserIdentity.provider == values["channel"],
                    UserIdentity.external_id == str(external_id),
                    UserIdentity.user_uuid == str(values["user_uuid"]),
                )
                .scalar_subquery()
            )
        if state.tool_call:
            state.next_step()
        values.update(state.next_attempt(provider, fields.get("requested_model")))
        values.update(
            fields,
            provider=provider,
            service=self.service,
            release=self.release,
            status=Status.PENDING,
            created_at=utc_now_naive(),
            billing_status=BillingStatus.UNKNOWN,
        )
        state.last_id = await self._write(
            insert(LlmUsage).values(**values).returning(LlmUsage.id), returning=True
        )
        return state.last_id

    async def update(self, row_id, **values):
        if row_id is not None:
            await self._write(update(LlmUsage).where(LlmUsage.id == row_id).values(**values))

    async def used(self, accepted):
        state = current.get()
        if state is not None and state.successful:
            state.regenerate = not accepted
            if state.last_id:
                await self._write(
                    update(LlmUsage)
                    .where(LlmUsage.id == state.last_id, LlmUsage.status == Status.SUCCESS)
                    .values(result_used=accepted)
                )

    @asynccontextmanager
    async def generation(self):
        async with request():
            try:
                yield
            except BaseException:
                await self.used(False)
                raise
            else:
                await self.used(True)
