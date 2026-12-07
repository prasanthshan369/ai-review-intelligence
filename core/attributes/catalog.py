import re
from collections.abc import Sequence

from core.attributes.defaults import CATEGORY_ALIASES, DEFAULT_ATTRIBUTES
from core.schemas.attributes import AttributeDefinition


class AttributeCatalogError(ValueError):
    """Raised when an attribute catalog operation or hierarchy definition is invalid."""


def _normalize_category_key(name: str) -> str:
    """Collapse whitespace, normalize slash spacing, and lowercase for category matching."""
    collapsed = " ".join(name.strip().split()).lower()
    return re.sub(r"\s*/\s*", " / ", collapsed)


class AttributeCatalog:
    """In-memory catalog of category default attributes and brand-specific custom attributes."""

    def __init__(self) -> None:
        self._defaults: dict[str, list[AttributeDefinition]] = {}
        self._canonical_lookup: dict[str, str] = {}
        self._custom: dict[str, dict[str, list[AttributeDefinition]]] = {}

        for canonical, definitions in DEFAULT_ATTRIBUTES.items():
            self.validate_definitions(definitions)
            self._defaults[canonical] = [defn.model_copy() for defn in definitions]
            self._canonical_lookup[_normalize_category_key(canonical)] = canonical

        self._alias_lookup: dict[str, str] = {
            _normalize_category_key(alias): canonical
            for alias, canonical in CATEGORY_ALIASES.items()
        }

    def resolve_category(self, name: str) -> str | None:
        """Resolve a category name or alias (case/space-insensitive) to its canonical name."""
        key = _normalize_category_key(name)
        if not key:
            return None
        if key in self._canonical_lookup:
            return self._canonical_lookup[key]
        return self._alias_lookup.get(key)

    def category_key(self, category: str) -> str:
        """Return canonical category name if known, else a normalized lowercase lookup key."""
        resolved = self.resolve_category(category)
        return resolved if resolved is not None else _normalize_category_key(category)

    def get_attributes(
        self,
        category: str,
        brand_id: str | None = None,
    ) -> list[AttributeDefinition]:
        """Return category defaults plus the brand's custom attributes for that category."""
        resolved = self.resolve_category(category)
        bucket_key = resolved if resolved is not None else _normalize_category_key(category)
        if not bucket_key:
            return []

        result: list[AttributeDefinition] = []
        if resolved is not None:
            result.extend(defn.model_copy() for defn in self._defaults[resolved])

        if brand_id is not None:
            clean_brand = brand_id.strip()
            brand_customs = self._custom.get(clean_brand, {}).get(bucket_key, [])
            result.extend(defn.model_copy() for defn in brand_customs)

        return result

    def add_custom_attribute(self, brand_id: str, attribute: AttributeDefinition) -> None:
        """Validate and store a custom attribute for a specific brand and category."""
        clean_brand = brand_id.strip()
        if not clean_brand:
            raise AttributeCatalogError("brand_id must be a non-empty string")

        clean_category = attribute.category.strip()
        if not clean_category:
            raise AttributeCatalogError("attribute.category must be a non-empty string")

        resolved = self.resolve_category(clean_category)
        bucket_key = self.category_key(clean_category)
        stored_category = resolved if resolved is not None else clean_category
        normalized_attr = attribute.model_copy(update={"category": stored_category})

        current_view = self.get_attributes(bucket_key, brand_id=clean_brand)
        self.validate_definitions([*current_view, normalized_attr])

        brand_buckets = self._custom.setdefault(clean_brand, {})
        brand_buckets.setdefault(bucket_key, []).append(normalized_attr)

    def get_children(
        self,
        category: str,
        attribute_id: str,
        brand_id: str | None = None,
    ) -> list[AttributeDefinition]:
        """Return direct child attributes of `attribute_id` in the category/brand view."""
        attributes = self.get_attributes(category, brand_id=brand_id)
        return [defn for defn in attributes if defn.parent_id == attribute_id]

    def get_parent_chain(
        self,
        category: str,
        attribute_id: str,
        brand_id: str | None = None,
    ) -> list[AttributeDefinition]:
        """Return ancestor attributes of `attribute_id`, ordered from immediate parent to root."""
        attributes = self.get_attributes(category, brand_id=brand_id)
        by_id = {defn.attribute_id: defn for defn in attributes}
        if attribute_id not in by_id:
            raise AttributeCatalogError(
                f"Attribute '{attribute_id}' not found in category '{category}'"
            )

        chain: list[AttributeDefinition] = []
        visited: set[str] = {attribute_id}
        parent_id = by_id[attribute_id].parent_id

        while parent_id is not None:
            if parent_id in visited:
                raise AttributeCatalogError(
                    f"Cycle detected while resolving parent chain for '{attribute_id}'"
                )
            parent = by_id.get(parent_id)
            if parent is None:
                raise AttributeCatalogError(
                    f"Parent attribute '{parent_id}' not found in category '{category}'"
                )
            visited.add(parent_id)
            chain.append(parent)
            parent_id = parent.parent_id

        return chain

    @staticmethod
    def _validate_acyclic(by_id: dict[str, AttributeDefinition]) -> None:
        # 0 = unvisited, 1 = visiting (on active path), 2 = verified acyclic
        state: dict[str, int] = {}
        for start_id in by_id:
            if state.get(start_id, 0) == 2:
                continue
            path: list[str] = []
            curr: str | None = start_id
            while curr is not None:
                curr_state = state.get(curr, 0)
                if curr_state == 2:
                    break
                if curr_state == 1:
                    cycle_start = path.index(curr)
                    cycle_path = " -> ".join([*path[cycle_start:], curr])
                    raise AttributeCatalogError(
                        f"Cycle detected in attribute hierarchy: {cycle_path}"
                    )
                state[curr] = 1
                path.append(curr)
                curr = by_id[curr].parent_id

            for node_id in path:
                state[node_id] = 2

    @staticmethod
    def validate_definitions(definitions: Sequence[AttributeDefinition]) -> None:
        """Validate uniqueness, parent existence, and acyclicity within a single category view."""
        by_id: dict[str, AttributeDefinition] = {}
        for defn in definitions:
            if not defn.attribute_id:
                raise AttributeCatalogError("attribute_id must be a non-empty string")
            if not defn.name:
                raise AttributeCatalogError(
                    f"name must be non-empty for attribute '{defn.attribute_id}'"
                )
            if defn.attribute_id in by_id:
                raise AttributeCatalogError(
                    f"Duplicate attribute_id '{defn.attribute_id}' in category '{defn.category}'"
                )
            by_id[defn.attribute_id] = defn

        for defn in definitions:
            if defn.parent_id is not None and defn.parent_id not in by_id:
                raise AttributeCatalogError(
                    f"Parent attribute '{defn.parent_id}' does not exist in category "
                    f"'{defn.category}'"
                )

        AttributeCatalog._validate_acyclic(by_id)

