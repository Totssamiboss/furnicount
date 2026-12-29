import csv
import io
import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    AccessDeniedError,
    Counterparty,
    Document,
    DomainError,
    Item,
    StockOperation,
    User,
)


OPERATION_ROLE_MAP = {
    "income": ("storekeeper", "admin"),
    "writeoff": ("storekeeper", "admin"),
    "inventory": ("storekeeper", "admin"),
    "production": ("master", "admin"),
    "shipment": ("admin",),
}

OPERATION_ITEM_TYPE_MAP = {
    "income": ("raw",),
    "writeoff": ("raw",),
    "inventory": ("raw", "product"),
    "production": ("product",),
    "shipment": ("product",),
}

OPERATION_DEFAULT_DOC_TYPE = {
    "income": "M4",
    "writeoff": "M11",
    "production": "MX18",
    "shipment": "TORG12",
    "inventory": "INV3",
}

DOC_PREFIX = {
    "M4": "М-4",
    "M11": "М-11",
    "MX18": "МХ-18",
    "TORG12": "ТОРГ-12",
    "INV3": "ИНВ-3",
}


def generate_qr_code(sku: str) -> str:
    clean_sku = sku.strip().upper().replace(" ", "-")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"FC-{clean_sku}-{suffix}"


def generate_doc_number(doc_type: str) -> str:
    prefix = DOC_PREFIX.get(doc_type, doc_type)
    suffix = uuid.uuid4().hex[:5].upper()
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{suffix}"


def create_document(
    db: Session,
    doc_type: str,
    user: User,
    counterparty_id: Optional[int] = None,
    doc_number: Optional[str] = None,
    doc_date: Optional[date] = None,
    comment: str = "",
) -> Document:
    if counterparty_id is not None:
        cp = db.get(Counterparty, counterparty_id)
        if cp is None:
            raise DomainError("Выбранный контрагент или подразделение не найден", status_code=404)

    number = (doc_number or "").strip() or generate_doc_number(doc_type)
    exists = db.scalars(select(Document).where(Document.doc_number == number)).first()
    if exists is not None:
        raise DomainError(f"Первичный документ с номером «{number}» уже существует", status_code=409)

    doc = Document(
        doc_type=doc_type,
        doc_number=number,
        doc_date=doc_date or date.today(),
        counterparty_id=counterparty_id,
        user_id=user.id,
        comment=(comment or "").strip(),
    )
    db.add(doc)
    db.flush()
    return doc


def apply_stock_operation(
    db: Session,
    item: Item,
    user: User,
    op_type: str,
    quantity: Decimal,
    comment: str = "",
    document_id: Optional[int] = None,
    doc_type: Optional[str] = None,
    doc_number: Optional[str] = None,
    counterparty_id: Optional[int] = None,
) -> StockOperation:
    allowed = OPERATION_ROLE_MAP.get(op_type, ("admin",))
    if user.role not in allowed:
        raise AccessDeniedError(role=user.role, operation=op_type)

    if user.role == "storekeeper" and item.item_type != "raw":
        raise AccessDeniedError(role=user.role, operation="операции с готовой продукцией")

    allowed_types = OPERATION_ITEM_TYPE_MAP.get(op_type, ("raw", "product"))
    if item.item_type not in allowed_types:
        raise DomainError(
            "Выбранная операция не применима к данному типу позиции (сырье / готовая продукция)",
            status_code=400,
        )

    current = Decimal(item.quantity)
    qty = Decimal(quantity)

    if op_type in ("income", "production"):
        delta = qty
    elif op_type in ("writeoff", "shipment"):
        delta = -qty
    elif op_type == "inventory":
        # При инвентаризации (ИНВ-3) пользователь вводит фактический остаток на складе
        delta = qty - current
    else:
        raise DomainError(f"Неизвестный тип операции: {op_type}", status_code=400)

    # Привязка к существующему первичному документу или автоматическое оформление нового
    doc: Optional[Document] = None
    if document_id is not None:
        doc = db.get(Document, document_id)
        if doc is None:
            raise DomainError("Указанный первичный документ не найден", status_code=404)
    else:
        resolved_doc_type = doc_type or OPERATION_DEFAULT_DOC_TYPE.get(op_type, "M4")
        doc = create_document(
            db=db,
            doc_type=resolved_doc_type,
            user=user,
            counterparty_id=counterparty_id,
            doc_number=doc_number,
            comment=comment,
        )

    new_balance = item.apply_delta(delta)

    op = StockOperation(
        document_id=doc.id if doc else None,
        item_id=item.id,
        user_id=user.id,
        op_type=op_type,
        quantity_delta=delta,
        balance_after=new_balance,
        comment=(comment or "").strip(),
    )
    db.add(op)
    db.commit()
    db.refresh(op)
    db.refresh(item)
    return op


def get_low_stock_items(db: Session) -> list[Item]:
    items = db.scalars(select(Item).order_by(Item.item_type, Item.name)).all()
    return [it for it in items if it.is_critical()]


def export_stock_csv(db: Session, only_item_type: Optional[str] = None) -> str:
    stmt = select(Item).order_by(Item.item_type, Item.name)
    if only_item_type in ("raw", "product"):
        stmt = stmt.where(Item.item_type == only_item_type)
    items = db.scalars(stmt).all()
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Артикул", "Наименование", "Тип", "Категория", "Остаток", "Мин. остаток", "Ед. изм.", "QR-код", "Статус"])
    for it in items:
        writer.writerow([
            it.sku,
            it.name,
            "Сырье" if it.item_type == "raw" else "Готовая продукция",
            it.category.name if it.category else "",
            f"{float(it.quantity):.2f}",
            f"{float(it.min_quantity):.2f}",
            it.unit,
            it.qr_code,
            "КРИТИЧЕСКИЙ" if it.is_critical() else "Норма",
        ])
    return "\ufeff" + buf.getvalue()
