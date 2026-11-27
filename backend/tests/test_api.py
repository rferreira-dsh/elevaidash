"""Testes da API com dados de exemplo. Usa um cliente ASGI mínimo (sem depender de httpx)."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repository import SampleRepository  # noqa: E402


def get(app, url: str, headers: dict[str, str] | None = None):
    parts = urlsplit(url)
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
        "scheme": "http", "path": parts.path, "raw_path": parts.path.encode(),
        "query_string": parts.query.encode(), "server": ("test", 80), "client": ("test", 1),
        "root_path": "", "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
    }
    out: dict = {"body": b"", "headers": {}}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
            out["headers"] = {k.decode(): v.decode() for k, v in message["headers"]}
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    ctype = out["headers"].get("content-type", "")
    out["json"] = json.loads(out["body"]) if "json" in ctype else None
    return out


def make_app(**overrides):
    return create_app(Settings(data_source="sample", **overrides), SampleRepository())


def test_health():
    r = get(make_app(), "/api/health")
    assert r["status"] == 200 and r["json"]["status"] == "ok"


def test_security_headers():
    r = get(make_app(frame_ancestors=["https://app.exemplo.com"]), "/api/health")
    assert r["headers"]["content-security-policy"] == "frame-ancestors https://app.exemplo.com"


def test_filter_options_and_filtering():
    app = make_app()
    options = get(app, "/api/filtros")["json"]
    assert {"company", "branch", "year_month", "technician", "area", "contract", "status"} <= set(options)
    total = get(app, "/api/chamados/resumo")["json"]["total"]
    area = options["area"][0]
    filtered = get(app, f"/api/chamados/resumo?area={area}")["json"]
    assert 0 < filtered["total"] < total
    assert all(item["label"] == area for item in filtered["por_area"])


def test_multi_value_filter_equals_sum():
    app = make_app()
    a, b = get(app, "/api/filtros")["json"]["area"][:2]
    ta = get(app, f"/api/chamados/resumo?area={a}")["json"]["total"]
    tb = get(app, f"/api/chamados/resumo?area={b}")["json"]["total"]
    assert get(app, f"/api/chamados/resumo?area={a},{b}")["json"]["total"] == ta + tb
    assert get(app, f"/api/chamados/resumo?area={a}&area={b}")["json"]["total"] == ta + tb


def test_chamados_breakdowns_are_consistent():
    data = get(make_app(), "/api/chamados/resumo")["json"]
    for key in ("por_tecnico", "por_defeito", "por_area", "por_dia_semana", "evolucao"):
        assert sum(i["value"] for i in data[key]) == data["total"], key


def test_chamados_pagination():
    app = make_app()
    page1 = get(app, "/api/chamados?limit=5&offset=0")["json"]
    page2 = get(app, "/api/chamados?limit=5&offset=5")["json"]
    assert len(page1["items"]) == 5 and page1["total"] == page2["total"]
    assert page1["items"][0]["code"] != page2["items"][0]["code"]
    assert len(get(app, "/api/chamados?limit=99999")["json"]["items"]) <= 500
    assert get(app, "/api/chamados?limit=abc")["status"] == 200


def test_preventivas_percentages():
    data = get(make_app(), "/api/preventivas/resumo")["json"]
    assert data["total"] == data["fechadas"] + data["pendentes"]
    assert abs(data["pct_fechadas"] + data["pct_pendentes"] - 100) < 0.2


def test_indicadores_faixas_cover_closed_tickets():
    data = get(make_app(), "/api/indicadores")["json"]
    assert len(data["faixas_tma"]) == 5
    assert abs(sum(f["pct"] for f in data["faixas_tma"]) - 100) < 0.5


def test_other_endpoints_respond():
    app = make_app()
    for path in ("/api/equipamentos", "/api/tres-mais", "/api/mapa"):
        r = get(app, path)
        assert r["status"] == 200 and r["json"]["total"] >= 0, path
    assert all(-90 <= p["latitude"] <= 90 for p in get(app, "/api/mapa")["json"]["pontos"])


def test_api_key_required_when_configured():
    app = make_app(api_key="segredo")
    assert get(app, "/api/filtros")["status"] == 401
    assert get(app, "/api/filtros", {"X-API-Key": "errada"})["status"] == 401
    assert get(app, "/api/filtros", {"X-API-Key": "segredo"})["status"] == 200


def test_sql_where_uses_parameters_not_string_concat():
    from app.filters import Filters
    from app.sqlserver import SqlServerRepository

    where, params = SqlServerRepository._where(Filters(areas=("x'; DROP TABLE t;--", "b"), technicians=("t",)))
    assert "DROP" not in where and where.count("?") == 3 and len(params) == 3


def test_sqlserver_unmapped_endpoints_return_501():
    from app.repository import NotConfigured
    from app.sqlserver import SqlServerRepository

    repo = SqlServerRepository(Settings(sql_connection_string="Driver=x;"))
    app = create_app(Settings(data_source="sample"), repo)
    for path in ("/api/preventivas/resumo", "/api/indicadores"):
        r = get(app, path)
        assert r["status"] == 501 and "detail" in r["json"], path
    try:
        repo.indicadores(None)  # type: ignore[arg-type]
    except NotConfigured:
        pass


# ------------------------------------------------------------------ drill-down
def test_agrupado_sums_to_total_for_every_dimension():
    app = make_app()
    total = get(app, "/api/chamados/resumo")["json"]["total"]
    for by in ("year_month", "date", "area", "contract", "equipment", "technician", "branch", "company", "status"):
        items = get(app, f"/api/chamados/agrupado?by={by}")["json"]["items"]
        assert sum(i["value"] for i in items) == total, by


def test_agrupado_ordering():
    app = make_app()
    months = [i["label"] for i in get(app, "/api/chamados/agrupado?by=year_month")["json"]["items"]]
    assert months == sorted(months)
    values = [i["value"] for i in get(app, "/api/chamados/agrupado?by=area")["json"]["items"]]
    assert values == sorted(values, reverse=True)


def test_agrupado_rejects_unknown_dimension():
    app = make_app()
    for by in ("", "nope", "area; DROP TABLE x"):
        r = get(app, "/api/chamados/agrupado?by=" + by.replace(" ", "%20"))
        assert r["status"] == 400 and "error" in r["json"], by


def test_drill_path_narrows_results():
    """Área -> contrato -> equipamento: cada nível só mostra o que pertence ao item escolhido acima."""
    app = make_app()
    area = get(app, "/api/chamados/agrupado?by=area")["json"]["items"][0]
    contracts = get(app, f"/api/chamados/agrupado?by=contract&area={area['label']}")["json"]["items"]
    assert sum(c["value"] for c in contracts) == area["value"]
    contract = contracts[0]
    equipments = get(app, f"/api/chamados/agrupado?by=equipment&area={area['label']}&contract={contract['label']}")["json"]["items"]
    assert sum(e["value"] for e in equipments) == contract["value"]


def test_month_to_day_drill_and_date_filter():
    app = make_app()
    month = get(app, "/api/chamados/agrupado?by=year_month")["json"]["items"][1]
    days = get(app, f"/api/chamados/agrupado?by=date&year_month={month['label']}")["json"]["items"]
    assert sum(d["value"] for d in days) == month["value"]
    day = days[0]
    listed = get(app, f"/api/chamados?date={day['label']}&limit=500")["json"]
    assert listed["total"] == day["value"] and all(i["created_at"] == day["label"] for i in listed["items"])


def test_equipment_filter():
    app = make_app()
    eq = get(app, "/api/chamados/agrupado?by=equipment")["json"]["items"][0]
    assert get(app, f"/api/chamados/resumo?equipment={eq['label']}")["json"]["total"] == eq["value"]


def test_sql_group_dimension_is_whitelisted():
    from app.sqlserver import GROUP_COLUMNS, SqlServerRepository

    repo = SqlServerRepository(Settings(sql_connection_string="Driver=x;"))
    try:
        repo.chamados_agrupado(None, "Area]; DROP TABLE t;--")  # type: ignore[arg-type]
        raise AssertionError("deveria ter recusado")
    except ValueError:
        pass
    assert set(GROUP_COLUMNS) == {"year_month", "date", "area", "contract", "equipment",
                                  "technician", "branch", "company", "status"}


def test_health_reports_whether_echarts_file_exists(tmp_path, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "FRONTEND_DIR", tmp_path)
    assert get(make_app(), "/api/health")["json"]["echarts"] is False
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "echarts.min.js").write_text("/* fake */")
    assert get(make_app(), "/api/health")["json"]["echarts"] is True
