import os

from fastapi import FastAPI, HTTPException

from .infrai_client import InfraiClient, InfraiError
from .order_service import CheckoutRequest, OrderResult, OrderService


app = FastAPI(title="Tenant order subdomains")


def build_service() -> OrderService:
    api_key = os.environ["INFRAI_API_KEY"]
    return OrderService(
        infrai=InfraiClient(api_key, base_url="https://api.infrai.cc/v1"),
        storefront_domain=os.environ["STOREFRONT_DOMAIN"],
        storefront_origin=os.environ["STOREFRONT_ORIGIN"],
        receipt_bucket=os.environ.get("RECEIPT_BUCKET", "tenant-receipts"),
    )


@app.post("/checkouts", response_model=OrderResult)
def create_checkout(checkout: CheckoutRequest) -> OrderResult:
    try:
        return build_service().accept_checkout(checkout)
    except InfraiError as exc:
        client_status = exc.status_code if 400 <= exc.status_code < 500 else 502
        raise HTTPException(
            status_code=client_status,
            detail={"code": exc.code, "message": exc.detail.get("message", str(exc))},
        ) from exc
