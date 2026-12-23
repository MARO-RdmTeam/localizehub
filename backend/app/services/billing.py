"""Payment abstraction.

LocalizeHub does not charge cards by itself. When STRIPE_SECRET_KEY and price
IDs are configured, `StripeProvider` creates a real Stripe Checkout Session and
returns its URL. Plan changes are applied from the Stripe webhook (configure
the webhook in your Stripe dashboard to call /api/billing/webhook after you
add signature verification for your deployment).

Without Stripe configuration, checkout returns a clear "not configured" error.
No fake payment flow is implemented.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from ..config import settings


class BillingNotConfigured(Exception):
    pass


class BillingError(Exception):
    pass


@dataclass
class CheckoutSession:
    url: str
    id: str


class PaymentProvider(ABC):
    name: str

    @abstractmethod
    def create_checkout(self, workspace_id: str, plan: str, email: str, success_url: str, cancel_url: str) -> CheckoutSession:
        raise NotImplementedError


class StripeProvider(PaymentProvider):
    name = "stripe"

    def __init__(self, secret_key: str, prices: dict[str, str]):
        self.secret_key = secret_key
        self.prices = prices

    def create_checkout(self, workspace_id: str, plan: str, email: str, success_url: str, cancel_url: str) -> CheckoutSession:
        price_id = self.prices.get(plan)
        if not price_id:
            raise BillingError(f"No Stripe price ID is configured for plan '{plan}'")
        try:
            resp = httpx.post(
                "https://api.stripe.com/v1/checkout/sessions",
                auth=(self.secret_key, ""),
                data={
                    "mode": "subscription",
                    "customer_email": email,
                    "line_items[0][price]": price_id,
                    "line_items[0][quantity]": 1,
                    "success_url": success_url,
                    "cancel_url": cancel_url,
                    "client_reference_id": workspace_id,
                    "metadata[workspace_id]": workspace_id,
                    "metadata[plan]": plan,
                },
                timeout=20,
            )
        except httpx.HTTPError as exc:
            raise BillingError("Could not reach the payment provider") from exc
        if resp.status_code >= 400:
            raise BillingError("The payment provider rejected the checkout request")
        data = resp.json()
        return CheckoutSession(url=data["url"], id=data["id"])


def get_payment_provider() -> PaymentProvider | None:
    if settings.stripe_secret_key:
        return StripeProvider(
            settings.stripe_secret_key,
            {"indie": settings.stripe_price_indie, "studio": settings.stripe_price_studio},
        )
    return None
