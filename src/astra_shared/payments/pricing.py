from decimal import Decimal
from typing import Literal

PaymentCurrency = Literal["RUB", "USD"]

USD_PACKAGE_PRICES = {
    10: 3,
    30: 7,
    50: 8,
    75: 11,
    100: 12,
    200: 20,
    300: 24,
    350: 27,
    1000: 73,
}

USD_PACKAGE_OLD_PRICES = {
    100: 14,
    200: 31,
    300: 44,
}


def provider_for_currency(currency: PaymentCurrency) -> Literal["yookassa", "stripe"]:
    return "stripe" if currency == "USD" else "yookassa"


def package_amount(tokens: int, amount_rub: int, currency: PaymentCurrency) -> int:
    return USD_PACKAGE_PRICES[tokens] if currency == "USD" else amount_rub


def amount_in_minor_units(amount: int | Decimal) -> int:
    return int(amount * 100)


def format_package_amount(amount: int, currency: PaymentCurrency) -> str:
    return f"${amount}" if currency == "USD" else f"{amount} ₽"
