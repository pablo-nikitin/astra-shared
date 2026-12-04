from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache

import stripe

from astra_shared.payments.pricing import amount_in_minor_units

CHECKOUT_EVENTS = (
    "checkout.session.completed",
    "checkout.session.async_payment_succeeded",
    "checkout.session.async_payment_failed",
    "checkout.session.expired",
)


@lru_cache
def stripe_client(secret_key: str) -> stripe.StripeClient:
    return stripe.StripeClient(
        secret_key,
        stripe_version="2026-11-18.endive",
        http_client=stripe.HTTPXClient(timeout=10),
        max_network_retries=2,
    )


async def create_hosted_checkout(
    secret_key: str,
    *,
    payment_id: str,
    amount: Decimal,
    description: str,
    return_url: str,
    customer_email: str | None = None,
) -> stripe.checkout.Session:
    return await stripe_client(secret_key).v1.checkout.sessions.create_async(
        {
            "mode": "payment",
            "ui_mode": "hosted_page",
            "client_reference_id": payment_id,
            "success_url": return_url,
            "cancel_url": return_url,
            **({"customer_email": customer_email} if customer_email else {}),
            "adaptive_pricing": {"enabled": False},
            "line_items": [{
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": description},
                    "unit_amount": amount_in_minor_units(amount),
                },
                "quantity": 1,
            }],
        },
        options={"idempotency_key": payment_id},
    )


async def retrieve_checkout(secret_key: str, session_id: str) -> stripe.checkout.Session:
    return await stripe_client(secret_key).v1.checkout.sessions.retrieve_async(
        session_id, params={"expand": ["payment_intent.latest_charge"]}
    )


def parse_checkout_event(body: bytes, signature: str, signing_secret: str) -> stripe.Event:
    return stripe.Webhook.construct_event(body, signature, signing_secret)


def matches_checkout(
    checkout: stripe.checkout.Session,
    *,
    payment_id: str,
    session_id: str | None,
    livemode: bool,
    currency: str,
    amount: Decimal,
) -> bool:
    return (
        checkout.client_reference_id == payment_id
        and (session_id is None or session_id == checkout.id)
        and checkout.livemode == livemode
        and checkout.mode == "payment"
        and checkout.currency == currency.lower()
        and checkout.amount_total == amount_in_minor_units(amount)
    )


def checkout_paid_at(checkout: stripe.checkout.Session) -> datetime | None:
    intent = checkout.payment_intent
    charge = getattr(intent, "latest_charge", None)
    if getattr(charge, "created", None) is None:
        return None
    return datetime.fromtimestamp(charge.created, tz=timezone.utc).replace(tzinfo=None)
