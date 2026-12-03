# Conversas no BigQuery

Levantamento da issue #2: de onde a **Execução** lê as **Conversas**, como distinguir os **Atendentes** e quais filtros estruturados um **Monitor** aceita.

Fonte: fichas do Dataform consultadas pelo Blue em 2026-12-03. Para cada afirmação, a ficha de origem aparece entre parênteses. A query de referência já foi executada no console do BigQuery. Os demais pontos que dependem de dados reais estão marcados como **Pendente**, com a query que os valida, porque o Metabase dentro do Blue ainda não está liberado para esta conta (piloto).

## Tabelas envolvidas

Todas são consultadas pelo projeto `contaazul-ssbi`. O projeto de produção, `contaazul-datalake-prod`, não é acessível à maioria das pessoas.

| Tabela | Uma linha é | Partição | Para que serve aqui |
| :--- | :--- | :--- | :--- |
| `silver_serve.zendesk_concatened_messages` | uma conversa | `created_at` (mês) | transcrição já concatenada, com o autor de cada mensagem |
| `silver_serve.ingestion_intercom_conversations` | uma conversa do Intercom | `updated_at` (mês) | se o Fin participou, tags e atributos |
| `silver_serve.ingestion_intercom_conversation_parts` | um evento da conversa | `updated_at` (mês) | data de encerramento (evento `close`) |
| `silver_serve.chatbot_intercom` | uma interação do chatbot | — | canal e chatbot (CA Mais, CA Pro, Conta PJ) |

Linhagem da tabela concatenada: `bronze_tool_intercom.conversation_parts` → `ingestion_intercom_conversation_parts` → `ingestion_intercom_messages` → `zendesk_chatbot_messages` → `zendesk_concatened_messages`. Cada etapa roda de hora em hora.

## Colunas de `zendesk_concatened_messages`

(`tables/contaazul-datalake-prod/silver_serve/zendesk_concatened_messages`)

| Coluna | Tipo | Uso |
| :--- | :--- | :--- |
| `ticket_id` | INTEGER | ticket do Zendesk. Quando existe, ele passa a ser a chave da conversa. |
| `intercom_conversation_id` | STRING | id da conversa no Intercom. Atenção: é STRING aqui e INTEGER nas tabelas `ingestion_intercom_*`. |
| `ultimate_conversation_id` | STRING | conversas do Ultimate, fora do escopo |
| `created_at` | DATETIME (São Paulo) | primeira mensagem; é a coluna de partição |
| `updated_at` | DATETIME (São Paulo) | última atualização de mensagem |
| `source` | STRING | `intercom`, `zendesk`, `ultimate` ou `zendesk_offline` |
| `conversation_bot_client` | STRING | mensagens até a primeira resposta de um humano, ou a conversa inteira se nenhum humano respondeu |
| `conversation_human_client` | STRING | mensagens a partir da primeira resposta de um humano; NULL se nenhum humano respondeu |
| `total_conversation` | STRING | transcrição completa |

A chave única é garantida por assertion do Dataform, e `source` nunca é nulo.

## Respostas aos itens da issue

### 1. Coluna que distingue a origem

É a `source`. As **Conversas** são as linhas com `source = 'intercom'`.

**Ressalva: algumas conversas do Intercom podem estar com `source = 'zendesk'`.** O pipeline liga cada mensagem do Intercom a um ticket do Zendesk de Chat ou WhatsApp, usando o `intercom_conversation_id` e o dia (`ingestion_intercom_messages`). Quando a mesma conversa existe nas duas origens, as mensagens do Zendesk têm prioridade e as do Intercom são descartadas (`zendesk_chatbot_messages`). Nesse caso a conversa sai com `source = 'zendesk'` e só com o lado do Zendesk. Isso contradiz o que foi combinado na issue ("o humano responde na mesma conversa do Intercom"), e ainda não se sabe se acontece hoje. **Pendente**: a query V1 abaixo mede quantas conversas do Intercom com participação do Fin caem nesse caso.

