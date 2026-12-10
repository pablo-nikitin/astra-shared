from datetime import UTC, datetime
from typing import Any, Protocol

STATUS_PENDING_FIRST_PAYMENT = "pending_activation"
STATUS_ACTIVE = "active"
STATUS_CANCELED = "canceled"

CANCELABLE_STATUSES = frozenset({STATUS_PENDING_FIRST_PAYMENT, STATUS_ACTIVE})

REASON_USER_REQUESTED = "user_requested"
REASON_ADMIN_REQUESTED = "admin_requested"

RENEWAL_STATE_SENDING = "sending"
RENEWAL_STATE_RECONCILE = "reconcile"
UNKNOWN_RENEWAL_REASON = "yookassa_create_payment/unknown"


class CancelableSubscription(Protocol):
    status: str
    canceled_reason: str | None
    canceled_at: datetime | None
    next_charge_at: datetime | None
    renewal_attempt: dict[str, Any] | None


def _utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def force_cancel(subscription: CancelableSubscription, reason: str) -> None:
    """Отменяет подписку в любом статусе: дальше шедулер её не списывает. renewal_attempt не трогает."""
    subscription.status = STATUS_CANCELED
    subscription.canceled_reason = reason
    subscription.canceled_at = _utc_now_naive()
    subscription.next_charge_at = None


def mark_for_renewal_reconciliation(subscription: CancelableSubscription, reason: str) -> None:
    """Списание продления могло уйти в ЮKassa: шедулер astra-payment сверит его позже."""
    subscription.next_charge_at = None
    subscription.renewal_attempt = {
        **(subscription.renewal_attempt or {}),
        "state": RENEWAL_STATE_RECONCILE,
        "reason": reason,
        "reconcile_after": _utc_now_naive().isoformat(),
    }


def cancel_subscription(subscription: CancelableSubscription, reason: str) -> bool:
    """Отмена по запросу (пользователь, администратор) действующей или ожидающей первого платежа подписки.

    Продление, отправленное в ЮKassa, уходит на сверку, остальные незавершённые попытки сбрасываются.
    False — подписка уже не в CANCELABLE_STATUSES, ничего не изменено.
    """
    if subscription.status not in CANCELABLE_STATUSES:
        return False
    force_cancel(subscription, reason)
    attempt = subscription.renewal_attempt
    if attempt and attempt["state"] == RENEWAL_STATE_SENDING:
        mark_for_renewal_reconciliation(subscription, attempt.get("reason", UNKNOWN_RENEWAL_REASON))
    elif attempt and attempt["state"] != RENEWAL_STATE_RECONCILE:
        subscription.renewal_attempt = None
    return True
