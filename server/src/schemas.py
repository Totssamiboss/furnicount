from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


RoleLiteral = Literal["storekeeper", "master", "admin"]
ItemTypeLiteral = Literal["raw", "product"]
OperationTypeLiteral = Literal["income", "writeoff", "inventory", "production", "shipment"]
PartyTypeLiteral = Literal["supplier", "workshop", "buyer"]
DocumentTypeLiteral = Literal["M4", "M11", "MX18", "TORG12", "INV3"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: RoleLiteral = "storekeeper"


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    item_type: ItemTypeLiteral


class CategoryOut(BaseModel):
    id: int
    name: str
    item_type: str

    model_config = {"from_attributes": True}


class CounterpartyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    party_type: PartyTypeLiteral
    contacts: Optional[str] = Field(default="", max_length=200)


class CounterpartyOut(BaseModel):
    id: int
    name: str
    party_type: str
    contacts: Optional[str] = ""

    model_config = {"from_attributes": True}


class DocumentCreate(BaseModel):
    doc_type: DocumentTypeLiteral
    doc_number: Optional[str] = Field(default=None, max_length=50)
    doc_date: Optional[date] = None
    counterparty_id: Optional[int] = Field(default=None, gt=0)
    comment: Optional[str] = Field(default="", max_length=500)


class DocumentLineOut(BaseModel):
    item_sku: str
    item_name: str
    item_unit: str
    item_qr: str = ""
    op_type: str
    quantity_delta: float
    balance_after: float
    comment: str = ""


class DocumentOut(BaseModel):
    id: int
    doc_type: str
    doc_number: str
    doc_date: date
    counterparty_id: Optional[int]
    counterparty_name: str
    counterparty_contacts: str = ""
    user_id: Optional[int]
    username: str
    user_full_name: str = ""
    operations_count: int
    lines: list[DocumentLineOut] = []
    comment: str
    created_at: datetime


class ItemCreate(BaseModel):
    category_id: int = Field(..., gt=0)
    sku: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=150)
    item_type: ItemTypeLiteral
    unit: str = Field(..., min_length=1, max_length=20)
    quantity: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("999999"))
    min_quantity: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("999999"))
    qr_code: Optional[str] = Field(default=None, max_length=100)


class ItemUpdate(BaseModel):
    category_id: Optional[int] = Field(default=None, gt=0)
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=20)
    min_quantity: Optional[Decimal] = Field(default=None, ge=0, le=Decimal("999999"))


class ItemOut(BaseModel):
    id: int
    category_id: int
    category_name: str
    sku: str
    name: str
    item_type: str
    unit: str
    quantity: float
    min_quantity: float
    qr_code: str
    is_critical: bool
    created_at: datetime


class OperationCreate(BaseModel):
    item_id: int = Field(..., gt=0)
    op_type: OperationTypeLiteral
    quantity: Decimal = Field(..., ge=0, le=Decimal("999999"))
    document_id: Optional[int] = Field(default=None, gt=0)
    doc_type: Optional[DocumentTypeLiteral] = None
    doc_number: Optional[str] = Field(default=None, max_length=50)
    counterparty_id: Optional[int] = Field(default=None, gt=0)
    comment: Optional[str] = Field(default="", max_length=500)

    @field_validator("quantity")
    @classmethod
    def check_positive_for_non_inventory(cls, v: Decimal, info):
        op_type = info.data.get("op_type")
        if op_type != "inventory" and v <= 0:
            raise ValueError("Количество для этой операции должно быть больше 0")
        return v


class OperationOut(BaseModel):
    id: int
    document_id: Optional[int]
    doc_type: str
    doc_number: str
    counterparty_name: str
    item_id: int
    item_name: str
    item_sku: str
    item_unit: str
    user_id: Optional[int]
    username: str
    user_full_name: str = ""
    op_type: str
    quantity_delta: float
    balance_after: float
    is_critical: bool
    comment: str
    created_at: datetime


class AuditOut(BaseModel):
    id: int
    user_id: Optional[int]
    username: str
    action: str
    details: str
    ip_address: Optional[str]
    created_at: datetime
