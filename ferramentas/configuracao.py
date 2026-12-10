"""Leitura e validação dos arquivos de Monitor e de Scorecard.

Os dois são Markdown com frontmatter YAML. Os campos estruturados ficam no
frontmatter e os textos longos no corpo: os Critérios de sinalização no
Monitor e a descrição de cada critério no Scorecard.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent

ATENDENTES = ("so_fin", "fin_e_humano", "qualquer")
STATUS = ("ativo", "arquivado")
FILTROS = ("tags", "assunto", "subcategoria", "resolucao_fin", "texto")
NAO_PONTUADO = "nao_pontuado"

# Veredito da Verificação: entra em todo Scorecard como critério crítico implícito (ADR-0002)
CRITERIO_VEREDITO = "Veredito"
VEREDITOS = {
    "Correta": 100.0,
    "Parcialmente correta": 50.0,
    "Incorreta": 0.0,
    "Sem cobertura": None,
}

CAMPOS_MONITOR = {"nome", "scorecard", "atendente", "status", "filtros"}
CAMPOS_SCORECARD = {"nome", "limite_aprovacao", "peso_veredito", "criterios"}
CAMPOS_CRITERIO = {"nome", "peso", "critico", "opcoes"}
CAMPOS_OPCAO = {"rotulo", "valor"}


class ErroDeConfiguracao(Exception):
    def __init__(self, erros: list[str]):
        super().__init__("\n".join(erros))
        self.erros = erros


@dataclass
class Opcao:
    rotulo: str
    valor: float | None  # None quando a opção é "não pontuado"


@dataclass
class Criterio:
    nome: str
    peso: float
    critico: bool
    opcoes: list[Opcao]
    descricao: str

    def opcao(self, rotulo: str) -> Opcao:
        for opcao in self.opcoes:
            if opcao.rotulo == rotulo:
                return opcao
        validas = ", ".join(f'"{o.rotulo}"' for o in self.opcoes)
        raise ValueError(
            f'Opção "{rotulo}" não existe no critério "{self.nome}". Opções: {validas}.'
        )


@dataclass
class Scorecard:
    slug: str
    caminho: Path
    nome: str
    limite_aprovacao: float
    peso_veredito: float
    criterios: list[Criterio]

    def criterio_veredito(self) -> Criterio:
        return Criterio(
            nome=CRITERIO_VEREDITO,
            peso=self.peso_veredito,
            critico=True,
            opcoes=[Opcao(rotulo=r, valor=v) for r, v in VEREDITOS.items()],
            descricao="Veredito da Verificação das respostas do Fin contra a Central de Ajuda.",
        )


@dataclass
class Monitor:
    slug: str
    caminho: Path
    nome: str
    scorecard: str
    atendente: str
    status: str
    filtros: dict[str, list[str]] = field(default_factory=dict)
    criterios_sinalizacao: str = ""


def ler_frontmatter(caminho: Path) -> tuple[dict, str]:
    texto = caminho.read_text(encoding="utf-8")
    partes = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n?(.*)\Z", texto, re.DOTALL)
    if not partes:
        raise ErroDeConfiguracao([f"{caminho.name}: falta o frontmatter entre linhas ---."])
    try:
        dados = yaml.safe_load(partes.group(1)) or {}
    except yaml.YAMLError as erro:
        raise ErroDeConfiguracao([f"{caminho.name}: frontmatter inválido: {erro}"]) from erro
    if not isinstance(dados, dict):
        raise ErroDeConfiguracao([f"{caminho.name}: o frontmatter precisa ser um mapa de campos."])
    return dados, partes.group(2)


def _numero(valor) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _texto(valor) -> bool:
    return isinstance(valor, str) and valor.strip() != ""


def _secoes(corpo: str) -> dict[str, str]:
    """Seções de nível 2 do corpo: título -> texto."""
    secoes: dict[str, str] = {}
    atual = None
    linhas: list[str] = []
    for linha in corpo.splitlines():
        titulo = re.match(r"^##\s+(.+?)\s*$", linha)
        if titulo:
            if atual is not None:
                secoes[atual] = "\n".join(linhas).strip()
            atual, linhas = titulo.group(1), []
        elif atual is not None:
            linhas.append(linha)
    if atual is not None:
        secoes[atual] = "\n".join(linhas).strip()
    return secoes


def carregar_scorecard(caminho: Path) -> Scorecard:
    caminho = Path(caminho)
    nome_arquivo = caminho.name
    dados, corpo = ler_frontmatter(caminho)
    erros: list[str] = []

    for campo in sorted(set(dados) - CAMPOS_SCORECARD):
        erros.append(f"{nome_arquivo}: campo desconhecido: {campo}.")
    if not _texto(dados.get("nome")):
        erros.append(f"{nome_arquivo}: falta o nome.")
    limite = dados.get("limite_aprovacao")
    if not _numero(limite) or not 0 <= limite <= 100:
        erros.append(f"{nome_arquivo}: limite_aprovacao precisa ser um número de 0 a 100.")
    peso_veredito = dados.get("peso_veredito")
    if not _numero(peso_veredito) or not 0 <= peso_veredito <= 100:
        erros.append(f"{nome_arquivo}: peso_veredito precisa ser um número de 0 a 100.")

    criterios_brutos = dados.get("criterios")
    if not isinstance(criterios_brutos, list) or not criterios_brutos:
        erros.append(f"{nome_arquivo}: o Scorecard precisa de pelo menos um critério.")
        criterios_brutos = []

    secoes = _secoes(corpo)
    criterios: list[Criterio] = []
    nomes_vistos: set[str] = set()
    for i, bruto in enumerate(criterios_brutos, start=1):
        if not isinstance(bruto, dict):
            erros.append(f"{nome_arquivo}: o critério {i} precisa ser um mapa de campos.")
            continue
        nome = bruto.get("nome")
        rotulo = f'{nome_arquivo}: critério "{nome}"' if _texto(nome) else f"{nome_arquivo}: critério {i}"
        for campo in sorted(set(bruto) - CAMPOS_CRITERIO):
            erros.append(f"{rotulo}: campo desconhecido: {campo}.")
        if not _texto(nome):
            erros.append(f"{rotulo}: falta o nome.")
        elif nome in nomes_vistos:
            erros.append(f"{rotulo}: nome repetido.")
        elif nome == CRITERIO_VEREDITO:
            erros.append(f'{rotulo}: o nome "{CRITERIO_VEREDITO}" é reservado ao Veredito da Verificação.')
        nomes_vistos.add(nome)

        peso = bruto.get("peso")
        if not _numero(peso) or not 0 <= peso <= 100:
            erros.append(f"{rotulo}: peso precisa ser um número de 0 a 100.")
        critico = bruto.get("critico", False)
        if not isinstance(critico, bool):
            erros.append(f"{rotulo}: critico precisa ser true ou false.")

        opcoes_brutas = bruto.get("opcoes")
        if not isinstance(opcoes_brutas, list) or len(opcoes_brutas) < 2:
            erros.append(f"{rotulo}: precisa de pelo menos 2 opções.")
            opcoes_brutas = opcoes_brutas if isinstance(opcoes_brutas, list) else []
        opcoes: list[Opcao] = []
        rotulos_vistos: set[str] = set()
        for j, opcao in enumerate(opcoes_brutas, start=1):
            if not isinstance(opcao, dict):
                erros.append(f"{rotulo}: a opção {j} precisa ter rotulo e valor.")
                continue
            for campo in sorted(set(opcao) - CAMPOS_OPCAO):
                erros.append(f"{rotulo}: opção {j}: campo desconhecido: {campo}.")
            texto_opcao = opcao.get("rotulo")
            if not _texto(texto_opcao):
                erros.append(f"{rotulo}: a opção {j} não tem rotulo.")
            elif texto_opcao in rotulos_vistos:
                erros.append(f'{rotulo}: opção "{texto_opcao}" repetida.')
            rotulos_vistos.add(texto_opcao)
            valor = opcao.get("valor")
            if valor == NAO_PONTUADO:
                valor_final = None
            elif _numero(valor) and 0 <= valor <= 100:
                valor_final = float(valor)
            else:
                erros.append(
                    f'{rotulo}: a opção "{texto_opcao}" precisa valer de 0 a 100 (%) ou "{NAO_PONTUADO}".'
                )
                valor_final = None
            opcoes.append(Opcao(rotulo=texto_opcao, valor=valor_final))

        if critico is True and opcoes and not any(o.valor == 0 for o in opcoes):
            erros.append(f"{rotulo}: um critério crítico precisa de uma opção que vale 0%, que é a que zera a Nota.")

        descricao = secoes.get(nome, "") if _texto(nome) else ""
        if _texto(nome) and not descricao:
            erros.append(f'{rotulo}: falta a descrição no corpo, numa seção "## {nome}".')

        criterios.append(
            Criterio(
                nome=nome,
                peso=float(peso) if _numero(peso) else 0.0,
                critico=critico is True,
                opcoes=opcoes,
                descricao=descricao,
            )
        )

    if criterios and all(_numero(c.get("peso")) for c in criterios_brutos if isinstance(c, dict)):
        extra = peso_veredito if _numero(peso_veredito) else 0
        if sum(c.peso for c in criterios) + extra <= 0:
            erros.append(f"{nome_arquivo}: a soma dos pesos precisa ser maior que 0.")

    if erros:
        raise ErroDeConfiguracao(erros)
    return Scorecard(
        slug=caminho.stem,
        caminho=caminho,
        nome=dados["nome"],
        limite_aprovacao=float(limite),
        peso_veredito=float(peso_veredito),
        criterios=criterios,
    )


def carregar_monitor(caminho: Path, raiz: Path = RAIZ) -> tuple[Monitor, Scorecard]:
    """Carrega o Monitor e o Scorecard que ele referencia, ou acusa todos os erros."""
    caminho = Path(caminho)
    nome_arquivo = caminho.name
    dados, corpo = ler_frontmatter(caminho)
    erros: list[str] = []

    for campo in sorted(set(dados) - CAMPOS_MONITOR):
        erros.append(f"{nome_arquivo}: campo desconhecido: {campo}.")
    if not _texto(dados.get("nome")):
        erros.append(f"{nome_arquivo}: falta o nome.")
    if dados.get("atendente") not in ATENDENTES:
        erros.append(f"{nome_arquivo}: atendente precisa ser um de: {', '.join(ATENDENTES)}.")
    if dados.get("status") not in STATUS:
        erros.append(
            f"{nome_arquivo}: status inválido: {dados.get('status')!r}. Use um de: {', '.join(STATUS)}."
        )

    filtros = dados.get("filtros") or {}
    if not isinstance(filtros, dict):
        erros.append(f"{nome_arquivo}: filtros precisa ser um mapa de filtro -> lista de valores.")
        filtros = {}
    for chave, valores in filtros.items():
        if chave not in FILTROS:
            erros.append(f"{nome_arquivo}: filtro desconhecido: {chave}. Use um de: {', '.join(FILTROS)}.")
        elif not isinstance(valores, list) or not all(_texto(v) for v in valores):
            erros.append(f"{nome_arquivo}: o filtro {chave} precisa ser uma lista de textos.")
        elif chave == "texto":
            for valor in valores:
                try:
                    re.compile(valor)
                except re.error as erro:
                    erros.append(f"{nome_arquivo}: filtro texto: expressão inválida {valor!r}: {erro}.")

    if not corpo.strip():
        erros.append(f"{nome_arquivo}: faltam os Critérios de sinalização no corpo.")

    scorecard = None
    referencia = dados.get("scorecard")
    if not _texto(referencia):
        erros.append(f"{nome_arquivo}: falta a referência ao Scorecard.")
    else:
        caminho_scorecard = Path(raiz) / "scorecards" / f"{referencia}.md"
        if not caminho_scorecard.is_file():
            erros.append(f"{nome_arquivo}: Scorecard referenciado não existe: scorecards/{referencia}.md.")
        else:
            try:
                scorecard = carregar_scorecard(caminho_scorecard)
            except ErroDeConfiguracao as erro:
                erros.extend(erro.erros)

    if erros:
        raise ErroDeConfiguracao(erros)
    monitor = Monitor(
        slug=caminho.stem,
        caminho=caminho,
        nome=dados["nome"],
        scorecard=referencia,
        atendente=dados["atendente"],
        status=dados["status"],
        filtros={k: list(v) for k, v in filtros.items() if v},
        criterios_sinalizacao=corpo.strip(),
    )
    return monitor, scorecard


def validar_tudo(raiz: Path = RAIZ) -> list[str]:
    """Valida todos os Scorecards e Monitores do repositório e devolve os erros."""
    raiz = Path(raiz)
    erros: list[str] = []
    for caminho in sorted((raiz / "scorecards").glob("*.md")):
        try:
            carregar_scorecard(caminho)
        except ErroDeConfiguracao as erro:
            erros.extend(erro.erros)
    for caminho in sorted((raiz / "monitores").glob("*.md")):
        try:
            carregar_monitor(caminho, raiz)
        except ErroDeConfiguracao as erro:
            # erros do Scorecard já foram acusados acima
            erros.extend(e for e in erro.erros if e.startswith(caminho.name))
    return erros
