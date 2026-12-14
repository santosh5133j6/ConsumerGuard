import io
import re
from datetime import timedelta

import pytest
from werkzeug.security import check_password_hash

from consumerguard import create_app
from consumerguard.models import Purchase, User, db, today
from consumerguard.services import score_url

PASSWORD = "test-only-long-password"


@pytest.fixture
def config(tmp_path):
    return {"TESTING": True, "SECRET_KEY": "pytest-only",
            "SESSION_COOKIE_SECURE": False,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.sqlite3').as_posix()}"}


@pytest.fixture
def app(config):
    return create_app(config)


@pytest.fixture
def client(app):
    return app.test_client()


def post(client, path, data, page=None):
    form = client.get(page or path)
    token = re.search(rb'name="csrf_token" value="([^"]+)"', form.data)
    assert token, (path, form.status_code)
    return client.post(path, data={**data, "csrf_token": token[1].decode()})


def register(client, email="sam@example.test"):
    response = post(client, "/register", {"name": "Sam Patel", "email": email,
                                          "new_password": PASSWORD, "confirm_password": PASSWORD})
    assert response.status_code == 302
    return response


def purchase(client, **overrides):
    fields = {"product": "Headphones", "seller": "Example Retail", "bought": str(today()),
              "category": "Electronics", "amount": "1599.99", "order_id": "CG-100", "payment": "UPI"}
    response = post(client, "/records/purchases/new", {**fields, **overrides})
    assert response.status_code == 302, response.get_data(as_text=True)
    return response.location


def linked(client, module, **fields):
    response = post(client, f"/records/{module}/new", {"purchase_id": 1, **fields})
    assert response.status_code == 302, response.get_data(as_text=True)
    return response.location


def test_auth_theme_password_and_session_revocation(app, client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/").status_code == 200
    assert client.post("/register").status_code == 400
    register(client)
    second = app.test_client()
    assert post(second, "/login", {"email": "sam@example.test", "password": PASSWORD}).status_code == 302
    assert post(client, "/settings", {"name": "Sam Updated", "email": "sam@example.test",
                                      "theme": "dark"}).status_code == 302
    assert b'data-theme="dark"' in client.get("/dashboard").data
    assert post(client, "/settings", {"action": "password", "password": PASSWORD,
                                      "new_password": PASSWORD + "2",
                                      "confirm_password": PASSWORD + "2"}).status_code == 302
    assert second.get("/dashboard").status_code == 302
    with app.app_context():
        user = db.session.get(User, 1)
        assert user.password_hash != PASSWORD
        assert check_password_hash(user.password_hash, PASSWORD + "2")
    assert post(client, "/logout", {}, "/dashboard").status_code == 302
    assert client.get("/settings").status_code == 302
    assert post(client, "/login", {"email": "sam@example.test", "password": PASSWORD}).status_code == 200
    assert post(client, "/login", {"email": "sam@example.test", "password": PASSWORD + "2"}).status_code == 302


def test_receipts_filter_export_and_account_isolation(app, client):
    register(client)
    invalid = post(client, "/records/purchases/new", {
        "product": "Invalid", "seller": "Shop", "bought": str(today()), "category": "Other",
        "amount": "10", "order_id": "1", "payment": "UPI", "document": (io.BytesIO(b"<html>"), "fake.pdf")
    })
    assert b"Upload a PDF" in invalid.data
    path = purchase(client, document=(io.BytesIO(b"%PDF-1.7\nexample"), "receipt.pdf"))
    second_path = purchase(client, product="=cmd", amount="9.00", category="Other")
    assert b"Headphones" in client.get(path).data
    assert b"Headphones" in client.get("/records/purchases?q=head&category=Electronics&sort=highest").data
    assert b"Headphones" not in client.get("/records/purchases?q=unmatched").data
    assert b"'=cmd" in client.get("/purchases/export").data
    assert b"=cmd" not in client.get("/purchases/export?category=Electronics").data
    receipt = client.get(path + "/download")
    assert receipt.data.startswith(b"%PDF")
    assert "attachment" in receipt.headers["Content-Disposition"]
    other = app.test_client()
    register(other, "other@example.test")
    assert other.get(path).status_code == 404
    assert other.get(path + "/edit").status_code == 404
    assert other.get(path + "/download").status_code == 404
    assert post(other, path + "/delete", {}, "/dashboard").status_code == 404
    assert b"Headphones" not in other.get("/purchases/export").data
    fields = {"product": "Revised", "seller": "Shop", "bought": str(today()), "category": "Other",
              "amount": "12", "order_id": "2", "payment": "Cash"}
    assert post(client, second_path + "/edit", fields).status_code == 302
    assert b"Revised" in client.get(second_path).data


def test_warranty_and_refund_alerts_timeline_and_cascade(client):
    register(client)
    path = purchase(client)
    expiry = today() + timedelta(days=7)
    warranty_fields = {"start": str(today()), "expiry": str(expiry)}
    warranty = linked(client, "warranties", **warranty_fields,
                      document=(io.BytesIO(b"%PDF-1.7\npolicy"), "warranty.pdf"))
    assert b"Expiring soon" in client.get(warranty).data
    assert client.get(warranty + "/download").data.startswith(b"%PDF")
    refund_fields = {"amount": "100.01", "reason": "Returned", "status": "Pending",
                     "requested": str(today() - timedelta(days=3)),
                     "expected": str(today() - timedelta(days=1))}
    refund = linked(client, "refunds", **refund_fields)
    assert b"Overdue" in client.get(refund).data
    alerts_page = client.get("/notifications")
    assert b"Refund overdue" in alerts_page.data and b"Warranty expires" in alerts_page.data
    key = f"warranties:1:{expiry}"
    for _ in range(2):
        assert post(client, "/notifications", {"key": key, "state": "read"}).status_code == 302
    assert b"Mark unread" in client.get("/notifications").data
    assert post(client, "/notifications", {"key": key, "state": "unread"}).status_code == 302
    assert b"Mark unread" not in client.get("/notifications").data
    assert post(client, refund + "/edit", {
        **refund_fields, "purchase_id": 1, "status": "Completed"}).status_code == 302
    detail = client.get(refund).data
    assert b"Status timeline" in detail and b"Pending" in detail and b"Completed" in detail
    assert b"Refund overdue" not in client.get("/notifications").data
    assert post(client, warranty + "/edit", {
        **warranty_fields, "purchase_id": 1, "expiry": str(today() + timedelta(days=45))}).status_code == 302
    assert b"Warranty expires" not in client.get("/notifications").data
    assert post(client, path + "/delete", {}, path).status_code == 302
    assert client.get(warranty).status_code == 404
    assert client.get(refund).status_code == 404


def test_complaint_preview_edit_export_and_delete(client):
    register(client)
    response = post(client, "/records/complaints/new", {
        "customer": "Sam", "contact": "sam@example.test", "seller": "Example Seller",
        "seller_contact": "Support office", "product": "Camera", "order_id": "C-1",
        "category": "Non-delivery", "problem": "<script>test</script>", "resolution": "Refund the payment"
    })
    assert response.status_code == 302
    path = response.location
    preview = client.get(path)
    assert b"&lt;script&gt;test&lt;/script&gt;" in preview.data
    assert b"Copy letter" in preview.data
    assert b"Refund the payment" in client.get(path + "/download").data
    assert post(client, path + "/edit", {"letter": "Revised letter"}).status_code == 302
    assert client.get(path + "/download").data == b"Revised letter"
    assert b"National Consumer Helpline" in client.get("/records/complaints").data
    assert post(client, path + "/delete", {}, path).status_code == 302
    assert client.get(path).status_code == 404


def test_scan_history_and_analytics_date_filter(client):
    register(client)
    purchase(client)
    response = post(client, "/records/scans/new", {"url": "http://user:secret@verify.example.test/path?token=x"})
    assert response.status_code == 302
    path = response.location
    detail = client.get(path).data
    assert b"High risk" in detail and b"secret" not in detail and b"token=x" not in detail
    assert b"verify.example.test" in client.get("/records/scans").data
    analytic = client.get("/analytics").data
    assert b"1599.99" in analytic and b"Website risk by month" in analytic
    assert b"1599.99" not in client.get("/analytics?to=2000-01-01").data
    assert b"Enter a valid date range" in client.get("/analytics?from=bad").data
    assert post(client, path + "/delete", {}, path).status_code == 302


def test_restart_persists_records(config, app):
    first = app.test_client()
    register(first)
    path = purchase(first, document=(io.BytesIO(b"%PDF-1.7\nreceipt"), "receipt.pdf"))
    with app.app_context():
        db.engine.dispose()
    restarted = create_app(config)
    second = restarted.test_client()
    assert post(second, "/login", {"email": "sam@example.test", "password": PASSWORD}).status_code == 302
    assert b"Headphones" in second.get(path).data
    assert b"1,599.99" in second.get("/dashboard").data
    assert second.get(path + "/download").data.endswith(b"receipt")
    with restarted.app_context():
        assert db.session.get(Purchase, 1).amount == 159999


def test_empty_modules_errors_and_request_limit(client, app):
    register(client)
    for endpoint in ("dashboard", "analytics", "notifications", "settings", "records/purchases",
                     "records/warranties", "records/refunds", "records/scans", "records/complaints",
                     "records/purchases/new", "records/warranties/new", "records/refunds/new"):
        assert client.get("/" + endpoint).status_code == 200
    assert client.get("/missing").status_code == 404
    response = client.post("/records/purchases/new", data=b"x" * (6 * 1024 * 1024 + 1),
                           content_type="application/x-www-form-urlencoded")
    assert response.status_code == 413
    app.config["PROPAGATE_EXCEPTIONS"] = False
    assert app.handle_http_exception is not None
    with app.test_request_context():
        from werkzeug.exceptions import InternalServerError
        _, status = app.handle_http_exception(InternalServerError())
        assert status == 500


@pytest.mark.parametrize("raw", ["ftp://example.com", "http://bad host.test", "https://x.test:bogus",
                                 "https://bad-.test", "localhost", "https://example.test\\@other.test"])
def test_invalid_urls(raw):
    with pytest.raises(ValueError):
        score_url(raw)


def test_low_and_moderate_url_scores():
    assert score_url("example.com") == ("https://example.com", 0, [])
    origin, score, indicators = score_url("http://example.com")
    assert origin == "http://example.com" and score == 35 and len(indicators) == 1
