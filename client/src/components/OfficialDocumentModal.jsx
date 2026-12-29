import React, { useState } from 'react';
import { downloadDocumentDocx, shareOrDownloadDocumentDocx } from '../api';

const OKEI_MAP = {
  'шт.': '796',
  шт: '796',
  лист: '796',
  'компл.': '839',
  компл: '839',
  'м²': '055',
  м2: '055',
  'м³': '113',
  м3: '113',
  'пог. м': '018',
  м: '006',
  л: '112',
  кг: '166',
};

const OFFICIAL_META = {
  M4: {
    formCode: 'Типовая межотраслевая форма № М-4',
    decree: 'Утверждена постановлением Госкомстата России от 30.10.97 № 71а',
    okud: '0315003',
    title: 'ПРИХОДНЫЙ ОРДЕР',
    ext: 'docx',
    extLabel: 'Word (.docx)',
  },
  M11: {
    formCode: 'Типовая межотраслевая форма № М-11',
    decree: 'Утверждена постановлением Госкомстата России от 30.10.97 № 71а',
    okud: '0315006',
    title: 'ТРЕБОВАНИЕ-НАКЛАДНАЯ',
    ext: 'docx',
    extLabel: 'Word (.docx)',
  },
  MX18: {
    formCode: 'Унифицированная форма № МХ-18',
    decree: 'Утверждена постановлением Госкомстата России от 09.08.99 № 66',
    okud: '0335018',
    title: 'НАКЛАДНАЯ НА ПЕРЕДАЧУ ГОТОВОЙ ПРОДУКЦИИ В МЕСТА ХРАНЕНИЯ',
    ext: 'xlsx',
    extLabel: 'Excel (.xlsx)',
  },
  TORG12: {
    formCode: 'Унифицированная форма № ТОРГ-12',
    decree: 'Утверждена постановлением Госкомстата России от 25.12.98 № 132',
    okud: '0330212',
    title: 'ТОВАРНАЯ НАКЛАДНАЯ',
    ext: 'xlsx',
    extLabel: 'Excel (.xlsx)',
  },
  INV3: {
    formCode: 'Унифицированная форма № ИНВ-3',
    decree: 'Утверждена постановлением Госкомстата России от 18.08.98 № 88',
    okud: '0317004',
    title: 'ИНВЕНТАРИЗАЦИОННАЯ ОПИСЬ ТОВАРНО-МАТЕРИАЛЬНЫХ ЦЕННОСТЕЙ',
    ext: 'xlsx',
    extLabel: 'Excel (.xlsx)',
  },
};

function fmtDateRu(iso) {
  if (!iso || iso.length < 10) return iso || '';
  const [y, m, d] = iso.slice(0, 10).split('-');
  return `${d}.${m}.${y}`;
}

function getOkei(unit) {
  return OKEI_MAP[(unit || '').trim().toLowerCase()] || '796';
}

