from collections.abc import Iterable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db.catalog_repository import (
    add_brand_attribute,
    list_brand_custom_attribute_keys,
    load_catalog,
)
from api.db.mappers import brand_attribute_to_definition
from api.schemas import AttributeCreate, BrandAttributeItem
from core.attributes import DEFAULT_ATTRIBUTES, AttributeCatalog
from core.schemas import AttributeDefinition


class DuplicateBrandAttributeError(ValueError):
    """Raised when a brand custom attribute violates DB uniqueness constraints."""


def list_brand_categories(
    catalog: AttributeCatalog,
    custom_categories: Iterable[str],
) -> list[str]:
    """Return canonical default categories followed by unique custom categories."""
    categories: list[str] = []
    seen_keys: set[str] = set()

    def _add_category(raw_category: str) -> None:
        resolved = catalog.resolve_category(raw_category)
        key = catalog.category_key(raw_category)
        if key and key not in seen_keys:
            seen_keys.add(key)
            categories.append(resolved or raw_category.strip())

    for default_category in DEFAULT_ATTRIBUTES:
        _add_category(default_category)

    for custom_category in custom_categories:
        _add_category(custom_category)

    return categories


def _to_brand_attribute_item(
    defn: AttributeDefinition,
    catalog: AttributeCatalog,
    custom_keys: set[tuple[str, str]],
) -> BrandAttributeItem:
    is_custom = (defn.attribute_id, catalog.category_key(defn.category)) in custom_keys
    return BrandAttributeItem(
        attribute_id=defn.attribute_id,
        name=defn.name,
        category=defn.category,
        parent_id=defn.parent_id,
        is_custom=is_custom,
    )


def create_brand_custom_attribute(
    session: Session,
    brand_name: str,
    payload: AttributeCreate,
) -> AttributeDefinition:
    """Validate and persist a brand custom attribute, rolling back on DB conflict."""
    try:
        record = add_brand_attribute(session, brand_name, payload.to_definition())
    except IntegrityError as exc:
        session.rollback()
        raise DuplicateBrandAttributeError(
            f"Duplicate attribute_id '{payload.attribute_id}' in category '{payload.category}'"
        ) from exc
    return brand_attribute_to_definition(record)


def list_brand_attributes_for_brand(
    session: Session,
    base_catalog: AttributeCatalog,
    brand_name: str,
    category: str | None = None,
) -> list[BrandAttributeItem]:
    """Load merged default + brand custom attributes tagged with `is_custom`."""
    catalog = load_catalog(session, base_catalog=base_catalog)
    custom_rows = list_brand_custom_attribute_keys(session, brand_name)
    custom_keys = {
        (attribute_id, catalog.category_key(custom_category))
        for attribute_id, custom_category in custom_rows
    }

    if category is not None and category.strip():
        definitions = catalog.get_attributes(category, brand_id=brand_name)
    else:
        definitions = []
        custom_categories = [custom_category for _, custom_category in custom_rows]
        for cat in list_brand_categories(catalog, custom_categories):
            definitions.extend(catalog.get_attributes(cat, brand_id=brand_name))

    return [_to_brand_attribute_item(defn, catalog, custom_keys) for defn in definitions]

