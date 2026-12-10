"""
找回密码接口测试
覆盖: 防账号枚举、开发模式返回链接、令牌一次性、过期失效、冷却时间、重新申请作废旧链接
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import settings
from app.models import PasswordResetToken


def _register(client, username="resetuser", email="reset@example.com", password="oldpassword"):
    resp = client.post("/auth/register", json={"username": username, "email": email, "password": password})
    assert resp.status_code == 201


def _login(client, username="resetuser", password="oldpassword"):
    return client.post("/auth/login", data={"username": username, "password": password})


def _request_token(client, email="reset@example.com"):
    resp = client.post("/auth/forgot-password", json={"email": email})
    assert resp.status_code == 200
    reset_url = resp.json()["reset_url"]
    assert reset_url
    return parse_qs(urlparse(reset_url).query)["token"][0]


@pytest.fixture
def no_cooldown(monkeypatch):
    """测试里关掉冷却时间，避免连续申请被 429"""
    monkeypatch.setattr(settings, "reset_request_cooldown_seconds", 0)


class TestForgotPassword:
    def test_unknown_email_returns_same_message_without_link(self, client):
        resp = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})
        assert resp.status_code == 200
        assert "如果该邮箱已注册" in resp.json()["message"]
        assert resp.json()["reset_url"] is None

    def test_known_email_returns_dev_reset_link(self, client):
        _register(client)
        resp = client.post("/auth/forgot-password", json={"email": "reset@example.com"})
        assert resp.status_code == 200
        reset_url = resp.json()["reset_url"]
        assert reset_url.startswith(settings.frontend_base_url.rstrip("/") + "/reset-password?token=")

    def test_invalid_email_rejected(self, client):
        resp = client.post("/auth/forgot-password", json={"email": "not-an-email"})
        assert resp.status_code == 422

    def test_cooldown_blocks_second_request(self, client):
        _register(client)
        assert client.post("/auth/forgot-password", json={"email": "reset@example.com"}).status_code == 200
        resp = client.post("/auth/forgot-password", json={"email": "reset@example.com"})
        assert resp.status_code == 429


class TestResetPassword:
    def test_reset_with_valid_token(self, client, no_cooldown):
        _register(client)
        token = _request_token(client)

        resp = client.post("/auth/reset-password", json={"token": token, "new_password": "newpassword"})
        assert resp.status_code == 200
        assert "密码已重置" in resp.json()["message"]

        assert _login(client).status_code == 401
        assert _login(client, password="newpassword").status_code == 200

    def test_token_is_single_use(self, client, no_cooldown):
        _register(client)
        token = _request_token(client)
        assert client.post("/auth/reset-password", json={"token": token, "new_password": "newpassword"}).status_code == 200
        resp = client.post("/auth/reset-password", json={"token": token, "new_password": "anotherpassword"})
        assert resp.status_code == 400

    def test_invalid_token_rejected(self, client):
        resp = client.post("/auth/reset-password", json={"token": "not-a-real-token", "new_password": "newpassword"})
        assert resp.status_code == 400

    def test_expired_token_rejected(self, client, db, no_cooldown):
        _register(client)
        token = _request_token(client)
        record = db.query(PasswordResetToken).one()
        record.expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1)
        db.commit()

        resp = client.post("/auth/reset-password", json={"token": token, "new_password": "newpassword"})
        assert resp.status_code == 400

    def test_new_request_invalidates_previous_token(self, client, no_cooldown):
        _register(client)
        first = _request_token(client)
        second = _request_token(client)

        resp = client.post("/auth/reset-password", json={"token": first, "new_password": "newpassword"})
        assert resp.status_code == 400
        resp = client.post("/auth/reset-password", json={"token": second, "new_password": "newpassword"})
        assert resp.status_code == 200

    def test_short_password_rejected(self, client, no_cooldown):
        _register(client)
        token = _request_token(client)
        resp = client.post("/auth/reset-password", json={"token": token, "new_password": "123"})
        assert resp.status_code == 422
