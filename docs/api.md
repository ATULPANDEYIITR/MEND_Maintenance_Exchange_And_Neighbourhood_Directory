# MEND HTTP API

Base URL for local development: `http://127.0.0.1:8000`.

All request bodies must be UTF-8 JSON objects with `Content-Type: application/json`. Write requests and repair/analytics reads require:

```http
Authorization: Bearer <MEND_API_TOKEN>
```

Responses are JSON. Successful responses use `{"data": ..., "request_id": "..." }`; errors use `{"error": {"code": "...", "message": "..."}, "request_id": "..." }`. Every response includes `X-Request-ID`, `Cache-Control: no-store`, and `X-Content-Type-Options: nosniff`.

The request body limit is 1 MiB. List endpoints accept `limit` from 1 to 100 and a non-negative `offset`.

## Health and readiness

- `GET /healthz`: process is responding.
- `GET /readyz`: database is reachable and ready.

## Provider discovery

`GET /v1/providers?category=appliance&postal_code=226001&limit=20&offset=0`

Provider listing is public and returns provider contact fields supplied at registration. Do not enter private personal contact data unless the deployment's privacy notice and consent process permit it.

`GET /v1/matching/providers?category=appliance&postal_code=226001&limit=20`

Ranking is deterministic: verified providers first, then average rating, completed repairs, name, and identifier. Providers without feedback have no numeric rating. Matching does not guarantee availability at a future appointment time.

## Register a provider

`POST /v1/providers`

```json
{
  "name": "Neighbourhood Appliance Repair",
  "primary_category": "appliance",
  "service_area_postcodes": ["226001", "226002"],
  "contact_email": "repairs@example.org",
  "phone": "+91-00000-00000"
}
```

New providers receive `pending` verification status. Registration does not verify identity, licenses, insurance, or qualifications.

## Create a repair request

`POST /v1/repairs`

```json
{
  "homeowner_id": "homeowner-123",
  "title": "Ceiling fan repair",
  "description": "The ceiling fan is making noise and stops intermittently.",
  "category": "appliance",
  "postal_code": "226001"
}
```

## Create and accept a quotation

`POST /v1/repairs/{repair_id}/quotes`

```json
{
  "provider_id": "provider-id-from-registration",
  "amount_cents": 125000,
  "currency": "INR",
  "notes": "Parts and labour estimate"
}
```

Amounts are integer minor units. For INR, 125000 represents ₹1,250.00. Quotation expiry defaults to seven days from creation.

`POST /v1/repairs/{repair_id}/quotes/{quote_id}/accept`

Acceptance assigns the provider to the repair and rejects other pending quotations.

## Update repair status

`POST /v1/repairs/{repair_id}/status`

```json
{"status": "in_progress"}
```

Allowed transitions are enforced in the service. A repair becomes assigned only through quotation acceptance. Completed repairs receive a completion timestamp.

## Record and update a deposit

`POST /v1/repairs/{repair_id}/deposits/{quote_id}`

```json
{
  "amount_cents": 25000,
  "currency": "INR",
  "external_reference": "manual-receipt-reference"
}
```

A deposit cannot exceed the accepted quote or use a different currency. The record does not initiate or confirm a bank/card transaction. `POST /v1/deposits/{deposit_id}/capture` and `POST /v1/deposits/{deposit_id}/refund` change internal states and append ledger entries; connect these actions to verified payment-provider webhooks before representing real money movement.

## Feedback and analytics

`POST /v1/repairs/{repair_id}/feedback` accepts `homeowner_id`, integer `rating` from 1 to 5, and optional comments. Only the request's homeowner can submit one review after completion.

`GET /v1/analytics` returns aggregate repair counts, completion rate, quote acceptance rate, average resolution hours, and provider verification counts.

## Error codes

| HTTP | Code | Meaning |
|---:|---|---|
| 400 | `invalid_request` | Invalid JSON, parameter, or domain validation |
| 401 | `unauthorized` | Missing or invalid bearer token |
| 404 | `not_found` | Resource or route does not exist |
| 409 | `conflict` | Lifecycle or uniqueness conflict |
| 500 | `internal_error` | Unexpected server-side error; inspect logs using request ID |
| 503 | `unauthorized` | Protected API is disabled because no token is configured |
