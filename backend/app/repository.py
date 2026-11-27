"""Contrato de acesso a dados e implementação com dados de exemplo.

A API só conhece `Repository`. `SampleRepository` serve para desenvolver e testar sem banco;
`SqlServerRepository` (em sqlserver.py) lê as views reais.

ATENÇÃO: as definições das métricas abaixo (carteira, índice de chamados, faixas de TMA, 3+...)
são PROVISÓRIAS. Elas devem ser conferidas contra as medidas DAX do relatório Power BI original.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from typing import Any, Iterable, Protocol

from . import sample_data
from .filters import Filters


# dimensões permitidas em /api/chamados/agrupado (nome público -> campo do registro de exemplo)
GROUP_DIMENSIONS = {
    "year_month": "year_month", "date": "created_at", "area": "area", "contract": "contract",
    "equipment": "equipment", "technician": "technician", "branch": "branch",
    "company": "company", "status": "status",
}
CHRONOLOGICAL = {"year_month", "date"}


class NotConfigured(Exception):
    """A consulta ainda não foi mapeada para esta fonte de dados."""


class Repository(Protocol):
    def filter_options(self) -> dict[str, list[str]]: ...
    def chamados_resumo(self, f: Filters) -> dict[str, Any]: ...
    def chamados_lista(self, f: Filters, limit: int, offset: int) -> dict[str, Any]: ...
    def chamados_agrupado(self, f: Filters, by: str) -> list[dict[str, Any]]: ...
    def preventivas_resumo(self, f: Filters) -> dict[str, Any]: ...
    def indicadores(self, f: Filters) -> dict[str, Any]: ...
    def equipamentos(self, f: Filters) -> dict[str, Any]: ...
    def tres_mais(self, f: Filters) -> dict[str, Any]: ...
    def mapa(self, f: Filters) -> dict[str, Any]: ...


def _count(rows: Iterable[dict], key: str, top: int | None = None) -> list[dict]:
    counter = Counter(r[key] for r in rows)
    items = [{"label": k, "value": v} for k, v in counter.most_common(top)]
    return items


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


class SampleRepository:
    def __init__(self, data: dict[str, list[dict]] | None = None) -> None:
        data = data or sample_data.build()
        self._tickets = data["tickets"]
        self._equipments = data["equipments"]

    # ---------------------------------------------------------------- filtros
    def _match(self, row: dict, f: Filters) -> bool:
        checks = (
            (f.companies, "company"), (f.branches, "branch"), (f.year_months, "year_month"),
            (f.technicians, "technician"), (f.areas, "area"), (f.contracts, "contract"),
            (f.statuses, "status"), (f.equipments, "equipment"), (f.dates, "created_at"),
        )
        return all(not values or row.get(key) in values for values, key in checks)

    def _tickets_f(self, f: Filters, kind: str | None = None) -> list[dict]:
        return [t for t in self._tickets
                if (kind is None or t["type"] == kind) and self._match(t, f)]

    def _equipments_f(self, f: Filters) -> list[dict]:
        return [e for e in self._equipments
                if (not f.companies or e["company"] in f.companies)
                and (not f.branches or e["branch"] in f.branches)
                and (not f.contracts or e["contract"] in f.contracts)
                and (not f.areas or e["area"] in f.areas)]

    def filter_options(self) -> dict[str, list[str]]:
        def uniq(key: str) -> list[str]:
            return sorted({t[key] for t in self._tickets})
        return {
            "company": uniq("company"), "branch": uniq("branch"), "year_month": uniq("year_month"),
            "technician": uniq("technician"), "area": uniq("area"),
            "contract": uniq("contract"), "status": uniq("status"),
        }

    # ---------------------------------------------------------------- chamados
    def chamados_resumo(self, f: Filters) -> dict[str, Any]:
        rows = self._tickets_f(f, "corretiva")
        days = {r["created_at"] for r in rows}
        closed = [r["service_minutes"] for r in rows if r["service_minutes"] is not None]
        by_day = Counter(r["created_at"] for r in rows)
        return {
            "total": len(rows),
            "tempo_medio_atendimento_min": _avg(closed),
            "media_chamados_dia": round(len(rows) / len(days), 1) if days else 0,
            "por_tecnico": _count(rows, "technician"),
            "por_defeito": _count(rows, "description"),
            "por_area": _count(rows, "area"),
            "por_dia_semana": [
                {"label": d, "value": sum(1 for r in rows if r["weekday"] == d)}
                for d in sample_data.WEEKDAYS
            ],
            "evolucao": [{"label": d, "value": by_day[d]} for d in sorted(by_day)],
        }

    def chamados_agrupado(self, f: Filters, by: str) -> list[dict[str, Any]]:
        if by not in GROUP_DIMENSIONS:
            raise ValueError(f"dimensão inválida: {by!r}; use uma de {sorted(GROUP_DIMENSIONS)}")
        counts = Counter(str(r[GROUP_DIMENSIONS[by]]) for r in self._tickets_f(f, "corretiva"))
        items = [{"label": k, "value": v} for k, v in counts.items()]
        items.sort(key=(lambda i: i["label"]) if by in CHRONOLOGICAL else (lambda i: (-i["value"], i["label"])))
        return items

    def chamados_lista(self, f: Filters, limit: int, offset: int) -> dict[str, Any]:
        rows = sorted(self._tickets_f(f, "corretiva"), key=lambda r: r["created_at"], reverse=True)
        cols = ("code", "contract", "created_at", "status", "description", "equipment", "technician")
        return {"total": len(rows), "limit": limit, "offset": offset,
                "items": [{c: r[c] for c in cols} for r in rows[offset:offset + limit]]}

    # ------------------------------------------------------------- preventivas
    def preventivas_resumo(self, f: Filters) -> dict[str, Any]:
        rows = self._tickets_f(f, "preventiva")
        fechadas = [r for r in rows if r["status"].startswith("Fechado")]
        pendentes = [r for r in rows if not r["status"].startswith("Fechado")]
        total = len(rows)
        pct = lambda n: round(100 * n / total, 1) if total else 0  # noqa: E731
        weeks = [f"Semana {i}" for i in range(1, 6)]
        areas = sorted({r["area"] for r in rows})
        cols = ("code", "contract", "status", "created_at", "technician")
        return {
            "total": total,
            "fechadas": len(fechadas), "pendentes": len(pendentes),
            "pct_fechadas": pct(len(fechadas)), "pct_pendentes": pct(len(pendentes)),
            "por_semana": [{"label": w, "value": sum(1 for r in fechadas if r["week_of_month"] == w)}
                           for w in weeks],
            "previstas_vs_realizadas": [
                {"label": a,
                 "previstas": sum(1 for r in rows if r["area"] == a),
                 "realizadas": sum(1 for r in fechadas if r["area"] == a)} for a in areas],
            "lista": [{c: r[c] for c in cols}
                      for r in sorted(rows, key=lambda r: r["created_at"], reverse=True)[:100]],
        }

    # ------------------------------------------------------------- indicadores
    def indicadores(self, f: Filters) -> dict[str, Any]:
        rows = self._tickets_f(f, "corretiva")
        equipments = self._equipments_f(f)
        closed = [r for r in rows if r["service_minutes"] is not None]
        bands = [("Até 1h", -1, 60), ("1h a 2h", 60, 120), ("2h a 3h", 120, 180),
                 ("3h a 6h", 180, 360), ("Acima de 6h", 360, 10**9)]
        faixas = []
        for label, lo, hi in bands:
            n = sum(1 for r in closed if lo < r["service_minutes"] <= hi)
            faixas.append({"label": label, "value": n,
                           "pct": round(100 * n / len(closed), 1) if closed else 0})
        by_month: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            by_month[r["year_month"]].append(r)
        n_eq = len(equipments) or 1
        return {
            "total_chamados": len(rows),
            "tempo_atendimento_min": _avg([r["service_minutes"] for r in closed]),
            "carteira_atual": sum(1 for r in rows if r["status"] in sample_data.OPEN_STATUSES),
            "fechados_pendencia": sum(1 for r in rows if r["status"] == "Fechado com pendência"),
            "tres_mais_30_dias": len(self._tres_mais_rows(f, 30)),
            "indice_chamados": round(len(rows) / n_eq, 2),
            "faixas_tma": faixas,
            "tma_mensal": [{"label": m, "value": _avg([r["service_minutes"] for r in rs
                                                          if r["service_minutes"] is not None])}
                           for m, rs in sorted(by_month.items())],
            "indice_mensal": [{"label": m, "value": round(len(rs) / n_eq, 2)}
                              for m, rs in sorted(by_month.items())],
            "evolucao_chamados": [{"label": d, "value": v}
                                  for d, v in sorted(Counter(r["created_at"] for r in rows).items())],
            "evolucao_carteira": [{"label": d, "value": v} for d, v in sorted(
                Counter(r["created_at"] for r in rows if r["status"] in sample_data.OPEN_STATUSES).items())],
        }

    # ------------------------------------------------------------- equipamentos
    def equipamentos(self, f: Filters) -> dict[str, Any]:
        eq = self._equipments_f(f)
        return {
            "total": len(eq),
            "por_marca": _count(eq, "brand"),
            "por_portas": [{"label": str(k), "value": v} for k, v in sorted(Counter(e["doors"] for e in eq).items())],
            "por_paradas": [{"label": str(k), "value": v} for k, v in sorted(Counter(e["stops"] for e in eq).items())],
            "itens": eq[:200],
        }

    # ------------------------------------------------------------------ 3 ou +
    def _tres_mais_rows(self, f: Filters, days: int) -> list[str]:
        limit = (sample_data.TODAY - timedelta(days=days)).isoformat()
        counter = Counter(t["equipment"] for t in self._tickets_f(f, "corretiva") if t["created_at"] >= limit)
        return [e for e, n in counter.items() if n >= 3]

    def tres_mais(self, f: Filters) -> dict[str, Any]:
        by_eq = {e["equipment"]: e for e in self._equipments}
        result = []
        sets = {d: set(self._tres_mais_rows(f, d)) for d in (30, 60, 90)}
        for name in sorted(sets[90]):
            result.append({"contract": by_eq[name]["contract"], "equipment": name,
                           "tres_mais_30": name in sets[30], "tres_mais_60": name in sets[60],
                           "tres_mais_90": True})
        return {"total": len(sets[90]), "itens": result}

    # -------------------------------------------------------------------- mapa
    def mapa(self, f: Filters) -> dict[str, Any]:
        rows = self._tickets_f(f, "corretiva")
        cols = ("code", "contract", "area", "latitude", "longitude", "status")
        return {"total": len(rows), "pontos": [{c: r[c] for c in cols} for r in rows]}


__all__ = ["Repository", "SampleRepository", "NotConfigured", "GROUP_DIMENSIONS"]
