"""Busca de Artigos na Central de Ajuda pela API pública do Zendesk (ADR-0003).

Não precisa de autenticação. A Verificação gera as consultas, lê os Artigos
mais relevantes e cita os que usou como Artigos de referência.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

BASE = "https://ajuda.contaazul.com/api/v2/help_center"
LOCALE = "pt-br"
LIMITE_TEXTO = 20000  # caracteres por Artigo; os maiores passam disso


def _baixar(url: str) -> dict:
    pedido = urllib.request.Request(url, headers={"User-Agent": "monitores-claude", "Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        return json.load(resposta)


class _Texto(HTMLParser):
    BLOCOS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "ul", "ol", "zd-summary-block"}

    def __init__(self):
        super().__init__()
        self.partes: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.partes.append("\n- ")
        elif tag in self.BLOCOS:
            self.partes.append("\n")
        elif tag == "img":
            alt = dict(attrs).get("alt")
            if alt:
                self.partes.append(f"[imagem: {alt}]")

    def handle_endtag(self, tag):
        if tag in self.BLOCOS:
            self.partes.append("\n")

    def handle_data(self, data):
        self.partes.append(data)


def html_para_texto(html: str) -> str:
    leitor = _Texto()
    leitor.feed(html or "")
    texto = "".join(leitor.partes).replace("\xa0", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r" *\n *", "\n", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def _data(artigo: dict) -> str:
    return (artigo.get("edited_at") or artigo.get("updated_at") or "")[:10]


def buscar(consulta: str, quantidade: int = 5, baixar=_baixar) -> list[dict]:
    parametros = urllib.parse.urlencode({"query": consulta, "locale": LOCALE, "per_page": quantidade})
    dados = baixar(f"{BASE}/articles/search.json?{parametros}")
    return [
        {
            "id": artigo["id"],
            "titulo": artigo["title"],
            "link": artigo["html_url"],
            "editado_em": _data(artigo),
            "trecho": html_para_texto(artigo.get("snippet", "")),
        }
        for artigo in dados.get("results", [])[:quantidade]
        if not artigo.get("draft")
    ]


def ler_artigo(artigo_id: int, baixar=_baixar) -> dict:
    artigo = baixar(f"{BASE}/{LOCALE}/articles/{int(artigo_id)}.json")["article"]
    texto = html_para_texto(artigo.get("body", ""))
    return {
        "id": artigo["id"],
        "titulo": artigo["title"],
        "link": artigo["html_url"],
        "editado_em": _data(artigo),
        "texto_cortado": len(texto) > LIMITE_TEXTO,
        "texto": texto[:LIMITE_TEXTO],
    }
