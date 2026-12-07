import copy

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db.mappers import brand_attribute_to_definition
from api.db.models import Brand, BrandAttribute
from api.db.review_repository import get_or_create_brand
from core.attributes import AttributeCatalog
from core.schemas import AttributeDefinition


def load_catalog(
    session: Session,
    base_catalog: AttributeCatalog | None = None,
) -> AttributeCatalog:
    """Load `AttributeCatalog` enriched with persisted `brand_attributes`."""
    catalog = copy.deepcopy(base_catalog) if base_catalog is not None else AttributeCatalog()
    rows = session.execute(
        select(BrandAttribute, Brand.name)
        .join(Brand, BrandAttribute.brand_id == Brand.id)
        .order_by(BrandAttribute.id)
    ).all()
    for attr_record, brand_name in rows:
        catalog.add_custom_attribute(brand_name, brand_attribute_to_definition(attr_record))
    return catalog


def list_brand_custom_attribute_keys(
    session: Session,
    brand_name: str,
) -> list[tuple[str, str]]:
    """Return `(attribute_id, category)` pairs explicitly defined for `brand_name`."""
    rows = session.execute(
        select(BrandAttribute.attribute_id, BrandAttribute.category)
        .join(Brand, BrandAttribute.brand_id == Brand.id)
        .where(Brand.name == brand_name)
    ).all()
    return [(attribute_id, category) for attribute_id, category in rows]


def add_brand_attribute(
    session: Session,
    brand_name: str,
    attribute: AttributeDefinition,
) -> BrandAttribute:
    """Validate a custom attribute through `AttributeCatalog` rules and persist it."""
    catalog = load_catalog(session)
    catalog.add_custom_attribute(brand_name, attribute)

    resolved_category = catalog.resolve_category(attribute.category) or attribute.category.strip()
    brand = get_or_create_brand(session, brand_name, {})
    record = BrandAttribute(
        brand_id=brand.id,
        attribute_id=attribute.attribute_id,
        name=attribute.name,
        category=resolved_category,
        parent_id=attribute.parent_id,
    )
    session.add(record)
    session.flush()
    return record
