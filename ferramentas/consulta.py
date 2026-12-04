"""Monta o SQL das candidatas de uma Execução a partir da query de referência.

A query de referência continua tendo uma única fonte: o bloco sql da seção
"Query de referência" de docs/conversas-no-bigquery.md. Esta função a adapta
para a Execução, sem reescrever o que ela já resolve:

- troca o DECLARE pela data escrita na query, porque o conector do BigQuery
  aceita só SELECT;
- traz assunto, subcategoria e resolução do Fin para os filtros estruturados;
- aplica os filtros estruturados e o tipo de Atendente do Monitor;
- tira o LIMIT 100, porque a sinalização pode precisar de mais candidatas;
- corta transcrições muito longas, para cada uma caber numa chamada.

Se o texto da query de referência mudar a ponto de uma troca não se aplicar,
a função falha em vez de gerar uma consulta errada.
"""

from __future__ import annotations

import re
from pathlib import Path

from .configuracao import RAIZ, Monitor

DOC = Path("docs") / "conversas-no-bigquery.md"
INICIO = "DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)"
LIMITE_TRANSCRICAO = 40000  # caracteres; o p95 medido em 2026-12-04 foi de cerca de 12 mil

COLUNAS_FILTRO = {
    "assunto": "a.subjects",
    "subcategoria": "a.subcategory",
    "resolucao_fin": "a.fin_ai_agent_resolution_state",
}


def query_de_referencia(raiz: Path = RAIZ) -> str:
    texto = (Path(raiz) / DOC).read_text(encoding="utf-8")
    secao = texto.split("## Query de referência", 1)
    if len(secao) != 2:
        raise ValueError(f'{DOC}: seção "## Query de referência" não encontrada.')
    bloco = re.search(r"```sql\n(.*?)```", secao[1], re.DOTALL)
    if not bloco:
        raise ValueError(f"{DOC}: bloco sql da query de referência não encontrado.")
    return bloco.group(1)


def _trocar(sql: str, antigo: str, novo: str) -> str:
    if sql.count(antigo) != 1:
        raise ValueError(
            "A query de referência mudou e a Execução não sabe mais adaptá-la. "
            f"Trecho esperado uma vez: {antigo!r}"
        )
    return sql.replace(antigo, novo)


def literal(valor: str) -> str:
    return "'" + valor.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _lista(valores: list[str]) -> str:
    return ", ".join(literal(v) for v in valores)


def condicoes(monitor: Monitor) -> list[str]:
    linhas = []
    if monitor.atendente == "so_fin":
        linhas.append("AND NOT t.tem_humano  -- Atendente: só Fin")
    elif monitor.atendente == "fin_e_humano":
        linhas.append("AND t.tem_humano  -- Atendente: Fin e humano")
    for chave, coluna in COLUNAS_FILTRO.items():
        valores = monitor.filtros.get(chave)
        if valores:
            linhas.append(f"AND {coluna} IN ({_lista(valores)})")
    tags = monitor.filtros.get("tags")
    if tags:
        linhas.append(
            "AND EXISTS (SELECT 1 FROM UNNEST(SPLIT(a.tags, ', ')) AS tag "
            f"WHERE tag IN ({_lista(tags)}))"
        )
    return linhas


def montar_consulta(monitor: Monitor, raiz: Path = RAIZ) -> str:
    sql = query_de_referencia(raiz)

    sql = re.sub(r"^DECLARE inicio .*\n+", "", sql, count=1, flags=re.MULTILINE)
    if "DECLARE" in sql:
        raise ValueError("A query de referência tem um DECLARE que a Execução não sabe tirar.")
    sql = re.sub(r"\binicio\b", INICIO, sql)

    sql = _trocar(
        sql,
        "SELECT intercom_conversation_id, ai_agent_participated, tags\n",
        "SELECT intercom_conversation_id, ai_agent_participated, tags,\n"
        "    subjects, subcategory, fin_ai_agent_resolution_state\n",
    )
    sql = _trocar(
        sql,
        "  a.tags,\n  t.transcricao\n",
        "  a.tags,\n"
        "  a.subjects AS assunto,\n"
        "  a.subcategory AS subcategoria,\n"
        "  a.fin_ai_agent_resolution_state AS resolucao_fin,\n"
        f"  LENGTH(t.transcricao) > {LIMITE_TRANSCRICAO} AS transcricao_cortada,\n"
        f"  LEFT(t.transcricao, {LIMITE_TRANSCRICAO}) AS transcricao\n",
    )
    filtros = "".join(f"  {linha}\n" for linha in condicoes(monitor))
    sql = _trocar(sql, "ORDER BY RAND()\nLIMIT 100", filtros + "ORDER BY RAND()")
    return sql.rstrip() + "\n"
