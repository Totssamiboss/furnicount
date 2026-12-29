import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiRequest } from '../api';

export default function CatalogPage({ user, itemType }) {
  const isRaw = itemType === 'raw';
  const [items, setItems] = useState([]);
  const [categories, setCategories] = useState([]);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Форма добавления новой позиции
  const [sku, setSku] = useState('');
  const [name, setName] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [unit, setUnit] = useState(isRaw ? 'лист' : 'шт.');
  const [quantity, setQuantity] = useState('0');
  const [minQuantity, setMinQuantity] = useState('5');

  const canCreate = user.role === 'admin' || (!isRaw && user.role === 'master');

  async function loadData() {
    setError('');
    try {
      const params = new URLSearchParams({ item_type: itemType });
      if (categoryFilter) params.set('category_id', categoryFilter);
      if (search.trim()) params.set('search', search.trim());
      const [its, cats] = await Promise.all([
        apiRequest(`/items?${params.toString()}`),
        apiRequest(`/categories?item_type=${itemType}`),
      ]);
      setItems(its);
      setCategories(cats);
      if (cats.length > 0 && !cats.some((c) => String(c.id) === String(categoryId))) {
        setCategoryId(String(cats[0].id));
      }
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    setCategoryFilter('');
    setSearch('');
    setShowForm(false);
    setSuccess('');
    setUnit(itemType === 'raw' ? 'лист' : 'шт.');
    setCategoryId('');
  }, [itemType]);

  useEffect(() => {
    loadData();
  }, [itemType, categoryFilter, search]);

  async function handleCreate(e) {
    e.preventDefault();
    setError('');
    setSuccess('');
    if (!sku.trim() || !name.trim() || !categoryId) {
      setError('Заполните артикул, наименование и категорию');
      return;
    }
    try {
      await apiRequest('/items', {
        method: 'POST',
        body: JSON.stringify({
          category_id: Number(categoryId),
          sku: sku.trim(),
          name: name.trim(),
          item_type: itemType,
          unit: unit.trim(),
          quantity: Number(quantity),
          min_quantity: Number(minQuantity),
        }),
      });
      setSku('');
      setName('');
      setQuantity('0');
      setShowForm(false);
      setSuccess('Позиция добавлена, QR-код сгенерирован автоматически');
      loadData();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <h1>{isRaw ? 'Склад сырья и материалов' : 'Готовая продукция'}</h1>
        {canCreate && (
          <button type="button" className="btn" onClick={() => setShowForm(!showForm)}>
            {showForm ? 'Закрыть форму' : isRaw ? '+ Добавить сырье' : '+ Добавить изделие'}
          </button>
        )}
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {success && <div className="alert-box alert-success">{success}</div>}

      {showForm && (
        <div className="card">
          <h2>Новая позиция ({isRaw ? 'сырье' : 'готовая продукция'})</h2>
          <form onSubmit={handleCreate}>
            <div className="form-grid">
              <div className="field">
                <label>Артикул (SKU)</label>
                <input value={sku} onChange={(e) => setSku(e.target.value)} placeholder="Например, LDSP-G16" required />
              </div>
              <div className="field">
                <label>Наименование</label>
                <input value={name} onChange={(e) => setName(e.target.value)} placeholder="ЛДСП Серый 16 мм" required />
              </div>
              <div className="field">
                <label>Категория</label>
                <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Единица измерения</label>
                <input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="лист / шт. / м²" required />
              </div>
              <div className="field">
                <label>Начальный остаток</label>
                <input type="number" min="0" step="0.01" value={quantity} onChange={(e) => setQuantity(e.target.value)} required />
              </div>
              <div className="field">
                <label>Минимальный порог</label>
                <input type="number" min="0" step="0.01" value={minQuantity} onChange={(e) => setMinQuantity(e.target.value)} required />
              </div>
            </div>
            <button type="submit" className="btn">Сохранить позицию</button>
          </form>
        </div>
      )}

      <div className="card">
        <div className="toolbar">
          <input
            style={{ flex: '1 1 240px' }}
            placeholder="Поиск по названию, артикулу или QR-коду..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
            <option value="">Все категории</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>

        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>Артикул</th>
                <th>Наименование</th>
                <th>Категория</th>
                <th>Остаток</th>
                <th>Мин. порог</th>
                <th>QR-код</th>
                <th>Статус</th>
                <th>Карточка</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan="8" className="empty-cell" style={{ textAlign: 'center', color: '#5f6c7b' }}>Позиции не найдены</td>
                </tr>
              ) : (
                items.map((it) => (
                  <tr key={it.id}>
                    <td data-label="Артикул"><strong>{it.sku}</strong></td>
                    <td data-label="Наименование">{it.name}</td>
                    <td data-label="Категория">{it.category_name}</td>
                    <td data-label="Остаток"><span><strong>{it.quantity}</strong> {it.unit}</span></td>
                    <td data-label="Мин. порог">{it.min_quantity} {it.unit}</td>
                    <td data-label="QR-код"><code>{it.qr_code}</code></td>
                    <td data-label="Статус">
                      {it.is_critical ? (
                        <span className="badge badge-danger">Критический</span>
                      ) : (
                        <span className="badge badge-ok">Норма</span>
                      )}
                    </td>
                    <td data-label="Действие">
                      <Link to={`/items/${it.id}`} className="btn btn-secondary btn-sm">
                        Операции / QR
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
