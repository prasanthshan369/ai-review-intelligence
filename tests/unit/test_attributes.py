import pytest

from core.attributes import (
    DEFAULT_ATTRIBUTES,
    AttributeCatalog,
    AttributeCatalogError,
)
from core.schemas import AttributeDefinition


def test_all_five_categories_load_with_pdf_counts() -> None:
    catalog = AttributeCatalog()

    expected_counts = {
        "Restaurant / Hotel": 10,
        "Hospital / Healthcare": 9,
        "Retail / Shopping": 9,
        "Banking / Financial Services": 8,
        "Automobile / Service Center": 8,
    }
    assert set(DEFAULT_ATTRIBUTES.keys()) == set(expected_counts.keys())

    for category, count in expected_counts.items():
        attrs = catalog.get_attributes(category)
        assert len(attrs) == count
        assert all(defn.category == category for defn in attrs)
        assert all(defn.parent_id is None for defn in attrs)

    # Default IDs like staff_behaviour validly repeat across multiple categories.
    restaurant_ids = {d.attribute_id for d in catalog.get_attributes("Restaurant / Hotel")}
    healthcare_ids = {d.attribute_id for d in catalog.get_attributes("Hospital / Healthcare")}
    banking_ids = {d.attribute_id for d in catalog.get_attributes("Banking / Financial Services")}
    assert "staff_behaviour" in restaurant_ids
    assert "staff_behaviour" in healthcare_ids
    assert "staff_behaviour" in banking_ids


def test_resolve_category_canonical_and_aliases() -> None:
    catalog = AttributeCatalog()

    assert catalog.resolve_category("Clinic") == "Hospital / Healthcare"
    assert catalog.resolve_category("  clinic ") == "Hospital / Healthcare"
    assert catalog.resolve_category("Restaurant/Hotel") == "Restaurant / Hotel"
    assert catalog.resolve_category("  RESTAURANT  /  HOTEL ") == "Restaurant / Hotel"
    assert catalog.resolve_category("cafe") == "Restaurant / Hotel"
    assert catalog.resolve_category("NBFC") == "Banking / Financial Services"
    assert catalog.resolve_category("car service") == "Automobile / Service Center"
    assert catalog.resolve_category("shop") == "Retail / Shopping"
    assert catalog.resolve_category("Unknown Vertical") is None
    assert catalog.resolve_category("   ") is None
    assert catalog.category_key("  clinic ") == "Hospital / Healthcare"
    assert catalog.category_key("  Pet  /  Grooming ") == "pet / grooming"


def test_unknown_category_returns_empty_or_brand_customs_without_error() -> None:
    catalog = AttributeCatalog()
    assert catalog.get_attributes("Pet Grooming") == []
    assert catalog.get_attributes("Pet Grooming", brand_id="brand_a") == []

    custom = AttributeDefinition(
        attribute_id="grooming_gentle",
        name="Gentle Handling",
        category="Pet Grooming",
    )
    catalog.add_custom_attribute("brand_a", custom)
    assert catalog.get_attributes("pet grooming", brand_id="brand_a") == [custom]
    assert catalog.get_attributes("Pet Grooming") == []


def test_add_custom_attribute_hierarchy_and_parent_chain() -> None:
    catalog = AttributeCatalog()

    pharmacy = AttributeDefinition(
        attribute_id="pharmacy",
        name="Pharmacy",
        category="Clinic",
        parent_id="facilities",
    )
    counter_24h = AttributeDefinition(
        attribute_id="counter_24h",
        name="24h Counter",
        category="Hospital / Healthcare",
        parent_id="pharmacy",
    )

    catalog.add_custom_attribute("brand_a", pharmacy)
    catalog.add_custom_attribute("brand_a", counter_24h)

    attrs = catalog.get_attributes("Hospital / Healthcare", brand_id="brand_a")
    assert len(attrs) == 11

    children = catalog.get_children("Hospital / Healthcare", "facilities", brand_id="brand_a")
    assert [c.attribute_id for c in children] == ["pharmacy"]

    chain = catalog.get_parent_chain("Hospital / Healthcare", "counter_24h", brand_id="brand_a")
    assert [p.attribute_id for p in chain] == ["pharmacy", "facilities"]
    assert catalog.get_parent_chain("Hospital / Healthcare", "facilities") == []


