# Instruções para o Copilot

Este repositório define os **Monitores**: a avaliação automática da qualidade das **Conversas** de atendimento da Conta Azul no Intercom, tanto do Fin quanto de atendentes humanos. O código fica em `ferramentas/` (validação, Nota, consulta e planilha), com testes em `tests/`; rode `python -m unittest` antes de abrir o PR. As skills ficam em `.claude/skills/`.

Antes de qualquer tarefa, leia:

- `GLOSSARY.md`: use exatamente esses termos (Conversa, Fin, Execução, Verificação, Veredito etc.) e evite os sinônimos listados em _Avoid_;
- `docs/conversas-no-bigquery.md`: onde estão as Conversas no BigQuery, a query de referência e as decisões já tomadas;
- `docs/adr/`: as decisões de arquitetura.

## Dados

- Use só tabelas de `contaazul-ssbi.silver_serve`.
- As Conversas vêm de `ingestion_intercom_conversation_parts` (eventos) e de `ingestion_intercom_conversations` (atributos). **Não use `zendesk_concatened_messages`**: ela perde as mensagens do Intercom de 36% das Conversas com Fin.
- As duas tabelas são particionadas por `updated_at` (DATETIME, por mês). Todo SQL precisa filtrar `updated_at`.
- Parta da query de referência de `docs/conversas-no-bigquery.md`. Não reescreva o que ela já resolve: encerramento, partes excluídas da transcrição, NPS e "Preview User".
- Todas as mensagens de bot ficam como `BOT:`, porque Fin e workflows não se separam pelos dados (V6 e V7). Não tente separá-los sem que a issue peça.
- Nomes de pessoas e de empresas não são mascarados nas transcrições. Não copie trechos de transcrição com nomes para issues, PRs ou docs; cite o `intercom_conversation_id`.

## Você não tem acesso ao BigQuery

Quando a tarefa depender de dados:

1. Escreva o SQL no PR, num bloco `sql`, dizendo o que cada resultado vai responder.
2. Peça num comentário que Caio rode a query no console do BigQuery e cole o resultado.
3. Espere o resultado antes de concluir qualquer coisa. **Nunca invente números, contagens ou exemplos.**
4. Registre a query e o resultado em `docs/conversas-no-bigquery.md`, na seção "Queries de validação", com a data.

## Como entregar

- Escreva em português.
- Atualize `docs/conversas-no-bigquery.md` em vez de criar documentos novos, a não ser que a issue peça.
- Não altere `GLOSSARY.md` nem os ADRs sem que a issue peça; se um termo novo for necessário, proponha no PR.
- Nunca commite `.env` nem tokens.
- Na descrição do PR, liste o que foi decidido, o que foi validado com dados reais e o que ficou pendente.
