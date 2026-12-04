"""Cálculo da Nota de uma Conversa num Scorecard, como no Fin.

- A Nota é a média das opções escolhidas, ponderada pelos pesos (os pesos são
  relativos: 60/30/10 e 6/3/1 dão a mesma Nota).
- Critério com opção "não pontuado" fica fora da conta, e o peso dele também.
- Critério crítico com a opção de 0% zera a Nota.
- A Conversa é aprovada quando a Nota atinge o limite de aprovação.
"""

from __future__ import annotations

from dataclasses import dataclass

from .configuracao import Scorecard


@dataclass
class ResultadoNota:
    nota: float | None  # de 0 a 100; None quando nenhum critério foi pontuado
    aprovada: bool | None
    zerada_por: str | None  # nome do critério crítico que zerou a Nota


def calcular_nota(scorecard: Scorecard, escolhas: dict[str, str]) -> ResultadoNota:
    """escolhas: nome do critério -> rótulo da opção escolhida."""
    faltando = [c.nome for c in scorecard.criterios if c.nome not in escolhas]
    if faltando:
        raise ValueError(f"Faltam critérios na avaliação: {', '.join(faltando)}.")
    sobrando = sorted(set(escolhas) - {c.nome for c in scorecard.criterios})
    if sobrando:
        raise ValueError(f"Critérios que não existem no Scorecard: {', '.join(sobrando)}.")

    soma = 0.0
    pesos = 0.0
    for criterio in scorecard.criterios:
        opcao = criterio.opcao(escolhas[criterio.nome])
        if criterio.critico and opcao.valor == 0:
            return ResultadoNota(nota=0.0, aprovada=False, zerada_por=criterio.nome)
        if opcao.valor is None:
            continue
        soma += opcao.valor * criterio.peso
        pesos += criterio.peso

    if pesos == 0:
        return ResultadoNota(nota=None, aprovada=None, zerada_por=None)
    nota = soma / pesos
    return ResultadoNota(nota=nota, aprovada=nota >= scorecard.limite_aprovacao, zerada_por=None)
