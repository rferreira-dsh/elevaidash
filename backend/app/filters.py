"""Filtros do dashboard (equivalentes aos slicers do Power BI)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

# nome do parâmetro na query string -> nome do campo
FILTER_PARAMS = {
    "company": "companies",
    "branch": "branches",
    "year_month": "year_months",
    "technician": "technicians",
    "area": "areas",
    "contract": "contracts",
    "status": "statuses",
    "equipment": "equipments",
    "date": "dates",
}


@dataclass(frozen=True)
class Filters:
    companies: tuple[str, ...] = field(default_factory=tuple)
    branches: tuple[str, ...] = field(default_factory=tuple)
    year_months: tuple[str, ...] = field(default_factory=tuple)
    technicians: tuple[str, ...] = field(default_factory=tuple)
    areas: tuple[str, ...] = field(default_factory=tuple)
    contracts: tuple[str, ...] = field(default_factory=tuple)
    statuses: tuple[str, ...] = field(default_factory=tuple)
    equipments: tuple[str, ...] = field(default_factory=tuple)
    dates: tuple[str, ...] = field(default_factory=tuple)  # AAAA-MM-DD

    @classmethod
    def from_query(cls, params: Mapping[str, str] | "QueryParams") -> "Filters":  # noqa: F821
        """Aceita parâmetros repetidos (?area=A&area=B) ou separados por vírgula (?area=A,B)."""
        getlist = getattr(params, "getlist", None)
        values: dict[str, tuple[str, ...]] = {}
        for param, attr in FILTER_PARAMS.items():
            raw = getlist(param) if getlist else ([params[param]] if param in params else [])
            items = [part.strip() for chunk in raw for part in chunk.split(",") if part.strip()]
            values[attr] = tuple(items)
        return cls(**values)
