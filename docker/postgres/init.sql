-- Инициализация PostgreSQL-контейнера (см. также sql/schema.sql)
-- Docker Compose монтирует sql/schema.sql в /docker-entrypoint-initdb.d/01_schema.sql
SELECT 1;
