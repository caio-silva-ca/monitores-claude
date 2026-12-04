"""Linha de comando: python -m ferramentas <comando>."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .central import buscar, ler_artigo
from .configuracao import RAIZ, ErroDeConfiguracao, validar_tudo
from .execucao import ErroDeExecucao, gerar_planilha, preparar, registrar, situacao


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(prog="python -m ferramentas")
    comandos = parser.add_subparsers(dest="comando", required=True)

    comandos.add_parser("validar", help="valida todos os Monitores e Scorecards")

    p = comandos.add_parser("preparar", help="valida o Monitor e cria a pasta da Execução")
    p.add_argument("monitor", type=Path)
    p.add_argument("--alvo", type=int, default=100, help="Conversas sinalizadas a juntar (padrão 100)")

    p = comandos.add_parser("registrar", help="guarda o job da consulta das candidatas")
    p.add_argument("pasta", type=Path)
    p.add_argument("--job-id", required=True)
    p.add_argument("--local", default="US")
    p.add_argument("--candidatas", type=int, required=True)

    p = comandos.add_parser("situacao", help="quantas Conversas já foram julgadas e sinalizadas")
    p.add_argument("pasta", type=Path)

    p = comandos.add_parser("planilha", help="calcula as Notas e grava o .xlsx")
    p.add_argument("pasta", type=Path)

    p = comandos.add_parser("buscar-artigos", help="busca Artigos na Central de Ajuda")
    p.add_argument("consulta")
    p.add_argument("--quantidade", type=int, default=5)

    p = comandos.add_parser("artigo", help="lê um Artigo da Central de Ajuda pelo id")
    p.add_argument("id", type=int)

    args = parser.parse_args(argv)
    try:
        if args.comando == "validar":
            erros = validar_tudo(RAIZ)
            if erros:
                print("Configuração inválida:", file=sys.stderr)
                for erro in erros:
                    print(f"- {erro}", file=sys.stderr)
                return 1
            print("Monitores e Scorecards válidos.")
        elif args.comando == "preparar":
            pasta = preparar(args.monitor, alvo=args.alvo)
            print(json.dumps({"pasta": str(pasta), "consulta": str(pasta / "consulta.sql")}, ensure_ascii=False))
        elif args.comando == "registrar":
            dados = registrar(args.pasta, args.job_id, args.local, args.candidatas)
            print(json.dumps(dados, ensure_ascii=False))
        elif args.comando == "situacao":
            print(json.dumps(situacao(args.pasta), ensure_ascii=False))
        elif args.comando == "planilha":
            _, resumo = gerar_planilha(args.pasta)
            print(json.dumps(resumo, ensure_ascii=False))
        elif args.comando == "buscar-artigos":
            print(json.dumps(buscar(args.consulta, args.quantidade), ensure_ascii=False, indent=1))
        elif args.comando == "artigo":
            print(json.dumps(ler_artigo(args.id), ensure_ascii=False, indent=1))
    except ErroDeConfiguracao as erro:
        print("Configuração inválida:", file=sys.stderr)
        for linha in erro.erros:
            print(f"- {linha}", file=sys.stderr)
        return 1
    except ErroDeExecucao as erro:
        print(f"Execução recusada: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
