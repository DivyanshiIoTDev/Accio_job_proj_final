from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    llm_provider: str = Field(default="groq", validation_alias=AliasChoices("LLM_PROVIDER", "llm_provider"))
    groq_api_key: str = Field(default="", validation_alias=AliasChoices("GROQ_API_KEY", "groq_api_key"))
    groq_model: str = Field(default="openai/gpt-oss-120b",
                            validation_alias=AliasChoices("GROQ_MODEL", "groq_model"))
    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("GEMINI_API_KEY", "gemini_api_key"))
    gemini_model: str = Field(default="gemini-2.5-flash",
                              validation_alias=AliasChoices("GEMINI_MODEL", "gemini_model"))
    db_path: str = "twiggy.db"
    sim_step_seconds: int = 20
    port: int = 8000
    usd_per_1m_tokens: float = 0.3


settings = Settings()
