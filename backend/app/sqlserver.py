"""Leitura das views do SQL Server (pyodbc).

STATUS: NÃO TESTADO contra o banco real. Foi escrito só com os nomes de views/colunas que aparecem
no relatório Power BI (sem o DDL nem as medidas DAX). Confira cada consulta antes de usar.

Só estão mapeados os endpoints que dependem de colunas conhecidas. Preventivas e Indicadores
dependem de regras (quais chamados são preventivas, medidas DAX, faixas de TMA) e levantam
NotConfigured até essas regras serem definidas.

Segurança: identificadores (tabelas/colunas) vêm de constantes deste arquivo; valores de filtro
sempre vão como parâmetros (?), nunca concatenados no SQL.
"""
from __future__ import annotations

from typing import Any

from .config import Settings
from .filters import Filters
from .repository import NotConfigured

# view -> nome no banco. Ajuste se o nome real não tiver o prefixo "ElevAi ".
CONTROL_ROOM = "V_CONTROL_ROOM"
EQUIPMENTS = "V_EQUIPMENTS_GENERAL"
TRES_MAIS = "V_TRESMAIS"

# filtro -> coluna da V_CONTROL_ROOM
FILTER_COLUMNS = {
    "companies": "CompanyName", "branches": "BranchName", "year_months": "ServiceOrderYearMonth",
    "technicians": "Technician", "areas": "Area", "contracts": "Contract", "statuses": "CurrentStatus",
    "equipments": "Equipment",
    "dates": "ServiceOrderDay",  # TODO: confirmar se ServiceOrderDay é a data completa ou só o dia do mês
}

# dimensão pública (/api/chamados/agrupado?by=...) -> coluna da V_CONTROL_ROOM
GROUP_COLUMNS = {
    "year_month": "ServiceOrderYearMonth", "date": "ServiceOrderDay", "area": "Area",
    "contract": "Contract", "equipment": "Equipment", "technician": "Technician",
    "branch": "BranchName", "company": "CompanyName", "status": "CurrentStatus",
}
CHRONOLOGICAL = {"year_month", "date"}


