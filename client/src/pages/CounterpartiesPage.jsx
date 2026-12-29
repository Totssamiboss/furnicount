import React, { useEffect, useState } from 'react';
import { PARTY_TYPE_LABELS, apiRequest } from '../api';

export default function CounterpartiesPage() {
  const [list, setList] = useState([]);
  const [name, setName] = useState('');
  const [partyType, setPartyType] = useState('supplier');
  const [contacts, setContacts] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function loadAll() {
    setError('');
    try {
      setList(await apiRequest('/counterparties'));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    setError('');
    setSuccess('');
    if (!name.trim()) {
      setError('Введите наименование контрагента или цеха');
      return;
    }
    try {
      await apiRequest('/counterparties', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          party_type: partyType,
          contacts: contacts.trim(),
        }),
      });
      setName('');
      setContacts('');
      setSuccess('Запись добавлена в справочник контрагентов');
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(cp) {
    if (!window.confirm(`Удалить «${cp.name}» из справочника?`)) return;
    setError('');
    setSuccess('');
    try {
      await apiRequest(`/counterparties/${cp.id}`, { method: 'DELETE' });
      setSuccess(`Запись «${cp.name}» удалена`);
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <h1>Справочник контрагентов и цехов</h1>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {success && <div className="alert-box alert-success">{success}</div>}

      <div className="card">
        <h2>Добавить поставщика, цех или покупателя</h2>
        <form onSubmit={handleCreate}>
          <div className="form-grid">
            <div className="field">
              <label>Наименование</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Например, ООО «ЛесПлит» или Сборочный цех № 1"
                required
              />
            </div>
            <div className="field">
              <label>Тип</label>
              <select value={partyType} onChange={(e) => setPartyType(e.target.value)}>
                <option value="supplier">Поставщик сырья</option>
                <option value="workshop">Производственный цех</option>
                <option value="buyer">Покупатель мебели</option>
              </select>
            </div>
            <div className="field">
              <label>Контакты / адрес (необязательно)</label>
              <input
                value={contacts}
                onChange={(e) => setContacts(e.target.value)}
                placeholder="Телефон, адрес или участок"
              />
            </div>
          </div>
          <button type="submit" className="btn">Добавить запись</button>
        </form>
      </div>

      <div className="card">
        <h2>Текущий справочник</h2>
        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>ID</th>
                <th>Наименование</th>
                <th>Тип</th>
                <th>Контакты</th>
                <th>Действие</th>
              </tr>
            </thead>
            <tbody>
              {list.length === 0 ? (
                <tr>
                  <td colSpan="5" className="empty-cell" style={{ textAlign: 'center', color: '#5f6c7b' }}>
                    Справочник контрагентов пуст. Добавьте поставщиков, цеха и покупателей выше — после этого их можно будет выбирать при оформлении документов.
                  </td>
                </tr>
              ) : (
                list.map((cp) => (
                  <tr key={cp.id}>
                    <td data-label="ID">{cp.id}</td>
                    <td data-label="Наименование"><strong>{cp.name}</strong></td>
                    <td data-label="Тип">{PARTY_TYPE_LABELS[cp.party_type] || cp.party_type}</td>
                    <td data-label="Контакты">{cp.contacts || '—'}</td>
                    <td data-label="Действие">
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDelete(cp)}>
                        Удалить
                      </button>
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
