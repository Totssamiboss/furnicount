import React, { useState } from 'react';
import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { ROLE_LABELS, apiRequest, clearAuth, getStoredUser, getToken } from './api';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import CatalogPage from './pages/CatalogPage';
import ScannerPage from './pages/ScannerPage';
import ItemDetailPage from './pages/ItemDetailPage';
import ReportsPage from './pages/ReportsPage';
import UsersPage from './pages/UsersPage';
import CounterpartiesPage from './pages/CounterpartiesPage';

function Layout({ user, onLogout, children }) {
  return (
    <div className="layout">
      <header className="topbar">
        <NavLink to="/" className="brand">FurniCount</NavLink>
        <nav className="nav">
          <NavLink to="/" end>Главная</NavLink>
          <NavLink to="/raw">Склад сырья</NavLink>
          {user?.role !== 'storekeeper' && <NavLink to="/products">Готовая продукция</NavLink>}
          <NavLink to="/scanner">QR-Сканер</NavLink>
          <NavLink to="/reports">Отчеты и документы</NavLink>
          {user?.role === 'admin' && <NavLink to="/counterparties">Контрагенты</NavLink>}
          {user?.role === 'admin' && <NavLink to="/users">Пользователи</NavLink>}
        </nav>
        <div className="user-bar">
          <span className="user-fullname">{user?.full_name}</span>
          <span className="role-chip">{ROLE_LABELS[user?.role] || user?.role}</span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onLogout}>
            Выйти
          </button>
        </div>
      </header>
      <main className="main-content">{children}</main>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(() => (getToken() ? getStoredUser() : null));
  const navigate = useNavigate();

  function handleLogin(loggedUser) {
    setUser(loggedUser);
    navigate('/');
  }

  async function handleLogout() {
    try {
      if (getToken()) {
        await apiRequest('/auth/logout', { method: 'POST' });
      }
    } catch {
      // Игнорируем ошибку сети при завершении сессии
    } finally {
      clearAuth();
      setUser(null);
      navigate('/login');
    }
  }

  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage onLogin={handleLogin} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <Layout user={user} onLogout={handleLogout}>
      <Routes>
        <Route path="/" element={<DashboardPage user={user} />} />
        <Route path="/raw" element={<CatalogPage user={user} itemType="raw" />} />
        <Route
          path="/products"
          element={user.role !== 'storekeeper' ? <CatalogPage user={user} itemType="product" /> : <Navigate to="/raw" replace />}
        />
        <Route path="/scanner" element={<ScannerPage />} />
        <Route path="/items/:id" element={<ItemDetailPage user={user} />} />
        <Route path="/reports" element={<ReportsPage user={user} />} />
        <Route
          path="/counterparties"
          element={user.role === 'admin' ? <CounterpartiesPage /> : <Navigate to="/" replace />}
        />
        <Route
          path="/users"
          element={user.role === 'admin' ? <UsersPage currentUser={user} onSelfDelete={handleLogout} /> : <Navigate to="/" replace />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}
