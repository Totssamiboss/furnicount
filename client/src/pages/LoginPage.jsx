import React, { useState } from 'react';
import { apiRequest, setAuth } from '../api';

export default function LoginPage({ onLogin }) {
  const [mode, setMode] = useState('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('storekeeper');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    if (username.trim().length < 2) {
      setError('Введите логин (минимум 2 символа)');
      return;
    }
    if (password.length < 4) {
      setError('Пароль должен содержать минимум 4 символа');
      return;
    }
    if (mode === 'register' && fullName.trim().length < 2) {
      setError('Введите ФИО сотрудника');
      return;
    }

    setLoading(true);
    try {
      const endpoint = mode === 'login' ? '/auth/login' : '/auth/register';
      const body =
        mode === 'login'
          ? { username: username.trim(), password }
          : { username: username.trim(), full_name: fullName.trim(), password, role };
      const data = await apiRequest(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      setAuth(data.access_token, data.user);
      onLogin(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-shell">
      <div className="login-card">
        <h1 style={{ margin: '0 0 6px', fontSize: '24px' }}>FurniCount</h1>
        <p style={{ margin: '0 0 20px', color: '#5f6c7b', fontSize: '14px' }}>
          Складской учет сырья и готовой продукции мебельного производства
        </p>

        {error && <div className="alert-box alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="field">
            <label htmlFor="username">Логин</label>
            <input
              id="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Введите логин сотрудника"
              required
            />
          </div>

          {mode === 'register' && (
            <>
              <div className="field">
                <label htmlFor="fullName">ФИО сотрудника</label>
                <input
                  id="fullName"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Иванов И.И."
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="role">Роль</label>
                <select id="role" value={role} onChange={(e) => setRole(e.target.value)}>
                  <option value="storekeeper">Кладовщик</option>
                  <option value="master">Мастер цеха</option>
                </select>
              </div>
            </>
          )}

          <div className="field">
            <label htmlFor="password">Пароль</label>
            <input
              id="password"
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'login' ? 'Введите пароль' : 'Минимум 8 символов (буквы, цифры, символы)'}
              required
            />
          </div>

          <button type="submit" className="btn" style={{ width: '100%' }} disabled={loading}>
            {loading ? 'Загрузка...' : mode === 'login' ? 'Войти в систему' : 'Зарегистрироваться'}
          </button>
        </form>

        <div style={{ marginTop: '14px', textAlign: 'center' }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ width: '100%' }}
            onClick={() => {
              setMode(mode === 'login' ? 'register' : 'login');
              setError('');
            }}
          >
            {mode === 'login' ? 'Создать учетную запись' : 'Уже есть аккаунт — Войти'}
          </button>
        </div>
      </div>
    </div>
  );
}
