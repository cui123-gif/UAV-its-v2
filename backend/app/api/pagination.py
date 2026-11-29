"""列表分页契约。

显式传 page/page_size 时返回统一分页信封；两个参数都不传时保持旧数组响应，
让尚未改版的页面和外部调用可以平滑迁移。
"""
from math import ceil

from fastapi import Query
from sqlalchemy.orm import Query as OrmQuery

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def page_params(
    page: int | None = Query(None, ge=1, description="页码，从 1 开始"),
    page_size: int | None = Query(None, ge=1, le=MAX_PAGE_SIZE, description="每页条数，最大 100"),
) -> tuple[int, int] | None:
    if page is None and page_size is None:
        return None
    return (page or 1, page_size or DEFAULT_PAGE_SIZE)


def page_payload(query: OrmQuery, params: tuple[int, int] | None, serialize,
                 legacy_limit: int | None = None):
    if params is None:
        if legacy_limit is not None:
            query = query.limit(legacy_limit)
        return serialize(query.all())
    page, page_size = params
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": serialize(rows),
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": ceil(total / page_size) if page_size else 0,
    }