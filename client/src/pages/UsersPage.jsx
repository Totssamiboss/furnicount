import React, { useEffect, useState } from 'react';
import { ROLE_LABELS, apiRequest } from '../api';

export default function UsersPage({ currentUser, onSelfDelete }) {
  const [users, setUsers] = useState([]);
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('storekeeper');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function loadUsers() {
    try {
      setUsers(await apiRequest('/users'));
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await apiRequest('/users', {
        method: 'POST',
        body: JSON.stringify({ username: username.trim(), full_name: fullName.trim(), password, role }),
      });
      setUsername('');
      setFullName('');
      setPassword('');
      setSuccess('Сотрудник добавлен');
      loadUsers();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(u) {
    if (!window.confirm(`Удалить пользователя «${u.username}»?`)) return;
    setError('');
    try {
      await apiRequest(`/users/${u.id}`, { method: 'DELETE' });
      setSuccess(`Пользователь «${u.username}» удален`);
      loadUsers();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSelfDeleteAccount() {
    if (!window.confirm('Удалить собственную учетную запись и персональные данные?')) return;
    try {
      await apiRequest('/auth/me', { method: 'DELETE' });
      onSelfDelete();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <h1>Управление пользователями</h1>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {success && <div className="alert-box alert-success">{success}</div>}

      <div className="card">
        <h2>Добавить сотрудника</h2>
        <form onSubmit={handleCreate}>
          <div className="form-grid">
            <div className="field">
              <label>Логин</label>
              <input value={username} onChange={(e) => setUsername(e.target.value)} required />
            </div>
            <div className="field">
              <label>ФИО</label>
              <input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            </div>
            <div className="field">
              <label>Пароль (от 8 символов, стойкий)</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required />
            </div>
            <div className="field">
              <label>Роль</label>
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="storekeeper">Кладовщик</option>
                <option value="master">Мастер цеха</option>
                <option value="admin">Администратор</option>
              </select>
            </div>
          </div>
          <button type="submit" className="btn">Создать пользователя</button>
        </form>
      </div>

      <div className="card">
        <h2>Список учетных записей</h2>
        <div className="table-wrap">
          <table className="mobile-cards">
            <thead>
              <tr>
                <th>ID</th>
                <th>Логин</th>
                <th>ФИО</th>
                <th>Роль</th>
                <th>Создан</th>
                <th>Действие</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td data-label="ID">{u.id}</td>
                  <td data-label="Логин"><strong>{u.username}</strong></td>
                  <td data-label="ФИО">{u.full_name}</td>
                  <td data-label="Роль">{ROLE_LABELS[u.role] || u.role}</td>
                  <td data-label="Создан">{new Date(u.created_at).toLocaleDateString('ru-RU')}</td>
                  <td data-label="Действие">
                    {u.id !== currentUser.id ? (
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDelete(u)}>
                        Удалить
                      </button>
                    ) : (
                      <button type="button" className="btn btn-secondary btn-sm" onClick={handleSelfDeleteAccount}>
                        Удалить свой аккаунт
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
