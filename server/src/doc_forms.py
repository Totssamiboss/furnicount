"""Автоматическое заполнение ОРИГИНАЛЬНЫХ унифицированных бланков Госкомстата РФ (КонсультантПлюс).

Оригинальные шаблоны (templates_official/):
- M4.docx     — Приходный ордер № М-4 (ОКУД 0315003, Постановление Госкомстата РФ от 30.10.1997 № 71а)
- M11.docx    — Требование-накладная № М-11 (ОКУД 0315006, Постановление Госкомстата РФ от 30.10.1997 № 71а)
- M17.docx    — Карточка учета материалов № М-17 (ОКУД 0315008, Постановление Госкомстата РФ от 30.10.1997 № 71а)
- MX18.xlsx   — Накладная на передачу готовой продукции № МХ-18 (ОКУД 0335018, от 09.08.1999 № 66)
- TORG12.xlsx — Товарная накладная № ТОРГ-12 (ОКУД 0330212, от 25.12.1998 № 132)
- INV3.xlsx   — Инвентаризационная опись № ИНВ-3 (ОКУД 0317004, от 18.08.1998 № 88)
"""
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Iterable, Tuple

import docx
from docx.shared import Pt
import openpyxl
from openpyxl.styles import Alignment, Font

ORG_NAME = "Мебельное производство «FurniCount»"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates_official"

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

ROLE_LABELS = {
    "admin": "Администратор",
    "storekeeper": "Кладовщик",
    "master": "Мастер цеха",
}

OP_RU_LABELS = {
    "income": "Приход от поставщика",
    "writeoff": "Отпуск в цех",
    "inventory": "Инвентаризация",
    "production": "Приемка из цеха",
    "shipment": "Отгрузка покупателю",
}

OKEI_MAP = {
    "шт.": "796",
    "шт": "796",
    "лист": "796",
    "компл.": "839",
    "компл": "839",
    "м²": "055",
    "м2": "055",
    "м³": "113",
    "м3": "113",
    "пог. м": "018",
    "м": "006",
    "л": "112",
    "кг": "166",
}

RU_MONTHS_GEN = [
    "",
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
]


def _okei(unit: str) -> str:
    return OKEI_MAP.get((unit or "").strip().lower(), "796")


def _parse_date_parts(iso_date) -> Tuple[str, str, str, str]:
    """Возвращает (DD.MM.YYYY, DD, месяц_род, YYYY)."""
    if isinstance(iso_date, (date, datetime)):
        dt = iso_date
    else:
        raw = str(iso_date or "").strip()[:10]
        try:
            dt = datetime.strptime(raw, "%Y-%m-%d")
        except ValueError:
            dt = datetime.now(timezone.utc)
    return dt.strftime("%d.%m.%Y"), f"{dt.day:02d}", RU_MONTHS_GEN[dt.month], str(dt.year)


def _short_doc_num(doc_number: str) -> str:
    """Для заголовков вида 'ПРИХОДНЫЙ ОРДЕР № ____' возвращает только номер после '№'."""
    s = (doc_number or "").strip()
    if "№" in s:
        part = s.split("№", 1)[1].strip()
        if part:
            return part
    return s


def _set_xl_cell(ws, coord: str, value, align: str = "center", size: int = 9, bold: bool = False, wrap: bool = True) -> None:
    cell = ws[coord]
    cell.value = value
    cell.font = Font(name="Times New Roman", size=size, bold=bold)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)


def _fmt_qty(val) -> str:
    try:
        f = float(val)
        return str(int(f)) if f.is_integer() else f"{f:g}"
    except (TypeError, ValueError):
        return str(val or "")


def _set_cell_text(cell, text: str, size_pt: float = 8.5, bold: bool = False) -> None:
    """Записывает текст в ячейку Word, сохраняя все исходные границы и стиль таблицы КонсультантПлюс."""
    p = cell.paragraphs[0]
    # Сохраняем исходное выравнивание и очищаем только текст
    for r in list(p.runs):
        r.text = ""
    if p.runs:
        run = p.runs[0]
        run.text = str(text)
    else:
        run = p.add_run(str(text))
    run.font.name = "Arial"
    run.font.size = Pt(size_pt)
    if bold:
        run.font.bold = True


