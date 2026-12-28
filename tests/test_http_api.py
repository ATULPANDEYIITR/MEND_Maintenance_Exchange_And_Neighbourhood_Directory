import io
import json

from mend_maintenance_exchange_and_neighbourhood_directory.http import create_app


def request(app, method, path, payload=None, token=None, query=""):
    raw = json.dumps(payload).encode("utf-8") if payload is not None else b""
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_TYPE": "application/json" if payload is not None else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
    }
    if token:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    captured = {}

    def start_response(status, headers):
        captured["status"] = int(status.split()[0])
        captured["headers"] = dict(headers)

    body = b"".join(app(environ, start_response))
    return captured["status"], captured["headers"], json.loads(body)


def test_health_ready_and_provider_discovery_are_public():
    app = create_app(":memory:", "test-token")
    assert request(app, "GET", "/healthz")[0] == 200
    assert request(app, "GET", "/readyz")[0] == 200
    assert request(app, "GET", "/v1/providers")[0] == 200
    app.database.close()


def test_write_routes_require_bearer_token_and_repair_reads_are_protected():
    app = create_app(":memory:", "test-token")
    payload = {
        "name": "Local Repair",
        "primary_category": "appliance",
        "service_area_postcodes": ["226001"],
    }
    assert request(app, "POST", "/v1/providers", payload)[0] == 401
    status, _, body = request(app, "POST", "/v1/providers", payload, token="test-token")
    assert status == 201
    provider_id = body["data"]["id"]

    repair_payload = {
        "homeowner_id": "homeowner-1",
        "title": "Fan inspection",
        "description": "The fan has begun making an unusual grinding noise.",
        "category": "appliance",
        "postal_code": "226001",
    }
    status, _, body = request(
        app, "POST", "/v1/repairs", repair_payload, token="test-token"
    )
    assert status == 201
    repair_id = body["data"]["id"]
    assert request(app, "GET", f"/v1/repairs/{repair_id}")[0] == 401
    assert request(app, "GET", f"/v1/repairs/{repair_id}", token="test-token")[0] == 200
    accepted_quote = app.service.create_quotation(
        repair_id, {"provider_id": provider_id, "amount_cents": 15000}, actor_id="provider-1"
    )
    status, _, accepted_body = request(
        app, "POST", f"/v1/repairs/{repair_id}/quotes/{accepted_quote['id']}/accept",
        token="test-token",
    )
    assert status == 200
    assert accepted_body["data"]["status"] == "assigned"
    app.database.close()


def test_missing_secret_disables_protected_writes():
    app = create_app(":memory:", api_token="")
    payload = {
        "name": "Local Repair",
        "primary_category": "appliance",
        "service_area_postcodes": ["226001"],
    }
    status, _, body = request(app, "POST", "/v1/providers", payload)
    assert status == 503
    assert body["error"]["code"] == "service_unavailable"
    app.database.close()



def test_public_provider_directory_redacts_contact_information():
    app = create_app(":memory:", "test-token")
    app.service.register_provider(
        {
            "name": "Local Repair",
            "primary_category": "appliance",
            "service_area_postcodes": ["226001"],
            "contact_email": "private@example.org",
            "phone": "+91-9000000000",
        },
        actor_id="admin",
    )
    status, _, body = request(app, "GET", "/v1/providers")
    assert status == 200
    provider = body["data"]["items"][0]
    assert "contact_email" not in provider
    assert "phone" not in provider
    app.database.close()
