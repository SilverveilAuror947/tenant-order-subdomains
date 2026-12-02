from tenant_orders.order_service import CheckoutRequest, OrderService


class RecordingInfrai:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def add_domain(self, domain: str, request_id: str) -> dict:
        self.calls.append(("add_domain", domain))
        return {"zone_id": "zone_tenant_42"}

    def upsert_cname(
        self, zone_id: str, name: str, content: str, request_id: str
    ) -> dict:
        self.calls.append(("upsert_cname", (zone_id, name, content)))
        return {"record_id": "record_42"}

    def create_bucket(self, name: str) -> dict:
        self.calls.append(("create_bucket", name))
        return {"name": name}

    def presign_receipt_upload(self, bucket: str, key: str, request_id: str) -> dict:
        self.calls.append(("presign_receipt_upload", (bucket, key)))
        return {"url": "https://signed.example/receipt"}


def service(client: RecordingInfrai) -> OrderService:
    return OrderService(client, "shops.example.com", "edge.example.net", "receipts")


def test_paid_checkout_provisions_hostname_and_receipt_upload() -> None:
    client = RecordingInfrai()
    result = service(client).accept_checkout(
        CheckoutRequest(
            order_id="order-1042",
            tenant_slug="northwind",
            customer_email="buyer@example.com",
            amount_minor=12900,
            currency="USD",
            payment_status="paid",
        )
    )

    assert result.fulfillment.state == "queued"
    assert result.receipt.state == "upload_pending"
    assert result.customer_update.tenant_hostname == "northwind.shops.example.com"
    assert client.calls[0] == ("add_domain", "shops.example.com")
    assert client.calls[1] == (
        "upsert_cname",
        ("zone_tenant_42", "northwind", "edge.example.net"),
    )


def test_pending_checkout_holds_without_provisioning() -> None:
    client = RecordingInfrai()
    result = service(client).accept_checkout(
        CheckoutRequest(
            order_id="order-1043",
            tenant_slug="northwind",
            customer_email="buyer@example.com",
            amount_minor=12900,
            currency="USD",
            payment_status="pending",
        )
    )

    assert result.fulfillment.state == "held"
    assert result.receipt.state == "not_requested"
    assert client.calls == []
