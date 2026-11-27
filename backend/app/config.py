"""Configuração da aplicação, lida de variáveis de ambiente."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # "sample" usa dados gerados em memória; "sqlserver" lê as views do banco.
    data_source: str = field(default_factory=lambda: os.getenv("DATA_SOURCE", "sample"))
    # Connection string ODBC completa. Em produção prefira Managed Identity / Key Vault.
    sql_connection_string: str = field(default_factory=lambda: os.getenv("SQLSERVER_CONNECTION_STRING", ""))
    # Prefixo das views (no Power BI elas aparecem como "ElevAi V_CONTROL_ROOM", etc.).
    sql_schema: str = field(default_factory=lambda: os.getenv("SQLSERVER_SCHEMA", "dbo"))
    # Se definido, toda chamada a /api exige o header X-API-Key com este valor.
    api_key: str = field(default_factory=lambda: os.getenv("API_KEY", ""))
    cors_origins: list[str] = field(default_factory=lambda: _split(os.getenv("CORS_ORIGINS", "")))
    # Origens autorizadas a embutir o dashboard em iframe (CSP frame-ancestors).
    frame_ancestors: list[str] = field(default_factory=lambda: _split(os.getenv("FRAME_ANCESTORS", "'self'")))


def get_settings() -> Settings:
    return Settings()
