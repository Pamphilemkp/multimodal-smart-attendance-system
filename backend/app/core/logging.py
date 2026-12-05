"""Logging setup. Passwords, API keys, images, and embeddings must not be logged."""

import logging

SENSITIVE_MARKERS = (
    "password",
    "embedding",
    "api_key",
    "face_embedding_key",
    "secret_key",
    "jwt_secret",
    "authorization",
    "x-device-key",
)


class SensitiveFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage().lower()
        if any(marker in message for marker in ("bearer ", "x-device-key:")):
            record.msg = "Redacted log line"
            record.args = ()
        return True


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if root.handlers:
        root.setLevel(level)
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(SensitiveFilter())
    root.addHandler(handler)
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True
