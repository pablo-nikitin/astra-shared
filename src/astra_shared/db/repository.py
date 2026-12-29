import uuid as uuid_lib

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from astra_shared.db.models import User, UserIdentity, utc_now_naive
from astra_shared.identity_contract import generate_referral_code
from astra_shared.referral import bind_registration_referral


class UserRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_uuid(self, user_uuid: str) -> User | None:
        return await self._session.get(User, user_uuid)

    async def get_by_referral_code(self, referral_code: str) -> User | None:
        result = await self._session.execute(select(User).where(User.referral_code == referral_code))
        return result.scalar_one_or_none()

    async def ensure_referral_code(self, user: User) -> str:
        if user.referral_code:
            return user.referral_code
        # Коллизии не проверяются — то же допущение, что и в проде astra
        # (8 hex-символов uuid4, полагается на уникальность в БД).
        user.referral_code = generate_referral_code()
        await self._session.commit()
        return user.referral_code

    async def _new_referral_code(self) -> str:
        """Свободный реферальный код: 8 символов UUID изредка совпадают с уже выданным."""
        while True:
            code = generate_referral_code()
            if await self.get_by_referral_code(code) is None:
                return code

    async def get_identity(self, provider: str, external_id: str) -> UserIdentity | None:
        result = await self._session.execute(
            select(UserIdentity).where(UserIdentity.provider == provider, UserIdentity.external_id == str(external_id))
        )
        return result.scalar_one_or_none()

    async def _get_by_identity(self, provider: str, external_id: str) -> User | None:
        result = await self._session.execute(
            select(User)
            .join(UserIdentity, UserIdentity.user_uuid == User.uuid)
            .where(UserIdentity.provider == provider, UserIdentity.external_id == str(external_id))
        )
        return result.scalar_one_or_none()

    async def get_or_create_by_identity(
        self, provider: str, external_id: str, *, signup_referral_code: str | None = None
    ) -> tuple[User, bool]:
        # Стартовые сообщения (initial_free_messages) здесь не начисляются, а
        # astra начисляет их при создании пользователя в
        # UserRepository._grant_initial_free_messages. Пока бот на онбординге v2,
        # это 0 и расхождения нет. Если вернуть v1 (5 сообщений), пользователи
        # astra-app останутся без них — тогда начисление нужно перенести сюда.
        existing = await self._get_by_identity(provider, external_id)
        if existing is not None:
            return existing, False

        user = User(
            uuid=str(uuid_lib.uuid4()), referral_code=await self._new_referral_code(), updated_at=utc_now_naive()
        )
        identity = UserIdentity(user_uuid=user.uuid, provider=provider, external_id=str(external_id))
        self._session.add_all([user, identity])
        try:
            if signup_referral_code:
                await self._session.flush()
                await bind_registration_referral(self._session, user, signup_referral_code)
            await self._session.commit()
        except IntegrityError:
            # Гонка на уникальном (provider, external_id) — конкурентный запрос
            # уже создал identity первым, подхватываем его результат.
            await self._session.rollback()
            existing = await self._get_by_identity(provider, external_id)
            if existing is not None:
                return existing, False
            raise
        await self._session.refresh(user)
        return user, True
