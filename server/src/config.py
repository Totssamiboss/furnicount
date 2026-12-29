import os
from pathlib import Path


def _load_dotenv() -> None:
    """Простая загрузка переменных из корневого .env (если файл существует)."""
    for candidate in [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]:
        if candidate.is_file():
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip())
            break


_load_dotenv()


def get_database_url() -> str:
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit

    db_host = os.getenv("DB_HOST")
    if db_host:
        db_port = os.getenv("DB_PORT", "5432")
        db_name = os.getenv("DB_NAME", "furnicount_db")
        db_user = os.getenv("DB_USER", "furnicount_user")
        db_pass = os.getenv("DB_PASSWORD", "changeme")
        return f"postgresql+psycopg://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"

    # Локальный режим без запущенного PostgreSQL (для быстрой отладки и pytest)
    default_db = Path(__file__).resolve().parents[1] / "furnicount_local.db"
    return f"sqlite:///{default_db.as_posix()}"


# Параметры модуля авторизации и криптографии (Argon2id + pepper, RS256 JWT + JWKS)
PASSWORD_PEPPER: str = os.getenv("PASSWORD_PEPPER", "dev-local-pepper-change-in-production-32chars!")
PASSWORD_MIN_LENGTH: int = int(os.getenv("PASSWORD_MIN_LENGTH", "8"))

RSA_KEY_PATH: Path = Path(
    os.getenv(
        "RSA_KEY_PATH",
        str(Path(__file__).resolve().parents[1] / "keys" / "rsa_private.pem"),
    )
)
RSA_KEY_ID: str = os.getenv("RSA_KEY_ID", "furnicount-rsa-1")
JWT_ISSUER: str = os.getenv("JWT_ISSUER", "furnicount-auth")
JWT_ALGORITHM: str = "RS256"
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
