from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Dellivery NDR Rescue"
    database_url: str = "sqlite:///./dellivery.db"
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""
    tms_timeout_seconds: int = 15
    tms_max_retries: int = 4
    tms_requests_per_minute: int = 28
    enable_eval_endpoints: bool = False
    reminder_delay_minutes: int = 30
    cors_origins: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
