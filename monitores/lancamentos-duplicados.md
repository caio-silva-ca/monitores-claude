---
nome: Lançamentos duplicados
scorecard: atendimento-do-fin-lancamentos-duplicados
atendente: qualquer
status: ativo
filtros:
  assunto:
    - Financeiro
  texto:
    - duplic
    - em dobro
    - repetid
    - repetiu
    - mesmo valor
    - "n[aã]o reconhe"
    - "dois lan[cç]amentos"
    - "lan[cç]amentos? a mais"
---

# Critérios de sinalização

Sinalize a Conversa quando os dois critérios abaixo forem verdadeiros.

1. **O cliente relata lançamentos a mais no financeiro da Conta Azul.** O cliente diz que encontrou no sistema lançamentos que não deveriam estar lá:
   - lançamentos duplicados, com o mesmo valor e a mesma descrição;
   - lançamentos com o mesmo valor e descrições diferentes, como um lançado à mão e outro importado do extrato ou da integração bancária;
   - lançamentos que o cliente não reconhece ou não sabe de onde vieram.

   Vale em qualquer lugar do financeiro: extrato, contas a pagar e a receber, conciliação, fluxo de caixa ou relatórios.
2. **É uma reclamação sobre esses lançamentos.** O cliente quer entender por que eles apareceram, ou corrigir: excluir, juntar ou desfazer. Não sinalize quando ele só pergunta como excluir um lançamento, sem dizer que há lançamento a mais.

Não sinalize quando:

- o que está duplicado não é um lançamento financeiro, como nota fiscal, cadastro de cliente ou de produto, ou boleto enviado duas vezes;
- a cobrança duplicada é da assinatura da Conta Azul, como mensalidade cobrada duas vezes no cartão;
- falta um lançamento, em vez de sobrar; esse caso é do Monitor "Lançamentos não aparecem";
- a queixa é só de saldo diferente, sem dizer que há lançamento a mais.
