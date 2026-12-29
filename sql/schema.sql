-- Полная схема базы данных ИС «FurniCount» (PostgreSQL 16)
-- Соответствует физической модели данных IDEF1X из раздела 3 (7 таблиц)

CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    item_type VARCHAR(20) NOT NULL CHECK (item_type IN ('raw', 'product'))
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('storekeeper', 'master', 'admin')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS items (
    id SERIAL PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    sku VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    item_type VARCHAR(20) NOT NULL CHECK (item_type IN ('raw', 'product')),
    unit VARCHAR(20) NOT NULL,
    quantity NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    min_quantity NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (min_quantity >= 0),
    qr_code VARCHAR(100) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS counterparties (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    party_type VARCHAR(20) NOT NULL CHECK (party_type IN ('supplier', 'workshop', 'buyer')),
    contacts VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    doc_type VARCHAR(20) NOT NULL CHECK (doc_type IN ('M4', 'M11', 'MX18', 'TORG12', 'INV3')),
    doc_number VARCHAR(50) NOT NULL UNIQUE,
    doc_date DATE NOT NULL DEFAULT CURRENT_DATE,
    counterparty_id INTEGER REFERENCES counterparties(id) ON DELETE RESTRICT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    comment TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_operations (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    op_type VARCHAR(20) NOT NULL CHECK (op_type IN ('income', 'writeoff', 'inventory', 'production', 'shipment')),
    quantity_delta NUMERIC(10, 2) NOT NULL,
    balance_after NUMERIC(10, 2) NOT NULL CHECK (balance_after >= 0),
    comment TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(50) NOT NULL,
    details TEXT,
    ip_address VARCHAR(45),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_items_qr_code ON items(qr_code);
CREATE INDEX IF NOT EXISTS idx_items_type ON items(item_type);
CREATE INDEX IF NOT EXISTS idx_documents_type ON documents(doc_type);
CREATE INDEX IF NOT EXISTS idx_documents_date ON documents(doc_date DESC);
CREATE INDEX IF NOT EXISTS idx_ops_document_id ON stock_operations(document_id);
CREATE INDEX IF NOT EXISTS idx_ops_item_id ON stock_operations(item_id);
CREATE INDEX IF NOT EXISTS idx_ops_created_at ON stock_operations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs(created_at DESC);
