# MEND development roadmap

This roadmap is based on the repository assessment in [initial-assessment.md](assessment/initial-assessment.md). Priorities are ordered to build a coherent usable system rather than add unrelated file count.

## Prioritized milestones

### P0 - Reliability baseline
1. Repair Python package metadata and remove the TOML BOM that breaks installation.
2. Expand CI to supported Python versions, linting, compilation, dependency checks, and coverage.
3. Correct package documentation and define local development commands.
4. Establish a test layout for domain, persistence, and API behaviour.

### P1 - Domain and data foundations
5. Introduce typed domain entities for providers, repair requests, quotations, deposits, service events, and feedback.
6. Add canonical enums and validation rules for categories, statuses, currencies, and lifecycle transitions.
7. Implement a SQLite schema and versioned migration runner.
8. Add repository interfaces and transaction-safe SQLite implementations.
9. Add indexes for provider discovery, repair status, timestamps, and foreign-key joins.
10. Add audit-event persistence with actor, action, target, timestamp, and metadata.

### P2 - Marketplace workflows
11. Implement provider registration, service categories, service areas, availability, and verification status.
12. Implement repair-request creation, updates, assignment, cancellation, and lifecycle transition guards.
13. Implement quotation creation, expiry, revision, acceptance, and rejection.
14. Implement deposit recording, refund state, and balanced append-only ledger entries without pretending to process real payments.
15. Implement repair history and service completion records.
16. Implement customer feedback with rating bounds and one-review-per-completed-repair rules.
17. Implement deterministic provider matching by category, service area, availability, rating, and response history.

### P3 - API and security
18. Add a versioned JSON HTTP API with consistent response envelopes and HTTP status codes.
19. Add bearer-token authentication for write operations and explicit read/write permission boundaries.
20. Add request-size limits, safe JSON parsing, request IDs, structured logs, and generic internal error responses.
21. Add health and readiness endpoints that distinguish process health from database readiness.
22. Add pagination, filtering, and stable ordering for provider and repair listings.

### P4 - Operations and insight
23. Add operational analytics for repair completion, quote conversion, provider response, and average resolution time.
24. Add exportable aggregate reporting with privacy-conscious field selection.
25. Add Docker packaging, non-root runtime, health check, and persistent-volume guidance.
26. Add security/dependency automation and a hardened GitHub Actions workflow.
27. Add database backup/restore and migration runbooks.
28. Add API, architecture, security, and operations documentation with reproducible examples.

### P5 - Production evolution (requires external decisions)
29. Replace the local SQLite deployment with PostgreSQL when concurrent multi-instance production operation is required.
30. Integrate an actual payment provider only after merchant onboarding, webhook verification, refund policy, and compliance review.
31. Add managed identity, email/SMS notifications, object storage, and geospatial search only after provider and privacy requirements are selected.
32. Add load testing, observability export, SLOs, and deployment automation for the chosen hosting environment.

## Acceptance criteria

A milestone is complete only when:
- business logic is implemented and connected to the application flow;
- invalid and boundary inputs are tested;
- the public interface and documentation are updated;
- relevant automated checks have run successfully;
- the change is committed separately on a development branch; and
- the remote commit and workflow result are verified.

## Explicit non-goals for the initial foundation

- No fake payment gateway, fabricated provider credentials, or seeded customer records.
- No production identity-verification claim.
- No frontend framework added before a functioning API/domain contract exists.
- No hard-coded location assumptions or external service dependency without an explicit integration contract.
