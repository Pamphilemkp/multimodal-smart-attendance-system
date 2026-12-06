"""Device traffic over HTTPS with certificate validation, against the real app served by uvicorn.

This proves the SERVER side and the verification rules (chain + host name) with a Python client.
It does NOT prove the ESP32's mbedTLS stack accepts this chain: that needs the board.
"""

from __future__ import annotations

import datetime
import socket
import ssl
import threading
import time

import httpx
import pytest
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tests.test_integrity import _setup_one_student


def _name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _make_ca(cn):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder().subject_name(_name(cn)).issuer_name(_name(cn)).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False, key_encipherment=False, data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _server_cert(ca_key, ca_cert, host, expired=False):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    start, end = (now - datetime.timedelta(days=30), now - datetime.timedelta(days=1)) if expired else (now - datetime.timedelta(days=1), now + datetime.timedelta(days=30))
    cert = (
        x509.CertificateBuilder().subject_name(_name(host)).issuer_name(ca_cert.subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    return key, cert


def _write(tmp_path, name, key, cert):
    (tmp_path / f"{name}.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (tmp_path / f"{name}.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return tmp_path / f"{name}.pem", tmp_path / f"{name}.key"


class _TlsServer:
    def __init__(self, app, certfile, keyfile):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        sock.close()
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="critical", ssl_certfile=str(certfile), ssl_keyfile=str(keyfile)))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                return self
            time.sleep(0.05)
        raise RuntimeError("TLS test server did not start")

    def __exit__(self, *_):
        self.server.should_exit = True
        self.thread.join(timeout=10)


def test_device_calls_succeed_over_verified_https_and_fail_closed_otherwise(client, admin, tmp_path):
    device = _setup_one_student(client)
    ca_key, ca_cert = _make_ca("Test Attendance CA")
    _other_key, other_ca = _make_ca("Some Other CA")
    key, cert = _server_cert(ca_key, ca_cert, "localhost")
    ca_pem, _ = _write(tmp_path, "ca", ca_key, ca_cert)
    other_pem, _ = _write(tmp_path, "other", _other_key, other_ca)
    certfile, keyfile = _write(tmp_path, "server", key, cert)
    headers = {"X-Device-Key": device["api_key"]}
    body = {"device_id": "classroom-node-01", "event_id": "tls-1", "card_uid": "AAAA1111"}

    with _TlsServer(client.app, certfile, keyfile) as server:
        url = f"https://localhost:{server.port}/api/v1/device/rfid/scans"
        # 1. The right CA and the right host name: the device protocol works over TLS.
        ok = httpx.post(url, json=body, headers=headers, verify=str(ca_pem))
        assert ok.status_code == 200 and ok.json()["result_code"] == "VERIFICATION_PENDING"
        # 2. A client that trusts a different CA must refuse the connection (no request is sent).
        with pytest.raises(httpx.ConnectError):
            httpx.post(url, json=body, headers=headers, verify=str(other_pem))
        # 3. The right CA but the wrong host name must be refused too (127.0.0.1 is not in the certificate).
        with pytest.raises(httpx.ConnectError):
            httpx.post(f"https://127.0.0.1:{server.port}/api/v1/device/rfid/scans", json=body, headers=headers, verify=str(ca_pem))
        # 4. Plain http to the TLS port gets nothing usable.
        with pytest.raises(httpx.HTTPError):
            httpx.post(f"http://localhost:{server.port}/api/v1/device/rfid/scans", json=body, headers=headers, timeout=3)

    # 5. An expired server certificate is refused.
    old_key, old_cert = _server_cert(ca_key, ca_cert, "localhost", expired=True)
    old_cert_path, old_key_path = _write(tmp_path, "expired", old_key, old_cert)
    with _TlsServer(client.app, old_cert_path, old_key_path) as server:
        with pytest.raises(httpx.ConnectError):
            httpx.post(f"https://localhost:{server.port}/api/v1/device/rfid/scans", json=body, headers=headers, verify=str(ca_pem))
    assert ssl.OPENSSL_VERSION  # the verifying client is OpenSSL, not the ESP32's mbedTLS
