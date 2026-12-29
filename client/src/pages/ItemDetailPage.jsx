import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { QRCodeSVG } from 'qrcode.react';
import { DOC_TYPE_LABELS, OP_DEFAULT_DOC, OP_LABELS, PARTY_TYPE_LABELS, apiRequest } from '../api';

export default function ItemDetailPage({ user }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [item, setItem] = useState(null);
  const [counterparties, setCounterparties] = useState([]);
  const [opType, setOpType] = useState('');
  const [docType, setDocType] = useState('M11');
  const [docNumber, setDocNumber] = useState('');
  const [counterpartyId, setCounterpartyId] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  function getAvailableOps(role, itemType) {
    const opsList = [];
    if (itemType === 'raw') {
      if (role === 'storekeeper' || role === 'admin') {
        opsList.push('income', 'writeoff', 'inventory');
      }
    } else {
      if (role === 'master' || role === 'admin') {
        opsList.push('production');
      }
      if (role === 'admin') {
        opsList.push('shipment', 'inventory');
      }
    }
    return opsList;
  }

  function getAllowedDocTypes(itemType) {
    return itemType === 'raw' ? ['M4', 'M11', 'INV3'] : ['MX18', 'TORG12', 'INV3'];
  }

  async function loadAll() {
    setError('');
    try {
      const [it, cps] = await Promise.all([
        apiRequest(`/items/${id}`),
        apiRequest('/counterparties'),
      ]);
      setItem(it);
      setCounterparties(cps);
      const allowed = getAvailableOps(user.role, it.item_type);
      if (allowed.length > 0 && !allowed.includes(opType)) {
        const initialOp = allowed[0];
        setOpType(initialOp);
        setDocType(OP_DEFAULT_DOC[initialOp] || 'M4');
      }
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, [id]);

  function handleOpTypeChange(newOp) {
    setOpType(newOp);
    setDocType(OP_DEFAULT_DOC[newOp] || 'M4');
  }

  async function handleOperation(e) {
    e.preventDefault();
    setError('');
    setSuccess('');
    const numQty = Number(quantity);
    if (Number.isNaN(numQty) || (opType !== 'inventory' && numQty <= 0) || numQty < 0) {
      setError('Введите корректное количество');
      return;
    }
    try {
      const payload = {
        item_id: Number(id),
        op_type: opType,
        quantity: numQty,
        doc_type: docType,
        comment: comment.trim(),
      };
      if (docNumber.trim()) payload.doc_number = docNumber.trim();
      if (counterpartyId) payload.counterparty_id = Number(counterpartyId);

      const res = await apiRequest('/operations', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setComment('');
      setDocNumber('');
      setSuccess(
        res.is_critical
          ? `Операция проведена (${res.doc_number}). Внимание: остаток (${res.balance_after} ${item.unit}) достиг критического порога!`
          : `Операция проведена (${res.doc_number}). Новый остаток: ${res.balance_after} ${item.unit}`
      );
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Удалить позицию «${item.name}»?`)) return;
    try {
      await apiRequest(`/items/${id}`, { method: 'DELETE' });
      navigate(item.item_type === 'raw' ? '/raw' : '/products');
    } catch (err) {
      setError(err.message);
    }
  }

  if (!item) {
    return error ? <div className="alert-box alert-error">{error}</div> : <div className="card">Загрузка карточки...</div>;
  }

  const availableOps = getAvailableOps(user.role, item.item_type);

  return (
    <div>
      <div className="page-header no-print">
        <h1>{item.name}</h1>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
            Распечатать QR-этикетку
          </button>
          {user.role === 'admin' && (
            <button type="button" className="btn btn-danger" onClick={handleDelete}>
              Удалить
            </button>
          )}
        </div>
      </div>

      {error && <div className="alert-box alert-error no-print">{error}</div>}
      {success && <div className="alert-box alert-success no-print">{success}</div>}

      <div className="detail-grid">
        <div className="card">
          <h2>Сведения о позиции</h2>
          <p><strong>Артикул:</strong> {item.sku}</p>
          <p><strong>Категория:</strong> {item.category_name}</p>
          <p><strong>Тип:</strong> {item.item_type === 'raw' ? 'Сырье и материалы' : 'Готовая продукция'}</p>
          <p>
            <strong>Текущий остаток:</strong>{' '}
            <span className={`badge ${item.is_critical ? 'badge-danger' : 'badge-ok'}`}>
              {item.quantity} {item.unit}
            </span>
          </p>
          <p><strong>Критический порог:</strong> {item.min_quantity} {item.unit}</p>

          {availableOps.length === 0 && (
            <div className="no-print" style={{ marginTop: '16px', padding: '12px', background: '#f4f7fb', borderRadius: '8px', fontSize: '14px', color: '#455568' }}>
              Для роли «Мастер цеха» доступен просмотр остатков сырья. Операции прихода и списания сырья выполняет кладовщик.
            </div>
          )}

          {availableOps.length > 0 && (
            <form onSubmit={handleOperation} className="no-print" style={{ marginTop: '18px', borderTop: '1px solid #d9e0e8', paddingTop: '14px' }}>
              <h2>Провести складскую операцию</h2>
              <div style={{ fontSize: '13px', color: '#455568', marginBottom: '10px', background: '#f4f7fb', padding: '8px 10px', borderRadius: '6px' }}>
                Ответственный (ФИО в документе): <strong>{user.full_name}</strong>
              </div>
              <div className="form-grid-2">
                <div className="field">
                  <label>Тип операции</label>
                  <select value={opType} onChange={(e) => handleOpTypeChange(e.target.value)}>
                    {availableOps.map((code) => (
                      <option key={code} value={code}>{OP_LABELS[code]}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>{opType === 'inventory' ? `Фактический остаток (${item.unit})` : `Количество (${item.unit})`}</label>
                  <input
                    type="number"
                    min={opType === 'inventory' ? '0' : '0.01'}
                    step="0.01"
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label>Первичный документ</label>
                  <select value={docType} onChange={(e) => setDocType(e.target.value)}>
                    {getAllowedDocTypes(item.item_type).map((k) => (
                      <option key={k} value={k}>{DOC_TYPE_LABELS[k]}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Контрагент / цех</label>
                  <select value={counterpartyId} onChange={(e) => setCounterpartyId(e.target.value)}>
                    <option value="">
                      {counterparties.length === 0 ? 'Не указан (справочник заполняет админ)' : 'Не указан'}
                    </option>
                    {counterparties.map((cp) => (
                      <option key={cp.id} value={cp.id}>
                        {cp.name} ({PARTY_TYPE_LABELS[cp.party_type] || cp.party_type})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="form-grid-2">
                <div className="field">
                  <label>Номер документа (необязательно)</label>
                  <input value={docNumber} onChange={(e) => setDocNumber(e.target.value)} placeholder="Автогенерация, например М-11 № 015" />
                </div>
                <div className="field">
                  <label>Комментарий</label>
                  <input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Например, заказ № 15 / партия № 4" />
                </div>
              </div>
              <button type="submit" className="btn">Выполнить операцию</button>
            </form>
          )}
        </div>

        <div className="card">
          <h2>QR-код позиции / партии</h2>
          <div className="qr-panel">
            <QRCodeSVG value={item.qr_code} size={190} />
            <strong>{item.qr_code}</strong>
            <div style={{ fontSize: '13px', color: '#5f6c7b', textAlign: 'center' }}>
              {item.name} ({item.sku})
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
