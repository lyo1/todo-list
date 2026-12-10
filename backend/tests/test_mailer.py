"""
邮件发送测试
用一个本地假 SMTP 服务器验证真实握手、AUTH LOGIN 与正文内容，
不依赖外网和真实邮箱授权码。
"""

import base64
import email
import socket
import threading

from app.config import Settings, settings
from app.mailer import send_password_reset_email


class FakeSmtpServer:
    """最小可用的 SMTP 服务器：支持 EHLO / AUTH LOGIN / MAIL / RCPT / DATA / QUIT"""

    def __init__(self):
        self._sock = socket.socket()
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(1)
        self.port = self._sock.getsockname()[1]
        self.messages: list[str] = []
        self.auth: list[tuple[str, str]] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self):
        self._thread.start()

    def join(self, timeout=5):
        self._thread.join(timeout)

    def _serve(self):
        conn, _ = self._sock.accept()
        file = conn.makefile("rb")
        conn.sendall(b"220 fake ESMTP\r\n")
        in_data = False
        buffer = b""
        while True:
            line = file.readline()
            if not line:
                break
            if in_data:
                if line.strip() == b".":
                    in_data = False
                    self.messages.append(buffer.decode("utf-8", "replace"))
                    buffer = b""
                    conn.sendall(b"250 OK queued\r\n")
                else:
                    buffer += line
                continue

            command = line.decode("utf-8", "replace").strip()
            upper = command.upper()
            if upper.startswith("EHLO"):
                conn.sendall(b"250-fake\r\n250-AUTH LOGIN PLAIN\r\n250 OK\r\n")
            elif upper.startswith("AUTH LOGIN"):
                parts = command.split()
                if len(parts) >= 3:
                    user = base64.b64decode(parts[2]).decode()
                    conn.sendall(b"334 UGFzc3dvcmQ6\r\n")
                    password = base64.b64decode(file.readline().strip()).decode()
                else:
                    conn.sendall(b"334 VXNlcm5hbWU6\r\n")
                    user = base64.b64decode(file.readline().strip()).decode()
                    conn.sendall(b"334 UGFzc3dvcmQ6\r\n")
                    password = base64.b64decode(file.readline().strip()).decode()
                self.auth.append((user, password))
                conn.sendall(b"235 Authentication successful\r\n")
            elif upper.startswith("AUTH PLAIN"):
                parts = command.split()
                payload = parts[2] if len(parts) >= 3 else file.readline().strip()
                parts_decoded = base64.b64decode(payload).decode().split("\x00")
                self.auth.append((parts_decoded[1], parts_decoded[2]))
                conn.sendall(b"235 Authentication successful\r\n")
            elif upper.startswith("DATA"):
                conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                in_data = True
            elif upper.startswith("QUIT"):
                conn.sendall(b"221 Bye\r\n")
                break
            else:
                conn.sendall(b"250 OK\r\n")

        conn.close()
        self._sock.close()


def _use_local_smtp(monkeypatch, port, **overrides):
    values = {
        "smtp_host": "127.0.0.1",
        "smtp_port": port,
        "smtp_ssl": False,
        "smtp_use_tls": False,
        "smtp_user": "sender@example.com",
        "smtp_password": "auth-code",
        "smtp_from": "Todo Demo <sender@example.com>",
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def test_send_email_over_smtp(monkeypatch):
    server = FakeSmtpServer()
    server.start()
    _use_local_smtp(monkeypatch, server.port)

    result = send_password_reset_email("to@example.com", "http://localhost:5173/reset-password?token=abc123")
    server.join()

    assert result is True
    assert ("sender@example.com", "auth-code") in server.auth

    message = email.message_from_string(server.messages[0])
    assert message["To"] == "to@example.com"
    assert "sender@example.com" in message["From"]
    body = message.get_payload(decode=True).decode("utf-8")
    assert "http://localhost:5173/reset-password?token=abc123" in body
    assert "30 分钟" in body


def test_dev_mode_without_smtp_returns_false(monkeypatch, caplog):
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "smtp_from", "")

    with caplog.at_level("WARNING"):
        result = send_password_reset_email("to@example.com", "http://localhost:5173/reset-password?token=dev")

    assert result is False
    assert "token=dev" in caplog.text


def test_half_configured_falls_back_to_dev_mode(monkeypatch, caplog):
    # 填了账号却没填授权码：应按未配置处理，避免既不发信也不返回链接
    monkeypatch.setattr(settings, "smtp_host", "smtp.qq.com")
    monkeypatch.setattr(settings, "smtp_from", "me@qq.com")
    monkeypatch.setattr(settings, "smtp_user", "me@qq.com")
    monkeypatch.setattr(settings, "smtp_password", "")

    with caplog.at_level("WARNING"):
        result = send_password_reset_email("to@example.com", "http://localhost:5173/reset-password?token=half")

    assert result is False
    assert "token=half" in caplog.text
    assert "SMTP_PASSWORD" in caplog.text


def test_connection_error_returns_false(monkeypatch):
    # 未监听的端口：应吞掉异常返回 False，而不是把 500 抛给前端
    _use_local_smtp(monkeypatch, 1, smtp_user="")

    assert send_password_reset_email("to@example.com", "http://localhost:5173/reset-password?token=x") is False


def test_settings_read_dotenv(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "SMTP_HOST=smtp.qq.com\nSMTP_PORT=465\nSMTP_SSL=true\nSMTP_FROM=me@qq.com\n",
        encoding="utf-8",
    )

    loaded = Settings(_env_file=env_file)

    assert loaded.smtp_host == "smtp.qq.com"
    assert loaded.smtp_port == 465
    assert loaded.smtp_ssl is True
    assert loaded.smtp_from == "me@qq.com"
