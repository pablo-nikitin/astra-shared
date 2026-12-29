from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from astra_shared.db.ledger import LedgerResult, TokenLedgerService
from astra_shared.db.models import TokenTransaction, User

ONBOARDING_REFERRAL_BONUS = 3
REFERRAL_SIGNUP_GIFT = 10
REFERRAL_REWARD_REASON = "referral_reward"
REFERRAL_SIGNUP_BONUS_REASON = "referral_signup_bonus"


@dataclass(frozen=True)
class OnboardingBonusResult:
    referred_user_uuid: str
    referrer_uuid: str
    referrer_credited: bool
    invitee_credited: bool
    referrer_balance: int | None
    invitee_balance: int | None


def referral_code_from_start(start_param: str | None) -> str | None:
    if start_param and start_param.startswith("ref_"):
        return start_param[4:].strip() or None
    return None


async def _credit_signup_gift(session: AsyncSession, user_uuid: str, referrer_uuid: str) -> LedgerResult:
    # Блокируем получателя до проверки подарка: ключ старых начислений включает UUID пригласившего.
    await session.execute(select(User.uuid).where(User.uuid == user_uuid).with_for_update())
    existing = await session.scalar(
        select(TokenTransaction.id)
        .where(TokenTransaction.user_uuid == user_uuid, TokenTransaction.reason_type == REFERRAL_SIGNUP_BONUS_REASON)
        .limit(1)
    )
    if existing is not None:
        return LedgerResult(ok=True, transaction_id=existing)
    return await TokenLedgerService.credit_in_session(
        session, user_uuid, REFERRAL_SIGNUP_GIFT,
        reason_type=REFERRAL_SIGNUP_BONUS_REASON, reference_type="referrer", reference_id=referrer_uuid,
        comment="welcome_gift_for_referred_user",
    )


async def bind_registration_referral(session: AsyncSession, user: User, referral_code: str | None) -> None:
    if not referral_code or user.referred_by:
        return
    referrer_uuid = await session.scalar(
        select(User.uuid)
        .where(User.referral_code == referral_code, User.uuid != user.uuid)
        .with_for_update(read=True, key_share=True)
    )
    if referrer_uuid is None:
        return
    result = await _credit_signup_gift(session, user.uuid, referrer_uuid)
    if not result.ok:
        raise RuntimeError("Referral signup gift could not be credited")
    user.referred_by = referral_code


async def award_onboarding_bonus_in_session(
    session: AsyncSession, referred_user_uuid: str
) -> OnboardingBonusResult | None:
    # Онбординг приглашённой (users.onboarding) здесь не проверяется: astra
    # проверяет его сама перед вызовом, а astra-app начисляет бонус при первом
    # сохранении имени в профиле. При онбординге v2 бота доступ к общению
    # открывается после оплаты. Подарок за регистрацию и бонус пригласившему
    # проверяются по общим записям ledger.
    user = await session.get(User, referred_user_uuid)
    if user is None or not user.referred_by:
        return None

    referrer = await session.scalar(select(User).where(User.referral_code == user.referred_by))
    if referrer is None or referrer.uuid == user.uuid:
        return None

    locked_users = await session.scalars(
        select(User).where(User.uuid.in_((user.uuid, referrer.uuid))).order_by(User.uuid)
        .with_for_update().execution_options(populate_existing=True)
    )
    users = {item.uuid: item for item in locked_users}
    user = users.get(user.uuid)
    referrer = users.get(referrer.uuid)
    if user is None or referrer is None or not user.referred_by or user.referred_by != referrer.referral_code:
        return None

    invitee_result = await _credit_signup_gift(session, user.uuid, referrer.uuid)
    referrer_result = LedgerResult(ok=False)
    if referrer.onboarding:
        referrer_result = await TokenLedgerService.credit_in_session(
            session, referrer.uuid, ONBOARDING_REFERRAL_BONUS,
            reason_type=REFERRAL_REWARD_REASON, reference_type="referred_user", reference_id=user.uuid,
            comment="onboarding_referral_bonus",
        )
    return OnboardingBonusResult(
        referred_user_uuid=user.uuid,
        referrer_uuid=referrer.uuid,
        referrer_credited=referrer_result.ok and referrer_result.balance is not None,
        invitee_credited=invitee_result.ok and invitee_result.balance is not None,
        referrer_balance=referrer_result.balance,
        invitee_balance=invitee_result.balance,
    )


async def award_onboarding_bonus(session: AsyncSession, referred_user_uuid: str) -> OnboardingBonusResult | None:
    result = await award_onboarding_bonus_in_session(session, referred_user_uuid)
    await session.commit()
    return result
