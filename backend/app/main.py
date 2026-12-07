"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging("WARNING" if settings.environment == "test" else "INFO")
    reader = None
    if settings.rfid_serial_enabled:
        from app.devices.serial_rfid import SerialRfidReader

        def _on_scan(device_id: str, event_id: str, card_uid: str) -> None:
            from sqlalchemy import select

            from app.db.session import get_session_factory
            from app.models import DeviceNode
            from app.services.verification_service import process_scan

            db = get_session_factory()()
            try:
                device = db.scalar(select(DeviceNode).where(DeviceNode.device_id == device_id, DeviceNode.is_active.is_(True)))
                if device is None:
                    logger.error("Serial RFID device id is not an active device")
                    return
                process_scan(db, device.id, event_id, card_uid)
            except Exception:
                logger.warning("Serial RFID scan failed")
                db.rollback()
            finally:
                db.close()

        reader = SerialRfidReader(
            settings.rfid_serial_port,
            settings.rfid_serial_baud,
            settings.rfid_serial_device_id,
            _on_scan,
        )
        reader.start()
    app.state.serial_reader = reader
    yield
    if reader is not None:
        reader.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Multimodal Smart Attendance System",
        version="1.0.0",
        summary="RFID identification with face verification of the scanned student only.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Device-Key"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if get_settings().environment == "production":
            # Browsers and well-behaved clients refuse to talk plain http to this host afterwards.
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.url.path.startswith("/api/"):
            # API answers carry personal data and results. Intermediaries must not cache them.
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(AppError)
    async def app_error(_request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        errors = [{"loc": [str(part) for part in err.get("loc", ())], "msg": err.get("msg", "Invalid value")} for err in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Validation failed", "errors": errors})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/")
    def root():
        return {
            "service": "Multimodal Smart Attendance System",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
