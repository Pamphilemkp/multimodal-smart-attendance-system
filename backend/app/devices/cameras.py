"""Camera providers. Capture URLs are per device and are not assumed to exist."""

from __future__ import annotations

import ipaddress
import logging
import socket
from urllib.parse import urlparse

import cv2
import httpx
import numpy as np

from app.core.errors import ImageRejected

logger = logging.getLogger(__name__)

# Hostnames that serve cloud instance metadata. A camera URL must not point at them.
_METADATA_HOSTS = frozenset(
    {
        "metadata",
        "metadata.google.internal",
        "metadata.google.com",
        "metadata.azure.com",
        "instance-data",
        "instance-data.ec2.internal",
    }
)
_METADATA_IPS = frozenset({ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("fd00:ec2::254")})


class CameraError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def _blocked_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if ip.is_link_local or ip in _METADATA_IPS:
        return True
    return False


def _allowed_hosts() -> set[str]:
    from app.core.config import get_settings

    raw = getattr(get_settings(), "camera_allowed_hosts", "") or ""
    return {item.strip().lower().rstrip(".") for item in raw.split(",") if item.strip()}


def reject_unsafe_camera_url(url: str, *, resolve: bool = True, resolver=None) -> None:
    """Reject file URLs, other schemes, link-local addresses, and metadata hosts.

    ``usb://`` is a local camera index on this machine, not a network fetch.
    Network capture is http or https only. When ``CAMERA_ALLOWED_HOSTS`` is set,
    the hostname must be in that list. The device row is still the only URL the
    server fetches. DNS failures are left to the HTTP client. A resolved
    link-local address is rejected.
    """
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    if scheme == "usb":
        return
    if scheme not in {"http", "https"}:
        raise CameraError("Camera error")
    if parsed.username or parsed.password:
        raise CameraError("Camera error")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in _METADATA_HOSTS or host.endswith(".metadata.google.internal"):
        logger.info("Camera URL rejected")
        raise CameraError("Camera error")
    if _blocked_ip(host):
        logger.info("Camera URL rejected host=%s", host)
        raise CameraError("Camera error")
    allowed = _allowed_hosts()
    if allowed and host not in allowed:
        logger.info("Camera URL host is not configured host=%s", host)
        raise CameraError("Camera error")
    if not resolve:
        return
    lookup = resolver or socket.getaddrinfo
    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        infos = lookup(host, port)
    except socket.gaierror:
        return
    for info in infos:
        address = info[4][0].split("%", 1)[0]
        if _blocked_ip(address):
            logger.info("Camera URL resolved to a blocked address host=%s", host)
            raise CameraError("Camera error")


def capture_frame(
    url: str | None,
    timeout: float,
    max_bytes: int,
    client: httpx.Client | None = None,
    resolver=None,
) -> bytes:
    if not url:
        raise CameraError("Camera not configured")
    if url.startswith("usb://"):
        return _capture_usb(url, max_bytes)
    # A test double skips live DNS. The hostname and scheme are still checked.
    reject_unsafe_camera_url(url, resolve=client is None, resolver=resolver)
    if url.startswith("http://") or url.startswith("https://"):
        return _capture_http(url, timeout, max_bytes, client)
    raise CameraError("Camera error")


def _capture_http(url: str, timeout: float, max_bytes: int, client: httpx.Client | None) -> bytes:
    host = urlparse(url).hostname or "unknown"
    owns_client = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=False)
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                logger.info("Camera capture failed host=%s status=%s", host, response.status_code)
                raise CameraError("Camera error")
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise CameraError("Image too large")
                chunks.append(chunk)
            data = b"".join(chunks)
    except CameraError:
        raise
    except httpx.HTTPError:
        logger.info("Camera capture connection failed host=%s", host)
        raise CameraError("Camera error")
    finally:
        if owns_client:
            client.close()
    logger.info("Camera capture host=%s bytes=%s", host, len(data))
    try:
        decode_image(data, max_bytes, filename=None, content_type=None)
    except ImageRejected as exc:
        raise CameraError("Invalid image") from exc
    return data


def _capture_usb(url: str, max_bytes: int) -> bytes:
    raw_index = url.removeprefix("usb://").split("?", 1)[0]
    try:
        index = int(raw_index)
    except ValueError as exc:
        raise CameraError("Camera error") from exc
    capture = cv2.VideoCapture(index)
    try:
        if not capture.isOpened():
            raise CameraError("Camera error")
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok or frame is None:
        raise CameraError("Camera error")
    encoded, buffer = cv2.imencode(".jpg", frame)
    if not encoded:
        raise CameraError("Camera error")
    data = buffer.tobytes()
    if len(data) > max_bytes:
        raise CameraError("Image too large")
    return data


def read_upload(upload, max_bytes: int) -> bytes:
    data = upload.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ImageRejected("Image too large", status_code=413)
    return data


def decode_image(data: bytes, max_bytes: int, filename: str | None, content_type: str | None) -> np.ndarray:
    if not data:
        raise ImageRejected("Invalid image")
    if len(data) > max_bytes:
        raise ImageRejected("Image too large", status_code=413)
    _check_filename(filename)
    _check_content_type(content_type)
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):
        raise ImageRejected("Invalid image")
    array = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ImageRejected("Invalid image")
    height, width = image.shape[:2]
    if height < 20 or width < 20 or height > 8000 or width > 8000:
        raise ImageRejected("Invalid image")
    return image


def _check_filename(filename: str | None) -> None:
    if not filename:
        return
    base = filename.replace("\\", "/").split("/")[-1]
    if base != filename.replace("\\", "/").split("/")[-1]:
        raise ImageRejected("Invalid image")
    if ".." in filename or filename.startswith("/") or filename.startswith("\\"):
        raise ImageRejected("Invalid image")
    extension = ""
    if "." in base:
        extension = "." + base.rsplit(".", 1)[1].lower()
    if extension not in {".jpg", ".jpeg", ".png"}:
        raise ImageRejected("Invalid image")


def _check_content_type(content_type: str | None) -> None:
    if not content_type:
        return
    media = content_type.split(";", 1)[0].strip().lower()
    if media not in {"image/jpeg", "image/png", "application/octet-stream"}:
        raise ImageRejected("Invalid image")
