"""Dados fictícios e determinísticos para desenvolver o dashboard sem acesso ao SQL Server."""
from __future__ import annotations

import random
from datetime import date, timedelta

WEEKDAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
COMPANIES = {
    "Elevadores Norte": ["Recife", "Olinda"],
    "Vertical Service": ["Salvador", "Fortaleza"],
}
AREAS = ["Zona Norte", "Zona Sul", "Centro", "Litoral"]
TECHNICIANS = ["Ana Souza", "Bruno Lima", "Carlos Dias", "Daniela Reis", "Eduardo Melo", "Fabiana Costa"]
DEFECTS = [
    "Porta não fecha", "Ruído excessivo", "Parada entre andares",
    "Botoeira com defeito", "Nivelamento irregular", "Painel apagado",
]
BRANDS = ["Otis", "Schindler", "Thyssenkrupp", "Atlas", "Orona"]
EQUIPMENT_TYPES = ["Passageiros", "Carga", "Monta-carga"]
OPEN_STATUSES = ["Aberto", "Em atendimento"]
CLOSED_STATUSES = ["Fechado", "Fechado com pendência"]

# centro aproximado das cidades, só para espalhar pontos no mapa de exemplo
CITY_CENTER = {
    "Recife": (-8.05, -34.88), "Olinda": (-8.01, -34.85),
    "Salvador": (-12.97, -38.50), "Fortaleza": (-3.73, -38.52),
}

TODAY = date(2026, 11, 27)  # fixo para os testes serem reproduzíveis


def _week_of_month(d: date) -> str:
    return f"Semana {(d.day - 1) // 7 + 1}"


def build(seed: int = 42) -> dict[str, list[dict]]:
    rnd = random.Random(seed)

    equipments: list[dict] = []
    contracts: list[str] = []
    eq_id = 1
    for company, branches in COMPANIES.items():
        for branch in branches:
            for _ in range(10):
                contract = f"CT-{1000 + len(contracts)}"
                contracts.append(contract)
                for _ in range(rnd.randint(1, 3)):
                    etype = rnd.choice(EQUIPMENT_TYPES)
                    equipments.append({
                        "equipment_id": eq_id, "company": company, "branch": branch,
                        "contract": contract, "client": f"Cliente {contract[-3:]}",
                        "equipment": f"EQ-{eq_id:04d}", "brand": rnd.choice(BRANDS),
                        "model": f"M{rnd.randint(1, 9)}00", "type": etype,
                        "capacity_kg": rnd.choice([320, 450, 630, 1000]),
                        "passengers": rnd.choice([4, 6, 8, 13]) if etype == "Passageiros" else 0,
                        "stops": rnd.randint(2, 20), "doors": rnd.randint(2, 20),
                        "speed": rnd.choice([0.5, 1.0, 1.6]),
                        "contact_name": f"Contato {eq_id}", "contact_email": f"contato{eq_id}@exemplo.com",
                        "contact_phone": f"(81) 9{rnd.randint(1000, 9999)}-{rnd.randint(1000, 9999)}",
                        "area": rnd.choice(AREAS),
                    })
                    eq_id += 1

    tickets: list[dict] = []
    for n in range(1, 481):
        eq = rnd.choice(equipments)
        created = TODAY - timedelta(days=rnd.randint(0, 120))
        is_prev = rnd.random() < 0.28
        closed = rnd.random() < 0.82 or created < TODAY - timedelta(days=45)
        status = rnd.choice(CLOSED_STATUSES if closed else OPEN_STATUSES)
        if is_prev:
            status = "Fechado" if closed else "Aberto"
        lat0, lon0 = CITY_CENTER[eq["branch"]]
        tickets.append({
            "id": n, "code": f"OS-{20000 + n}", "type": "preventiva" if is_prev else "corretiva",
            "company": eq["company"], "branch": eq["branch"], "contract": eq["contract"],
            "equipment": eq["equipment"], "equipment_id": eq["equipment_id"], "area": eq["area"],
            "technician": rnd.choice(TECHNICIANS), "status": status,
            "description": "Manutenção preventiva programada" if is_prev else rnd.choice(DEFECTS),
            "created_at": created.isoformat(), "year_month": created.strftime("%Y-%m"),
            "day": created.day, "weekday": WEEKDAYS[created.weekday()],
            "week_of_month": _week_of_month(created),
            "service_minutes": rnd.choice([25, 40, 55, 75, 95, 130, 170, 240, 400, 700]) if closed else None,
            "latitude": round(lat0 + rnd.uniform(-0.06, 0.06), 6),
            "longitude": round(lon0 + rnd.uniform(-0.06, 0.06), 6),
        })
    return {"equipments": equipments, "tickets": tickets}
