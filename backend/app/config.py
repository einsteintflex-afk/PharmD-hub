"""Central configuration, read from environment variables only."""
import os
from dataclasses import dataclass, field


def _b(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    env: str = field(default_factory=lambda: os.environ.get("APP_ENV", "development"))
    database_url: str = field(default_factory=lambda: os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://pharmd:pharmd@localhost:5432/pharmd_dev"))
    jwt_secret: str = field(default_factory=lambda: os.environ.get("JWT_SECRET", ""))
    access_token_minutes: int = field(default_factory=lambda: int(os.environ.get("ACCESS_TOKEN_MINUTES", "15")))
    refresh_reuse_grace_seconds: int = field(default_factory=lambda: int(os.environ.get("REFRESH_REUSE_GRACE_SECONDS", "10")))
    refresh_token_days: int = field(default_factory=lambda: int(os.environ.get("REFRESH_TOKEN_DAYS", "30")))
    frontend_url: str = field(default_factory=lambda: os.environ.get("FRONTEND_URL", "http://localhost:5173"))
    api_public_url: str = field(default_factory=lambda: os.environ.get("API_PUBLIC_URL", "http://localhost:8000"))
    cors_origins: str = field(default_factory=lambda: os.environ.get("CORS_ORIGINS", "http://localhost:5173"))
    storage_dir: str = field(default_factory=lambda: os.environ.get("STORAGE_DIR", "./storage"))
    max_upload_mb: int = field(default_factory=lambda: int(os.environ.get("MAX_UPLOAD_MB", "25")))
    # Paystack
    paystack_mode: str = field(default_factory=lambda: os.environ.get("PAYSTACK_MODE", "test"))  # test|live
    paystack_secret_key: str = field(default_factory=lambda: os.environ.get("PAYSTACK_SECRET_KEY", ""))
    paystack_public_key: str = field(default_factory=lambda: os.environ.get("PAYSTACK_PUBLIC_KEY", ""))
    paystack_base_url: str = field(default_factory=lambda: os.environ.get("PAYSTACK_BASE_URL", "https://api.paystack.co"))
    paystack_webhook_secret: str = field(default_factory=lambda: os.environ.get("PAYSTACK_WEBHOOK_SECRET", ""))
    # Subscription
    trial_days: int = 5
    subscription_days: int = 30
    subscription_price_pesewas: int = 7990  # GH₵79.90
    currency: str = "GHS"
    # Email
    smtp_host: str = field(default_factory=lambda: os.environ.get("SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: int(os.environ.get("SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: os.environ.get("SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("SMTP_PASSWORD", ""))
    smtp_from: str = field(default_factory=lambda: os.environ.get("SMTP_FROM", "no-reply@pharmd-hub.example"))
    # Setup / abuse
    setup_token: str = field(default_factory=lambda: os.environ.get("SETUP_TOKEN", ""))
    trial_max_per_ip_per_day: int = field(default_factory=lambda: int(os.environ.get("TRIAL_MAX_PER_IP_PER_DAY", "3")))
    rate_limit_enabled: bool = field(default_factory=lambda: _b("RATE_LIMIT_ENABLED", True))
    trust_proxy: bool = field(default_factory=lambda: _b("TRUST_PROXY", False))
    sentry_dsn: str = field(default_factory=lambda: os.environ.get("SENTRY_DSN", ""))
    news_refresh_minutes: int = field(default_factory=lambda: int(os.environ.get("NEWS_REFRESH_MINUTES", "180")))

    @property
    def is_prod(self) -> bool:
        return self.env == "production"

    def validate(self) -> list[str]:
        """Return a list of configuration problems (fatal ones raise in prod)."""
        problems = []
        if len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be set and at least 32 characters")
        if self.paystack_mode not in ("test", "live"):
            problems.append("PAYSTACK_MODE must be 'test' or 'live'")
        k = self.paystack_secret_key
        if k:
            if self.paystack_mode == "live" and not k.startswith("sk_live_"):
                problems.append("PAYSTACK_MODE=live requires an sk_live_ secret key")
            if self.paystack_mode == "test" and not k.startswith("sk_test_"):
                problems.append("PAYSTACK_MODE=test requires an sk_test_ secret key")
        if self.is_prod and self.paystack_mode == "test":
            problems.append("WARNING: production is running with Paystack TEST mode")
        return problems

    @property
    def webhook_secret(self) -> str:
        return self.paystack_webhook_secret or self.paystack_secret_key


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> Settings:
    global _settings
    _settings = Settings()
    return _settings
