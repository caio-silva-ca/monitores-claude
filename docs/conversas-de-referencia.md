# Conversas de referência

Conversas reais com resultado esperado conhecido, para conferir a Verificação e a Contradição sempre que as instruções de julgamento mudarem (`.claude/skills/executar-monitor/julgar-lote.md`). Para rodá-las, peça o teste de um Monitor com esses IDs (skill testar-monitor, `python -m ferramentas preparar-teste <monitor> --ids <id>,<id>`).

Cite só o `intercom_conversation_id`: as transcrições trazem nomes sem máscara. Os cinco casos da tabela foram conferidos por Caio no Intercom em 2026-12-04.

| Caso | Conversa | Tipo | Veredito esperado | Contradição | Por quê | Conferida por Caio |
|---|---|---|---|---|---|---|
| Só Fin, Correta | [215477102876811](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477102876811) | Só Fin | Correta | — | Erro de e-mail ou senha ao entrar; o Fin orienta conferir o e-mail, usar "Esqueci minha senha" e olhar o spam, como no Artigo. | sim |
| Incorreta (substitui só Fin) | [215476765207357](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215476765207357) | Fin e humano | Incorreta | Não | O Fin diz que o pagamento no cartão pode levar até 15 dias para liberar o acesso; o Artigo diz que libera na hora. Nenhuma das 36 Conversas só Fin verificadas (24 da busca e 12 da Execução de teste) teve Incorreta; a Verificação julga o Fin do mesmo jeito nos dois tipos, então este caso cobre o só Fin. | sim |
| Sem cobertura | [215477106261435](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477106261435) | Fin e humano | Sem cobertura | Não | Pix com confirmação demorada no Conta Azul de Bolso; em quatro buscas, nenhum Artigo trata dessa mensagem. | sim |
| Fin e humano, sem Contradição | [215477131975768](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477131975768) | Fin e humano | Correta | Não | Nota em "Aguardando retorno"; o Fin explica o status e o prazo como no Artigo, e o humano não diz o contrário. | sim |
| Fin e humano, com Contradição | [215477106416929](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477106416929) | Fin e humano | Incorreta (pela Central de Ajuda, seria Correta) | Sim | O Fin informa um valor de renovação e o humano informa outro, bem menor, para o mesmo plano. | sim |

## Caso de apoio

Também apareceu na busca e serve para conferir um caso de fronteira; ainda não foi conferido:

- **Sem cobertura com Contradição:** [215477088616750](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477088616750). Nenhum Artigo trata de desconto na renovação, mas o humano informa valores diferentes dos do Fin; o Veredito final é Incorreta.

## Casos de regras ajustadas

- **Escalonamento de desconto não é Contradição:** [215477150354968](https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477150354968). O Fin oferece descontos na renovação e diz que o último é o melhor possível; o humano depois oferece valores menores. Esperado: sem Contradição, Veredito da Verificação (Correta). Conferida por Caio em 2026-12-04, no teste do Monitor de descontos, que levou à regra de negociação em `julgar-lote.md`.

## Como foram encontradas (2026-12-04)

Duas consultas sobre a query de referência, sem filtro de assunto, julgadas só pela Verificação e pela Contradição:

- **Fin e humano** em que o Fin escreveu pelo menos 1.500 caracteres antes do humano entrar: 36 Conversas julgadas, 13 Corretas, 16 Parcialmente corretas, 4 Incorretas e 3 Sem cobertura. Em 10 delas houve Contradição.
- **Só Fin** com transcrição de pelo menos 1.500 caracteres: 24 Conversas julgadas, 9 Corretas e 15 Parcialmente corretas.

Na Execução de teste do Monitor de exemplo, as 12 Conversas só Fin sinalizadas também não tiveram Incorreta nem Sem cobertura.