### 2. Formato das mensagens

As mensagens vêm **concatenadas num único texto**, uma por linha (separador `\n`) e em ordem cronológica. Cada linha recebe o prefixo do autor:

```
CLIENTE: <mensagem>
BOT: <mensagem>
ATENDIMENTO HUMANO: <mensagem>
```

Detalhes vindos do SQL:

- Só a tag `<p>` é removida do corpo. Outras tags HTML do Intercom, como `<br>`, `<a>` e `<b>`, continuam no texto (`ingestion_intercom_messages`).
- Links, e-mails, CPF, CNPJ, telefones e senhas são mascarados, por exemplo `[LINK REMOVIDO]`. **Links de `ajuda.contaazul.com`, `app.contaazul.com`, `mais.contaazul.com`, `status.contaazul.com` e `conta.co` são mantidos** (`ingestion_intercom_conversation_parts`).
- Mensagens com corpo vazio são descartadas.

Para ter uma mensagem por linha, com autor e horário separados, a fonte é `zendesk_chatbot_messages`, que tem uma linha por mensagem e as colunas `actor_type`, `actor_name`, `message_body` e `created_at`.

### 3. Autor de cada mensagem: Fin, humano ou cliente

| Prefixo no texto | `actor_type` no Intercom | Quem é |
| :--- | :--- | :--- |
| `CLIENTE:` | `user` | cliente |
| `ATENDIMENTO HUMANO:` | `admin` | humano |
| `BOT:` | `bot` | Fin **ou outra automação** |

Ressalvas:

- **`BOT:` não é o mesmo que Fin.** No Intercom, workflows e bots customizados também têm `actor_type = 'bot'`. Para separar o Fin, o caminho é o `actor_name` em `zendesk_chatbot_messages`. **Pendente**: a query V2 lista os nomes de autor `bot` para descobrir qual deles é o Fin.
- **Notas internas podem aparecer como `ATENDIMENTO HUMANO:`.** `ingestion_intercom_messages` não filtra por `part_type`, então qualquer evento com corpo entra na transcrição. Uma nota interna escrita por um humano seria lida como se tivesse sido dita ao cliente, o que daria uma falsa **Contradição**. **Pendente**: a query V3 confere quais `part_type` com corpo existem.

### 4. Estado e data de encerramento

**A tabela concatenada não tem estado nem data de encerramento.** O `updated_at` é a última mensagem, não o encerramento.

O encerramento vem de `ingestion_intercom_conversation_parts`, nos eventos com `part_type = 'close'`. Como uma conversa pode ser reaberta, a definição proposta é: **uma Conversa está encerrada quando o último `close` é posterior à última mensagem**. Nenhuma tabela traz o estado atual (`open` ou `closed`).

### 5. Canal, equipe, tags e atributos

Nada disso está na tabela concatenada. Tudo vem de `ingestion_intercom_conversations`, ligada pelo `intercom_conversation_id` com CAST de tipo, ou de `chatbot_intercom`.

| Dado | Coluna | Tabela |
| :--- | :--- | :--- |
| Fin participou | `ai_agent_participated` (BOOLEAN) | `ingestion_intercom_conversations` |
| Tags | `tags` (texto separado por `, `) | `ingestion_intercom_conversations` |
| Canal | `zendesk_channel` (atributo "Zendesk Messaging channel") | `ingestion_intercom_conversations` |
| Canal | `channel` | `chatbot_intercom` |
| Chatbot / produto | `team` (CA Mais, CA Pro, Conta PJ) e `brand` | `chatbot_intercom` / `ingestion_intercom_conversations` |
| Assunto e subcategoria do Intercom | `subjects`, `subcategory` | `ingestion_intercom_conversations` |
| Categoria e subcategoria por LLM | `category_gem`, `subcategory_gem` | `chatbot_intercom` |
| Resolução do Fin | `fin_ai_agent_resolution_state` | `ingestion_intercom_conversations` |
| Avaliação | `conversation_rating`, `cx_score_rating` | `ingestion_intercom_conversations` |
| Sentimento | `sentiment` | `ingestion_intercom_conversations` |
| Tipo de interação | `interaction_type` (ex.: transbordado, retido) | `ingestion_intercom_conversations` |
| Transbordo sem contexto | `is_transfer_without_context` | `ingestion_intercom_conversations` |
| Idioma | `language` | `ingestion_intercom_conversations` |

