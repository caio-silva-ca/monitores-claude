"""Cálculo da Nota de uma Conversa num Scorecard, como no Fin.

- A Nota é a média das opções escolhidas, ponderada pelos pesos (os pesos são
  relativos: 60/30/10 e 6/3/1 dão a mesma Nota).
- Critério com opção "não pontuado" fica fora da conta, e o peso dele também.
- Critério crítico com a opção de 0% zera a Nota.
- O Veredito da Verificação entra como critério crítico implícito, com o peso
  peso_veredito do Scorecard: Correta 100%, Parcialmente correta 50%,
  Incorreta 0% (zera a Nota) e Sem cobertura não pontuado (ADR-0002).
- Com Contradição, o Veredito é Incorreta, seja qual for o da Verificação.
- A Conversa é aprovada quando a Nota atinge o limite de aprovação.
"""

from __future__ import annotations

from dataclasses import dataclass

from .configuracao import CRITERIO_VEREDITO, VEREDITOS, Scorecard


@dataclass
class ResultadoNota:
    nota: float | None  # de 0 a 100; None quando nenhum critério foi pontuado
    aprovada: bool | None
    zerada_por: str | None  # nome do critério crítico que zerou a Nota
    veredito: str  # Veredito final, já com a Contradição aplicada


def veredito_final(veredito: str, contradicao: bool) -> str:
    if veredito not in VEREDITOS:
        raise ValueError(f'Veredito "{veredito}" não existe. Use um de: {", ".join(VEREDITOS)}.')
    return "Incorreta" if contradicao else veredito


def calcular_nota(
    scorecard: Scorecard, escolhas: dict[str, str], veredito: str, contradicao: bool = False
) -> ResultadoNota:
    """escolhas: nome do critério -> rótulo da opção escolhida, sem o Veredito."""
    faltando = [c.nome for c in scorecard.criterios if c.nome not in escolhas]
    if faltando:
        raise ValueError(f"Faltam critérios na avaliação: {', '.join(faltando)}.")
    sobrando = sorted(set(escolhas) - {c.nome for c in scorecard.criterios})
    if sobrando:
        raise ValueError(f"Critérios que não existem no Scorecard: {', '.join(sobrando)}.")

    final = veredito_final(veredito, contradicao)
    avaliacao = [(c, c.opcao(escolhas[c.nome])) for c in scorecard.criterios]
    criterio_veredito = scorecard.criterio_veredito()
    avaliacao.append((criterio_veredito, criterio_veredito.opcao(final)))

    soma = 0.0
    pesos = 0.0
    for criterio, opcao in avaliacao:
        if criterio.critico and opcao.valor == 0:
            return ResultadoNota(nota=0.0, aprovada=False, zerada_por=criterio.nome, veredito=final)
        if opcao.valor is None:
            continue
        soma += opcao.valor * criterio.peso
        pesos += criterio.peso

    if pesos == 0:
        return ResultadoNota(nota=None, aprovada=None, zerada_por=None, veredito=final)
    nota = soma / pesos
    return ResultadoNota(
        nota=nota, aprovada=nota >= scorecard.limite_aprovacao, zerada_por=None, veredito=final
    )


__all__ = ["CRITERIO_VEREDITO", "ResultadoNota", "calcular_nota", "veredito_final"]
