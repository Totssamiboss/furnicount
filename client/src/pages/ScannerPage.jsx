import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Html5Qrcode } from 'html5-qrcode';
import { apiRequest } from '../api';

export default function ScannerPage() {
  const [manualCode, setManualCode] = useState('');
  const [cameraActive, setCameraActive] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('Наведите камеру на QR-код или введите код вручную');
  const scannerRef = useRef(null);
  const handledRef = useRef(false);
  const navigate = useNavigate();

  async function lookupCode(code) {
    setError('');
    const clean = code.trim();
    if (!clean) {
      setError('Введите значение QR-кода');
      return;
    }
    try {
      const item = await apiRequest(`/items/by-qr/${encodeURIComponent(clean)}`);
      await stopCamera();
      navigate(`/items/${item.id}`);
    } catch (err) {
      handledRef.current = false;
      setError(err.message);
    }
  }

  async function startCamera() {
    setError('');
    handledRef.current = false;
    setStatus('Запуск камеры...');
    try {
      const qr = new Html5Qrcode('qr-reader-region');
      scannerRef.current = qr;
      await qr.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (decodedText) => {
          if (handledRef.current) return;
          handledRef.current = true;
          setStatus(`Считан код: ${decodedText}`);
          lookupCode(decodedText);
        },
        () => {}
      );
      setCameraActive(true);
      setStatus('Камера активна — наведите на этикетку с QR-кодом');
    } catch {
      setCameraActive(false);
      setError('Не удалось открыть камеру (требуется разрешение браузера и HTTPS). Используйте ручной ввод кода ниже.');
      setStatus('Ожидание ручного ввода');
    }
  }

  async function stopCamera() {
    if (scannerRef.current) {
      try {
        await scannerRef.current.stop();
        scannerRef.current.clear();
      } catch {
        // Камера уже остановлена
      }
      scannerRef.current = null;
    }
    setCameraActive(false);
  }

  useEffect(() => {
    return () => {
      stopCamera();
    };
  }, []);

  return (
    <div>
      <div className="page-header">
        <h1>Веб-сканер QR-кодов</h1>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}

      <div className="card">
        <h2>Сканирование через камеру смартфона</h2>
        <p style={{ color: '#5f6c7b', marginTop: 0 }}>{status}</p>
        <div id="qr-reader-region" style={{ width: '100%', maxWidth: '360px', margin: '0 auto 14px' }} />
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          {!cameraActive ? (
            <button type="button" className="btn" style={{ width: '100%', maxWidth: '360px' }} onClick={startCamera}>
              Включить камеру
            </button>
          ) : (
            <button type="button" className="btn btn-danger" style={{ width: '100%', maxWidth: '360px' }} onClick={stopCamera}>
              Остановить камеру
            </button>
          )}
        </div>
      </div>

      <div className="card">
        <h2>Поиск позиции по коду вручную</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            lookupCode(manualCode);
          }}
          className="toolbar"
        >
          <input
            style={{ flex: '1 1 240px' }}
            value={manualCode}
            onChange={(e) => setManualCode(e.target.value)}
            placeholder="Например, FC-LDSP-W16"
          />
          <button type="submit" className="btn">Найти и открыть позицию</button>
        </form>
      </div>
    </div>
  );
}