export default function OfficialDocumentModal({ doc, onClose }) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  if (!doc) return null;
  const meta = OFFICIAL_META[doc.doc_type] || OFFICIAL_META.M4;
  const author = doc.user_full_name || doc.username;
  const cpRaw = doc.counterparty_name && doc.counterparty_name !== '—' ? doc.counterparty_name : '';
  const dmy = fmtDateRu(doc.doc_date);
  const lines = doc.lines || [];
  const totalQty = lines.reduce((acc, ln) => acc + Math.abs(ln.quantity_delta), 0);
  const fileName = `${doc.doc_number.replace(/[\\/:*?"<>|]/g, '_')}.${meta.ext}`;

  async function handleDownload() {
    setBusy(true);
    setNotice('');
    try {
      await downloadDocumentDocx(doc.id, fileName);
      setNotice(`Оригинальный бланк «${fileName}» скачан`);
    } catch (err) {
      setNotice(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleShare() {
    setBusy(true);
    setNotice('');
    try {
      const mode = await shareOrDownloadDocumentDocx(doc.id, fileName, `${meta.title} ${doc.doc_number}`);
      setNotice(mode === 'shared' ? 'Документ отправлен' : `Оригинал «${fileName}» сохранен — можно отправить по почте или в мессенджер`);
    } catch (err) {
      if (err?.name !== 'AbortError') setNotice(err.message);
    } finally {
      setBusy(false);
    }
  }

  function renderTopStamp(extraCodeRows = []) {
    return (
      <div className="gost-top">
        <div className="gost-stamp">
          <div className="gost-cons">Оригинальная форма Госкомстата РФ (КонсультантПлюс)</div>
          <div>{meta.formCode}</div>
          <div>{meta.decree}</div>
        </div>
        <div className="gost-okud-row">
          <div className="gost-org-block">
            <div className="gost-line-field">
              <span>Организация</span>
              <span className="gost-underline">Мебельное производство «FurniCount»</span>
            </div>
            <div className="gost-line-field">
              <span>Структурное подразделение</span>
              <span className="gost-underline">
                {doc.doc_type === 'TORG12' || doc.doc_type === 'MX18'
                  ? 'Склад готовой продукции'
                  : 'Склад сырья и материалов'}
              </span>
            </div>
          </div>
          <table className="gost-code-box">
            <tbody>
              <tr>
                <td className="gost-code-label" />
                <td className="gost-code-val gost-code-head">Коды</td>
              </tr>
              <tr>
                <td className="gost-code-label">Форма по ОКУД</td>
                <td className="gost-code-val"><strong>{meta.okud}</strong></td>
              </tr>
              <tr>
                <td className="gost-code-label">по ОКПО</td>
                <td className="gost-code-val">&nbsp;</td>
              </tr>
              {extraCodeRows.map(([lbl, val], idx) => (
                <tr key={idx}>
                  <td className="gost-code-label">{lbl}</td>
                  <td className="gost-code-val">{val || '\u00a0'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  function renderOriginalForm() {
    // 1. ПРИХОДНЫЙ ОРДЕР № М-4 (12 официальных граф)
    if (doc.doc_type === 'M4') {
      return (
        <div className="gost-form">
          {renderTopStamp()}
          <div className="gost-doc-title">
            ПРИХОДНЫЙ ОРДЕР № <span className="gost-num-box">{doc.doc_number}</span>
          </div>
          <div className="table-wrap">
            <table className="gost-table">
              <thead>
                <tr>
                  <th rowSpan="2">Дата составления</th>
                  <th rowSpan="2">Код вида операции</th>
                  <th rowSpan="2">Склад</th>
                  <th colSpan="2">Поставщик</th>
                  <th rowSpan="2">Страховая компания</th>
                  <th colSpan="2">Корреспондирующий счет</th>
                  <th colSpan="2">Номер документа</th>
                </tr>
                <tr>
                  <th>наименование</th>
                  <th>код</th>
                  <th>счет, субсчет</th>
                  <th>код аналит. учета</th>
                  <th>сопроводительного</th>
                  <th>платежного</th>
                </tr>
              </thead>
              <tbody>
                <tr className="gost-thick-row">
                  <td>{dmy}</td>
                  <td>&nbsp;</td>
                  <td>Склад сырья</td>
                  <td>{cpRaw || '—'}</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>{doc.doc_number}</td>
                  <td>&nbsp;</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="table-wrap" style={{ marginTop: '10px' }}>
            <table className="gost-table">
              <thead>
                <tr>
                  <th colSpan="2">Материальные ценности</th>
                  <th colSpan="2">Единица измерения</th>
                  <th colSpan="2">Количество</th>
                  <th rowSpan="2">Цена, руб. коп.</th>
                  <th rowSpan="2">Сумма без учета НДС, руб. коп.</th>
                  <th rowSpan="2">Сумма НДС, руб. коп.</th>
                  <th rowSpan="2">Всего с учетом НДС, руб. коп.</th>
                  <th rowSpan="2">Номер паспорта</th>
                  <th rowSpan="2">Порядковый номер по картотеке</th>
                </tr>
                <tr>
                  <th>наименование, сорт, размер, марка</th>
                  <th>номенклатурный номер</th>
                  <th>код</th>
                  <th>наименование</th>
                  <th>по документу</th>
                  <th>принято</th>
                </tr>
                <tr className="gost-col-nums">
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((n) => <th key={n}>{n}</th>)}
                </tr>
              </thead>
              <tbody>
                {lines.map((ln, i) => (
                  <tr key={i}>
                    <td style={{ textAlign: 'left' }}>{ln.item_name}</td>
                    <td>{ln.item_sku}</td>
                    <td>{getOkei(ln.item_unit)}</td>
                    <td>{ln.item_unit}</td>
                    <td>{Math.abs(ln.quantity_delta)}</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>{ln.item_id}</td>
                  </tr>
                ))}
                <tr>
                  <td colSpan="5" style={{ textAlign: 'right', fontWeight: 700, border: 'none' }}>Итого</td>
                  <td><strong>{totalQty}</strong></td>
                  <td>Х</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td colSpan="2" style={{ border: 'none' }} />
                </tr>
              </tbody>
            </table>
          </div>

          <div className="gost-sigs">
            <div className="gost-sig-row">
              <strong>Принял</strong>
              <span className="gost-sig-part"><span>Кладовщик</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
            </div>
            <div className="gost-sig-row">
              <strong>Сдал</strong>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span>{cpRaw || '\u00a0'}</span><small>(расшифровка подписи)</small></span>
            </div>
          </div>
        </div>
      );
    }

    // 2. ТРЕБОВАНИЕ-НАКЛАДНАЯ № М-11 (11 официальных граф — 1:1 как на КонсультантПлюс!)
    if (doc.doc_type === 'M11') {
      return (
        <div className="gost-form">
          {renderTopStamp()}
          <div className="gost-doc-title">
            ТРЕБОВАНИЕ-НАКЛАДНАЯ № <span className="gost-num-box">{doc.doc_number}</span>
          </div>
          <div className="table-wrap">
            <table className="gost-table">
              <thead>
                <tr>
                  <th rowSpan="2">Дата составления</th>
                  <th rowSpan="2">Код вида операции</th>
                  <th colSpan="2">Отправитель</th>
                  <th colSpan="2">Получатель</th>
                  <th colSpan="2">Корреспондирующий счет</th>
                  <th rowSpan="2">Учетная единица выпуска продукции (работ, услуг)</th>
                </tr>
                <tr>
                  <th>структурное подразделение</th>
                  <th>вид деятельности</th>
                  <th>структурное подразделение</th>
                  <th>вид деятельности</th>
                  <th>счет, субсчет</th>
                  <th>код аналит. учета</th>
                </tr>
              </thead>
              <tbody>
                <tr className="gost-thick-row">
                  <td>{dmy}</td>
                  <td>&nbsp;</td>
                  <td>Склад сырья и материалов</td>
                  <td>&nbsp;</td>
                  <td>{cpRaw || 'Сборочный цех'}</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>{doc.comment || '—'}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="gost-line-field" style={{ marginTop: '8px' }}>
            <span>Через кого</span>
            <span className="gost-underline">{author}</span>
          </div>
          <div className="gost-two-lines">
            <div className="gost-line-field">
              <span>Затребовал</span>
              <span className="gost-underline">{cpRaw || 'Сборочный цех'}</span>
            </div>
            <div className="gost-line-field">
              <span>Разрешил</span>
              <span className="gost-underline">Администратор</span>
            </div>
          </div>

          <div className="table-wrap" style={{ marginTop: '8px' }}>
            <table className="gost-table">
              <thead>
                <tr>
                  <th colSpan="2">Корреспондирующий счет</th>
                  <th colSpan="2">Материальные ценности</th>
                  <th colSpan="2">Единица измерения</th>
                  <th colSpan="2">Количество</th>
                  <th rowSpan="2">Цена, руб. коп.</th>
                  <th rowSpan="2">Сумма без учета НДС, руб. коп.</th>
                  <th rowSpan="2">Порядковый номер по складской картотеке</th>
                </tr>
                <tr>
                  <th>счет, субсчет</th>
                  <th>код аналит. учета</th>
                  <th>наименование</th>
                  <th>номенклатурный номер</th>
                  <th>код</th>
                  <th>наименование</th>
                  <th>затребовано</th>
                  <th>отпущено</th>
                </tr>
                <tr className="gost-col-nums">
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((n) => <th key={n}>{n}</th>)}
                </tr>
              </thead>
              <tbody>
                {lines.map((ln, i) => (
                  <tr key={i}>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td style={{ textAlign: 'left' }}>{ln.item_name}</td>
                    <td>{ln.item_sku}</td>
                    <td>{getOkei(ln.item_unit)}</td>
                    <td>{ln.item_unit}</td>
                    <td>{Math.abs(ln.quantity_delta)}</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>{ln.item_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="gost-sigs">
            <div className="gost-sig-row">
              <strong>Отпустил</strong>
              <span className="gost-sig-part"><span>Кладовщик</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
            </div>
            <div className="gost-sig-row">
              <strong>Получил</strong>
              <span className="gost-sig-part"><span>{cpRaw || 'Сборочный цех'}</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(расшифровка подписи)</small></span>
            </div>
          </div>
        </div>
      );
    }

    // 3. НАКЛАДНАЯ № МХ-18 (16 официальных граф)
    if (doc.doc_type === 'MX18') {
      return (
        <div className="gost-form">
          {renderTopStamp([['Вид деятельности по ОКДП', ''], ['Вид операции', '']])}
          <div className="gost-doc-title-box">
            <strong>НАКЛАДНАЯ НА ПЕРЕДАЧУ ГОТОВОЙ ПРОДУКЦИИ В МЕСТА ХРАНЕНИЯ</strong>
            <table className="gost-num-date">
              <thead>
                <tr><th>Номер документа</th><th>Дата составления</th></tr>
              </thead>
              <tbody>
                <tr><td><strong>{doc.doc_number}</strong></td><td><strong>{dmy}</strong></td></tr>
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="gost-table">
              <thead>
                <tr>
                  <th colSpan="2">Отправитель</th>
                  <th colSpan="2">Получатель</th>
                  <th colSpan="2">Корреспондирующий счет</th>
                </tr>
                <tr>
                  <th>структурное подразделение</th>
                  <th>вид деятельности по ОКДП</th>
                  <th>структурное подразделение</th>
                  <th>вид деятельности по ОКДП</th>
                  <th>счет, субсчет</th>
                  <th>код аналит. учета</th>
                </tr>
              </thead>
              <tbody>
                <tr className="gost-thick-row">
                  <td>{cpRaw || 'Сборочный цех'}</td>
                  <td>&nbsp;</td>
                  <td>Склад готовой продукции</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="table-wrap" style={{ marginTop: '10px' }}>
            <table className="gost-table">
              <thead>
                <tr>
                  <th colSpan="2">Продукция, ТМЦ</th>
                  <th colSpan="4">Характеристика (QR-код партии)</th>
                  <th colSpan="2">Ед. измерения</th>
                  <th rowSpan="2">Вид упаковки</th>
                  <th colSpan="2">Количество</th>
                  <th rowSpan="2">Масса брутто</th>
                  <th rowSpan="2">Количество (масса нетто)</th>
                  <th colSpan="2">По учетным ценам</th>
                </tr>
                <tr>
                  <th>наименование</th>
                  <th>код</th>
                  <th>QR-код</th>
                  <th>4</th>
                  <th>5</th>
                  <th>6</th>
                  <th>наименов.</th>
                  <th>ОКЕИ</th>
                  <th>в 1 месте</th>
                  <th>мест, штук</th>
                  <th>цена</th>
                  <th>сумма</th>
                </tr>
                <tr className="gost-col-nums">
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16].map((n) => <th key={n}>{n}</th>)}
                </tr>
              </thead>
              <tbody>
                {lines.map((ln, i) => (
                  <tr key={i}>
                    <td style={{ textAlign: 'left' }}>{ln.item_name}</td>
                    <td>{ln.item_sku}</td>
                    <td><code>{ln.item_qr || '—'}</code></td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>{ln.item_unit}</td>
                    <td>{getOkei(ln.item_unit)}</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                  </tr>
                ))}
                <tr>
                  <td colSpan="10" style={{ textAlign: 'right', fontWeight: 700, border: 'none' }}>Итого по накладной</td>
                  <td><strong>{totalQty}</strong></td>
                  <td>&nbsp;</td>
                  <td><strong>{totalQty}</strong></td>
                  <td>Х</td>
                  <td>&nbsp;</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="gost-sigs">
            <div className="gost-sig-row">
              <strong>Отпустил (МОЛ)</strong>
              <span className="gost-sig-part"><span>Мастер цеха</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
            </div>
            <div className="gost-sig-row">
              <strong>Получил</strong>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(расшифровка подписи)</small></span>
            </div>
          </div>
        </div>
      );
    }

    // 4. ТОВАРНАЯ НАКЛАДНАЯ № ТОРГ-12 (15 официальных граф)
    if (doc.doc_type === 'TORG12') {
      return (
        <div className="gost-form">
          {renderTopStamp([['Вид деятельности по ОКДП', ''], ['Вид операции', '']])}
          <div className="gost-torg-parties">
            <div className="gost-line-field"><span>Грузополучатель</span><span className="gost-underline">{cpRaw || '___________________________'}</span></div>
            <div className="gost-line-field"><span>Поставщик</span><span className="gost-underline">Мебельное производство «FurniCount»</span></div>
            <div className="gost-line-field"><span>Плательщик</span><span className="gost-underline">{cpRaw || '___________________________'}</span></div>
            <div className="gost-line-field"><span>Основание</span><span className="gost-underline">{doc.comment || 'Отгрузка готовой продукции по заказу'}</span></div>
          </div>
          <div className="gost-doc-title-box">
            <strong>ТОВАРНАЯ НАКЛАДНАЯ</strong>
            <table className="gost-num-date">
              <thead>
                <tr><th>Номер документа</th><th>Дата составления</th></tr>
              </thead>
              <tbody>
                <tr><td><strong>{doc.doc_number}</strong></td><td><strong>{dmy}</strong></td></tr>
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="gost-table">
              <thead>
                <tr>
                  <th rowSpan="2">№ п/п</th>
                  <th colSpan="2">Товар</th>
                  <th colSpan="2">Ед. измерения</th>
                  <th rowSpan="2">Вид упаковки</th>
                  <th colSpan="2">Количество</th>
                  <th rowSpan="2">Масса брутто</th>
                  <th rowSpan="2">Количество (масса нетто)</th>
                  <th rowSpan="2">Цена, руб. коп.</th>
                  <th rowSpan="2">Сумма без НДС</th>
                  <th colSpan="2">НДС</th>
                  <th rowSpan="2">Сумма с НДС</th>
                </tr>
                <tr>
                  <th>наименование, характеристика, артикул</th>
                  <th>код</th>
                  <th>наим.</th>
                  <th>ОКЕИ</th>
                  <th>в 1 месте</th>
                  <th>мест, штук</th>
                  <th>ставка, %</th>
                  <th>сумма</th>
                </tr>
                <tr className="gost-col-nums">
                  {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15].map((n) => <th key={n}>{n}</th>)}
                </tr>
              </thead>
              <tbody>
                {lines.map((ln, i) => (
                  <tr key={i}>
                    <td>{i + 1}</td>
                    <td style={{ textAlign: 'left' }}>{ln.item_name} (арт. {ln.item_sku})</td>
                    <td>{ln.item_sku}</td>
                    <td>{ln.item_unit}</td>
                    <td>{getOkei(ln.item_unit)}</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td><strong>{Math.abs(ln.quantity_delta)}</strong></td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                  </tr>
                ))}
                <tr>
                  <td colSpan="7" style={{ textAlign: 'right', fontWeight: 700, border: 'none' }}>Всего по накладной</td>
                  <td><strong>{totalQty}</strong></td>
                  <td>&nbsp;</td>
                  <td><strong>{totalQty}</strong></td>
                  <td>Х</td>
                  <td>&nbsp;</td>
                  <td>Х</td>
                  <td>&nbsp;</td>
                  <td>&nbsp;</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div className="gost-sigs">
            <div className="gost-sig-row">
              <strong>Отпуск груза разрешил</strong>
              <span className="gost-sig-part"><span>Администратор</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
            </div>
            <div className="gost-sig-row">
              <strong>Отпуск груза произвел</strong>
              <span className="gost-sig-part"><span>Администратор</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
            </div>
            <div className="gost-sig-row">
              <strong>Груз получил грузополучатель</strong>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(должность)</small></span>
              <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
              <span className="gost-sig-part"><span>{cpRaw || '\u00a0'}</span><small>(расшифровка подписи)</small></span>
            </div>
          </div>
        </div>
      );
    }

    // 5. ИНВЕНТАРИЗАЦИОННАЯ ОПИСЬ № ИНВ-3 (РАСПИСКА + 13 официальных граф)
    const totalFact = lines.reduce((acc, ln) => acc + Number(ln.balance_after || 0), 0);
    const totalBook = lines.reduce((acc, ln) => acc + (Number(ln.balance_after || 0) - Number(ln.quantity_delta || 0)), 0);
    return (
      <div className="gost-form">
        {renderTopStamp([['Дата начала инвентаризации', dmy], ['Дата окончания', dmy]])}
        <div className="gost-doc-title-box">
          <strong>ИНВЕНТАРИЗАЦИОННАЯ ОПИСЬ товарно-материальных ценностей</strong>
          <table className="gost-num-date">
            <thead>
              <tr><th>Номер документа</th><th>Дата составления</th></tr>
            </thead>
            <tbody>
              <tr><td><strong>{doc.doc_number}</strong></td><td><strong>{dmy}</strong></td></tr>
            </tbody>
          </table>
        </div>
        <div className="gost-raspis">
          <div style={{ textAlign: 'center', fontWeight: 700, marginBottom: '4px' }}>РАСПИСКА</div>
          К началу проведения инвентаризации все расходные и приходные документы на товарно-материальные ценности сданы в бухгалтерию
          и все товарно-материальные ценности, поступившие на мою (нашу) ответственность, оприходованы, а выбывшие списаны в расход.
          <div className="gost-sig-row" style={{ marginTop: '6px' }}>
            <strong>МОЛ:</strong>
            <span className="gost-sig-part"><span>Кладовщик</span><small>(должность)</small></span>
            <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
            <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
          </div>
        </div>

        <div className="table-wrap" style={{ marginTop: '10px' }}>
          <table className="gost-table">
            <thead>
              <tr>
                <th rowSpan="2">№ п/п</th>
                <th rowSpan="2">Счет, субсчет</th>
                <th colSpan="2">Товарно-материальные ценности</th>
                <th colSpan="2">Ед. измерения</th>
                <th rowSpan="2">Цена, руб. коп.</th>
                <th colSpan="2">Номер</th>
                <th colSpan="2">Фактическое наличие</th>
                <th colSpan="2">По данным бух. учета</th>
              </tr>
              <tr>
                <th>наименование, характеристика</th>
                <th>номенкл. номер</th>
                <th>ОКЕИ</th>
                <th>наим.</th>
                <th>инвент.</th>
                <th>паспорта</th>
                <th>кол-во</th>
                <th>сумма</th>
                <th>кол-во</th>
                <th>сумма</th>
              </tr>
              <tr className="gost-col-nums">
                {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13].map((n) => <th key={n}>{n}</th>)}
              </tr>
            </thead>
            <tbody>
              {lines.map((ln, i) => {
                const book = +(ln.balance_after - ln.quantity_delta).toFixed(2);
                return (
                  <tr key={i}>
                    <td>{i + 1}</td>
                    <td>&nbsp;</td>
                    <td style={{ textAlign: 'left' }}>{ln.item_name}</td>
                    <td>{ln.item_sku}</td>
                    <td>{getOkei(ln.item_unit)}</td>
                    <td>{ln.item_unit}</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td>&nbsp;</td>
                    <td><strong>{ln.balance_after}</strong></td>
                    <td>&nbsp;</td>
                    <td>{book}</td>
                    <td>&nbsp;</td>
                  </tr>
                );
              })}
              <tr>
                <td colSpan="9" style={{ textAlign: 'right', fontWeight: 700, border: 'none' }}>Итого</td>
                <td><strong>{+totalFact.toFixed(2)}</strong></td>
                <td>&nbsp;</td>
                <td>{+totalBook.toFixed(2)}</td>
                <td>&nbsp;</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="gost-sigs">
          <div className="gost-sig-row">
            <strong>Председатель комиссии</strong>
            <span className="gost-sig-part"><span>&nbsp;</span><small>(должность)</small></span>
            <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
            <span className="gost-sig-part"><span>&nbsp;</span><small>(расшифровка подписи)</small></span>
          </div>
          <div className="gost-sig-row">
            <strong>Лицо, ответственное за сохранность ТМЦ</strong>
            <span className="gost-sig-part"><span>Кладовщик</span><small>(должность)</small></span>
            <span className="gost-sig-part"><span>&nbsp;</span><small>(подпись)</small></span>
            <span className="gost-sig-part"><span><strong>{author}</strong></span><small>(расшифровка подписи)</small></span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="doc-sheet doc-sheet-wide" onClick={(e) => e.stopPropagation()}>
        {renderOriginalForm()}

        {notice && <div className="alert-box alert-success no-print" style={{ marginTop: '14px', marginBottom: 0 }}>{notice}</div>}

        <div className="no-print" style={{ display: 'flex', gap: '8px', marginTop: '18px', flexWrap: 'wrap' }}>
          <button type="button" className="btn" disabled={busy} onClick={handleDownload}>
            Скачать оригинал {meta.extLabel}
          </button>
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={handleShare}>
            Отправить документ
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
            Печать / PDF
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Закрыть
          </button>
        </div>
      </div>
    </div>
  );
}
