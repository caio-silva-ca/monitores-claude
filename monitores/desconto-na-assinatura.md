---
nome: Desconto na assinatura
scorecard: cami-descontos-enviados
atendente: qualquer
status: ativo
filtros:
  assunto:
    - Retenção CS
    - Serviços financeiros
---

# Critérios de sinalização

Sinalize a Conversa quando os dois critérios abaixo forem verdadeiros.

1. **Um desconto na assinatura da Conta Azul é oferecido ao cliente.** O Fin, um fluxo automático (`BOT:`) ou um atendente humano (`ATENDIMENTO HUMANO:`) oferece ao cliente um preço menor no plano. Vale desconto em percentual ou em valor, meses com desconto ou grátis, condição especial de renovação e renegociação de mensalidades em atraso com abatimento. A oferta pode ser para o cliente não cancelar, para renovar ou para regularizar o pagamento.
2. **A oferta é concreta e feita para o cliente da Conversa.** O desconto ou o preço novo é apresentado como disponível para esse cliente. Não basta citar que existem descontos.

Sinalize seja qual for a resposta do cliente: aceitar, recusar, pedir para pensar ou parar de responder. A resposta do cliente é avaliada pelo Scorecard, não pela sinalização.

Não sinalize quando:

- o cliente pede desconto e ninguém oferece;
- o desconto é em outra coisa que não a assinatura, como antecipação de recebíveis, tarifas da Conta Digital ou produtos de parceiros;
- a Conversa só informa preço de tabela, uma promoção geral ou a troca de plano, sem abatimento.
