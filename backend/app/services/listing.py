from __future__ import annotations

from sqlalchemy import func, select


def paginate(db, stmt, page: int, page_size: int):
    page = max(int(page), 1)
    page_size = min(max(int(page_size), 1), 200)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    pages = (total + page_size - 1) // page_size if total else 0
    return rows, int(total), page, page_size, pages


def paginate_rows(db, stmt, page: int, page_size: int):
    page = max(int(page), 1)
    page_size = min(max(int(page_size), 1), 200)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    pages = (total + page_size - 1) // page_size if total else 0
    return rows, int(total), page, page_size, pages


def sort_column(model, name: str, direction: str, allowed: set[str]):
    if name not in allowed:
        from app.core.errors import AppError

        raise AppError(f"Cannot sort by {name}", 422)
    if direction not in {"asc", "desc"}:
        from app.core.errors import AppError

        raise AppError("Order must be asc or desc", 422)
    column = getattr(model, name)
    return column.asc() if direction == "asc" else column.desc()


def contains(column, text: str):
    from sqlalchemy import func

    escaped = text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return func.lower(column).like(f"%{escaped}%", escape="\\")