def _append_after_tab(paragraph, value: str, size_pt: float = 9.0) -> None:
    """Дописывает значение на строку подчёркивания после табуляции (в оригинальных RTF-формах)."""
    val = (value or "").strip()
    if not val:
        return
    # Если уже есть текст после \t, заменяем аккуратно
    base = paragraph.text.split("\t")[0].rstrip()
    for r in list(paragraph.runs):
        r.text = ""
    if paragraph.runs:
        paragraph.runs[0].text = f"{base}  {val}"
        paragraph.runs[0].font.size = Pt(size_pt)
    else:
        r = paragraph.add_run(f"{base}  {val}")
        r.font.size = Pt(size_pt)


def _build_m4_docx(doc_row, counterparty_name: str, user_name: str, user_role: str, lines: list) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Приходный ордер № М-4 (ОКУД 0315003)."""
    d = docx.Document(str(TEMPLATES_DIR / "M4.docx"))
    dmy, _, _, _ = _parse_date_parts(doc_row.doc_date)
    role_title = ROLE_LABELS.get(user_role, "Кладовщик")
    supplier = counterparty_name if counterparty_name and counterparty_name != "—" else ""

    # Шапка (Table 0)
    _set_cell_text(d.tables[0].rows[0].cells[1], _short_doc_num(doc_row.doc_number), size_pt=9.5, bold=True)
    _set_cell_text(d.tables[0].rows[3].cells[1], ORG_NAME, size_pt=9.0)
    _append_after_tab(d.paragraphs[3], "Склад сырья и материалов")

    # Таблица реквизитов (Table 1, строка 2)
    r_hdr = d.tables[1].rows[2].cells
    _set_cell_text(r_hdr[0], dmy, size_pt=6.8)
    _set_cell_text(r_hdr[2], "Склад сырья", size_pt=7.5)
    if supplier:
        _set_cell_text(r_hdr[3], supplier, size_pt=7.5)
    _set_cell_text(r_hdr[8], doc_row.doc_number, size_pt=8.0)

    # Табличная часть (Table 2: строки 3..10 на 1-й странице, Table 3: строки 3..16 на 2-й)
    total_qty = 0.0
    for idx, (op, item) in enumerate(lines):
        qty = abs(float(op.quantity_delta))
        total_qty += qty
        if idx < 8:
            cells = d.tables[2].rows[3 + idx].cells
        elif idx - 8 < 14:
            cells = d.tables[3].rows[3 + (idx - 8)].cells
        else:
            break
        _set_cell_text(cells[0], item.name, size_pt=8.0)
        _set_cell_text(cells[1], item.sku, size_pt=8.0)
        _set_cell_text(cells[2], _okei(item.unit), size_pt=8.0)
        _set_cell_text(cells[3], item.unit, size_pt=8.0)
        _set_cell_text(cells[4], _fmt_qty(qty), size_pt=8.0)
        _set_cell_text(cells[5], _fmt_qty(qty), size_pt=8.0)
        _set_cell_text(cells[11], str(item.id), size_pt=8.0)

    # Итого (Table 3, строка 17)
    _set_cell_text(d.tables[3].rows[17].cells[5], _fmt_qty(total_qty), size_pt=8.5, bold=True)

    # Подписи (Table 4, строка 0): Принял (C1 должность, C5 ФИО) / Сдал (C11 поставщик)
    sig = d.tables[4].rows[0].cells
    _set_cell_text(sig[1], role_title, size_pt=7.0)
    _set_cell_text(sig[5], user_name, size_pt=8.0, bold=True)
    if supplier:
        _set_cell_text(sig[11], supplier, size_pt=7.5)

    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def _build_m11_docx(doc_row, counterparty_name: str, user_name: str, user_role: str, lines: list) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Требование-накладная № М-11 (ОКУД 0315006)."""
    d = docx.Document(str(TEMPLATES_DIR / "M11.docx"))
    dmy, _, _, _ = _parse_date_parts(doc_row.doc_date)
    role_title = ROLE_LABELS.get(user_role, "Кладовщик")
    workshop = counterparty_name if counterparty_name and counterparty_name != "—" else "Сборочный цех"

    # Шапка (Table 0)
    _set_cell_text(d.tables[0].rows[0].cells[1], _short_doc_num(doc_row.doc_number), size_pt=9.5, bold=True)
    _set_cell_text(d.tables[0].rows[2].cells[1], ORG_NAME, size_pt=9.0)

    # Таблица реквизитов (Table 1, строка 2)
    r_hdr = d.tables[1].rows[2].cells
    _set_cell_text(r_hdr[0], dmy, size_pt=6.8)
    _set_cell_text(r_hdr[2], "Склад сырья и материалов", size_pt=7.5)
    _set_cell_text(r_hdr[4], workshop, size_pt=7.5)
    if doc_row.comment:
        _set_cell_text(r_hdr[8], doc_row.comment[:50], size_pt=7.0)

    # Через кого (Paragraph 4) + Затребовал/Разрешил (Table 2)
    _append_after_tab(d.paragraphs[4], user_name)
    _set_cell_text(d.tables[2].rows[0].cells[1], workshop, size_pt=8.5)
    _set_cell_text(d.tables[2].rows[0].cells[3], "Администратор", size_pt=8.5)

    # Табличная часть (Table 3: строки 3..10 на 1-й стр., Table 4: строки 3..15 на 2-й стр.)
    for idx, (op, item) in enumerate(lines):
        qty = abs(float(op.quantity_delta))
        if idx < 8:
            cells = d.tables[3].rows[3 + idx].cells
        elif idx - 8 < 13:
            cells = d.tables[4].rows[3 + (idx - 8)].cells
        else:
            break
        _set_cell_text(cells[2], item.name, size_pt=8.0)
        _set_cell_text(cells[3], item.sku, size_pt=8.0)
        _set_cell_text(cells[4], _okei(item.unit), size_pt=8.0)
        _set_cell_text(cells[5], item.unit, size_pt=8.0)
        _set_cell_text(cells[6], _fmt_qty(qty), size_pt=8.0)
        _set_cell_text(cells[7], _fmt_qty(qty), size_pt=8.0)
        _set_cell_text(cells[10], str(item.id), size_pt=8.0)

    # Подписи (Table 5, строка 0): Отпустил (C1 должность, C5 ФИО) / Получил (C7 цех)
    sig = d.tables[5].rows[0].cells
    _set_cell_text(sig[1], role_title, size_pt=7.0)
    _set_cell_text(sig[5], user_name, size_pt=8.0, bold=True)
    _set_cell_text(sig[7], "Мастер цеха" if "цех" in workshop.lower() else workshop, size_pt=7.0)

    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def _build_mx18_xlsx(doc_row, counterparty_name: str, user_name: str, user_role: str, lines: list) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Накладная № МХ-18 (ОКУД 0335018)."""
    wb = openpyxl.load_workbook(str(TEMPLATES_DIR / "MX18.xlsx"))
    ws1 = wb["стр1"]
    ws2 = wb["стр2"]
    dmy, _, _, _ = _parse_date_parts(doc_row.doc_date)
    role_title = ROLE_LABELS.get(user_role, "Мастер цеха")
    workshop = counterparty_name if counterparty_name and counterparty_name != "—" else "Сборочный цех"

    ws1["A7"] = ORG_NAME
    ws1["L11"] = doc_row.doc_number
    ws1["O11"] = dmy
    ws1["A16"] = workshop
    ws1["E16"] = "Склад готовой продукции"

    total_qty = 0.0
    for idx, (op, item) in enumerate(lines):
        qty = abs(float(op.quantity_delta))
        total_qty += qty
        if idx < 8:
            r = 23 + idx
            ws1.row_dimensions[r].height = 24
            _set_xl_cell(ws1, f"A{r}", item.name, align="left", size=8.5)
            _set_xl_cell(ws1, f"C{r}", item.sku, align="center", size=8)
            _set_xl_cell(ws1, f"D{r}", item.qr_code, align="center", size=7)
            _set_xl_cell(ws1, f"I{r}", item.unit, align="center", size=8.5)
            _set_xl_cell(ws1, f"K{r}", _okei(item.unit), align="center", size=8.5)
            _set_xl_cell(ws1, f"P{r}", qty, align="center", size=9)
            _set_xl_cell(ws1, f"T{r}", qty, align="center", size=9)
        elif idx - 8 < 8:
            r = 7 + (idx - 8)
            ws2.row_dimensions[r].height = 24
            _set_xl_cell(ws2, f"A{r}", item.name, align="left", size=8.5)
            _set_xl_cell(ws2, f"D{r}", item.sku, align="center", size=8)
            _set_xl_cell(ws2, f"F{r}", item.qr_code, align="center", size=7)
            _set_xl_cell(ws2, f"O{r}", item.unit, align="center", size=8.5)
            _set_xl_cell(ws2, f"Q{r}", _okei(item.unit), align="center", size=8.5)
            _set_xl_cell(ws2, f"U{r}", qty, align="center", size=9)
            _set_xl_cell(ws2, f"X{r}", qty, align="center", size=9)

    ws1["P31"] = total_qty
    ws1["T31"] = total_qty
    ws2["U16"] = total_qty
    ws2["X16"] = total_qty
    ws2["K17"] = str(len(lines))
    ws2["E21"] = role_title
    ws2["T21"] = user_name

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_torg12_xlsx(doc_row, counterparty_name: str, user_name: str, user_role: str, lines: list) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Товарная накладная № ТОРГ-12 (ОКУД 0330212)."""
    wb = openpyxl.load_workbook(str(TEMPLATES_DIR / "TORG12.xlsx"))
    ws = wb["стр1"]
    dmy, day_s, month_s, year_s = _parse_date_parts(doc_row.doc_date)
    role_title = ROLE_LABELS.get(user_role, "Администратор")
    buyer = counterparty_name if counterparty_name and counterparty_name != "—" else "Покупатель (не указан)"

    ws["A7"] = ORG_NAME
    ws["A9"] = "Склад готовой продукции"
    ws["L12"] = buyer
    ws["I14"] = ORG_NAME
    ws["I16"] = buyer
    ws["I18"] = doc_row.comment or "Отгрузка готовой продукции по заказу"
    ws["AX26"] = doc_row.doc_number
    ws["BI26"] = dmy

    total_qty = 0.0
    for idx, (op, item) in enumerate(lines[:31]):
        qty = abs(float(op.quantity_delta))
        total_qty += qty
        r = 31 + idx
        ws.row_dimensions[r].height = 22
        _set_xl_cell(ws, f"A{r}", idx + 1, align="center", size=8.5)
        _set_xl_cell(ws, f"D{r}", item.name, align="left", size=8.5)
        _set_xl_cell(ws, f"T{r}", item.sku, align="center", size=7.5)
        _set_xl_cell(ws, f"X{r}", item.unit, align="center", size=8.5)
        _set_xl_cell(ws, f"AC{r}", _okei(item.unit), align="center", size=8.5)
        _set_xl_cell(ws, f"AR{r}", qty, align="center", size=9)
        _set_xl_cell(ws, f"BB{r}", qty, align="center", size=9)

    ws["AR62"] = total_qty
    ws["BB62"] = total_qty
    ws["AR63"] = total_qty
    ws["BB63"] = total_qty
    ws["K66"] = str(len(lines))
    ws["K72"] = _fmt_qty(total_qty)

    # Подписи (Отпуск груза разрешил / произвел + дата)
    ws["L81"] = role_title
    ws["AG81"] = user_name
    ws["L85"] = role_title
    ws["AG85"] = user_name
    ws["N88"] = day_s
    ws["R88"] = month_s
    ws["AA88"] = year_s

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_inv3_xlsx(doc_row, counterparty_name: str, user_name: str, user_role: str, lines: list) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Инвентаризационная опись № ИНВ-3 (ОКУД 0317004)."""
    wb = openpyxl.load_workbook(str(TEMPLATES_DIR / "INV3.xlsx"))
    ws1 = wb["стр1"]
    ws2 = wb["стр2"]
    ws3 = wb["стр3"]
    dmy, day_s, month_s, year_s = _parse_date_parts(doc_row.doc_date)
    role_title = ROLE_LABELS.get(user_role, "Кладовщик")
    subdiv = counterparty_name if counterparty_name and counterparty_name != "—" else "Склад сырья и материалов"

    # Страница 1: шапка и расписка МОЛ
    ws1["A6"] = ORG_NAME
    ws1["A8"] = subdiv
    ws1["S13"] = dmy
    ws1["S14"] = dmy
    ws1["M18"] = doc_row.doc_number
    ws1["R18"] = dmy
    ws1["A20"] = "Сырье, материалы, фурнитура и комплектующие"
    ws1["D22"] = "в собственности организации"
    ws1["E28"] = role_title
    ws1["M28"] = user_name
    ws1["I32"] = day_s
    ws1["K32"] = month_s
    ws1["O32"] = year_s

    # Страница 2: таблица фактического наличия и данных учета (строки 5..17)
    total_fact = 0.0
    total_book = 0.0
    for idx, (op, item) in enumerate(lines[:13]):
        fact_q = float(op.balance_after)
        book_q = float(op.balance_after) - float(op.quantity_delta)
        total_fact += fact_q
        total_book += book_q
        r = 5 + idx
        ws2.row_dimensions[r].height = 26
        _set_xl_cell(ws2, f"A{r}", idx + 1, align="center", size=9)
        _set_xl_cell(ws2, f"F{r}", item.name, align="left", size=8.5)
        _set_xl_cell(ws2, f"G{r}", item.sku, align="center", size=8)
        _set_xl_cell(ws2, f"I{r}", _okei(item.unit), align="center", size=8.5)
        _set_xl_cell(ws2, f"J{r}", item.unit, align="center", size=8.5)
        _set_xl_cell(ws2, f"Q{r}", fact_q, align="center", size=9, bold=True)
        _set_xl_cell(ws2, f"T{r}", book_q, align="center", size=9)

    ws2["Q18"] = total_fact
    ws2["T18"] = total_book
    ws2["K21"] = str(len(lines))
    ws2["K23"] = _fmt_qty(total_fact)

    # Страница 3: итоги описи и подписи МОЛ
    ws3["L3"] = str(len(lines))
    ws3["L5"] = _fmt_qty(total_fact)
    ws3["X19"] = "1"
    ws3["AA19"] = str(max(1, len(lines)))
    ws3["E24"] = role_title
    ws3["U24"] = user_name
    ws3["G31"] = day_s
    ws3["J31"] = month_s
    ws3["Q31"] = year_s

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_document_file(
    doc_row,
    counterparty_name: str,
    user_name: str,
    lines: Iterable[tuple],
    user_role: str = "storekeeper",
) -> Tuple[bytes, str, str]:
    """Возвращает (bytes, extension, media_type) для оригинального бланка КонсультантПлюс."""
    lines_list = list(lines)
    dtype = doc_row.doc_type

    if dtype == "M4":
        return _build_m4_docx(doc_row, counterparty_name, user_name, user_role, lines_list), "docx", DOCX_MIME
    if dtype == "M11":
        return _build_m11_docx(doc_row, counterparty_name, user_name, user_role, lines_list), "docx", DOCX_MIME
    if dtype == "MX18":
        return _build_mx18_xlsx(doc_row, counterparty_name, user_name, user_role, lines_list), "xlsx", XLSX_MIME
    if dtype == "TORG12":
        return _build_torg12_xlsx(doc_row, counterparty_name, user_name, user_role, lines_list), "xlsx", XLSX_MIME
    if dtype == "INV3":
        return _build_inv3_xlsx(doc_row, counterparty_name, user_name, user_role, lines_list), "xlsx", XLSX_MIME
    # Fallback на М-11
    return _build_m11_docx(doc_row, counterparty_name, user_name, user_role, lines_list), "docx", DOCX_MIME


def generate_m17_card_docx(
    item,
    category_name: str,
    operations_rows: Iterable[dict],
    responsible_name: str = "",
    responsible_role: str = "storekeeper",
) -> bytes:
    """Оригинальный бланк КонсультантПлюс: Карточка учета материалов № М-17 (ОКУД 0315008)."""
    d = docx.Document(str(TEMPLATES_DIR / "M17.docx"))
    now = datetime.now(timezone.utc)
    day_s = f"{now.day:02d}"
    month_num = f"{now.month:02d}"
    month_ru = RU_MONTHS_GEN[now.month]
    year_s = str(now.year)
    role_title = ROLE_LABELS.get(responsible_role, "Кладовщик")
    subdiv = "Склад сырья и материалов" if item.item_type == "raw" else "Склад готовой продукции"

    # Шапка (Table 0)
    _set_cell_text(d.tables[0].rows[0].cells[1], str(item.id), size_pt=9.5, bold=True)
    _set_cell_text(d.tables[0].rows[3].cells[1], ORG_NAME, size_pt=9.0)
    _set_cell_text(d.tables[0].rows[4].cells[6], day_s, size_pt=8.0)
    _set_cell_text(d.tables[0].rows[4].cells[7], month_num, size_pt=8.0)
    _set_cell_text(d.tables[0].rows[4].cells[8], year_s, size_pt=8.0)
    _append_after_tab(d.paragraphs[3], subdiv)

    # Таблица реквизитов материала (Table 1, строка 2)
    r_hdr = d.tables[1].rows[2].cells
    _set_cell_text(r_hdr[0], subdiv, size_pt=7.0)
    _set_cell_text(r_hdr[2], "Склад 1", size_pt=7.0)
    _set_cell_text(r_hdr[5], category_name[:18], size_pt=6.5)
    _set_cell_text(r_hdr[9], item.sku, size_pt=7.5)
    _set_cell_text(r_hdr[10], _okei(item.unit), size_pt=7.5)
    _set_cell_text(r_hdr[11], item.unit, size_pt=7.5)
    _set_cell_text(r_hdr[13], _fmt_qty(item.min_quantity), size_pt=7.5)

    # Наименование материала (Table 2)
    _set_cell_text(d.tables[2].rows[0].cells[1], item.name, size_pt=8.5, bold=True)
    _set_cell_text(d.tables[2].rows[1].cells[0], f"QR-код: {item.qr_code} | Текущий остаток: {_fmt_qty(item.quantity)} {item.unit}", size_pt=7.5)

    # Журнал движения (Table 3: строки 3..8 на 1-й стр., Table 4: строки 3..21 на 2-й стр.)
    for idx, op in enumerate(list(operations_rows)):
        delta = float(op["quantity_delta"])
        inc = _fmt_qty(delta) if delta > 0 else ""
        exp = _fmt_qty(abs(delta)) if delta < 0 else ""
        if idx < 6:
            cells = d.tables[3].rows[3 + idx].cells
        elif idx - 6 < 19:
            cells = d.tables[4].rows[3 + (idx - 6)].cells
        else:
            break
        _set_cell_text(cells[0], str(op["date"])[:10], size_pt=6.5)
        _set_cell_text(cells[1], str(op["doc_number"]), size_pt=7.5)
        _set_cell_text(cells[2], str(idx + 1), size_pt=7.5)
        _set_cell_text(cells[3], str(op["counterparty"]), size_pt=7.5)
        _set_cell_text(cells[4], str(op.get("comment") or ""), size_pt=7.5)
        _set_cell_text(cells[5], inc, size_pt=7.5)
        _set_cell_text(cells[6], exp, size_pt=7.5)
        _set_cell_text(cells[7], _fmt_qty(op["balance_after"]), size_pt=7.5, bold=True)
        _set_cell_text(cells[8], str(op["user_name"]), size_pt=7.5)

    # Подпись на оборотной стороне (Table 5 и Table 6)
    sig = d.tables[5].rows[0].cells
    _set_cell_text(sig[1], role_title, size_pt=8.0)
    _set_cell_text(sig[5], responsible_name or "Ответственный сотрудник", size_pt=8.5, bold=True)
    dt_row = d.tables[6].rows[0].cells
    _set_cell_text(dt_row[1], day_s, size_pt=8.0)
    _set_cell_text(dt_row[3], month_ru, size_pt=8.0)
    _set_cell_text(dt_row[5], year_s[-2:], size_pt=8.0)

    buf = BytesIO()
    d.save(buf)
    return buf.getvalue()


def build_official_document_file(doc_obj) -> Tuple[bytes, str, str]:
    """Высокоуровневая обертка для ORM-модели Document -> (bytes, ext, media_type)."""
    cp_name = doc_obj.counterparty.name if doc_obj.counterparty else "—"
    if doc_obj.user:
        user_name = doc_obj.user.full_name or doc_obj.user.username
        user_role = doc_obj.user.role
    else:
        user_name = "Ответственный сотрудник"
        user_role = "storekeeper"
    lines = [(op, op.item) for op in (doc_obj.operations or []) if op.item is not None]
    return generate_document_file(doc_obj, cp_name, user_name, lines, user_role=user_role)


def build_m17_card_docx(item, ops, responsible_user=None) -> bytes:
    """Высокоуровневая обертка для ORM-моделей Item + StockOperation -> .docx (оригинал М-17)."""
    category_name = item.category.name if item.category else ""
    op_rows = []
    for op in ops:
        doc_num = op.document.doc_number if op.document else f"Оп. #{op.id}"
        if op.document and op.document.counterparty:
            cp = op.document.counterparty.name
        else:
            cp = OP_RU_LABELS.get(op.op_type, op.op_type)
        uname = (op.user.full_name or op.user.username) if op.user else "—"
        op_rows.append({
            "date": op.created_at.strftime("%d.%m.%Y") if op.created_at else "",
            "doc_number": doc_num,
            "counterparty": cp,
            "comment": op.comment or "",
            "quantity_delta": op.quantity_delta,
            "balance_after": op.balance_after,
            "user_name": uname,
        })
    resp_name = (responsible_user.full_name or responsible_user.username) if responsible_user else ""
    resp_role = responsible_user.role if responsible_user else "storekeeper"
    return generate_m17_card_docx(
        item=item,
        category_name=category_name,
        operations_rows=op_rows,
        responsible_name=resp_name,
        responsible_role=resp_role,
    )
