"""Etapas locais de uma Execução: preparar, registrar a consulta, acompanhar e gravar a planilha.

O julgamento das Conversas é feito pelo Claude da sessão (skill executar-monitor).
Cada subagente grava um lote em <pasta>/lote-*.json, neste formato:

    {"conversas": [
      {"posicao": 0,
       "intercom_conversation_id": "215477117903509",
       "link": "https://app.intercom.com/...",
       "tipo_conversa": "so_fin",
       "sinalizada": true,
       "justificativa_sinalizacao": "...",
       "criterios": [{"criterio": "...", "opcao": "...", "justificativa": "..."}],
       "verificacao": {"veredito": "Correta", "justificativa": "...",
                       "artigos": [{"titulo": "...", "link": "...", "editado_em": "2026-11-10"}]},
       "contradicao": {"houve": false, "trechos": ""}}
    ]}

As não sinalizadas levam "criterios": [] e não têm verificacao nem contradicao.
No teste por IDs, cada Conversa leva também "passa_filtros", copiado da consulta.

"posicao" é a linha da Conversa no resultado da consulta, que vem em ordem
aleatória. As sinalizadas entram na planilha pela ordem da posição, até o alvo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

from .configuracao import RAIZ, VEREDITOS, Monitor, Scorecard, carregar_monitor
from .consulta import montar_consulta, normalizar_ids
from .nota import calcular_nota

FUSO = ZoneInfo("America/Sao_Paulo")
PASTA_EXECUCOES = ".execucoes"
CAUSAS = (
    "Artigo desatualizado",
    "Artigo faltando",
    "Fin interpretou mal o artigo",
    "Humano contradisse o Fin",
    "Verificação errou",
    "Outro",
)
VEREDITOS_DA_FILA = ("Parcialmente correta", "Incorreta")
MODOS = ("execucao", "amostra", "ids")
TESTE_SINALIZADAS = 10  # o teste sorteado mostra 10 sinalizadas...
TESTE_NAO_SINALIZADAS = 5  # ...e até 5 não sinalizadas, para conferir a sinalização


class ErroDeExecucao(Exception):
    pass


def versao_da_configuracao(monitor: Monitor, scorecard: Scorecard, raiz: Path = RAIZ) -> str:
    """Último commit que mexeu no Monitor ou no Scorecard, e se há alterações fora do git."""
    arquivos = [str(monitor.caminho), str(scorecard.caminho)]

    def git(*args: str) -> str:
        resultado = subprocess.run(
            ["git", "-C", str(raiz), *args], capture_output=True, text=True, encoding="utf-8"
        )
        return resultado.stdout.strip() if resultado.returncode == 0 else ""

    commit = git("log", "-1", "--format=%h", "--", *arquivos)
    alterado = git("status", "--porcelain", "--", *arquivos)
    if not commit:
        return "não versionada"
    return f"{commit} + alterações locais" if alterado else commit


def preparar(
    caminho_monitor: Path,
    alvo: int = 100,
    destino: Path | None = None,
    agora: datetime | None = None,
    raiz: Path = RAIZ,
    modo: str = "execucao",
    ids: list[str] | None = None,
) -> Path:
    """modo: execucao, amostra (teste sorteado) ou ids (teste com IDs informados).

    O teste aceita Monitor de qualquer status, porque é usado antes de ativar,
    e não gera planilha: a pasta é descartada no fim (descartar_teste).
    """
    if modo not in MODOS:
        raise ErroDeExecucao(f'Modo "{modo}" não existe. Use um de: {", ".join(MODOS)}.')
    if (modo == "ids") != bool(ids):
        raise ErroDeExecucao("Informe IDs de Conversa só no teste por IDs, e nele pelo menos um.")
    monitor, scorecard = carregar_monitor(Path(caminho_monitor), raiz)
    if modo == "execucao" and monitor.status != "ativo":
        raise ErroDeExecucao(
            f'O Monitor "{monitor.nome}" está {monitor.status} e não pode ser executado.'
        )
    if modo == "amostra":
        alvo = TESTE_SINALIZADAS
    if alvo < 1:
        raise ErroDeExecucao("O alvo de Conversas sinalizadas precisa ser pelo menos 1.")
    try:
        ids = normalizar_ids(ids) if ids else None
        consulta = montar_consulta(monitor, raiz, ids=ids)
    except ValueError as erro:
        raise ErroDeExecucao(str(erro)) from erro
    if ids:
        alvo = len(ids)

    agora = agora or datetime.now(FUSO)
    carimbo = agora.strftime("%Y-%m-%d-%H%M")
    destino = Path(destino) if destino else Path.cwd()
    prefixo = "" if modo == "execucao" else "teste-"
    pasta = destino / PASTA_EXECUCOES / f"{prefixo}{monitor.slug}-{carimbo}"
    pasta.mkdir(parents=True, exist_ok=False)

    (pasta / "consulta.sql").write_text(consulta, encoding="utf-8")
    dados = {
        "raiz": str(Path(raiz).resolve()),
        "monitor": str(Path(monitor.caminho).resolve()),
        "modo": modo,
        "ids": ids,
        "data_hora": agora.isoformat(timespec="minutes"),
        "carimbo": carimbo,
        "alvo": alvo,
        "versao": versao_da_configuracao(monitor, scorecard, raiz),
        "job_id": None,
        "local": None,
        "candidatas": None,
    }
    _gravar(pasta, dados)
    return pasta


def _ler(pasta: Path) -> dict:
    return json.loads((Path(pasta) / "execucao.json").read_text(encoding="utf-8"))


def _gravar(pasta: Path, dados: dict) -> None:
    (Path(pasta) / "execucao.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def registrar(pasta: Path, job_id: str, local: str, candidatas: int) -> dict:
    dados = _ler(pasta)
    dados.update(job_id=job_id, local=local, candidatas=candidatas)
    _gravar(pasta, dados)
    return dados


def ler_julgamentos(pasta: Path, scorecard: Scorecard) -> list[dict]:
    """Lê os lotes, confere o formato e devolve as Conversas julgadas pela posição."""
    julgadas: dict[int, dict] = {}
    nomes = {c.nome: c for c in scorecard.criterios}
    for arquivo in sorted(Path(pasta).glob("lote-*.json")):
        try:
            lote = json.loads(arquivo.read_text(encoding="utf-8"))
        except json.JSONDecodeError as erro:
            raise ErroDeExecucao(f"{arquivo.name}: JSON inválido: {erro}") from erro
        for conversa in lote.get("conversas", []):
            posicao = conversa.get("posicao")
            if not isinstance(posicao, int):
                raise ErroDeExecucao(f"{arquivo.name}: Conversa sem posição: {conversa.get('intercom_conversation_id')}")
            if posicao in julgadas:
                raise ErroDeExecucao(f"{arquivo.name}: posição {posicao} julgada duas vezes.")
            for campo in ("intercom_conversation_id", "link", "tipo_conversa", "sinalizada"):
                if campo not in conversa:
                    raise ErroDeExecucao(f"{arquivo.name}: posição {posicao}: falta {campo}.")
            if conversa["sinalizada"]:
                escolhas = {c.get("criterio"): c.get("opcao") for c in conversa.get("criterios", [])}
                try:
                    for nome, rotulo in escolhas.items():
                        if nome not in nomes:
                            raise ValueError(f'critério "{nome}" não existe no Scorecard.')
                        nomes[nome].opcao(rotulo)
                    if set(escolhas) != set(nomes):
                        faltam = ", ".join(sorted(set(nomes) - set(escolhas)))
                        raise ValueError(f"faltam critérios: {faltam}.")
                    _conferir_verificacao(conversa)
                except ValueError as erro:
                    raise ErroDeExecucao(f"{arquivo.name}: posição {posicao}: {erro}") from erro
            julgadas[posicao] = conversa
    return [julgadas[p] for p in sorted(julgadas)]


def _conferir_verificacao(conversa: dict) -> None:
    verificacao = conversa.get("verificacao")
    if not isinstance(verificacao, dict):
        raise ValueError("falta a verificacao.")
    veredito = verificacao.get("veredito")
    if veredito not in VEREDITOS:
        raise ValueError(f'Veredito "{veredito}" não existe. Use um de: {", ".join(VEREDITOS)}.')
    if not str(verificacao.get("justificativa", "")).strip():
        raise ValueError("falta a justificativa do Veredito.")
    artigos = verificacao.get("artigos")
    if not isinstance(artigos, list) or not all(
        isinstance(a, dict) and a.get("titulo") and a.get("link") for a in artigos
    ):
        raise ValueError("artigos precisa ser uma lista com titulo e link.")
    if veredito != "Sem cobertura" and not artigos:
        raise ValueError(f"um Veredito {veredito} precisa de pelo menos um Artigo de referência.")

    contradicao = conversa.get("contradicao")
    if not isinstance(contradicao, dict) or not isinstance(contradicao.get("houve"), bool):
        raise ValueError("falta contradicao.houve (true ou false).")
    if contradicao["houve"]:
        if conversa["tipo_conversa"] != "fin_e_humano":
            raise ValueError("só há Contradição em Conversa com Fin e humano.")
        if not str(contradicao.get("trechos", "")).strip():
            raise ValueError("uma Contradição precisa dos trechos.")


def _artigos_em_texto(artigos: list[dict]) -> str:
    linhas = []
    for artigo in artigos:
        editado = f" (editado em {artigo['editado_em']})" if artigo.get("editado_em") else ""
        linhas.append(f"{artigo['titulo']}{editado}: {artigo['link']}")
    return "\n".join(linhas)


def situacao(pasta: Path) -> dict:
    dados = _ler(pasta)
    _, scorecard = carregar_monitor(Path(dados["monitor"]), Path(dados["raiz"]))
    julgadas = ler_julgamentos(pasta, scorecard)
    posicoes = {c["posicao"] for c in julgadas}
    proxima = max(posicoes) + 1 if posicoes else 0
    sinalizadas = sum(1 for c in julgadas if c["sinalizada"])
    candidatas = dados.get("candidatas")
    if dados.get("modo") == "ids":
        # no teste por IDs, todas as candidatas são julgadas
        faltam = max((dados["alvo"] if candidatas is None else candidatas) - len(julgadas), 0)
    else:
        faltam = max(dados["alvo"] - sinalizadas, 0)
    return {
        "alvo": dados["alvo"],
        "candidatas": candidatas,
        "julgadas": len(julgadas),
        "sinalizadas": sinalizadas,
        "faltam": faltam,
        "proxima_posicao": proxima,
        "lacunas": sorted(set(range(proxima)) - posicoes),
        "esgotou": candidatas is not None and len(julgadas) >= candidatas,
    }


def _linha_de_conversa(conversa: dict, resultado, dados: dict, data_execucao: str) -> dict:
    verificacao = conversa["verificacao"]
    contradicao = conversa["contradicao"]
    justificativa = verificacao["justificativa"]
    if contradicao["houve"] and verificacao["veredito"] != "Incorreta":
        justificativa = (
            f"Incorreta por Contradição. Pela Central de Ajuda, seria {verificacao['veredito']}: "
            f"{justificativa}"
        )
    return {
        "ID da Conversa": str(conversa["intercom_conversation_id"]),
        "Link": conversa["link"],
        "Tipo de Conversa": "Só Fin" if conversa["tipo_conversa"] == "so_fin" else "Fin e humano",
        "Data da Execução": data_execucao,
        "Versão da configuração": dados["versao"],
        "Nota": None if resultado.nota is None else resultado.nota / 100,
        "Aprovada": {True: "Sim", False: "Não", None: "Não pontuada"}[resultado.aprovada],
        "Veredito": resultado.veredito,
        "Justificativa do Veredito": justificativa,
        "Artigos de referência": _artigos_em_texto(verificacao["artigos"]),
        "Contradição": "Sim" if contradicao["houve"] else "Não",
        "Trechos da Contradição": contradicao.get("trechos", "") if contradicao["houve"] else "",
        "Por que foi sinalizada": conversa.get("justificativa_sinalizacao", ""),
    }


def _formatar(aba, cabecalho: list[str], larguras: dict[str, int]) -> None:
    for celula in aba[1]:
        celula.font = Font(bold=True)
    for i, coluna in enumerate(cabecalho, start=1):
        aba.column_dimensions[get_column_letter(i)].width = larguras.get(coluna, 60)
    for linha in aba.iter_rows(min_row=2):
        for celula in linha:
            coluna = cabecalho[celula.column - 1]
            if coluna == "Link" and celula.value:
                celula.hyperlink = celula.value
                celula.style = "Hyperlink"
            elif coluna == "Nota":
                celula.number_format = "0.0%"
            if larguras.get(coluna, 60) >= 40:
                celula.alignment = Alignment(wrap_text=True, vertical="top")
    aba.freeze_panes = "B2"


LARGURAS = {
    "ID da Conversa": 18, "Link": 20, "Tipo de Conversa": 14, "Data da Execução": 17,
    "Versão da configuração": 22, "Nota": 8, "Aprovada": 10, "Veredito": 20,
    "Contradição": 12, "Veredito revisado": 20, "Causa": 28, "Revisor": 20,
}


def _avaliar(conversa: dict, scorecard: Scorecard):
    """Critérios da Conversa sinalizada, pelo nome, e o resultado da Nota."""
    avaliacao = {c["criterio"]: c for c in conversa.get("criterios", [])}
    resultado = calcular_nota(
        scorecard,
        {n: a["opcao"] for n, a in avaliacao.items()},
        veredito=conversa["verificacao"]["veredito"],
        contradicao=conversa["contradicao"]["houve"],
    )
    return avaliacao, resultado


def _teste(pasta: Path) -> dict:
    dados = _ler(pasta)
    if dados.get("modo", "execucao") == "execucao":
        raise ErroDeExecucao(f"{Path(pasta).name} é uma Execução, não um teste.")
    return dados


def resultado_do_teste(pasta: Path) -> dict:
    """O que o teste mostra à pessoa, uma entrada por Conversa.

    Amostra: as primeiras 10 sinalizadas e até 5 não sinalizadas, pela posição.
    IDs: todas as encontradas, e a lista das que a consulta não achou.
    """
    pasta = Path(pasta)
    dados = _teste(pasta)
    monitor, scorecard = carregar_monitor(Path(dados["monitor"]), Path(dados["raiz"]))
    julgadas = ler_julgamentos(pasta, scorecard)
    if dados["modo"] == "amostra":
        sinalizadas = [c for c in julgadas if c["sinalizada"]][:TESTE_SINALIZADAS]
        nao = [c for c in julgadas if not c["sinalizada"]][:TESTE_NAO_SINALIZADAS]
        mostradas = sorted(sinalizadas + nao, key=lambda c: c["posicao"])
    else:
        mostradas = julgadas

    conversas = []
    for conversa in mostradas:
        item = {
            "id": str(conversa["intercom_conversation_id"]),
            "link": conversa["link"],
            "tipo": "Só Fin" if conversa["tipo_conversa"] == "so_fin" else "Fin e humano",
            "sinalizada": conversa["sinalizada"],
            "por_que": conversa.get("justificativa_sinalizacao", ""),
        }
        if "passa_filtros" in conversa:
            item["passa_filtros"] = conversa["passa_filtros"]
        if conversa["sinalizada"]:
            avaliacao, resultado = _avaliar(conversa, scorecard)
            verificacao, contradicao = conversa["verificacao"], conversa["contradicao"]
            item.update(
                nota=None if resultado.nota is None else round(resultado.nota, 1),
                aprovada=resultado.aprovada,
                zerada_por=resultado.zerada_por,
                veredito=resultado.veredito,
                veredito_da_verificacao=verificacao["veredito"],
                justificativa_do_veredito=verificacao["justificativa"],
                artigos=_artigos_em_texto(verificacao["artigos"]),
                contradicao=contradicao["houve"],
                trechos=contradicao.get("trechos", "") if contradicao["houve"] else "",
                criterios=[
                    {"criterio": c.nome, "opcao": avaliacao[c.nome]["opcao"],
                     "justificativa": avaliacao[c.nome].get("justificativa", "")}
                    for c in scorecard.criterios
                ],
            )
        conversas.append(item)

    resultado = {
        "monitor": monitor.nome,
        "modo": dados["modo"],
        "candidatas": dados.get("candidatas"),
        "julgadas": len(julgadas),
        "sinalizadas": sum(1 for c in julgadas if c["sinalizada"]),
        "conversas": conversas,
    }
    if dados["modo"] == "ids":
        achadas = {str(c["intercom_conversation_id"]) for c in julgadas}
        resultado["nao_encontradas"] = [i for i in dados["ids"] if i not in achadas]
    return resultado


def descartar_teste(pasta: Path) -> None:
    """Apaga a pasta de trabalho do teste. Recusa apagar a de uma Execução."""
    pasta = Path(pasta)
    _teste(pasta)
    if pasta.resolve().parent.name != PASTA_EXECUCOES:
        raise ErroDeExecucao(f"{pasta} não está em {PASTA_EXECUCOES}/.")
    shutil.rmtree(pasta)


def gerar_planilha(pasta: Path, destino: Path | None = None) -> tuple[Path, dict]:
    pasta = Path(pasta)
    dados = _ler(pasta)
    if dados.get("modo", "execucao") != "execucao":
        raise ErroDeExecucao("O teste não gera planilha. Use resultado-teste.")
    monitor, scorecard = carregar_monitor(Path(dados["monitor"]), Path(dados["raiz"]))
    julgadas = ler_julgamentos(pasta, scorecard)
    sinalizadas = [c for c in julgadas if c["sinalizada"]][: dados["alvo"]]
    data_execucao = datetime.fromisoformat(dados["data_hora"]).strftime("%d/%m/%Y %H:%M")

    livro = Workbook()
    execucoes = livro.active
    execucoes.title = "Execuções"
    fila = livro.create_sheet("Fila de revisão")

    colunas_criterios = []
    for criterio in scorecard.criterios:
        colunas_criterios += [f"{criterio.nome}: opção", f"{criterio.nome}: justificativa"]
    linhas = []
    resultados = []
    for conversa in sinalizadas:
        avaliacao, resultado = _avaliar(conversa, scorecard)
        resultados.append(resultado)
        linha = _linha_de_conversa(conversa, resultado, dados, data_execucao)
        for criterio in scorecard.criterios:
            linha[f"{criterio.nome}: opção"] = avaliacao[criterio.nome]["opcao"]
            linha[f"{criterio.nome}: justificativa"] = avaliacao[criterio.nome].get("justificativa", "")
        linhas.append(linha)

    cabecalho = [
        "ID da Conversa", "Link", "Tipo de Conversa", "Data da Execução", "Versão da configuração",
        "Nota", "Aprovada", "Veredito", "Justificativa do Veredito", "Artigos de referência",
        "Contradição", "Trechos da Contradição", "Por que foi sinalizada",
    ] + colunas_criterios
    execucoes.append(cabecalho)
    for linha in linhas:
        execucoes.append([linha[c] for c in cabecalho])
    _formatar(execucoes, cabecalho, LARGURAS)

    cabecalho_fila = [
        "ID da Conversa", "Link", "Tipo de Conversa", "Nota", "Veredito", "Justificativa do Veredito",
        "Artigos de referência", "Contradição", "Trechos da Contradição",
        "Veredito revisado", "Causa", "Revisor",
    ]
    fila.append(cabecalho_fila)
    na_fila = [l for l in linhas if l["Veredito"] in VEREDITOS_DA_FILA]
    for linha in na_fila:
        fila.append([linha.get(c, "") for c in cabecalho_fila])
    _formatar(fila, cabecalho_fila, LARGURAS)
    # A Fila não tem limite: toda Parcialmente correta e Incorreta entra, e as
    # listas cobrem exatamente as linhas dela.
    for coluna, opcoes in (("Veredito revisado", VEREDITOS), ("Causa", CAUSAS)):
        if not na_fila:
            break
        letra = get_column_letter(cabecalho_fila.index(coluna) + 1)
        lista = DataValidation(type="list", formula1='"' + ",".join(opcoes) + '"', allow_blank=True)
        lista.error = "Escolha um valor da lista."
        lista.showErrorMessage = True
        fila.add_data_validation(lista)
        lista.add(f"{letra}2:{letra}{len(na_fila) + 1}")

    destino = Path(destino) if destino else Path.cwd()
    arquivo = destino / f"{monitor.slug}-{dados['carimbo']}.xlsx"
    livro.save(arquivo)

    pontuadas = [r for r in resultados if r.nota is not None]
    resumo = {
        "planilha": str(arquivo),
        "candidatas": dados.get("candidatas"),
        "julgadas": len(julgadas),
        "sinalizadas_na_planilha": len(sinalizadas),
        "aprovadas": sum(1 for r in pontuadas if r.aprovada),
        "nota_media": round(sum(r.nota for r in pontuadas) / len(pontuadas), 1) if pontuadas else None,
        "zeradas_por_critico": sum(1 for r in pontuadas if r.zerada_por),
        "vereditos": {v: sum(1 for r in resultados if r.veredito == v) for v in VEREDITOS},
        "contradicoes": sum(1 for c in sinalizadas if c["contradicao"]["houve"]),
        "fila_de_revisao": len(na_fila),
    }
    return arquivo, resumo
