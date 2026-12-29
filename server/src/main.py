from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from database import Base, SessionLocal, engine, get_db
from models import AuditLog, Category, Counterparty, Document, DomainError, Item, StockOperation, User
from schemas import (
    AuditOut,
    CategoryCreate,
    CategoryOut,
    CounterpartyCreate,
    CounterpartyOut,
    DocumentCreate,
    DocumentLineOut,
    DocumentOut,
    ItemCreate,
    ItemOut,
    ItemUpdate,
    LoginRequest,
    OperationCreate,
    OperationOut,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from security import (
    build_jwks,
    create_access_token,
    get_current_token_payload,
    get_current_user,
    hash_password,
    normalize_username,
    require_roles,
    revoke_token_jti,
    revoke_user_tokens,
    validate_password_policy,
    verify_password,
    write_audit,
)
from urllib.parse import quote

from doc_forms import build_m17_card_docx, build_official_document_file
from seed import seed_demo_data
from services import apply_stock_operation, create_document, export_stock_csv, generate_qr_code


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="FurniCount API",
    description="REST API веб-приложения складского учета мебельного производства с QR-сканированием и первичными документами",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


# Единый формат ответа об ошибке {"error": "описание"}
@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.exception_handler(DomainError)
async def domain_error_handler(_request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    msg = first.get("msg", "Некорректные входные данные")
    text = f"Ошибка поля «{field}»: {msg}" if field else msg
    return JSONResponse(status_code=422, content={"error": text})


def serialize_item(it: Item) -> ItemOut:
    return ItemOut(
        id=it.id,
        category_id=it.category_id,
        category_name=it.category.name if it.category else "",
        sku=it.sku,
        name=it.name,
        item_type=it.item_type,
        unit=it.unit,
        quantity=float(it.quantity),
        min_quantity=float(it.min_quantity),
        qr_code=it.qr_code,
        is_critical=it.is_critical(),
        created_at=it.created_at,
    )


def serialize_document(doc: Document) -> DocumentOut:
    lines = [
        DocumentLineOut(
            item_sku=op.item.sku if op.item else "",
            item_name=op.item.name if op.item else "",
            item_unit=op.item.unit if op.item else "",
            item_qr=op.item.qr_code if op.item else "",
            op_type=op.op_type,
            quantity_delta=float(op.quantity_delta),
            balance_after=float(op.balance_after),
            comment=op.comment or "",
        )
        for op in (doc.operations or [])
    ]
    return DocumentOut(
        id=doc.id,
        doc_type=doc.doc_type,
        doc_number=doc.doc_number,
        doc_date=doc.doc_date,
        counterparty_id=doc.counterparty_id,
        counterparty_name=doc.counterparty.name if doc.counterparty else "—",
        counterparty_contacts=(doc.counterparty.contacts or "") if doc.counterparty else "",
        user_id=doc.user_id,
        username=doc.user.username if doc.user else "удален",
        user_full_name=doc.user.full_name if doc.user else "удален",
        operations_count=len(lines),
        lines=lines,
        comment=doc.comment or "",
        created_at=doc.created_at,
    )


def serialize_op(op: StockOperation) -> OperationOut:
    doc = op.document
    cp_name = doc.counterparty.name if (doc and doc.counterparty) else "—"
    return OperationOut(
        id=op.id,
        document_id=op.document_id,
        doc_type=doc.doc_type if doc else "",
        doc_number=doc.doc_number if doc else "—",
        counterparty_name=cp_name,
        item_id=op.item_id,
        item_name=op.item.name if op.item else "",
        item_sku=op.item.sku if op.item else "",
        item_unit=op.item.unit if op.item else "",
        user_id=op.user_id,
        username=op.user.username if op.user else "удален",
        user_full_name=op.user.full_name if op.user else "удален",
        op_type=op.op_type,
        quantity_delta=float(op.quantity_delta),
        balance_after=float(op.balance_after),
        is_critical=op.item.is_critical() if op.item else False,
        comment=op.comment or "",
        created_at=op.created_at,
    )


# ---------------------------------------------------------------------------
# HEALTH CHECK & JWKS (RFC 7517)
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "FurniCount"}


@app.get("/.well-known/jwks.json")
@app.get("/api/.well-known/jwks.json")
def jwks_endpoint():
    """Публикация открытого ключа RSA для проверки подписи RS256 JWT."""
    return JSONResponse(
        content=build_jwks(),
        headers={"Cache-Control": "public, max-age=3600"},
    )


# ---------------------------------------------------------------------------
# AUTH & USERS
# ---------------------------------------------------------------------------
@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    uname = normalize_username(payload.username)
    user = db.scalars(select(User).where(User.username == uname)).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        write_audit(db, "LOGIN_FAILED", f"Неудачная попытка входа для логина '{uname}'", user_id=user.id if user else None, request=request)
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    token = create_access_token(user)
    write_audit(db, "LOGIN_SUCCESS", f"Успешный вход пользователя '{user.username}'", user_id=user.id, request=request)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    uname = normalize_username(payload.username)
    exists = db.scalars(select(User).where(User.username == uname)).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Пользователь с таким логином уже существует")

    # Проверка политики стойкости пароля (zxcvbn >= 3)
    validate_password_policy(payload.password, user_inputs=[uname, payload.full_name])

    # Самостоятельная регистрация не дает роль admin (защита от эскалации привилегий)
    safe_role = "storekeeper" if payload.role == "admin" else payload.role
    user = User(
        username=uname,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=safe_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    write_audit(db, "REGISTER", f"Регистрация пользователя '{user.username}' ({user.role})", user_id=user.id, request=request)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/logout", status_code=200)
def logout(
    request: Request,
    db: Session = Depends(get_db),
    token_payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
):
    """Серверный выход: отзыв текущего JWT-токена по jti (blacklist)."""
    jti = token_payload.get("jti")
    exp = token_payload.get("exp")
    if jti:
        revoke_token_jti(jti, float(exp) if exp else None)
    write_audit(db, "LOGOUT", f"Выход пользователя '{current_user.username}' и отзыв токена", user_id=current_user.id, request=request)
    return {"message": "Сессия завершена, токен отозван"}


@app.post("/api/auth/refresh", response_model=TokenResponse)
def refresh_token(
    token_payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
):
    old_jti = token_payload.get("jti")
    old_exp = token_payload.get("exp")
    if old_jti:
        revoke_token_jti(old_jti, float(old_exp) if old_exp else None)
    token = create_access_token(current_user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(current_user))


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@app.delete("/api/auth/me", status_code=200)
def delete_my_account(request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Очистка персональных данных: пользователь удаляет свою учетную запись с отзывом всех токенов."""
    username = current_user.username
    uid = current_user.id
    write_audit(db, "SELF_DELETE_ACCOUNT", f"Пользователь '{username}' удалил свою учетную запись", user_id=None, request=request)
    db.delete(current_user)
    db.commit()
    revoke_user_tokens(uid)
    return {"message": f"Учетная запись «{username}» удалена"}


@app.get("/api/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_roles(["admin"]))):
    users = db.scalars(select(User).order_by(User.id)).all()
    return [UserOut.model_validate(u) for u in users]


@app.post("/api/users", response_model=UserOut, status_code=201)
def admin_create_user(payload: RegisterRequest, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(["admin"]))):
    uname = normalize_username(payload.username)
    exists = db.scalars(select(User).where(User.username == uname)).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Логин уже занят")
    validate_password_policy(payload.password, user_inputs=[uname, payload.full_name])
    user = User(
        username=uname,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    write_audit(db, "ADMIN_CREATE_USER", f"Создан пользователь '{user.username}' с ролью '{user.role}'", user_id=admin.id, request=request)
    return UserOut.model_validate(user)


@app.delete("/api/users/{user_id}")
def admin_delete_user(user_id: int, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_roles(["admin"]))):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Нельзя удалить текущую учетную запись администратора через этот раздел")
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    uname = target.username
    db.delete(target)
    db.commit()
    revoke_user_tokens(user_id)
    write_audit(db, "ADMIN_DELETE_USER", f"Удален пользователь '{uname}'", user_id=admin.id, request=request)
    return {"message": f"Пользователь «{uname}» удален"}


# ---------------------------------------------------------------------------
# CATEGORIES & COUNTERPARTIES
# ---------------------------------------------------------------------------
@app.get("/api/categories", response_model=list[CategoryOut])
def list_categories(item_type: Optional[str] = None, db: Session = Depends(get_db), _u: User = Depends(get_current_user)):
    stmt = select(Category).order_by(Category.name)
    if item_type in ("raw", "product"):
        stmt = stmt.where(Category.item_type == item_type)
    return [CategoryOut.model_validate(c) for c in db.scalars(stmt).all()]


@app.post("/api/categories", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db), _admin: User = Depends(require_roles(["admin"]))):
    cat = Category(name=payload.name.strip(), item_type=payload.item_type)
    db.add(cat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Категория с таким названием уже существует")
    db.refresh(cat)
    return CategoryOut.model_validate(cat)


@app.get("/api/counterparties", response_model=list[CounterpartyOut])
def list_counterparties(
    party_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    stmt = select(Counterparty).order_by(Counterparty.party_type, Counterparty.name)
    if party_type in ("supplier", "workshop", "buyer"):
        stmt = stmt.where(Counterparty.party_type == party_type)
    return [CounterpartyOut.model_validate(c) for c in db.scalars(stmt).all()]


@app.post("/api/counterparties", response_model=CounterpartyOut, status_code=201)
def create_counterparty(
    payload: CounterpartyCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    cp = Counterparty(
        name=payload.name.strip(),
        party_type=payload.party_type,
        contacts=(payload.contacts or "").strip(),
    )
    db.add(cp)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Контрагент или подразделение с таким названием уже существует")
    db.refresh(cp)
    write_audit(db, "COUNTERPARTY_CREATE", f"Добавлен контрагент '{cp.name}' ({cp.party_type})", user_id=admin.id, request=request)
    return CounterpartyOut.model_validate(cp)


@app.delete("/api/counterparties/{counterparty_id}")
def delete_counterparty(
    counterparty_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    cp = db.get(Counterparty, counterparty_id)
    if cp is None:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    used = db.scalars(select(Document).where(Document.counterparty_id == counterparty_id).limit(1)).first()
    if used is not None:
        raise HTTPException(status_code=409, detail="Нельзя удалить контрагента, по которому уже оформлены документы")
    name = cp.name
    db.delete(cp)
    db.commit()
    write_audit(db, "COUNTERPARTY_DELETE", f"Удален контрагент '{name}'", user_id=admin.id, request=request)
    return {"message": f"Контрагент «{name}» удален"}


# ---------------------------------------------------------------------------
# PRIMARY DOCUMENTS (№ М-4, № М-11, № МХ-18, № ТОРГ-12, № ИНВ-3)
# ---------------------------------------------------------------------------
@app.get("/api/documents", response_model=list[DocumentOut])
def list_documents(
    doc_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(Document)
        .options(
            joinedload(Document.counterparty),
            joinedload(Document.user),
            joinedload(Document.operations).joinedload(StockOperation.item),
        )
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(limit)
    )
    if current_user.role == "storekeeper":
        stmt = stmt.where(Document.doc_type.in_(("M4", "M11", "INV3")))
    elif current_user.role == "master":
        stmt = stmt.where(Document.doc_type == "MX18")
    if doc_type in ("M4", "M11", "MX18", "TORG12", "INV3"):
        stmt = stmt.where(Document.doc_type == doc_type)
    docs = db.scalars(stmt).unique().all()
    return [serialize_document(d) for d in docs]


@app.post("/api/documents", response_model=DocumentOut, status_code=201)
def create_primary_document(
    payload: DocumentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = create_document(
        db=db,
        doc_type=payload.doc_type,
        user=current_user,
        counterparty_id=payload.counterparty_id,
        doc_number=payload.doc_number,
        doc_date=payload.doc_date,
        comment=payload.comment or "",
    )
    db.commit()
    write_audit(db, "DOCUMENT_CREATE", f"Оформлен документ {doc.doc_number} ({doc.doc_type})", user_id=current_user.id, request=request)
    doc = db.scalars(
        select(Document)
        .options(joinedload(Document.counterparty), joinedload(Document.user), joinedload(Document.operations))
        .where(Document.id == doc.id)
    ).unique().first()
    return serialize_document(doc)


# ---------------------------------------------------------------------------
# ITEMS (CRUD + поиск по QR)
# ---------------------------------------------------------------------------
@app.get("/api/items", response_model=list[ItemOut])
def list_items(
    item_type: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    only_critical: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = select(Item).options(joinedload(Item.category)).order_by(Item.id.desc())
    # Кладовщик работает строго со складом сырья (готовая мебель закрыта)
    effective_type = "raw" if current_user.role == "storekeeper" else item_type
    if effective_type in ("raw", "product"):
        stmt = stmt.where(Item.item_type == effective_type)
    if category_id:
        stmt = stmt.where(Item.category_id == category_id)
    items = db.scalars(stmt).all()
    if search:
        q = search.strip().lower()
        items = [it for it in items if q in it.name.lower() or q in it.sku.lower() or q in it.qr_code.lower()]
    if only_critical:
        items = [it for it in items if it.is_critical()]
    return [serialize_item(it) for it in items]


@app.get("/api/items/by-qr/{qr_code}", response_model=ItemOut)
def get_item_by_qr(qr_code: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    it = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.qr_code == qr_code.strip())).first()
    if it is None:
        raise HTTPException(status_code=404, detail=f"Позиция с QR-кодом «{qr_code}» не найдена")
    if current_user.role == "storekeeper" and it.item_type != "raw":
        raise HTTPException(status_code=403, detail="Доступ ограничен: кладовщик работает только со складом сырья")
    return serialize_item(it)


@app.get("/api/items/{item_id}", response_model=ItemOut)
def get_item(item_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    it = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.id == item_id)).first()
    if it is None:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    if current_user.role == "storekeeper" and it.item_type != "raw":
        raise HTTPException(status_code=403, detail="Доступ ограничен: кладовщик работает только со складом сырья")
    return serialize_item(it)


@app.post("/api/items", response_model=ItemOut, status_code=201)
def create_item(
    payload: ItemCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "master"])),
):
    if current_user.role == "master" and payload.item_type != "product":
        raise HTTPException(status_code=403, detail="Мастер цеха может добавлять только готовую продукцию")
    cat = db.get(Category, payload.category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="Выбранная категория не найдена")

    qr = (payload.qr_code or "").strip() or generate_qr_code(payload.sku)
    it = Item(
        category_id=payload.category_id,
        sku=payload.sku.strip().upper(),
        name=payload.name.strip(),
        item_type=payload.item_type,
        unit=payload.unit.strip(),
        quantity=payload.quantity,
        min_quantity=payload.min_quantity,
        qr_code=qr,
    )
    db.add(it)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Позиция с таким артикулом или QR-кодом уже существует")
    db.refresh(it)
    write_audit(db, "ITEM_CREATE", f"Добавлена позиция '{it.name}' ({it.sku})", user_id=current_user.id, request=request)
    it = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.id == it.id)).first()
    return serialize_item(it)


@app.put("/api/items/{item_id}", response_model=ItemOut)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    it = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.id == item_id)).first()
    if it is None:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    if payload.category_id is not None:
        if db.get(Category, payload.category_id) is None:
            raise HTTPException(status_code=404, detail="Категория не найдена")
        it.category_id = payload.category_id
    if payload.name is not None:
        it.name = payload.name.strip()
    if payload.unit is not None:
        it.unit = payload.unit.strip()
    if payload.min_quantity is not None:
        it.min_quantity = payload.min_quantity
    db.commit()
    db.refresh(it)
    write_audit(db, "ITEM_UPDATE", f"Обновлена позиция '{it.name}' (id={it.id})", user_id=admin.id, request=request)
    return serialize_item(it)


@app.delete("/api/items/{item_id}")
def delete_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(["admin"])),
):
    it = db.get(Item, item_id)
    if it is None:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    name = it.name
    db.delete(it)
    db.commit()
    write_audit(db, "ITEM_DELETE", f"Удалена позиция '{name}' (id={item_id})", user_id=admin.id, request=request)
    return {"message": f"Позиция «{name}» удалена"}


# ---------------------------------------------------------------------------
# STOCK OPERATIONS (Приход, Списание, Инвентаризация, Приемка, Отгрузка)
# ---------------------------------------------------------------------------
@app.get("/api/operations", response_model=list[OperationOut])
def list_operations(
    item_id: Optional[int] = Query(default=None),
    op_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(StockOperation)
        .join(Item, StockOperation.item_id == Item.id)
        .options(
            joinedload(StockOperation.item),
            joinedload(StockOperation.user),
            joinedload(StockOperation.document).joinedload(Document.counterparty),
        )
        .order_by(StockOperation.created_at.desc(), StockOperation.id.desc())
        .limit(limit)
    )
    if current_user.role == "storekeeper":
        stmt = stmt.where(Item.item_type == "raw")
    if item_id:
        stmt = stmt.where(StockOperation.item_id == item_id)
    if op_type:
        stmt = stmt.where(StockOperation.op_type == op_type)
    ops = db.scalars(stmt).all()
    return [serialize_op(o) for o in ops]


@app.post("/api/operations", response_model=OperationOut, status_code=201)
def create_operation(
    payload: OperationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.id == payload.item_id)).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Позиция не найдена")

    op = apply_stock_operation(
        db=db,
        item=item,
        user=current_user,
        op_type=payload.op_type,
        quantity=payload.quantity,
        comment=payload.comment or "",
        document_id=payload.document_id,
        doc_type=payload.doc_type,
        doc_number=payload.doc_number,
        counterparty_id=payload.counterparty_id,
    )
    op = db.scalars(
        select(StockOperation)
        .options(
            joinedload(StockOperation.item),
            joinedload(StockOperation.user),
            joinedload(StockOperation.document).joinedload(Document.counterparty),
        )
        .where(StockOperation.id == op.id)
    ).first()
    doc_label = op.document.doc_number if op.document else "без документа"
    write_audit(
        db,
        f"OP_{payload.op_type.upper()}",
        f"[{doc_label}] {item.name} ({item.sku}): изменение {float(op.quantity_delta):+.2f} {item.unit}, остаток {float(op.balance_after):.2f}",
        user_id=current_user.id,
        request=request,
    )
    return serialize_op(op)


# ---------------------------------------------------------------------------
# DASHBOARD, ALERTS, REPORTS, AUDIT
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def get_dashboard(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    items = db.scalars(select(Item).options(joinedload(Item.category))).all()
    raw_items = [it for it in items if it.item_type == "raw"]
    prod_items = [it for it in items if it.item_type == "product"]

    visible_items = raw_items if current_user.role == "storekeeper" else items
    critical = [serialize_item(it) for it in visible_items if it.is_critical()]

    op_stmt = (
        select(StockOperation)
        .join(Item, StockOperation.item_id == Item.id)
        .options(
            joinedload(StockOperation.item),
            joinedload(StockOperation.user),
            joinedload(StockOperation.document).joinedload(Document.counterparty),
        )
        .order_by(StockOperation.created_at.desc(), StockOperation.id.desc())
        .limit(8)
    )
    if current_user.role == "storekeeper":
        op_stmt = op_stmt.where(Item.item_type == "raw")
        total_ops = db.query(StockOperation).join(Item).filter(Item.item_type == "raw").count()
        total_docs = db.query(Document).filter(Document.doc_type.in_(("M4", "M11", "INV3"))).count()
    else:
        total_ops = db.query(StockOperation).count()
        total_docs = db.query(Document).count()

    recent_ops = db.scalars(op_stmt).all()

    return {
        "raw_count": len(raw_items),
        "product_count": 0 if current_user.role == "storekeeper" else len(prod_items),
        "critical_count": len(critical),
        "total_operations": total_ops,
        "total_documents": total_docs,
        "critical_items": critical,
        "recent_operations": [serialize_op(o) for o in recent_ops],
    }


@app.get("/api/alerts", response_model=list[ItemOut])
def get_alerts(db: Session = Depends(get_db), _u: User = Depends(get_current_user)):
    items = db.scalars(select(Item).options(joinedload(Item.category))).all()
    return [serialize_item(it) for it in items if it.is_critical()]


@app.get("/api/documents/{doc_id}/file")
@app.get("/api/documents/{doc_id}/docx")
def download_document_file(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Скачивание заполненного ОРИГИНАЛЬНОГО бланка КонсультантПлюс (Word .docx для М-4/М-11, Excel .xlsx для МХ-18/ТОРГ-12/ИНВ-3)."""
    doc_obj = db.scalars(
        select(Document)
        .options(
            joinedload(Document.counterparty),
            joinedload(Document.user),
            joinedload(Document.operations).joinedload(StockOperation.item),
        )
        .where(Document.id == doc_id)
    ).unique().first()
    if doc_obj is None:
        raise HTTPException(status_code=404, detail="Документ не найден")
    if current_user.role == "storekeeper" and doc_obj.doc_type not in ("M4", "M11", "INV3"):
        raise HTTPException(status_code=403, detail="Кладовщик может работать только с документами склада сырья (М-4, М-11, ИНВ-3)")
    if current_user.role == "master" and doc_obj.doc_type != "MX18":
        raise HTTPException(status_code=403, detail="Мастер цеха работает только с накладными передачи готовой продукции (МХ-18)")
    data, ext, media_type = build_official_document_file(doc_obj)
    safe_name = f"{doc_obj.doc_type}_{doc_obj.id}.{ext}"
    utf8_name = quote(f"{doc_obj.doc_number}.{ext}")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{utf8_name}"},
    )


@app.get("/api/items/{item_id}/m17.docx")
def download_item_m17_docx(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "storekeeper"])),
):
    """Скачивание ОРИГИНАЛЬНОЙ Карточки учета материалов № М-17 (ОКУД 0315008) по выбранной позиции."""
    item = db.scalars(select(Item).options(joinedload(Item.category)).where(Item.id == item_id)).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    if current_user.role == "storekeeper" and item.item_type != "raw":
        raise HTTPException(status_code=403, detail="Кладовщик может формировать карточку М-17 только по сырью")
    ops = db.scalars(
        select(StockOperation)
        .options(
            joinedload(StockOperation.user),
            joinedload(StockOperation.document).joinedload(Document.counterparty),
        )
        .where(StockOperation.item_id == item_id)
        .order_by(StockOperation.created_at.asc(), StockOperation.id.asc())
    ).all()
    data = build_m17_card_docx(item, ops, responsible_user=current_user)
    safe_name = f"M17_{item.sku}.docx"
    utf8_name = quote(f"М-17_{item.sku}.docx")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{utf8_name}"},
    )


@app.get("/api/reports/stock.csv")
def download_stock_csv(db: Session = Depends(get_db), current_user: User = Depends(require_roles(["admin", "storekeeper"]))):
    only_type = "raw" if current_user.role == "storekeeper" else None
    csv_text = export_stock_csv(db, only_item_type=only_type)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="furnicount_stock_report.csv"'},
    )


@app.get("/api/audit", response_model=list[AuditOut])
def get_audit_logs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db), _admin: User = Depends(require_roles(["admin"]))):
    logs = db.scalars(
        select(AuditLog)
        .options(joinedload(AuditLog.user))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [
        AuditOut(
            id=lg.id,
            user_id=lg.user_id,
            username=lg.user.username if lg.user else "система",
            action=lg.action,
            details=lg.details or "",
            ip_address=lg.ip_address,
            created_at=lg.created_at,
        )
        for lg in logs
    ]


# Локальная раздача собранного React-клиента (если есть client/dist), чтобы удобно запускать без Docker
CLIENT_DIST = Path(__file__).resolve().parents[2] / "client" / "dist"
if CLIENT_DIST.is_dir():
    assets_dir = CLIENT_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path in ("docs", "redoc", "openapi.json"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = CLIENT_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(CLIENT_DIST / "index.html"))
