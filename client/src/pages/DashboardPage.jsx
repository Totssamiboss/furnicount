import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { OP_LABELS, apiRequest } from '../api';

export default function DashboardPage({ user }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    apiRequest('/dashboard')
      .then(setData)
      .catch((err) => setError(err.message));
  }, []);

  if (error) return <div className="alert-box alert-error">{error}</div>;
  if (!data) return <div className="card">Загрузка сводки...</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Главная — Сводка склада</h1>
        <Link to="/scanner" className="btn">Открыть QR-сканер</Link>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-label">Позиции сырья</div>
          <div className="stat-value">{data.raw_count}</div>
        </div>
        {user?.role !== 'storekeeper' && (
          <div className="stat-card">
            <div className="stat-label">Готовая продукция</div>
            <div className="stat-value">{data.product_count}</div>
          </div>
        )}
        <div className={`stat-card ${data.critical_count > 0 ? 'danger' : ''}`}>
          <div className="stat-label">Критический остаток</div>
          <div className="stat-value">{data.critical_count}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Документов / операций</div>
          <div className="stat-value">{data.total_documents} / {data.total_operations}</div>
        </div>
      </div>

      {data.critical_items.length > 0 && (
        <div className="card" style={{ borderColor: '#f1b5b5' }}>
          <h2 style={{ color: '#c62828' }}>Уведомления о критическом остатке</h2>
          <div className="table-wrap">
            <table className="mobile-cards">
              <thead>
                <tr>
                  <th>Артикул</th>
                  <th>Наименование</th>
                  <th>Остаток</th>
                  <th>Мин. порог</th>
                  <th>Действие</th>
                </tr>
              </thead>
              <tbody>
                {data.critical_items.map((it) => (
                  <tr key={it.id}>
                    <td data-label="Артикул"><strong>{it.sku}</strong></td>
                    <td data-label="Наименование">{it.name}</td>
                    <td data-label="Остаток">
                      <span className="badge badge-danger">
                        {it.quantity} {it.unit}
                      </span>
                    </td>
                    <td data-label="Мин. порог">{it.min_quantity} {it.unit}</td>
                    <td data-label="Действие">
                      <Link to={`/items/${it.id}`} className="btn btn-secondary btn-sm">
                        Открыть карточку
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <h2>Последние складские операции</h2>
        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>Дата</th>
                <th>Документ</th>
                <th>Позиция</th>
                <th>Операция</th>
                <th>Контрагент / цех</th>
                <th>Изменение</th>
                <th>Остаток</th>
                <th>Сотрудник</th>
              </tr>
            </thead>
            <tbody>
              {data.recent_operations.map((op) => (
                <tr key={op.id}>
                  <td data-label="Дата">{new Date(op.created_at).toLocaleString('ru-RU')}</td>
                  <td data-label="Документ"><code>{op.doc_number}</code></td>
                  <td data-label="Позиция">
                    <Link to={`/items/${op.item_id}`}>{op.item_name}</Link>
                  </td>
                  <td data-label="Операция">{OP_LABELS[op.op_type] || op.op_type}</td>
                  <td data-label="Контрагент">{op.counterparty_name}</td>
                  <td data-label="Изменение">
                    {op.quantity_delta > 0 ? `+${op.quantity_delta}` : op.quantity_delta} {op.item_unit}
                  </td>
                  <td data-label="Остаток">{op.balance_after} {op.item_unit}</td>
                  <td data-label="Сотрудник">{op.user_full_name || op.username}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