**A equipe humana que atendeu não existe em nenhuma tabela.** Os eventos `assignment` existem em `conversation_parts`, mas não trazem a equipe como coluna.

### 6. Latência

Pelo contrato, são 4 modelos encadeados, todos de hora em hora, além da ingestão da bronze (cadência não documentada). O melhor caso é cerca de 1 hora; se as etapas rodarem fora de sequência, o atraso pode chegar a algumas horas. Para uma janela de 30 dias, isso não muda o resultado. **Pendente**: a query V4 mede o atraso real.

### 7. Fontes citadas pelo Fin

**Nenhuma tabela registra as fontes do Fin.** As únicas pistas são:

- `fin_ai_agent_preview`, uma prévia da resposta, não as fontes;
- os links para `ajuda.contaazul.com` que estiverem no corpo das mensagens, que escapam do mascaramento.

Não dá para afirmar, sem dados reais, se as citações do Fin vão no corpo da mensagem. **Pendente**: a query V5 conta respostas do Fin com links para a Central de Ajuda. Isso não afeta a **Verificação**, que busca os **Artigos** por conta própria (ADR 0002 e 0003).

### 8. Link da conversa no Intercom

```
https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/<intercom_conversation_id>
```

O `x4vo131o` é o app_id do workspace da Conta Azul, informado por Caio. Ele não está em nenhuma tabela.

## Tipos de Conversa: só Fin, Fin e humano, só humano

| Tipo | Regra |
| :--- | :--- |
| Só Fin | `ai_agent_participated` e `conversation_human_client IS NULL` |
| Fin e humano | `ai_agent_participated` e `conversation_human_client IS NOT NULL` |
| Só humano | `NOT ai_agent_participated` e `conversation_human_client IS NOT NULL` (nunca entra num Monitor) |

O corte entre as etapas é a primeira mensagem de um humano (`ATENDIMENTO HUMANO:`). Se as notas internas entrarem na transcrição (item 3), uma nota pode antecipar esse corte.

## Filtros estruturados do Monitor (proposta)

Todas as colunas vêm de `ingestion_intercom_conversations`, exceto as marcadas.

| Filtro | Coluna | Tipo de filtro |
| :--- | :--- | :--- |
| Tipo de Conversa | regra da seção anterior | só Fin / Fin e humano |
| Tags | `tags` | contém alguma de |
| Produto / chatbot | `chatbot_intercom.team` | igual a |
| Canal | `chatbot_intercom.channel` | igual a |
| Assunto | `subjects` | igual a |
| Subcategoria | `subcategory` | igual a |
| Categoria por LLM | `chatbot_intercom.category_gem` | igual a |
| Resolução do Fin | `fin_ai_agent_resolution_state` | igual a |
| Avaliação do cliente | `conversation_rating` | igual a |
| Tipo de interação | `interaction_type` | igual a |

A lista está fechada pelo que os dados oferecem. Ainda falta decidir quais desses filtros fazem sentido para a equipe de autoatendimento, porque é uma decisão de produto. Equipe humana e fontes do Fin ficam de fora porque não existem nos dados.

## Query de referência

Retorna as Conversas do Intercom encerradas nos últimos 30 dias em que o Fin participou, com a transcrição e o tipo.

**Executada por Caio no console do BigQuery em 2026-12-03.** Com `ORDER BY RAND() LIMIT 100`, devolveu 100 linhas, ou seja, há ao menos 100 Conversas no recorte. O cruzamento das três tabelas pelo `CAST` do `intercom_conversation_id` funciona. Exemplo real:

