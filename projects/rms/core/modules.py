from typing import Any, Literal

BusinessType = Literal["DINE_IN", "CAFE", "QSR", "CLOUD_KITCHEN", "CLOTHING"]

VALID_BUSINESS_TYPES: tuple[str, ...] = (
    "DINE_IN",
    "CAFE",
    "QSR",
    "CLOUD_KITCHEN",
    "CLOTHING",
)


def get_default_modules(business_type: str | None) -> dict[str, Any]:
    """Return default feature module flags for the given business type."""
    normalized = (business_type or "DINE_IN").upper()

    if normalized == "CLOTHING":
        return {
            "tables": False,
            "kds": False,
            "vegTag": False,
            "inventory": True,
            "skuBarcode": True,
            "returns": True,
            "itemLevelTax": True,
            "variantsMode": "SIZE_COLOR",
        }

    if normalized == "CLOUD_KITCHEN":
        return {
            "tables": False,
            "kds": True,
            "vegTag": True,
            "inventory": True,
            "skuBarcode": False,
            "returns": False,
            "itemLevelTax": True,
            "variantsMode": "ADDON",
        }

    return {
        "tables": True,
        "kds": True,
        "vegTag": True,
        "inventory": True,
        "skuBarcode": False,
        "returns": False,
        "itemLevelTax": True,
        "variantsMode": "ADDON",
    }


def resolve_business_modules(business_doc: dict[str, Any] | None) -> dict[str, Any]:
    """Merge businessType defaults with any explicit overrides stored on the business doc."""
    if not business_doc:
        return get_default_modules("DINE_IN")
    defaults = get_default_modules(business_doc.get("businessType"))
    overrides = business_doc.get("modules")
    if isinstance(overrides, dict):
        defaults.update(overrides)
    return defaults
