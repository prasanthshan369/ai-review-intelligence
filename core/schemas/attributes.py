from pydantic import BaseModel, ConfigDict, Field


class AttributeDefinition(BaseModel):
    """Definition of a trackable business attribute and optional parent link."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    attribute_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    parent_id: str | None = None

