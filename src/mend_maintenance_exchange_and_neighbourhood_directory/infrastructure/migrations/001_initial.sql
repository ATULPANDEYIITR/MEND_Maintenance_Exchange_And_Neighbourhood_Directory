BEGIN IMMEDIATE;

CREATE TABLE providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 120),
    primary_category TEXT NOT NULL CHECK(primary_category IN (
        'appliance', 'clothing', 'furniture', 'bicycle',
        'electrical', 'plumbing', 'painting', 'other'
    )),
    service_area_postcodes TEXT NOT NULL,
    contact_email TEXT,
    phone TEXT,
    is_available INTEGER NOT NULL DEFAULT 1 CHECK(is_available IN (0, 1)),
    verification_status TEXT NOT NULL DEFAULT 'pending'
        CHECK(verification_status IN ('pending', 'verified', 'suspended')),
    created_at TEXT NOT NULL
);

CREATE TABLE repair_requests (
    id TEXT PRIMARY KEY,
    homeowner_id TEXT NOT NULL,
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
    description TEXT NOT NULL CHECK(length(description) BETWEEN 10 AND 5000),
    category TEXT NOT NULL CHECK(category IN (
        'appliance', 'clothing', 'furniture', 'bicycle',
        'electrical', 'plumbing', 'painting', 'other'
    )),
    postal_code TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK(status IN ('open', 'quoted', 'assigned', 'in_progress', 'completed', 'cancelled')),
    assigned_provider_id TEXT REFERENCES providers(id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    CHECK((status = 'completed' AND completed_at IS NOT NULL) OR status != 'completed'),
    CHECK((status = 'assigned' AND assigned_provider_id IS NOT NULL) OR status != 'assigned')
);

CREATE TABLE quotations (
    id TEXT PRIMARY KEY,
    repair_request_id TEXT NOT NULL REFERENCES repair_requests(id) ON DELETE CASCADE,
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0 AND amount_cents <= 100000000000),
    currency TEXT NOT NULL CHECK(length(currency) = 3),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK(status IN ('pending', 'accepted', 'rejected', 'expired')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE deposits (
    id TEXT PRIMARY KEY,
    repair_request_id TEXT NOT NULL REFERENCES repair_requests(id) ON DELETE RESTRICT,
    quotation_id TEXT NOT NULL UNIQUE REFERENCES quotations(id) ON DELETE RESTRICT,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL CHECK(length(currency) = 3),
    status TEXT NOT NULL DEFAULT 'recorded'
        CHECK(status IN ('recorded', 'captured', 'refunded')),
    created_at TEXT NOT NULL,
    external_reference TEXT
);

CREATE TABLE repair_events (
    id TEXT PRIMARY KEY,
    repair_request_id TEXT NOT NULL REFERENCES repair_requests(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE feedback (
    id TEXT PRIMARY KEY,
    repair_request_id TEXT NOT NULL UNIQUE REFERENCES repair_requests(id) ON DELETE RESTRICT,
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
    homeowner_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comments TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE audit_events (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE payment_ledger (
    id TEXT PRIMARY KEY,
    deposit_id TEXT NOT NULL REFERENCES deposits(id) ON DELETE RESTRICT,
    entry_type TEXT NOT NULL CHECK(entry_type IN ('deposit_recorded', 'deposit_captured', 'deposit_refunded')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL CHECK(length(currency) = 3),
    created_at TEXT NOT NULL
);

CREATE INDEX idx_providers_category_available ON providers(primary_category, is_available);
CREATE INDEX idx_repairs_status_created ON repair_requests(status, created_at DESC);
CREATE INDEX idx_repairs_postcode_category ON repair_requests(postal_code, category);
CREATE INDEX idx_quotes_repair_status ON quotations(repair_request_id, status);
CREATE INDEX idx_quotes_provider_created ON quotations(provider_id, created_at DESC);
CREATE INDEX idx_events_repair_created ON repair_events(repair_request_id, created_at);
CREATE INDEX idx_feedback_provider ON feedback(provider_id, rating);
CREATE INDEX idx_audit_target_created ON audit_events(target_type, target_id, created_at);
CREATE INDEX idx_ledger_deposit_created ON payment_ledger(deposit_id, created_at);

CREATE TRIGGER prevent_ledger_update
BEFORE UPDATE ON payment_ledger
BEGIN
    SELECT RAISE(ABORT, 'payment ledger is append-only');
END;

CREATE TRIGGER prevent_ledger_delete
BEFORE DELETE ON payment_ledger
BEGIN
    SELECT RAISE(ABORT, 'payment ledger is append-only');
END;

PRAGMA user_version = 1;
COMMIT;
