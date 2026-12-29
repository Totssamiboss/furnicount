from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from database import Base


class DomainError(Exception):
    """Базовое доменное исключение приложения."""

    def __init__(self, message: str, status_code: int = 400, code: str = "DOMAIN_ERROR"):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class InsufficientStockError(DomainError):
    """Попытка списать больше материала, чем есть на складе."""

    def __init__(self, available: Decimal, requested: Decimal):
        super().__init__(
            f"Недостаточно остатка на складе: доступно {available}, запрошено {requested}",
            status_code=400,
            code="INSUFFICIENT_STOCK",
        )
        self.available = available
        self.requested = requested


class AccessDeniedError(DomainError):
    """Попытка выполнить операцию при отсутствии необходимых прав роли."""

    def __init__(self, role: str, operation: str = ""):
        msg = (
            f"Роль «{role}» не имеет прав на операцию «{operation}»"
            if operation
            else f"Недостаточно прав для роли «{role}»"
        )
        super().__init__(msg, status_code=403, code="ACCESS_DENIED")
        self.role = role


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True)
    item_type = Column(String(20), nullable=False)  # 'raw' | 'product'

    items = relationship("Item", back_populates="category")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), nullable=False, unique=True, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)  # 'storekeeper' | 'master' | 'admin'
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    documents = relationship("Document", back_populates="user")
    operations = relationship("StockOperation", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")

    def has_role(self, *roles: str) -> bool:
        return self.role in roles


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_items_quantity_non_negative"),
        CheckConstraint("min_quantity >= 0", name="ck_items_min_quantity_non_negative"),
    )

    id = Column(Integer, primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    sku = Column(String(50), nullable=False, unique=True, index=True)
    name = Column(String(150), nullable=False)
    item_type = Column(String(20), nullable=False)  # 'raw' | 'product'
    unit = Column(String(20), nullable=False)
    quantity = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    min_quantity = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    qr_code = Column(String(100), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    category = relationship("Category", back_populates="items")
    operations = relationship("StockOperation", back_populates="item", cascade="all, delete-orphan")

    def is_critical(self) -> bool:
        return Decimal(self.quantity) <= Decimal(self.min_quantity)

    def apply_delta(self, delta: Decimal) -> Decimal:
        current = Decimal(self.quantity)
        new_val = current + Decimal(delta)
        if new_val < 0:
            raise InsufficientStockError(available=current, requested=abs(Decimal(delta)))
        self.quantity = new_val
        return new_val


class Counterparty(Base):
    __tablename__ = "counterparties"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False, unique=True)
    party_type = Column(String(20), nullable=False)  # 'supplier' | 'workshop' | 'buyer'
    contacts = Column(String(200), nullable=True)

    documents = relationship("Document", back_populates="counterparty")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    doc_type = Column(String(20), nullable=False, index=True)  # 'M4' | 'M11' | 'MX18' | 'TORG12' | 'INV3'
    doc_number = Column(String(50), nullable=False, unique=True, index=True)
    doc_date = Column(Date, nullable=False, default=date.today)
    counterparty_id = Column(Integer, ForeignKey("counterparties.id", ondelete="RESTRICT"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    counterparty = relationship("Counterparty", back_populates="documents")
    user = relationship("User", back_populates="documents")
    operations = relationship("StockOperation", back_populates="document", cascade="all, delete-orphan")

    def add_operation(self, operation: "StockOperation") -> None:
        self.operations.append(operation)


class StockOperation(Base):
    __tablename__ = "stock_operations"
    __table_args__ = (
        CheckConstraint("balance_after >= 0", name="ck_ops_balance_non_negative"),
    )

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    op_type = Column(String(20), nullable=False)  # income | writeoff | inventory | production | shipment
    quantity_delta = Column(Numeric(10, 2), nullable=False)
    balance_after = Column(Numeric(10, 2), nullable=False)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    document = relationship("Document", back_populates="operations")
    item = relationship("Item", back_populates="operations")
    user = relationship("User", back_populates="operations")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(50), nullable=False)
    details = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    user = relationship("User", back_populates="audit_logs")
