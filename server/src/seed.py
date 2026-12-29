from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import AuditLog, Category, Document, Item, StockOperation, User
from security import hash_password


def seed_demo_data(db: Session) -> None:
    """Заполняет базу стартовыми данными, если таблица users еще пуста.
    Справочник контрагентов (counterparties) намеренно остается пустым — его заполняет администратор.
    """
    existing_user = db.scalars(select(User).limit(1)).first()
    if existing_user is not None:
        return

    # 1. Три учетные записи по ролям (чистое ФИО для автоподстановки в официальные документы)
    admin = User(username="admin", full_name="Титов Александр Павлович", password_hash=hash_password("admin123"), role="admin")
    klad = User(username="klad", full_name="Иванов Сергей Викторович", password_hash=hash_password("klad123"), role="storekeeper")
    master = User(username="master", full_name="Петров Дмитрий Алексеевич", password_hash=hash_password("master123"), role="master")
    db.add_all([admin, klad, master])
    db.flush()

    # 2. Категории сырья и готовой мебели
    cat_sheet = Category(name="Листовые материалы", item_type="raw")
    cat_wood = Category(name="Пиломатериалы", item_type="raw")
    cat_furn = Category(name="Фурнитура", item_type="raw")
    cat_paint = Category(name="Лакокрасочные материалы", item_type="raw")
    cat_prod = Category(name="Готовая мебель", item_type="product")
    db.add_all([cat_sheet, cat_wood, cat_furn, cat_paint, cat_prod])
    db.flush()

    # 3. Номенклатура (часть с критическим остатком для наглядной демонстрации уведомлений)
    items = [
        Item(category_id=cat_sheet.id, sku="LDSP-W16", name="ЛДСП Белый 16 мм (2800×2070)", item_type="raw", unit="лист", quantity=Decimal("3"), min_quantity=Decimal("5"), qr_code="FC-LDSP-W16"),
        Item(category_id=cat_sheet.id, sku="MDF-18", name="МДФ шлифованный 18 мм", item_type="raw", unit="лист", quantity=Decimal("18"), min_quantity=Decimal("6"), qr_code="FC-MDF-18"),
        Item(category_id=cat_wood.id, sku="BRUS-50", name="Брус сосновый сухой 50×50×3000", item_type="raw", unit="шт.", quantity=Decimal("42"), min_quantity=Decimal("15"), qr_code="FC-BRUS-50"),
        Item(category_id=cat_furn.id, sku="PET-DOV", name="Петля накладная с доводчиком 110°", item_type="raw", unit="шт.", quantity=Decimal("12"), min_quantity=Decimal("20"), qr_code="FC-PET-DOV"),
        Item(category_id=cat_furn.id, sku="NAP-450", name="Направляющие шариковые 450 мм (пара)", item_type="raw", unit="компл.", quantity=Decimal("34"), min_quantity=Decimal("10"), qr_code="FC-NAP-450"),
        Item(category_id=cat_paint.id, sku="LAK-MAT", name="Лак полиуретановый матовый", item_type="raw", unit="л", quantity=Decimal("14"), min_quantity=Decimal("5"), qr_code="FC-LAK-MAT"),
        Item(category_id=cat_prod.id, sku="TBL-OF120", name="Стол офисный «Классик» 120×60", item_type="product", unit="шт.", quantity=Decimal("7"), min_quantity=Decimal("2"), qr_code="FC-TBL-OF120"),
        Item(category_id=cat_prod.id, sku="SHK-2D", name="Шкаф двухдверный платяной", item_type="product", unit="шт.", quantity=Decimal("4"), min_quantity=Decimal("2"), qr_code="FC-SHK-2D"),
        Item(category_id=cat_prod.id, sku="STL-LOFT", name="Стул обеденный «Лофт»", item_type="product", unit="шт.", quantity=Decimal("16"), min_quantity=Decimal("4"), qr_code="FC-STL-LOFT"),
    ]
    db.add_all(items)
    db.flush()

    # 4. Стартовые первичные документы всех 5 операционных форм (контрагент пустой — заполняется администратором)
    doc_m4 = Document(doc_type="M4", doc_number="М-4 № 001", doc_date=date.today(), counterparty_id=None, user_id=klad.id, comment="Приход партии ЛДСП на склад сырья")
    doc_m11 = Document(doc_type="M11", doc_number="М-11 № 014", doc_date=date.today(), counterparty_id=None, user_id=klad.id, comment="Отпуск ЛДСП в производство на заказ № 14")
    doc_mx18 = Document(doc_type="MX18", doc_number="МХ-18 № 007", doc_date=date.today(), counterparty_id=None, user_id=master.id, comment="Передача готовой партии столов на склад")
    doc_torg12 = Document(doc_type="TORG12", doc_number="ТОРГ-12 № 021", doc_date=date.today(), counterparty_id=None, user_id=admin.id, comment="Отгрузка партии стульев со склада")
    doc_inv3 = Document(doc_type="INV3", doc_number="ИНВ-3 № 003", doc_date=date.today(), counterparty_id=None, user_id=klad.id, comment="Плановая инвентаризация фурнитуры")
    db.add_all([doc_m4, doc_m11, doc_mx18, doc_torg12, doc_inv3])
    db.flush()

    ops = [
        StockOperation(document_id=doc_m4.id, item_id=items[0].id, user_id=klad.id, op_type="income", quantity_delta=Decimal("10"), balance_after=Decimal("10"), comment="Приход по ордеру М-4 № 001"),
        StockOperation(document_id=doc_m11.id, item_id=items[0].id, user_id=klad.id, op_type="writeoff", quantity_delta=Decimal("-7"), balance_after=Decimal("3"), comment="Отпуск в производство на заказ № 14"),
        StockOperation(document_id=doc_mx18.id, item_id=items[6].id, user_id=master.id, op_type="production", quantity_delta=Decimal("5"), balance_after=Decimal("7"), comment="Передача готовых столов из цеха"),
        StockOperation(document_id=doc_torg12.id, item_id=items[8].id, user_id=admin.id, op_type="shipment", quantity_delta=Decimal("-4"), balance_after=Decimal("16"), comment="Отгрузка готовых стульев"),
        StockOperation(document_id=doc_inv3.id, item_id=items[3].id, user_id=klad.id, op_type="inventory", quantity_delta=Decimal("-2"), balance_after=Decimal("12"), comment="Сверка фактического остатка петель"),
    ]
    db.add_all(ops)

    db.add(AuditLog(user_id=admin.id, action="SYSTEM_SEED", details="Инициализация стартовых данных FurniCount", ip_address="127.0.0.1"))
    db.commit()
