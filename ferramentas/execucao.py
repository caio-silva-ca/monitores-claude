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
       "criterios": [{"criterio": "...", "opcao": "...", "justificativa": "..."}]}
    ]}

"posicao" é a linha da Conversa no resultado da consulta, que vem em ordem
aleatória. As sinalizadas entram na planilha pela ordem da posição, até o alvo.
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .configuracao import RAIZ, Monitor, Scorecard, carregar_monitor
from .consulta import montar_consulta
from .nota import calcular_nota

FUSO = ZoneInfo("America/Sao_Paulo")
PASTA_EXECUCOES = ".execucoes"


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
) -> Path:
    monitor, scorecard = carregar_monitor(Path(caminho_monitor), raiz)
    if monitor.status != "ativo":
        raise ErroDeExecucao(
            f'O Monitor "{monitor.nome}" está {monitor.status} e não pode ser executado.'
        )
    if alvo < 1:
        raise ErroDeExecucao("O alvo de Conversas sinalizadas precisa ser pelo menos 1.")

    agora = agora or datetime.now(FUSO)
    carimbo = agora.strftime("%Y-%m-%d-%H%M")
    destino = Path(destino) if destino else Path.cwd()
    pasta = destino / PASTA_EXECUCOES / f"{monitor.slug}-{carimbo}"
    pasta.mkdir(parents=True, exist_ok=False)

    (pasta / "consulta.sql").write_text(montar_consulta(monitor, raiz), encoding="utf-8")
    dados = {
        "raiz": str(Path(raiz).resolve()),
        "monitor": str(Path(monitor.caminho).resolve()),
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
                except ValueError as erro:
                    raise ErroDeExecucao(f"{arquivo.name}: posição {posicao}: {erro}") from erro
            julgadas[posicao] = conversa
    return [julgadas[p] for p in sorted(julgadas)]


def situacao(pasta: Path) -> dict:
    dados = _ler(pasta)
    _, scorecard = carregar_monitor(Path(dados["monitor"]), Path(dados["raiz"]))
    julgadas = ler_julgamentos(pasta, scorecard)
    posicoes = {c["posicao"] for c in julgadas}
    proxima = max(posicoes) + 1 if posicoes else 0
    sinalizadas = sum(1 for c in julgadas if c["sinalizada"])
    candidatas = dados.get("candidatas")
    return {
        "alvo": dados["alvo"],
        "candidatas": candidatas,
        "julgadas": len(julgadas),
        "sinalizadas": sinalizadas,
        "faltam": max(dados["alvo"] - sinalizadas, 0),
        "proxima_posicao": proxima,
        "lacunas": sorted(set(range(proxima)) - posicoes),
        "esgotou": candidatas is not None and len(julgadas) >= candidatas,
    }


def gerar_planilha(pasta: Path, destino: Path | None = None) -> tuple[Path, dict]:
    pasta = Path(pasta)
    dados = _ler(pasta)
    monitor, scorecard = carregar_monitor(Path(dados["monitor"]), Path(dados["raiz"]))
    julgadas = ler_julgamentos(pasta, scorecard)
    sinalizadas = [c for c in julgadas if c["sinalizada"]][: dados["alvo"]]

    livro = Workbook()
    aba = livro.active
    aba.title = "Execuções"
    cabecalho = [
        "ID da Conversa",
        "Link",
        "Tipo de Conversa",
        "Data da Execução",
        "Versão da configuração",
        "Nota",
        "Aprovada",
        "Por que foi sinalizada",
    ]
    for criterio in scorecard.criterios:
        cabecalho += [f"{criterio.nome}: opção", f"{criterio.nome}: justificativa"]
    aba.append(cabecalho)
    for celula in aba[1]:
        celula.font = Font(bold=True)

    data_execucao = datetime.fromisoformat(dados["data_hora"]).strftime("%d/%m/%Y %H:%M")
    notas = []
    for conversa in sinalizadas:
        avaliacao = {c["criterio"]: c for c in conversa.get("criterios", [])}
        resultado = calcular_nota(scorecard, {n: a["opcao"] for n, a in avaliacao.items()})
        if resultado.nota is not None:
            notas.append(resultado)
        linha = [
            str(conversa["intercom_conversation_id"]),
            conversa["link"],
            "Só Fin" if conversa["tipo_conversa"] == "so_fin" else "Fin e humano",
            data_execucao,
            dados["versao"],
            None if resultado.nota is None else resultado.nota / 100,
            {True: "Sim", False: "Não", None: "Não pontuada"}[resultado.aprovada],
            conversa.get("justificativa_sinalizacao", ""),
        ]
        for criterio in scorecard.criterios:
            linha += [avaliacao[criterio.nome]["opcao"], avaliacao[criterio.nome].get("justificativa", "")]
        aba.append(linha)
        atual = aba.max_row
        aba.cell(atual, 2).hyperlink = conversa["link"]
        aba.cell(atual, 2).style = "Hyperlink"
        aba.cell(atual, 6).number_format = "0.0%"

    larguras = [18, 20, 14, 17, 22, 8, 10, 60] + [22, 60] * len(scorecard.criterios)
    for i, largura in enumerate(larguras, start=1):
        aba.column_dimensions[get_column_letter(i)].width = largura
    aba.freeze_panes = "B2"

    destino = Path(destino) if destino else Path.cwd()
    arquivo = destino / f"{monitor.slug}-{dados['carimbo']}.xlsx"
    livro.save(arquivo)

    resumo = {
        "planilha": str(arquivo),
        "candidatas": dados.get("candidatas"),
        "julgadas": len(julgadas),
        "sinalizadas_na_planilha": len(sinalizadas),
        "aprovadas": sum(1 for r in notas if r.aprovada),
        "nota_media": round(sum(r.nota for r in notas) / len(notas), 1) if notas else None,
        "zeradas_por_critico": sum(1 for r in notas if r.zerada_por),
    }
    return arquivo, resumo