class SqlServerRepository:
    def __init__(self, settings: Settings) -> None:
        if not settings.sql_connection_string:
            raise RuntimeError("SQLSERVER_CONNECTION_STRING não definida.")
        self._dsn = settings.sql_connection_string
        self._schema = settings.sql_schema

    # ----------------------------------------------------------------- infra
    def _table(self, name: str) -> str:
        return f"[{self._schema}].[{name}]"

    def _query(self, sql: str, params: list[Any] | tuple = ()) -> list[dict[str, Any]]:
        import pyodbc  # import tardio: só é necessário quando DATA_SOURCE=sqlserver

        with pyodbc.connect(self._dsn, timeout=15) as conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    @staticmethod
    def _where(f: Filters) -> tuple[str, list[Any]]:
        clauses, params = [], []
        for attr, column in FILTER_COLUMNS.items():
            values = getattr(f, attr)
            if values:
                clauses.append(f"[{column}] IN ({','.join('?' * len(values))})")
                params.extend(values)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def _group(self, f: Filters, column: str, count: str = "Id", top: int | None = None,
               by_label: bool = False) -> list[dict]:
        where, params = self._where(f)
        limit = f"TOP {int(top)} " if top else ""
        order = "label" if by_label else "value DESC"
        sql = (f"SELECT {limit}[{column}] AS label, COUNT([{count}]) AS value FROM {self._table(CONTROL_ROOM)}"
               f"{where} GROUP BY [{column}] ORDER BY {order}")
        return self._query(sql, params)

    def chamados_agrupado(self, f: Filters, by: str) -> list[dict[str, Any]]:
        if by not in GROUP_COLUMNS:
            raise ValueError(f"dimensão inválida: {by!r}; use uma de {sorted(GROUP_COLUMNS)}")
        rows = self._group(f, GROUP_COLUMNS[by], by_label=by in CHRONOLOGICAL)
        return [{"label": str(r["label"]), "value": r["value"]} for r in rows]

    # ---------------------------------------------------------------- filtros
    def filter_options(self) -> dict[str, list[str]]:
        names = {"company": "CompanyName", "branch": "BranchName", "year_month": "ServiceOrderYearMonth",
                 "technician": "Technician", "area": "Area", "contract": "Contract", "status": "CurrentStatus"}
        return {
            key: [r["v"] for r in self._query(
                f"SELECT DISTINCT [{col}] AS v FROM {self._table(CONTROL_ROOM)} "
                f"WHERE [{col}] IS NOT NULL ORDER BY v")]
            for key, col in names.items()
        }

    # --------------------------------------------------------------- chamados
    def chamados_resumo(self, f: Filters) -> dict[str, Any]:
        where, params = self._where(f)
        # TODO: confirmar se a V_CONTROL_ROOM mistura preventivas e corretivas e filtrar só as corretivas.
        head = self._query(
            f"SELECT COUNT(Id) AS total, AVG(CAST(TMA AS float)) AS tma, "
            f"COUNT(DISTINCT ServiceOrderDay) AS dias FROM {self._table(CONTROL_ROOM)}{where}", params)[0]
        total, dias = head["total"] or 0, head["dias"] or 0
        return {
            "total": total,
            # TODO: confirmar a unidade da coluna TMA e a definição da medida TempoMedioAtendimento.
            "tempo_medio_atendimento_min": round(head["tma"], 1) if head["tma"] is not None else None,
            "media_chamados_dia": round(total / dias, 1) if dias else 0,
            "por_tecnico": self._group(f, "Technician"),
            "por_defeito": self._group(f, "Description"),
            "por_area": self._group(f, "Area"),
            "por_dia_semana": self._group(f, "DiaSemana"),  # TODO: ordenar Segunda..Domingo
            "evolucao": self._group(f, "ServiceOrderDay"),   # TODO: confirmar se é data completa ou dia do mês
        }

    def chamados_lista(self, f: Filters, limit: int, offset: int) -> dict[str, Any]:
        where, params = self._where(f)
        total = self._query(f"SELECT COUNT(*) AS n FROM {self._table(CONTROL_ROOM)}{where}", params)[0]["n"]
        rows = self._query(
            f"SELECT Code, Contract, CreatedAt, CurrentStatus, Description, Equipment, Technician "
            f"FROM {self._table(CONTROL_ROOM)}{where} ORDER BY CreatedAt DESC "
            f"OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", [*params, offset, limit])
        return {"total": total, "limit": limit, "offset": offset, "items": [
            {"code": r["Code"], "contract": r["Contract"], "created_at": str(r["CreatedAt"]),
             "status": r["CurrentStatus"], "description": r["Description"],
             "equipment": r["Equipment"], "technician": r["Technician"]} for r in rows]}

    def mapa(self, f: Filters) -> dict[str, Any]:
        where, params = self._where(f)
        extra = "[Latitude] IS NOT NULL AND [Longitude] IS NOT NULL"
        where = f"{where} AND {extra}" if where else f" WHERE {extra}"
        rows = self._query(
            f"SELECT Code, Contract, Area, Latitude, Longitude, CurrentStatus "
            f"FROM {self._table(CONTROL_ROOM)}{where}", params)
        pontos = [{"code": r["Code"], "contract": r["Contract"], "area": r["Area"],
                   "latitude": float(r["Latitude"]), "longitude": float(r["Longitude"]),
                   "status": r["CurrentStatus"]} for r in rows]
        return {"total": len(pontos), "pontos": pontos}

    # ------------------------------------------------------------ equipamentos
    def equipamentos(self, f: Filters) -> dict[str, Any]:
        # A V_EQUIPMENTS_GENERAL não tem as colunas de filtro do relatório (empresa/filial);
        # no Power BI ela é filtrada por Contrato. TODO: aplicar filtro por contrato.
        rows = self._query(f"SELECT * FROM {self._table(EQUIPMENTS)}")
        def count(col: str) -> list[dict]:
            acc: dict[str, int] = {}
            for r in rows:
                acc[str(r[col])] = acc.get(str(r[col]), 0) + 1
            return [{"label": k, "value": v} for k, v in sorted(acc.items())]
        return {"total": len(rows), "por_marca": count("Marca"), "por_portas": count("Portas"),
                "por_paradas": count("Paradas"), "itens": rows[:200]}

    # ----------------------------------------------------------------- 3 ou +
    def tres_mais(self, f: Filters) -> dict[str, Any]:
        rows = self._query(
            f"SELECT Contract, Equipment, TresMais_30, TresMais_60, TresMais_90, Total_TresMais_90 "
            f"FROM {self._table(TRES_MAIS)}")
        return {"total": len(rows), "itens": rows}  # TODO: aplicar filtros e confirmar tipos das colunas

    # ----------------------------------------------- dependem de regras / DAX
    def preventivas_resumo(self, f: Filters) -> dict[str, Any]:
        raise NotConfigured("Defina como identificar preventivas e as medidas TotalPreventivasFechadas / "
                            "%PreventivasFechadas / PreventivasPendentes (DAX).")

    def indicadores(self, f: Filters) -> dict[str, Any]:
        raise NotConfigured("Traduza as medidas CarteiraAtual, FechadoPendencia, IndiceChamados, "
                            "TresMais30Dias e TMA_01..TMA_06 (DAX) para SQL.")
