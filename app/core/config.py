"""
Application Configuration
Centralized settings management using Pydantic Settings

Security notes:
- Jangan pernah hardcode secret di kode.
- SECRET_KEY WAJIB diset via environment/.env (tanpa default fallback).
"""

from typing import List, Optional

from pydantic import Field, field_validator
from pydantic.aliases import AliasChoices
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Database
    supabase_url: Optional[str] = Field(default=None, validation_alias=AliasChoices("SUPABASE_URL"))
    # Recommended env: SUPABASE_ANON_KEY (alias: SUPABASE_KEY)
    supabase_key: Optional[str] = Field(default=None, validation_alias=AliasChoices("SUPABASE_ANON_KEY", "SUPABASE_KEY"))
    # Recommended env: SUPABASE_SERVICE_ROLE_KEY (aliases: SUPABASE_SERVICE_KEY)
    supabase_service_key: Optional[str] = Field(default=None, validation_alias=AliasChoices("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY"))
    
    # Security
    # Recommended env: SECRET_KEY (alias: JWT_SECRET_KEY)
    secret_key: Optional[str] = Field(default=None, validation_alias=AliasChoices("SECRET_KEY", "JWT_SECRET_KEY"))
    algorithm: str = Field(default="HS256", validation_alias=AliasChoices("ALGORITHM"))
    access_token_expire_minutes: int = Field(default=480, validation_alias=AliasChoices("ACCESS_TOKEN_EXPIRE_MINUTES"))
    
    # CORS - Comma-separated list of allowed origins
    # Example: "http://localhost:8000,https://yourdomain.com"
    allowed_origins: str = Field(
        default="http://localhost:8000,http://127.0.0.1:8000",
        validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS"),
    )
    
    # Rate Limiting
    rate_limit_per_minute: int = Field(default=100, validation_alias=AliasChoices("RATE_LIMIT_PER_MINUTE"))
    rate_limit_login_per_minute: int = Field(default=5, validation_alias=AliasChoices("RATE_LIMIT_LOGIN_PER_MINUTE"))
    
    # Logging
    log_level: str = Field(default="INFO", validation_alias=AliasChoices("LOG_LEVEL"))
    log_file: str = Field(default="logs/jks_api.log", validation_alias=AliasChoices("LOG_FILE"))
    
    # TSP Settings
    tsp_time_limit_seconds: int = Field(default=30, validation_alias=AliasChoices("TSP_TIME_LIMIT_SECONDS"))
    
    # Distance Validation
    # Default maksimum jarak dari depo (dalam km). Bisa di-override per depo di database.
    # Jika depo tidak punya max_distance_km di database, gunakan nilai ini.
    default_max_distance_km: float = Field(default=100.0, validation_alias=AliasChoices("DEFAULT_MAX_DISTANCE_KM"))

    # Concurrency (protect CPU/DB heavy endpoints)
    # IMPORTANT: this is per-process. For true horizontal scaling, use a job queue.
    max_concurrent_heavy_jobs: int = Field(default=2, validation_alias=AliasChoices("MAX_CONCURRENT_HEAVY_JOBS"))
    
    # Upload Preview Limit
    # Maximum number of rows to show in upload preview (0 = unlimited)
    # Note: Error rows are always shown (no limit), this only limits valid rows
    upload_preview_limit: int = Field(default=10000, validation_alias=AliasChoices("UPLOAD_PREVIEW_LIMIT"))
    
    # Environment
    environment: str = Field(default="development", validation_alias=AliasChoices("ENVIRONMENT"))
    
    # OSRM Routing (untuk tampilan rute mengikuti jalan raya)
    # Kosongkan atau hapus untuk gunakan public OSRM. Bisa pakai self-hosted.
    osrm_routing_url: Optional[str] = Field(default=None, validation_alias=AliasChoices("OSRM_ROUTING_URL"))

    # Feature Flags (dengan fallback ke env vars)
    multi_app_portal_enabled: bool = False
    portal_redirect_enabled: bool = False
    hr_app_enabled: bool = False
    routing_app_enabled: bool = False
    sfa_app_enabled: bool = False
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into list"""
        if not self.allowed_origins:
            return ["http://localhost:8000"]
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]
    
    @property
    def is_production(self) -> bool:
        """Check if running in production"""
        return self.environment.lower() == "production"

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url_required(cls, value: Optional[str]) -> str:
        supabase_url: str = (value or "").strip()
        if not supabase_url:
            raise ValueError("SUPABASE_URL is required (fail-fast)")
        return supabase_url

    @field_validator("supabase_key")
    @classmethod
    def validate_supabase_anon_key_required(cls, value: Optional[str]) -> str:
        supabase_key: str = (value or "").strip()
        if not supabase_key:
            raise ValueError("SUPABASE_ANON_KEY (or SUPABASE_KEY) is required (fail-fast)")
        return supabase_key

    @field_validator("supabase_service_key")
    @classmethod
    def validate_supabase_service_key_required(cls, value: Optional[str]) -> str:
        supabase_service_key: str = (value or "").strip()
        if not supabase_service_key:
            raise ValueError("SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_SERVICE_KEY) is required (fail-fast)")
        return supabase_service_key

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: Optional[str]) -> str:
        """
        Enforce strong SECRET_KEY and prevent insecure placeholders.
        """
        candidate: str = (value or "").strip()
        if not candidate:
            raise ValueError("SECRET_KEY is required (fail-fast)")
        if len(candidate) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")

        lowered: str = candidate.lower()
        if "your-secret-key" in lowered or "change-this" in lowered or "change-in-production" in lowered:
            raise ValueError("SECRET_KEY appears to be a placeholder; please set a strong secret")

        return candidate
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignore extra fields in .env (for backward compatibility)


# Global settings instance
settings = Settings()