def test_duplicate_id_within_category_rejected_and_cross_category_allowed() -> None:
    catalog = AttributeCatalog()

    # Custom ID colliding with default ID in same category is rejected.
    with pytest.raises(AttributeCatalogError, match="Duplicate attribute_id 'facilities'"):
        catalog.add_custom_attribute(
            "brand_a",
            AttributeDefinition(
                attribute_id="facilities",
                name="Extra Facilities",
                category="Hospital / Healthcare",
            ),
        )

    # Custom ID colliding with existing custom ID in same brand + category is rejected.
    pharmacy = AttributeDefinition(
        attribute_id="pharmacy",
        name="Pharmacy",
        category="Hospital / Healthcare",
        parent_id="facilities",
    )
    catalog.add_custom_attribute("brand_a", pharmacy)

    with pytest.raises(AttributeCatalogError, match="Duplicate attribute_id 'pharmacy'"):
        catalog.add_custom_attribute("brand_a", pharmacy)

    # Same custom ID in a different category for the same brand is accepted.
    retail_pharmacy = AttributeDefinition(
        attribute_id="pharmacy",
        name="Pharmacy Counter",
        category="Retail / Shopping",
    )
    catalog.add_custom_attribute("brand_a", retail_pharmacy)
    retail_ids = {
        d.attribute_id for d in catalog.get_attributes("Retail / Shopping", brand_id="brand_a")
    }
    assert "pharmacy" in retail_ids


def test_invalid_and_cross_category_parent_rejected() -> None:
    catalog = AttributeCatalog()

    with pytest.raises(AttributeCatalogError, match="does not exist"):
        catalog.add_custom_attribute(
            "brand_a",
            AttributeDefinition(
                attribute_id="pharmacy",
                name="Pharmacy",
                category="Hospital / Healthcare",
                parent_id="nonexistent_parent",
            ),
        )

    # food_quality exists in Restaurant / Hotel, NOT in Hospital / Healthcare.
    with pytest.raises(AttributeCatalogError, match="does not exist"):
        catalog.add_custom_attribute(
            "brand_a",
            AttributeDefinition(
                attribute_id="canteen_food",
                name="Canteen Food",
                category="Hospital / Healthcare",
                parent_id="food_quality",
            ),
        )


def test_cycle_rejected() -> None:
    catalog = AttributeCatalog()

    # Self-cycle via add_custom_attribute.
    with pytest.raises(AttributeCatalogError, match="Cycle detected"):
        catalog.add_custom_attribute(
            "brand_a",
            AttributeDefinition(
                attribute_id="loop_attr",
                name="Loop",
                category="Hospital / Healthcare",
                parent_id="loop_attr",
            ),
        )

    # Two-node cycle via validate_definitions.
    defs = [
        AttributeDefinition(
            attribute_id="a",
            name="A",
            category="Hospital / Healthcare",
            parent_id="b",
        ),
        AttributeDefinition(
            attribute_id="b",
            name="B",
            category="Hospital / Healthcare",
            parent_id="a",
        ),
    ]
    with pytest.raises(AttributeCatalogError, match="Cycle detected"):
        AttributeCatalog.validate_definitions(defs)


def test_brand_isolation() -> None:
    catalog = AttributeCatalog()

    brand_a_pharmacy = AttributeDefinition(
        attribute_id="pharmacy",
        name="Brand A Pharmacy",
        category="Hospital / Healthcare",
        parent_id="facilities",
    )
    catalog.add_custom_attribute("brand_a", brand_a_pharmacy)

    no_brand_ids = {d.attribute_id for d in catalog.get_attributes("Hospital / Healthcare")}
    brand_b_ids = {
        d.attribute_id for d in catalog.get_attributes("Hospital / Healthcare", brand_id="brand_b")
    }
    brand_a_ids = {
        d.attribute_id for d in catalog.get_attributes("Hospital / Healthcare", brand_id="brand_a")
    }

    assert "pharmacy" not in no_brand_ids
    assert "pharmacy" not in brand_b_ids
    assert "pharmacy" in brand_a_ids

    # Brand B can independently define its own custom attribute with the same ID.
    brand_b_pharmacy = AttributeDefinition(
        attribute_id="pharmacy",
        name="Brand B Pharmacy",
        category="Hospital / Healthcare",
        parent_id="facilities",
    )
    catalog.add_custom_attribute("brand_b", brand_b_pharmacy)
    brand_b_attrs = {
        d.attribute_id: d
        for d in catalog.get_attributes("Hospital / Healthcare", brand_id="brand_b")
    }
    assert brand_b_attrs["pharmacy"].name == "Brand B Pharmacy"

