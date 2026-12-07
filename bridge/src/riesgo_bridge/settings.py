from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class BridgeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_url: str = "http://localhost:8000"
    bridge_token: str = ""
    interval_seconds: int = 30
    max_backoff_seconds: int = 300
    # Credenciales MT5: usar SIEMPRE la contraseña de INVERSOR (solo lectura).
    mt5_login: int = 0
    mt5_server: str = ""
    mt5_password: SecretStr = SecretStr("")
    mt5_path: str = ""  # terminal64.exe opcional
    bridge_symbols: str = "XAUUSDm,BTCUSDm"
    history_days: int = 7  # historial a pedir en la primera sincronización
    state_file: str = ".bridge_state.json"  # última sincronización (local)
    server_utc_offset_hours: int = 0  # hora del servidor MT5 respecto a UTC (Exness: 0)

    @property
    def symbols(self) -> list[str]:
        return [s.strip() for s in self.bridge_symbols.split(",") if s.strip()]
