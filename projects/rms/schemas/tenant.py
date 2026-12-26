from typing import Literal
from pydantic import BaseModel, Field


class CategoryIn(BaseModel):
    name: str = Field(min_length=1)
    sortOrder: int = 0
    isActive: bool = True


class CategoryPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    sortOrder: int | None = None
    isActive: bool | None = None


class MenuItemVariantIn(BaseModel):
    name: str = Field(min_length=1)
    priceDelta: float = 0
    size: str | None = None
    color: str | None = None
    sku: str | None = None
    barcode: str | None = None
    stockQty: float | None = Field(default=None, ge=0)


class MenuItemIn(BaseModel):
    categoryId: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    price: float = Field(ge=0)
    taxRate: float = Field(default=5, ge=0)
    isVeg: bool = True
    inStock: bool = True
    brand: str | None = None
    sku: str | None = None
    barcode: str | None = None
    hsnCode: str | None = None
    mrp: float | None = Field(default=None, ge=0)
    costPrice: float | None = Field(default=None, ge=0)
    trackInventory: bool = False
    stockQty: float | None = Field(default=None, ge=0)
    variants: list[MenuItemVariantIn] = Field(default_factory=list)


class MenuItemPatchIn(BaseModel):
    categoryId: str | None = Field(default=None, min_length=1)
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None
    price: float | None = Field(default=None, ge=0)
    taxRate: float | None = Field(default=None, ge=0)
    isVeg: bool | None = None
    inStock: bool | None = None
    brand: str | None = None
    sku: str | None = None
    barcode: str | None = None
    hsnCode: str | None = None
    mrp: float | None = Field(default=None, ge=0)
    costPrice: float | None = Field(default=None, ge=0)
    trackInventory: bool | None = None
    stockQty: float | None = Field(default=None, ge=0)
    variants: list[MenuItemVariantIn] | None = None


class StockToggleIn(BaseModel):
    inStock: bool


class AreaIn(BaseModel):
    name: str = Field(min_length=1)


class TableIn(BaseModel):
    areaId: str = Field(min_length=1)
    tableNumber: str = Field(min_length=1)
    capacity: int = Field(default=4, ge=1)
    status: Literal["AVAILABLE", "OCCUPIED", "RESERVED", "BILLING"] = "AVAILABLE"


class TablePatchIn(BaseModel):
    areaId: str | None = Field(default=None, min_length=1)
    tableNumber: str | None = Field(default=None, min_length=1)
    capacity: int | None = Field(default=None, ge=1)
    status: Literal["AVAILABLE", "OCCUPIED", "RESERVED", "BILLING"] | None = None


class SettingsPatchIn(BaseModel):
    businessName: str | None = Field(default=None, min_length=2)
    phone: str | None = None
    gstNumber: str | None = None
    currency: str | None = Field(default=None, min_length=1)
    outletName: str | None = Field(default=None, min_length=2)
    address: str | None = None
    taxRate: float | None = Field(default=None, ge=0, le=100)
    invoicePrefix: str | None = Field(default=None, min_length=1)
