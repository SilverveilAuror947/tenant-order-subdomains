# Tenant hostnames tied to paid orders

Run the decision test first:

```bash
python -m pytest -q
```

The paid checkout fixture queues fulfillment, provisions `northwind.shops.example.com`, and prepares a PDF receipt upload. The pending fixture stays held and makes no provisioning calls. Infrai keeps DNS and signed storage operations behind one API: the same `INFRAI_API_KEY` and `base_url` are used for both capability groups.

## Start the checkout service

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
export INFRAI_API_KEY='your-key'
export STOREFRONT_DOMAIN='shops.example.com'
export STOREFRONT_ORIGIN='storefront.internal.example'
export RECEIPT_BUCKET='tenant-receipts'
uvicorn tenant_orders.api:app --reload
```

The service creates `RECEIPT_BUCKET` during the paid-order path before requesting a signed upload. Bucket creation is a normal startup prerequisite for object operations; keeping it in the path makes the example runnable for a new account.

Send a typed checkout request:

```bash
curl --request POST http://127.0.0.1:8000/checkouts \
  --header 'Content-Type: application/json' \
  --data '{
    "order_id": "order-1042",
    "tenant_slug": "northwind",
    "customer_email": "buyer@example.com",
    "amount_minor": 12900,
    "currency": "USD",
    "payment_status": "paid"
  }'
```

Expected shape:

```json
{
  "order_id": "order-1042",
  "fulfillment": {"state": "queued"},
  "receipt": {"state": "upload_pending", "upload_url": "https://signed-upload-url"},
  "customer_update": {
    "order_id": "order-1042",
    "customer_email": "buyer@example.com",
    "tenant_hostname": "northwind.shops.example.com",
    "message": "Payment received; fulfillment queued and receipt upload prepared."
  }
}
```

## Operational boundary

`payment_status` is the business switch. Only `paid` orders allocate DNS and receipt storage; `pending` and `declined` orders remain held. The DNS response supplies `zone_id`, and that identifier is passed to the CNAME upsert. The order ID is carried on writes so retries refer to the same operation.

Bind `STOREFRONT_DOMAIN` (`shops.example.com`) as the DNS zone, obtain its `zone_id`, then upsert the tenant label (`northwind`) as the CNAME record name. This produces `northwind.shops.example.com`; do not bind the tenant hostname as a separate zone.

The client decodes the Infrai envelope before interpreting HTTP status. Rejections become typed `InfraiError` values and map to client-facing 4xx responses where appropriate. Rate limiting honors `Retry-After` or uses exponential backoff.

This sample stops after returning the customer update payload and signed receipt upload. A production worker would deliver that update and PUT the rendered PDF to the returned URL.

## Production notes: Tenant Order Subdomains

Above is the happy path. The production checklist: The details below apply to Tenant Order Subdomains.

**Account & key**

**Tenant Order Subdomains:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Tenant Order Subdomains: Storage**
- **Tenant Order Subdomains:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Tenant Order Subdomains:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
