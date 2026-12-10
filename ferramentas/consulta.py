"""Monta o SQL das candidatas de uma Execução a partir da query de referência.

A query de referência continua tendo uma única fonte: o bloco sql da seção
"Query de referência" de docs/conversas-no-bigquery.md. Esta função a adapta
para a Execução, sem reescrever o que ela já resolve:

- troca o DECLARE pela data escrita na query, porque o conector do BigQuery
  aceita só SELECT;
- traz assunto, subcategoria e resolução do Fin para os filtros estruturados;
- aplica os filtros estruturados e o tipo de Atendente do Monitor; o filtro
  texto procura expressões regulares, sem diferenciar maiúsculas, nas
  mensagens do cliente;
- tira o LIMIT 100, porque a sinalização pode precisar de mais candidatas;
- corta transcrições muito longas, para cada uma caber numa chamada.

No teste por IDs (skill testar-monitor), a consulta busca só as Conversas
informadas, encerradas nos últimos 90 dias, e em vez de filtrar diz em
passa_filtros se cada uma passaria pelos filtros do Monitor.

Se o texto da query de referência mudar a ponto de uma troca não se aplicar,
a função falha em vez de gerar uma consulta errada.
"""

from __future__ import annotations

import re
from pathlib import Path

from .configuracao import RAIZ, Monitor

DOC = Path("docs") / "conversas-no-bigquery.md"
INICIO = "DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)"
INICIO_IDS = "DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 90 DAY)"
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


def _expressoes(monitor: Monitor) -> list[tuple[str, str]]:
    """Os filtros do Monitor, como (expressão, comentário)."""
    expressoes = []
    if monitor.atendente == "so_fin":
        expressoes.append(("NOT t.tem_humano", "Atendente: só Fin"))
    elif monitor.atendente == "fin_e_humano":
        expressoes.append(("t.tem_humano", "Atendente: Fin e humano"))
    for chave, coluna in COLUNAS_FILTRO.items():
        valores = monitor.filtros.get(chave)
        if valores:
            expressoes.append((f"{coluna} IN ({_lista(valores)})", ""))
    tags = monitor.filtros.get("tags")
    if tags:
        expressoes.append((
            "EXISTS (SELECT 1 FROM UNNEST(SPLIT(a.tags, ', ')) AS tag "
            f"WHERE tag IN ({_lista(tags)}))",
            "",
        ))
    if monitor.filtros.get("texto"):
        expressoes.append((
            "t.intercom_conversation_id IN (SELECT intercom_conversation_id FROM texto_cliente)",
            "Texto do cliente",
        ))
    return expressoes


def expressao_de_texto(termos: list[str]) -> str:
    """Os termos do filtro texto como uma expressão regular sem diferenciar maiúsculas."""
    return "(?i)" + "|".join(f"(?:{t})" for t in termos)


def _cte_texto(monitor: Monitor) -> str:
    termos = monitor.filtros.get("texto")
    if not termos:
        return ""
    return (
        "texto_cliente AS (\n"
        "  -- filtro texto: alguma mensagem do cliente tem um dos termos\n"
        "  SELECT DISTINCT intercom_conversation_id\n"
        "  FROM partes\n"
        "  WHERE autor_tipo = 'user'\n"
        f"    AND REGEXP_CONTAINS(corpo, {literal(expressao_de_texto(termos))})\n"
        "),\n"
    )


def condicoes(monitor: Monitor) -> list[str]:
    return [f"AND {e}  -- {c}" if c else f"AND {e}" for e, c in _expressoes(monitor)]


def normalizar_ids(ids: list[str]) -> list[str]:
    limpos = list(dict.fromkeys(str(i).strip() for i in ids if str(i).strip()))
    invalidos = [i for i in limpos if not i.isdigit()]
    if invalidos or not limpos:
        raise ValueError(
            f"IDs de Conversa precisam ser só números: {', '.join(invalidos) or 'nenhum informado'}."
        )
    return limpos


