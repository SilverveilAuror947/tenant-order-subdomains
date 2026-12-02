from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class CheckoutRequest(BaseModel):
    order_id: str = Field(min_length=1)
    tenant_slug: str = Field(pattern=r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
    customer_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    amount_minor: int = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    payment_status: Literal["paid", "pending", "declined"]


class Fulfillment(BaseModel):
    state: Literal["queued", "held"]


class Receipt(BaseModel):
    state: Literal["upload_pending", "not_requested"]
    upload_url: str | None = None


class CustomerOrderUpdate(BaseModel):
    order_id: str
    customer_email: str
    tenant_hostname: str
    message: str


class OrderResult(BaseModel):
    order_id: str
    fulfillment: Fulfillment
    receipt: Receipt
    customer_update: CustomerOrderUpdate


class OrderService:
    def __init__(
        self,
        infrai: Any,
        storefront_domain: str,
        storefront_origin: str,
        receipt_bucket: str,
    ) -> None:
        self.infrai = infrai
        self.storefront_domain = storefront_domain
        self.storefront_origin = storefront_origin
        self.receipt_bucket = receipt_bucket

    def accept_checkout(self, checkout: CheckoutRequest) -> OrderResult:
        hostname = f"{checkout.tenant_slug}.{self.storefront_domain}"
        if checkout.payment_status != "paid":
            return OrderResult(
                order_id=checkout.order_id,
                fulfillment=Fulfillment(state="held"),
                receipt=Receipt(state="not_requested"),
                customer_update=CustomerOrderUpdate(
                    order_id=checkout.order_id,
                    customer_email=checkout.customer_email,
                    tenant_hostname=hostname,
                    message="Payment pending; fulfillment is held.",
                ),
            )

        domain = self.infrai.add_domain(self.storefront_domain, checkout.order_id)
        zone_id = str(domain["zone_id"])
        self.infrai.upsert_cname(
            zone_id=zone_id,
            name=checkout.tenant_slug,
            content=self.storefront_origin,
            request_id=checkout.order_id,
        )
        self.infrai.create_bucket(self.receipt_bucket)
        upload = self.infrai.presign_receipt_upload(
            bucket=self.receipt_bucket,
            key=f"{checkout.tenant_slug}/{checkout.order_id}.pdf",
            request_id=f"receipt-{checkout.order_id}",
        )
        return OrderResult(
            order_id=checkout.order_id,
            fulfillment=Fulfillment(state="queued"),
            receipt=Receipt(state="upload_pending", upload_url=str(upload["url"])),
            customer_update=CustomerOrderUpdate(
                order_id=checkout.order_id,
                customer_email=checkout.customer_email,
                tenant_hostname=hostname,
                message="Payment received; fulfillment queued and receipt upload prepared.",
            ),
        )
