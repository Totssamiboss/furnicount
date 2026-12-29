const API_BASE = '/api';

export function getToken() {
  return localStorage.getItem('fc_token') || '';
}

export function setAuth(token, user) {
  localStorage.setItem('fc_token', token);
  localStorage.setItem('fc_user', JSON.stringify(user));
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem('fc_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearAuth() {
  localStorage.removeItem('fc_token');
  localStorage.removeItem('fc_user');
}

export async function apiRequest(path, options = {}) {
  const token = getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401 && path !== '/auth/login' && path !== '/auth/register') {
    clearAuth();
    window.location.href = '/login';
    throw new Error('Сессия истекла, войдите снова');
  }

  const contentType = res.headers.get('content-type') || '';
  if (!res.ok) {
    let errText = `Ошибка сервера (${res.status})`;
    if (contentType.includes('application/json')) {
      const data = await res.json();
      errText = data.error || data.detail || errText;
    }
    throw new Error(errText);
  }

  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res.text();
}

export async function fetchAuthBlob(path) {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    let msg = `Не удалось скачать файл (${res.status})`;
    try {
      const err = await res.json();
      if (err.error) msg = err.error;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.blob();
}

export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function downloadCsvReport() {
  const blob = await fetchAuthBlob('/reports/stock.csv');
  triggerBlobDownload(blob, 'furnicount_stock_report.csv');
}

export async function downloadDocumentDocx(docId, filename) {
  const blob = await fetchAuthBlob(`/documents/${docId}/file`);
  triggerBlobDownload(blob, filename);
}

export async function shareOrDownloadDocumentDocx(docId, filename, title) {
  const blob = await fetchAuthBlob(`/documents/${docId}/file`);
  const mime = filename.endsWith('.xlsx')
    ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
  const file = new File([blob], filename, { type: mime });
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    await navigator.share({
      title,
      text: `Официальный бланк ${title} (FurniCount)`,
      files: [file],
    });
    return 'shared';
  }
  triggerBlobDownload(blob, filename);
  return 'downloaded';
}

export async function downloadM17Docx(itemId, sku) {
  const blob = await fetchAuthBlob(`/items/${itemId}/m17.docx`);
  triggerBlobDownload(blob, `М-17_${sku}.docx`);
}

export const ROLE_LABELS = {
  admin: 'Администратор',
  storekeeper: 'Кладовщик',
  master: 'Мастер цеха',
};

export const OP_LABELS = {
  income: 'Приход',
  writeoff: 'Списание в цех',
  inventory: 'Инвентаризация',
  production: 'Приемка из цеха',
  shipment: 'Отгрузка',
};

export const DOC_TYPE_LABELS = {
  M4: 'Приходный ордер № М-4',
  M11: 'Требование-накладная № М-11',
  MX18: 'Накладная № МХ-18',
  TORG12: 'Товарная накладная № ТОРГ-12',
  INV3: 'Опись № ИНВ-3',
};

export const OP_DEFAULT_DOC = {
  income: 'M4',
  writeoff: 'M11',
  production: 'MX18',
  shipment: 'TORG12',
  inventory: 'INV3',
};

export const PARTY_TYPE_LABELS = {
  supplier: 'Поставщик',
  workshop: 'Цех',
  buyer: 'Покупатель',
};
