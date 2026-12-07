from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from api.schemas import AttributeCreate
from api.services.brands import (
    DuplicateBrandAttributeError,
    create_brand_custom_attribute,
    list_brand_attributes_for_brand,
    list_brand_categories,
)
from core.attributes import DEFAULT_ATTRIBUTES, AttributeCatalog
from core.schemas import AttributeDefinition


def test_list_brand_categories_merges_defaults_and_customs_without_duplicates() -> None:
    catalog = AttributeCatalog()
    categories = list_brand_categories(
        catalog,
        ["clinic", "Pet Grooming", "  pet   grooming  ", "   "],
    )
    assert categories[: len(DEFAULT_ATTRIBUTES)] == list(DEFAULT_ATTRIBUTES.keys())
    assert categories[len(DEFAULT_ATTRIBUTES) :] == ["Pet Grooming"]


def test_create_brand_custom_attribute_rolls_back_on_integrity_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock()

    def _raise_integrity(*args: object, **kwargs: object) -> object:
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    monkeypatch.setattr("api.services.brands.add_brand_attribute", _raise_integrity)

    payload = AttributeCreate(
        attribute_id="valet_parking",
        name="Valet Parking",
        category="Restaurant / Hotel",
    )
    with pytest.raises(
        DuplicateBrandAttributeError,
        match="Duplicate attribute_id 'valet_parking'",
    ):
        create_brand_custom_attribute(session, "Spice Garden", payload)

    session.rollback.assert_called_once()


def test_list_brand_attributes_for_brand_includes_custom_category_and_tags_custom_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    catalog = AttributeCatalog()
    catalog.add_custom_attribute(
        "Spice Garden",
        AttributeDefinition(
            attribute_id="pet_spa",
            name="Pet Spa",
            category="Pet Grooming",
        ),
    )

    monkeypatch.setattr(
        "api.services.brands.load_catalog",
        lambda session, base_catalog=None: catalog,
    )
    monkeypatch.setattr(
        "api.services.brands.list_brand_custom_attribute_keys",
        lambda session, brand_name: [("pet_spa", "Pet Grooming")],
    )

    items = list_brand_attributes_for_brand(MagicMock(), AttributeCatalog(), "Spice Garden")
    by_id = {(item.category, item.attribute_id): item for item in items}
    assert by_id[("Pet Grooming", "pet_spa")].is_custom is True
    assert by_id[("Restaurant / Hotel", "food_quality")].is_custom is False