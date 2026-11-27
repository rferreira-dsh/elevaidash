# Elevaidash

Dashboard Elevai Tech: recriação do relatório Power BI `elevai_bicenter` como aplicação web (API + front), para rodar no Azure e ser consumida por outra aplicação.

**Status: MVP inicial.** Funciona de ponta a ponta com **dados fictícios**. A leitura do SQL Server está escrita, mas **não foi testada** contra o banco real.

## Estrutura

```
backend/    API (Python / Starlette) + testes
frontend/   Páginas estáticas (HTML/CSS/JS, sem dependências) servidas pela própria API
Dockerfile  Imagem única (API + front + driver ODBC da Microsoft)
```

## Rodar localmente (dados fictícios)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                          # 20 testes
uvicorn app.main:app --reload --port 8000
```

Abra http://localhost:8000. Para usar o banco: copie `.env.example` para `.env`, defina `DATA_SOURCE=sqlserver` e a connection string, e exporte as variáveis.

## Endpoints

Todos são `GET` e aceitam os filtros `company`, `branch`, `year_month`, `technician`, `area`, `contract`, `status`, `equipment`, `date` (AAAA-MM-DD) (repetidos ou separados por vírgula, ex.: `?area=Centro,Litoral`).

| Rota | Página do Power BI |
|---|---|
| `/api/filtros` | opções dos slicers |
| `/api/chamados/resumo`, `/api/chamados?limit=&offset=` | Chamados |
| `/api/chamados/agrupado?by=` | alimenta o drill-down (ver abaixo) |
| `/api/preventivas/resumo` | Preventivas |
| `/api/indicadores` | Indicadores de Performance |
| `/api/equipamentos` | Equipamentos |
| `/api/tres-mais` | Gestão dos 3 ou + |
| `/api/mapa` | Mapa dos Chamados |
| `/api/health` | verificação de saúde |

Respostas `501` indicam consulta ainda não mapeada para o SQL Server (ver abaixo).

## Drill-down e cross-filter

Na página **Chamados**, dois gráficos já são interativos:

- **Evolução dos chamados:** mês → dia.
- **Chamados por área:** área → contrato → equipamento.

Clicar num item desce um nível, e o item escolhido vira filtro da página inteira (cross-filter). As "migalhas" acima do gráfico permitem voltar. No último nível o clique seleciona/desmarca o item e a tabela "Relação de chamados" mostra só aquele recorte. **Limpar seleção** zera tudo.

`/api/chamados/agrupado?by=<dimensão>` conta chamados por `year_month`, `date`, `area`, `contract`, `equipment`, `technician`, `branch`, `company` ou `status` (lista fixa; outro valor retorna 400) e respeita todos os filtros.

**Biblioteca gráfica: Apache ECharts (opcional).** Sem ela os gráficos funcionam em modo simplificado (barras clicáveis). Para ativar os gráficos interativos, baixe o arquivo uma vez e faça commit dele:

```bash
mkdir -p frontend/vendor
curl -L -o frontend/vendor/echarts.min.js https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js
```

A API informa em `/api/health` (`"echarts": true`) quando o arquivo existe, e o front só então o carrega.

> As hierarquias acima são uma suposição minha: o `.pbix` não expõe os níveis definidos no modelo. Se o Power BI usa outros (por exemplo Empresa → Filial → Contrato), é só trocar a lista em `PAGES.chamados` no `frontend/app.js`.
> O visual com ECharts real **não foi testado**: aqui não foi possível baixar a biblioteca. O código de interação foi testado no navegador com o modo simplificado e com um substituto do ECharts.

## O que falta (precisa de insumo do time)

1. **Medidas DAX.** O `.pbix` guarda o modelo comprimido e não foi possível lê-lo. Foram identificados só os *nomes* das medidas. As métricas do repositório de exemplo (`repository.py`) são **definições provisórias** e precisam ser conferidas.
2. **DDL das views** (`V_CONTROL_ROOM`, `V_EQUIPMENTS_GENERAL`, `V_EQUIPMENTS_HISTORY`, `V_MONTHLY_EQUIPMENTS_PORTFOLIO`, `V_TRESMAIS`, `Mapping_Table`) e os relacionamentos entre elas.
3. **`sqlserver.py`**: Preventivas e Indicadores levantam `NotConfigured` até definirmos a regra de preventiva e a tradução das medidas para SQL. As demais consultas usam só colunas vistas no relatório e têm `TODO` onde há dúvida (unidade do `TMA`, se a view mistura preventivas e corretivas, etc.).
4. **Mapa:** a página usa um gráfico de pontos provisório; o visual original é Azure Maps.
5. **Autenticação / iframe:** há `API_KEY` opcional e `FRAME_ANCESTORS` (CSP) prontos, mas o desenho final depende de como a outra aplicação vai chamar (Entra ID, token, iframe ou só API).
6. O `Dockerfile` não foi construído nem testado.

## Identidade visual

Paleta: Azul `#2196E9`, Laranja `#FFB703`, Off White `#F5F6FC`, Midnight `#023047`. Tipografia da marca: Pogonia (o CSS usa Poppins/system-ui como alternativa até a fonte ser hospedada). Logos em `frontend/assets/`.

> Nota: no PDF de identidade o Midnight aparece rotulado como `#161A14`, mas a cor aplicada no próprio PDF é `#023047` (azul-marinho). Foi usado `#023047`; confirmar com o design.
