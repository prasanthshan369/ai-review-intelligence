from core.schemas.attributes import AttributeDefinition


def _make_defaults(category: str, names: tuple[str, ...]) -> list[AttributeDefinition]:
    return [
        AttributeDefinition(
            attribute_id=name.lower().replace(" ", "_"),
            name=name,
            category=category,
            parent_id=None,
        )
        for name in names
    ]


DEFAULT_ATTRIBUTES: dict[str, list[AttributeDefinition]] = {
    "Restaurant / Hotel": _make_defaults(
        "Restaurant / Hotel",
        (
            "Food Quality",
            "Taste",
            "Staff Behaviour",
            "Ambience",
            "Cleanliness",
            "Pricing",
            "Delivery",
            "Waiting Time",
            "Hospitality",
            "Portion Size",
        ),
    ),
    "Hospital / Healthcare": _make_defaults(
        "Hospital / Healthcare",
        (
            "Doctor Expertise",
            "Staff Behaviour",
            "Treatment Quality",
            "Waiting Time",
            "Cleanliness",
            "Facilities",
            "Billing",
            "Appointment Management",
            "Patient Care",
        ),
    ),
    "Retail / Shopping": _make_defaults(
        "Retail / Shopping",
        (
            "Product Quality",
            "Product Availability",
            "Pricing",
            "Staff Assistance",
            "Billing Speed",
            "Store Cleanliness",
            "Offers",
            "Customer Service",
            "Return Policy",
        ),
    ),
    "Banking / Financial Services": _make_defaults(
        "Banking / Financial Services",
        (
            "Staff Behaviour",
            "Transaction Speed",
            "Loan Processing",
            "Customer Support",
            "Transparency",
            "Charges",
            "Digital Banking",
            "Issue Resolution",
        ),
    ),
    "Automobile / Service Center": _make_defaults(
        "Automobile / Service Center",
        (
            "Service Quality",
            "Technician Expertise",
            "Delivery Punctuality",
            "Repair Cost",
            "Spare Parts Availability",
            "Staff Behaviour",
            "Vehicle Condition",
            "Customer Support",
        ),
    ),
}

CATEGORY_ALIASES: dict[str, str] = {
    "restaurant": "Restaurant / Hotel",
    "restaurants": "Restaurant / Hotel",
    "hotel": "Restaurant / Hotel",
    "hotels": "Restaurant / Hotel",
    "cafe": "Restaurant / Hotel",
    "cafes": "Restaurant / Hotel",
    "hospital": "Hospital / Healthcare",
    "hospitals": "Hospital / Healthcare",
    "clinic": "Hospital / Healthcare",
    "clinics": "Hospital / Healthcare",
    "healthcare": "Hospital / Healthcare",
    "retail": "Retail / Shopping",
    "shop": "Retail / Shopping",
    "shopping": "Retail / Shopping",
    "store": "Retail / Shopping",
    "bank": "Banking / Financial Services",
    "banking": "Banking / Financial Services",
    "finance": "Banking / Financial Services",
    "financial services": "Banking / Financial Services",
    "nbfc": "Banking / Financial Services",
    "automobile": "Automobile / Service Center",
    "automotive": "Automobile / Service Center",
    "car service": "Automobile / Service Center",
    "service center": "Automobile / Service Center",
    "service centre": "Automobile / Service Center",
}

