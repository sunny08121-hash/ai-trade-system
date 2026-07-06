"""应用配置。"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """通过 .env 文件读取配置。"""

    tushare_token: str = ""
    database_url: str = "sqlite:///./trade_assistant.db"
    log_level: str = "INFO"

    # LLM（硅基流动 / OpenAI 兼容）
    llm_api_key: str = ""
    llm_base_url: str = "https://api.siliconflow.cn/v1"
    llm_model: str = "Qwen/Qwen3-235B-A22B-Instruct-2507"

    # 数据源优先级（逗号分隔）
    data_source_order: str = "akshare,tushare"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    @property
    def data_sources(self) -> list[str]:
        return [s.strip() for s in self.data_source_order.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