| intercom_conversation_id | created_at | encerrada_at |
| :--- | :--- | :--- |
| 215477117903509 | 2026-12-01 21:08:16 | 2026-12-01 21:45:57 |

Link gerado: `https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477117903509`

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH conversas AS (
  SELECT
    intercom_conversation_id,
    created_at,
    updated_at AS ultima_mensagem_at,
    total_conversation,
    conversation_bot_client,
    conversation_human_client
  FROM `contaazul-ssbi.silver_serve.zendesk_concatened_messages`
  WHERE source = 'intercom'
    -- poda de partição: uma conversa encerrada há 30 dias pode ter começado antes
    AND created_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
encerramentos AS (
  SELECT
    CAST(intercom_conversation_id AS STRING) AS intercom_conversation_id,
    MAX(created_at) AS encerrada_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE part_type = 'close'
    AND updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
  GROUP BY 1
),
atributos AS (
  SELECT
    CAST(intercom_conversation_id AS STRING) AS intercom_conversation_id,
    ai_agent_participated,
    tags
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
)
SELECT
  c.intercom_conversation_id,
  CONCAT('https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/', c.intercom_conversation_id) AS link,
  c.created_at,
  e.encerrada_at,
  IF(c.conversation_human_client IS NULL, 'so_fin', 'fin_e_humano') AS tipo_conversa,
  a.tags,
  c.total_conversation
FROM conversas c
JOIN encerramentos e USING (intercom_conversation_id)
JOIN atributos a USING (intercom_conversation_id)
WHERE a.ai_agent_participated
  AND e.encerrada_at >= inicio
  AND e.encerrada_at >= c.ultima_mensagem_at  -- não foi reaberta depois do último close
```

Para a amostra de 100 Conversas de uma **Execução**, acrescente `ORDER BY RAND() LIMIT 100`.

## Queries de validação (pendentes)

Rodar no console do BigQuery ou pelo Metabase do Blue, quando o piloto for liberado.

**V1: conversas do Intercom com Fin que saem como `zendesk`**

```sql
SELECT m.source, COUNT(*) AS conversas
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations` i
JOIN `contaazul-ssbi.silver_serve.zendesk_chatbot_messages` m
  ON m.intercom_conversation_id = CAST(i.intercom_conversation_id AS STRING)
WHERE i.ai_agent_participated
  AND i.updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
  AND m.created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 60 DAY)
GROUP BY 1
```

**V2: nome do Fin entre os autores `bot`**

```sql
SELECT actor_name, COUNT(*) AS mensagens
FROM `contaazul-ssbi.silver_serve.zendesk_chatbot_messages`
WHERE source = 'intercom' AND actor_type = 'bot'
  AND created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
GROUP BY 1 ORDER BY 2 DESC
```

**V3: tipos de evento com corpo (existem notas internas?)**

```sql
SELECT part_type, JSON_VALUE(author, '$.type') AS autor, COUNT(*) AS eventos
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
WHERE body IS NOT NULL
  AND updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 7 DAY)
GROUP BY 1, 2 ORDER BY 3 DESC
```

**V4: latência entre o encerramento e a chegada na tabela**

```sql
SELECT
  MAX(updated_at) AS ultima_mensagem_na_tabela,
  CURRENT_DATETIME('America/Sao_Paulo') AS agora,
  DATETIME_DIFF(CURRENT_DATETIME('America/Sao_Paulo'), MAX(updated_at), MINUTE) AS atraso_min
FROM `contaazul-ssbi.silver_serve.zendesk_concatened_messages`
WHERE source = 'intercom'
  AND created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 2 DAY)
```

**V5: respostas do Fin com link para a Central de Ajuda**

```sql
SELECT
  COUNTIF(REGEXP_CONTAINS(message_body, r'ajuda\.contaazul\.com')) AS com_link,
  COUNT(*) AS total
FROM `contaazul-ssbi.silver_serve.zendesk_chatbot_messages`
WHERE source = 'intercom' AND actor_type = 'bot'
  AND created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
```