def montar_consulta(monitor: Monitor, raiz: Path = RAIZ, ids: list[str] | None = None) -> str:
    sql = query_de_referencia(raiz)

    sql = re.sub(r"^DECLARE inicio .*\n+", "", sql, count=1, flags=re.MULTILINE)
    if "DECLARE" in sql:
        raise ValueError("A query de referência tem um DECLARE que a Execução não sabe tirar.")
    sql = re.sub(r"\binicio\b", INICIO_IDS if ids else INICIO, sql)

    sql = _trocar(
        sql,
        "SELECT intercom_conversation_id, ai_agent_participated, tags\n",
        "SELECT intercom_conversation_id, ai_agent_participated, tags,\n"
        "    subjects, subcategory, fin_ai_agent_resolution_state\n",
    )
    cte_texto = _cte_texto(monitor)
    if cte_texto:
        sql = _trocar(sql, "atributos AS (", cte_texto + "atributos AS (")
    if ids:
        # um NULL (assunto vazio, por exemplo) conta como não passar
        filtros = " AND ".join(f"COALESCE({e}, FALSE)" for e, _ in _expressoes(monitor)) or "TRUE"
        passa_filtros = f"  {filtros} AS passa_filtros,\n"
    else:
        passa_filtros = ""
    sql = _trocar(
        sql,
        "  a.tags,\n  t.transcricao\n",
        "  a.tags,\n"
        "  a.subjects AS assunto,\n"
        "  a.subcategory AS subcategoria,\n"
        "  a.fin_ai_agent_resolution_state AS resolucao_fin,\n"
        + passa_filtros
        + f"  LENGTH(t.transcricao) > {LIMITE_TRANSCRICAO} AS transcricao_cortada,\n"
        f"  LEFT(t.transcricao, {LIMITE_TRANSCRICAO}) AS transcricao\n",
    )
    if ids:
        fim = f"  AND CAST(t.intercom_conversation_id AS STRING) IN ({_lista(normalizar_ids(ids))})\nORDER BY t.created_at"
    else:
        fim = "".join(f"  {linha}\n" for linha in condicoes(monitor)) + "ORDER BY RAND()"
    sql = _trocar(sql, "ORDER BY RAND()\nLIMIT 100", fim)
    return sql.rstrip() + "\n"


def consulta_dos_filtros(tema: str | None = None) -> str:
    """Valores de cada filtro estruturado nos últimos 30 dias, para a entrevista de criação.

    Com tema (expressão regular, em minúsculas), conta só as Conversas em que o
    bot ou um humano escreveu algo que casa com ela, para ver por quais valores o
    tema passa; a linha "total" dá o tamanho do tema e "(vazio)" o que fica sem valor.
    """
    if tema is None:
        do_tema, juntar, vazio = "", "", "WHERE {coluna} IS NOT NULL"
    else:
        do_tema = f"""tema AS (
  SELECT DISTINCT intercom_conversation_id
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
    AND JSON_VALUE(author, '$.type') IN ('bot', 'admin')
    AND part_type NOT IN ('note', 'conversation_summary')
    AND REGEXP_CONTAINS(LOWER(body), {literal(tema)})
),
"""
        juntar = "\n  JOIN tema USING (intercom_conversation_id)"
        vazio = ""

    def valor(coluna: str) -> str:
        return coluna if tema is None else f"IFNULL({coluna}, '(vazio)')"

    total = "\n  UNION ALL SELECT 'total', 'total' FROM conversas" if tema else ""
    return f"""WITH {do_tema}conversas AS (
  SELECT intercom_conversation_id, subjects, subcategory,
    CAST(fin_ai_agent_resolution_state AS STRING) AS resolucao, tags
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`{juntar}
  WHERE updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
    AND ai_agent_participated
),
valores AS (
  SELECT 'assunto' AS filtro, {valor('subjects')} AS valor FROM conversas {vazio.format(coluna='subjects')}
  UNION ALL SELECT 'subcategoria', {valor('subcategory')} FROM conversas {vazio.format(coluna='subcategory')}
  UNION ALL SELECT 'resolucao_fin', {valor('resolucao')} FROM conversas {vazio.format(coluna='resolucao')}
  UNION ALL SELECT 'tags', tag FROM conversas, UNNEST(SPLIT(tags, ', ')) AS tag WHERE tag != ''{total}
),
contagem AS (
  SELECT filtro, valor, COUNT(*) AS conversas FROM valores GROUP BY 1, 2
)
SELECT filtro, valor, conversas FROM contagem
QUALIFY ROW_NUMBER() OVER (PARTITION BY filtro ORDER BY conversas DESC) <= 60
ORDER BY filtro, conversas DESC
"""
