from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api.dependencies import get_base_catalog, get_db
from api.schemas import AttributeCreate, BrandAttributeItem
from api.services.brands import (
    DuplicateBrandAttributeError,
    create_brand_custom_attribute,
    list_brand_attributes_for_brand,
)
from core.attributes import AttributeCatalog, AttributeCatalogError
from core.schemas import AttributeDefinition

router = APIRouter(prefix="/brands", tags=["brands"])


def _clean_brand_name(brand_name: str) -> str:
    clean = brand_name.strip()
    if not clean or len(clean) > 255:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="brand_name must be between 1 and 255 non-whitespace characters",
        )
    return clean


@router.post(
    "/{brand_name}/attributes",
    status_code=status.HTTP_201_CREATED,
    response_model=AttributeDefinition,
)
def create_brand_attribute(
    brand_name: str,
    payload: AttributeCreate,
    session: Annotated[Session, Depends(get_db)],
) -> AttributeDefinition:
    """Validate and persist a custom attribute for a brand and category."""
    clean_brand = _clean_brand_name(brand_name)
    try:
        return create_brand_custom_attribute(session, clean_brand, payload)
    except AttributeCatalogError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_409_CONFLICT
            if "Duplicate attribute_id" in detail
            else status.HTTP_422_UNPROCESSABLE_CONTENT
        )
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except DuplicateBrandAttributeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/{brand_name}/attributes",
    response_model=list[BrandAttributeItem],
)
def list_brand_attributes(
    brand_name: str,
    session: Annotated[Session, Depends(get_db)],
    base_catalog: Annotated[AttributeCatalog, Depends(get_base_catalog)],
    category: str | None = Query(default=None),
) -> list[BrandAttributeItem]:
    """Return default category attributes merged with custom attributes for a brand."""
    clean_brand = _clean_brand_name(brand_name)
    return list_brand_attributes_for_brand(session, base_catalog, clean_brand, category)
