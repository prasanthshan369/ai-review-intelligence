from pydantic import BaseModel, ConfigDict


class AttributeDefinition(BaseModel):
    """Definition of a trackable business attribute and optional parent link."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attribute_id: str
    name: str
    category: str
    parent_id: str | None = None

