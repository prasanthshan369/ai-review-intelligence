"""Backward-compatible facade re-exporting domain DB repositories."""

from api.db.agent3_repository import load_batch_for_export, save_agent3_results
from api.db.catalog_repository import (
    add_brand_attribute,
    list_brand_custom_attribute_keys,
    load_catalog,
)
from api.db.job_repository import (
    create_job,
    fail_job,
    finish_job,
    get_job_or_raise,
    mark_job_running,
)
from api.db.review_repository import (
    _get_or_create_store,
    get_or_create_brand,
    upsert_reviews,
)

_get_or_create_brand = get_or_create_brand
_get_job_or_raise = get_job_or_raise

__all__ = [
    "_get_job_or_raise",
    "_get_or_create_brand",
    "_get_or_create_store",
    "add_brand_attribute",
    "create_job",
    "fail_job",
    "finish_job",
    "get_job_or_raise",
    "get_or_create_brand",
    "list_brand_custom_attribute_keys",
    "load_batch_for_export",
    "load_catalog",
    "mark_job_running",
    "save_agent3_results",
    "upsert_reviews",
]
