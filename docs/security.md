# Security model and limitations

## Implemented controls

- Strict domain validation for identifiers, descriptions, postal codes, email shape, ratings, currency codes, amounts, and timezone-aware timestamps.
- Parameterized SQL statements and SQLite foreign-key enforcement.
- Explicit repair lifecycle transitions and quote/deposit invariants.
- One shared bearer token for write routes and repair/analytics reads.
- Constant-time token comparison with `hmac.compare_digest`.
- Protected API routes fail closed when `MEND_API_TOKEN` is absent.
- JSON request bodies are limited to 1 MiB and decoded as strict UTF-8.
- Unexpected errors return a generic message while details are written to application logs with a request ID.
- Responses disable caching and set `X-Content-Type-Options: nosniff`.
- Append-only payment ledger enforced by SQLite triggers.
- No secrets or real customer records are included in the repository.

## Important deployment limitations

This is an initial security baseline, not a full production identity system.

1. The shared token does not create individual user identities, roles, or tenant boundaries. Any holder can read all protected repair records and perform every exposed mutation. Do not issue it to untrusted end users.
2. Provider registration defaults to `pending`, but an external identity/license verification workflow is not implemented.
3. Public provider discovery returns the contact email and phone provided at registration. Review consent, data minimization, retention, and privacy notice requirements before production use.
4. The WSGI development server is single-process and does not provide TLS, rate limiting, request quotas, or robust worker isolation.
5. The deposit workflow records internal states only. There is no payment processor, webhook signature verification, settlement reconciliation, or automated refund.
6. No account recovery, MFA, session management, abuse reporting, or moderation system is implemented.
7. No third-party dependency is required at runtime. Re-run dependency and container scans when dependencies or base images change.

## Required before public multi-user launch

- Replace the shared token with managed identity and scoped authorization.
- Enforce homeowner/provider/admin authorization on every resource and action.
- Hide private provider contact data unless the requester is authorized and the provider has consented.
- Put the API behind HTTPS and a reverse proxy or production WSGI server.
- Add rate limiting, IP abuse controls, security headers, and request tracing.
- Define retention/deletion/export workflows and a privacy impact assessment for personal data.
- Add a reviewed provider verification workflow.
- Integrate payments through a real provider only after webhook authentication, idempotency, refunds, reconciliation, and compliance are designed.
- Run threat modelling and an external security review.
