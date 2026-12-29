import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { DOC_TYPE_LABELS, OP_LABELS, apiRequest, downloadCsvReport, downloadM17Docx } from '../api';
import OfficialDocumentModal from '../components/OfficialDocumentModal';

export default function ReportsPage({ user }) {
  const [ops, setOps] = useState([]);
  const [docs, setDocs] = useState([]);
  const [items, setItems] = useState([]);
  const [m17ItemId, setM17ItemId] = useState('');
  const [audit, setAudit] = useState([]);
  const [opFilter, setOpFilter] = useState('');
  const [docFilter, setDocFilter] = useState('');
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [error, setError] = useState('');

  const canExportCsv = user.role === 'admin' || user.role === 'storekeeper';
  const canExportM17 = user.role === 'admin' || user.role === 'storekeeper';
  const visibleDocTypes = user.role === 'storekeeper' ? ['M4', 'M11', 'INV3'] : Object.keys(DOC_TYPE_LABELS);
  const visibleOpTypes = user.role === 'storekeeper' ? ['income', 'writeoff', 'inventory'] : Object.keys(OP_LABELS);

  useEffect(() => {
    const q = opFilter ? `?op_type=${opFilter}&limit=100` : '?limit=100';
    const dq = docFilter ? `?doc_type=${docFilter}&limit=60` : '?limit=60';
    Promise.all([
      apiRequest(`/operations${q}`),
      apiRequest(`/documents${dq}`),
    ])
      .then(([opsData, docsData]) => {
        setOps(opsData);
        // Мастеру цеха по умолчанию показываем передачу готовой продукции МХ-18, если фильтр не выбран
        setDocs(user.role === 'master' && !docFilter ? docsData.filter((d) => d.doc_type === 'MX18') : docsData);
      })
      .catch((err) => setError(err.message));
  }, [opFilter, docFilter, user.role]);

  useEffect(() => {
    if (canExportM17) {
      apiRequest('/items')
        .then((data) => {
          setItems(data);
          if (data.length > 0) setM17ItemId(String(data[0].id));
        })
        .catch(() => {});
    }
    if (user.role === 'admin') {
      apiRequest('/audit?limit=40')
        .then(setAudit)
        .catch(() => {});
    }
  }, [user.role, canExportM17]);

  async function handleExportCsv() {
    setError('');
    try {
      await downloadCsvReport();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleExportM17() {
    setError('');
    const chosen = items.find((i) => String(i.id) === String(m17ItemId));
    if (!chosen) return;
    try {
      await downloadM17Docx(chosen.id, chosen.sku);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header no-print">
        <h1>Отчеты и первичные документы</h1>
        {canExportCsv && (
          <button type="button" className="btn" onClick={handleExportCsv}>
            {user.role === 'storekeeper' ? 'Скачать отчет по остаткам сырья (CSV)' : 'Скачать отчет по остаткам (CSV)'}
          </button>
        )}
      </div>

      {error && <div className="alert-box alert-error no-print">{error}</div>}

      <div className="card no-print">
        <h2>{user.role === 'master' ? 'Накладные передачи готовой продукции (№ МХ-18)' : 'Реестр первичных складских документов'}</h2>
        {user.role !== 'master' && (
          <div className="toolbar">
            <select value={docFilter} onChange={(e) => setDocFilter(e.target.value)}>
              <option value="">
                {user.role === 'storekeeper'
                  ? 'Все формы склада сырья (М-4, М-11, ИНВ-3)'
                  : 'Все формы (М-4, М-11, МХ-18, ТОРГ-12, ИНВ-3)'}
              </option>
              {visibleDocTypes.map((k) => (
                <option key={k} value={k}>{DOC_TYPE_LABELS[k]}</option>
              ))}
            </select>
          </div>
        )}
        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>Номер</th>
                <th>Официальная форма</th>
                <th>Дата</th>
                <th>Контрагент / цех</th>
                <th>Ответственный</th>
                <th>Официальный бланк</th>
              </tr>
            </thead>
            <tbody>
              {docs.length === 0 ? (
                <tr>
                  <td colSpan="6" className="empty-cell" style={{ textAlign: 'center', color: '#5f6c7b' }}>
                    Документов выбранного типа пока нет
                  </td>
                </tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id}>
                    <td data-label="Номер"><code>{d.doc_number}</code></td>
                    <td data-label="Форма">{DOC_TYPE_LABELS[d.doc_type] || d.doc_type}</td>
                    <td data-label="Дата">{d.doc_date}</td>
                    <td data-label="Контрагент">{d.counterparty_name}</td>
                    <td data-label="Ответственный">{d.user_full_name || d.username}</td>
                    <td data-label="Бланк">
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedDoc(d)}
                      >
                        Открыть / Скачать
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {canExportM17 && items.length > 0 && (
        <div className="card no-print">
          <h2>Карточка учета материалов (Унифицированная форма № М-17, ОКУД 0315008)</h2>
          <p style={{ color: '#5f6c7b', marginTop: 0, fontSize: '14px' }}>
            Сформировать и скачать официальную карточку движения по конкретной позиции номенклатуры в формате Word (.docx):
          </p>
          <div className="toolbar">
            <select value={m17ItemId} onChange={(e) => setM17ItemId(e.target.value)} style={{ flex: '1 1 260px' }}>
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.sku} — {it.name} (остаток: {it.quantity} {it.unit})
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-secondary" onClick={handleExportM17}>
              Скачать карточку № М-17 (.docx)
            </button>
          </div>
        </div>
      )}

      <div className="card no-print">
        <h2>Журнал складских операций</h2>
        <div className="toolbar">
          <select value={opFilter} onChange={(e) => setOpFilter(e.target.value)}>
            <option value="">Все типы операций</option>
            {visibleOpTypes.map((k) => (
              <option key={k} value={k}>{OP_LABELS[k]}</option>
            ))}
          </select>
        </div>

        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>Дата</th>
                <th>Документ</th>
                <th>Позиция</th>
                <th>Тип</th>
                <th>Контрагент / цех</th>
                <th>Изменение</th>
                <th>Остаток</th>
                <th>Сотрудник</th>
              </tr>
            </thead>
            <tbody>
              {ops.map((op) => (
                <tr key={op.id}>
                  <td data-label="Дата">{new Date(op.created_at).toLocaleString('ru-RU')}</td>
                  <td data-label="Документ"><code>{op.doc_number}</code></td>
                  <td data-label="Позиция"><Link to={`/items/${op.item_id}`}>{op.item_name}</Link></td>
                  <td data-label="Тип">{OP_LABELS[op.op_type] || op.op_type}</td>
                  <td data-label="Контрагент">{op.counterparty_name}</td>
                  <td data-label="Изменение">{op.quantity_delta > 0 ? `+${op.quantity_delta}` : op.quantity_delta} {op.item_unit}</td>
                  <td data-label="Остаток">{op.balance_after} {op.item_unit}</td>
                  <td data-label="Ответственный">{op.user_full_name || op.username}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {user.role === 'admin' && (
        <div className="card no-print">
          <h2>Журнал событий безопасности (аудит-лог)</h2>
          <div className="table-wrap">
            <table className="mobile-cards">
              <thead>
                <tr>
                  <th>Дата</th>
                  <th>Событие</th>
                  <th>Пользователь</th>
                  <th>IP</th>
                  <th>Подробности</th>
                </tr>
              </thead>
              <tbody>
                {audit.map((a) => (
                  <tr key={a.id}>
                    <td data-label="Дата">{new Date(a.created_at).toLocaleString('ru-RU')}</td>
                    <td data-label="Событие"><code>{a.action}</code></td>
                    <td data-label="Пользователь">{a.username}</td>
                    <td data-label="IP">{a.ip_address || '—'}</td>
                    <td data-label="Подробности">{a.details}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <OfficialDocumentModal doc={selectedDoc} onClose={() => setSelectedDoc(null)} />
    </div>
  );
}
