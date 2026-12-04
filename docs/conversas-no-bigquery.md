# Conversas no BigQuery

Levantamento da issue #2: de onde a **Execução** lê as **Conversas**, como distinguir os **Atendentes** e quais filtros estruturados um **Monitor** aceita.

Fonte: fichas do Dataform consultadas pelo Blue em 2026-12-03. Para cada afirmação, a ficha de origem aparece entre parênteses. Os pontos que dependiam de dados reais foram validados com queries rodadas por Caio no console do BigQuery (V1, V2/V3, V4, V6, V7, V8 e a query de referência v1), porque o Metabase dentro do Blue ainda não está liberado para esta conta (piloto). As queries e os resultados estão no fim do documento.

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

**Ressalva: algumas conversas do Intercom podem estar com `source = 'zendesk'`.** O pipeline liga cada mensagem do Intercom a um ticket do Zendesk de Chat ou WhatsApp, usando o `intercom_conversation_id` e o dia (`ingestion_intercom_messages`). Quando a mesma conversa existe nas duas origens, as mensagens do Zendesk têm prioridade e as do Intercom são descartadas (`zendesk_chatbot_messages`). Nesse caso a conversa sai com `source = 'zendesk'` e só com o lado do Zendesk. Isso contradiz o que foi combinado na issue ("o humano responde na mesma conversa do Intercom").

**Medido com a V1 em 2026-12-03**, sobre as Conversas do Intercom com participação do Fin atualizadas nos últimos 30 dias:

| Origem das mensagens em `zendesk_chatbot_messages` | Conversas | % | Exemplo |
| :--- | ---: | ---: | :--- |
| `intercom` | 31.323 | 63,7 | 215477076584433 |
| `zendesk` | 17.813 | 36,2 | 215477143071890 |
| sem mensagens | 59 | 0,1 | 215475947300599 |

Nenhuma conversa tem mensagens das duas origens. **Filtrar `source = 'intercom'` perde 36% das Conversas com Fin.**

**Os dois lados têm a conversa completa (medido em 2026-12-03).** Para as conversas que saem como `zendesk`, foram contados os tipos de autor em cada lado:

| Lado | Autor | Conversas |
| :--- | :--- | ---: |
| Intercom (`ingestion_intercom_messages`) | `bot` / `user` / `admin` | 39.080 / 38.978 / 38.299 |
| Zendesk (`zendesk_chatbot_messages`) | `bot` / `end_user` / `agent` | 39.079 / 39.056 / 38.296 |

A conversa do Intercom tem a resposta do humano, o que confirma a premissa da issue do ponto de vista do Intercom. Quase todas essas conversas (98%) têm humano: **são exatamente as conversas "Fin e humano"**, as únicas em que pode haver **Contradição**.

**Conclusão:** a Execução não deve ler de `zendesk_concatened_messages`. Ela lê as mensagens direto de `ingestion_intercom_conversation_parts`, que tem todas as Conversas do Intercom, o autor e o tipo de evento. O tipo de evento permite tirar as notas internas. A tabela concatenada continua útil só como referência do formato da transcrição.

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

Ressalvas, confirmadas pela V2/V3 (7 dias, executada em 2026-12-03):

- **`BOT:` não é o mesmo que Fin, e o nome do autor não resolve.** Toda parte de `bot` tem `autor_nome = "Cami"`, inclusive as mensagens de fila, de CSAT e de inatividade dos workflows. Em `comment` / `bot` / `Cami` são 141.758 partes em 15.187 conversas. `ingestion_intercom_conversation_parts` só tem 7 colunas (`id`, `intercom_conversation_id`, `part_type`, `author`, `body`, `created_at`, `updated_at`), então nenhuma coluna separa a resposta de IA do workflow. O `id` e o `email` do JSON `author` também não separam: a V6 mostrou um único autor de bot, o operador do Intercom (`10112391`, `operator+x4vo131o@intercom.io`). Os sinais que sobram são a repetição do texto (workflows repetem a mesma mensagem em muitas conversas) e a proximidade de um evento `ai_agent_event`. A V7 testou os dois e nenhum separa de forma limpa (resultado na V7). **Decidido por Caio em 2026-12-03:** as mensagens de bot ficam todas como `BOT:` e as de humano como `ATENDIMENTO HUMANO:`, sem tentar separar o Fin dos workflows na query. A Verificação recebe as mensagens fixas de workflow como contexto da conversa.
- **Notas internas existem e precisam sair.** Há notas de `bot` (11.768 em 7 dias: o Fin justificando os atributos que preencheu, como "I've chosen 'Cross' for 'Assuntos'", e erros da API do Fin) e de `admin` (macros como "/el"). Pela tabela concatenada, elas entrariam como mensagens ditas ao cliente. A query de referência as exclui.
- **Outras partes com corpo que não são conversa com o cliente:** `conversation_summary` (resumo de transbordo, seção "O que a V2/V3 mostrou"), `merged_primary_conversation` e `close` (10 partes com texto de prévia, como "Clique em Recomeçar...").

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

A Execução lê `ingestion_intercom_conversation_parts` e `ingestion_intercom_conversations`, que estão a um modelo da bronze e rodam de hora em hora. A cadência da ingestão da bronze não está documentada. **Medida em 2026-12-03 (V4):** o último evento estava a **73 minutos** em `ingestion_intercom_conversation_parts` e a **74 minutos** em `ingestion_intercom_conversations`. Foi uma medição só, então o atraso varia ao longo do dia; o esperado é ficar entre 1 e 2 horas. Numa janela de 30 dias isso não muda o resultado.

### 7. Fontes citadas pelo Fin

**Atualizado com dados reais:** as fontes estão no corpo das respostas do Fin, no bloco `Sources:` e nas citações no meio do texto. O id do Artigo na URL vem mascarado, mas o título e o `data-article-id` ficam. Detalhes na seção "O que a amostra de 100 mostrou".

**Em volume, a citação é rara (V7, 7 dias):** das 49.643 mensagens de bot com texto único, 560 têm link para `ajuda.contaazul.com` e 15 têm "Sources" ou `data-article-id`. A maior parte das respostas do Fin não traz a fonte no corpo. Isso não afeta a Verificação, que busca os Artigos por conta própria.

O texto abaixo é a análise feita antes de ver os dados.

**Nenhuma coluna registra as fontes do Fin.** As únicas pistas são:

- `fin_ai_agent_preview`, uma prévia da resposta, não as fontes;
- os links para `ajuda.contaazul.com` que estiverem no corpo das mensagens, que escapam do mascaramento.

Não dá para afirmar, sem dados reais, se as citações do Fin vão no corpo da mensagem. **Pendente**: a query V5 conta respostas do Fin com links para a Central de Ajuda. Isso não afeta a **Verificação**, que busca os **Artigos** por conta própria (ADR 0002 e 0003).

### 8. Link da conversa no Intercom

```
https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/<intercom_conversation_id>
```

O `x4vo131o` é o app_id do workspace da Conta Azul, informado por Caio. Ele não está em nenhuma tabela.

**Validado em 2026-12-03:** o link da conversa `215477117903509`, gerado pela query de referência, abriu a conversa certa no Intercom.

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

A lista está fechada pelo que os dados oferecem. Equipe humana e fontes do Fin ficam de fora porque não existem nos dados.

### Recomendação para a primeira versão

Caio pediu uma recomendação em 2026-12-03. Ela foi revisada com o preenchimento medido pela V8: 49.086 Conversas com Fin em 30 dias. A decisão continua sendo de produto.

| Filtro | Preenchido | Recomendação | Motivo |
| :--- | ---: | :--- | :--- |
| Tipo de Conversa | 100% (calculado) | **entra** | Separa o que o Fin resolveu sozinho do que passou para humano. A Verificação muda entre os dois. |
| Resolução do Fin | 93,8% | **entra** | 5 valores: Assumed Resolution, Confirmed Resolution, Routed to team, Procedure Handoff, Abandoned. "Assumed Resolution" é onde uma resposta errada passa despercebida. |
| Assunto e Subcategoria | 73,5% e 74,4% | **entram** | 7 assuntos e 39 subcategorias, preenchidos pelo próprio Fin. Cerca de um quarto das Conversas fica sem valor e não aparece quando o filtro é usado. |
| Tags | 97,1% | **entra** | Quase todas as Conversas têm tag. Isso corrige a impressão da amostra de 100. Os valores ainda não foram vistos. |
| Produto | — | **entra, via `chatbot_intercom.team`** | O `brand` está 100% preenchido, mas mistura canal, produto e fila: "Chat Web \| FIN - CA Mais", "Chat web \| CA PRO", "WhatsApp - FIN AI", "CA de Bolso - IOS", "Ouvidoria", "Conta Azul - Pesquisas". O `team` de `chatbot_intercom` traz o produto limpo (CA Mais, CA Pro, Conta PJ), mas o preenchimento dele não foi medido. |
| Avaliação do cliente | 4,9% | segunda versão | Só 2.410 Conversas têm avaliação. Como filtro, quase sempre devolveria pouca coisa. |
| Canal | — | segunda versão | O `brand` dá uma aproximação (Chat Web, WhatsApp, App). Só vale se o canal mudar o que se espera da resposta. |
| Categoria por LLM | — | **fica de fora** | É uma segunda taxonomia concorrendo com Assunto e Subcategoria. |
| Tipo de interação | — | **fica de fora** | É coberto por Tipo de Conversa e Resolução do Fin. |

O `brand` "Conta Azul - Pesquisas" provavelmente corresponde às pesquisas de NPS. Ele pode virar um segundo critério de exclusão, mas isso não foi verificado.

## Query de referência

Retorna as Conversas do Intercom encerradas nos últimos 30 dias em que o Fin participou, com a transcrição montada a partir dos eventos do Intercom. Assim cobre também os 36% que a tabela concatenada perde (item 1).

**Versão 3 (2026-12-03), executada e revisada por Caio:**

- a transcrição exclui as partes que o cliente não vê (`note`, `conversation_summary`, `merged_primary_conversation` e `close`);
- saem as conversas de teste do Intercom ("Preview User" ou mensagem do bot contendo "Isso é só uma prévia");
- saem as respostas a pesquisa de NPS (confirmado por Caio em 2026-12-03).
- saem, antes do sorteio, as Conversas em que todas as mensagens do cliente são fragmentos neutros reconhecidos; a regra foi revisada na V10.

As mensagens de workflow ficam como `BOT:`, junto com as do Fin, por decisão de Caio (item 3). A versão 1, executada, diferia só nesses três filtros: ela excluía apenas `note`.

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH RECURSIVE partes AS (
  SELECT
    id,
    intercom_conversation_id,
    part_type,
    JSON_VALUE(author, '$.type') AS autor_tipo,
    JSON_VALUE(author, '$.name') AS autor_nome,
    REGEXP_REPLACE(body, r'</?p[^>]*>', '') AS corpo,
    created_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  -- poda de partição: uma conversa encerrada há 30 dias pode ter começado antes
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
excluidas AS (
  -- conversas de teste do Intercom e respostas a pesquisa de NPS
  SELECT DISTINCT intercom_conversation_id
  FROM partes
  WHERE intercom_conversation_id IS NOT NULL  -- um id nulo faria o NOT IN abaixo devolver zero linhas
    AND (
      autor_nome = 'Preview User'
      OR corpo LIKE '%Nome da Pesquisa:%'
      OR (autor_tipo = 'bot' AND LOWER(corpo) LIKE '%isso é só uma prévia%')
    )
),
encerramentos AS (
  SELECT intercom_conversation_id, MAX(created_at) AS encerrada_at
  FROM partes
  WHERE part_type = 'close'
  GROUP BY 1
),
transcricoes AS (
  SELECT
    intercom_conversation_id,
    MIN(created_at) AS created_at,
    MAX(created_at) AS ultima_mensagem_at,
    LOGICAL_OR(autor_tipo = 'admin') AS tem_humano,
    STRING_AGG(
      CASE autor_tipo
        WHEN 'user' THEN 'CLIENTE: '
        WHEN 'bot' THEN 'BOT: '
        WHEN 'admin' THEN 'ATENDIMENTO HUMANO: '
        ELSE autor_tipo || ': '
      END || corpo,
      '\n' ORDER BY created_at
    ) AS transcricao
  FROM partes
  WHERE corpo IS NOT NULL
    -- partes que o cliente não vê: nota interna, resumo de transbordo, fusão e prévia do close
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
  GROUP BY 1
),
partes_com_bot_anterior AS (
  SELECT
    *,
    LAST_VALUE(IF(autor_tipo = 'bot', corpo, NULL) IGNORE NULLS) OVER (
      PARTITION BY intercom_conversation_id
      ORDER BY created_at
      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    ) AS bot_anterior
  FROM partes
),
opcoes_menu AS (
  SELECT
    TRIM(REGEXP_REPLACE(
      NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS texto_opcao
  FROM partes_com_bot_anterior
  WHERE autor_tipo = 'user'
    AND corpo IS NOT NULL
    AND REGEXP_CONTAINS(
      NORMALIZE_AND_CASEFOLD(bot_anterior, NFKC),
      r'escolha uma das opções abaixo'
    )
  GROUP BY texto_opcao
  HAVING COUNT(*) >= 3
    AND LENGTH(texto_opcao) <= 80
    AND texto_opcao != ''
),
clientes AS (
  SELECT
    id,
    intercom_conversation_id,
    corpo,
    TRIM(NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC)) AS texto
  FROM partes
  WHERE autor_tipo = 'user'
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
),
limpeza AS (
  SELECT id, texto AS residuo
  FROM clientes
  WHERE corpo IS NOT NULL
  UNION ALL
  SELECT
    id,
    REGEXP_REPLACE(
      residuo,
      r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|j[aá]\s+resolvi|resolvido|tudo\s+(?:certo|bem)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
      r'\1 \2'
    )
  FROM limpeza
  WHERE REGEXP_REPLACE(
    residuo,
    r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|j[aá]\s+resolvi|resolvido|tudo\s+(?:certo|bem)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
    r'\1 \2'
  ) != residuo
),
limpeza_final AS (
  SELECT
    id,
    ARRAY_AGG(residuo ORDER BY LENGTH(residuo) LIMIT 1)[OFFSET(0)] AS residuo
  FROM limpeza
  GROUP BY id
),
residuos AS (
  SELECT
    c.*,
    COALESCE(l.residuo, c.texto) AS residuo,
    TRIM(REGEXP_REPLACE(
      COALESCE(l.residuo, c.texto),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS residuo_opcao
  FROM clientes c
  LEFT JOIN limpeza_final l USING (id)
),
mensagens AS (
  SELECT
    r.*,
    o.texto_opcao IS NOT NULL AS eh_opcao_menu
  FROM residuos r
  LEFT JOIN opcoes_menu o
    ON r.residuo_opcao = o.texto_opcao
),
classificacao AS (
  SELECT
    intercom_conversation_id,
    COUNT(*) > 0 AND COUNTIF(
      corpo IS NOT NULL AND (
        corpo = ''
        OR REGEXP_CONTAINS(corpo, r'<\s*(img|a)(?:\s|/|>)|https?://')
        OR (
          REGEXP_CONTAINS(residuo, r'[\p{L}\p{N}]')
          AND NOT eh_opcao_menu
        )
      )
    ) = 0 AS marcada
  FROM mensagens
  GROUP BY 1
),
atributos AS (
  SELECT intercom_conversation_id, ai_agent_participated, tags
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
)
SELECT
  t.intercom_conversation_id,
  CONCAT('https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/', CAST(t.intercom_conversation_id AS STRING)) AS link,
  t.created_at,
  e.encerrada_at,
  IF(t.tem_humano, 'fin_e_humano', 'so_fin') AS tipo_conversa,
  a.tags,
  t.transcricao
FROM transcricoes t
JOIN encerramentos e USING (intercom_conversation_id)
JOIN atributos a USING (intercom_conversation_id)
LEFT JOIN classificacao c USING (intercom_conversation_id)
WHERE a.ai_agent_participated
  AND e.encerrada_at >= inicio
  AND e.encerrada_at >= t.ultima_mensagem_at  -- não foi reaberta depois do último close
  AND t.intercom_conversation_id NOT IN (SELECT intercom_conversation_id FROM excluidas)
  AND NOT COALESCE(c.marcada, FALSE)  -- excluir sem conteúdo antes do sorteio
ORDER BY RAND()
LIMIT 100
```

Aqui o tipo da Conversa vem de haver mensagem de `admin` na conversa, e não da coluna `conversation_human_client`.

**A Execução usa este bloco como fonte.** A skill `executar-monitor` lê o bloco sql acima e o adapta em `ferramentas/consulta.py`: tira o `DECLARE`, aplica os filtros do Monitor, tira o `LIMIT 100` e corta transcrições acima de 40 mil caracteres. Ao editar a query, rode `python -m unittest`: se a adaptação não encontrar algum trecho, os testes falham em vez de gerar uma consulta errada.

**Executada pelo conector do BigQuery em 2026-12-04:** só com as contagens, a query devolveu 25.464 Conversas (12.578 só Fin e 12.886 Fin e humano) e processou 1,5 GB. Com o filtro de assunto Financeiro, que é o do Monitor de exemplo, ficaram 3.015 candidatas. A transcrição tem em média cerca de 4.900 caracteres; o p95 fica entre 8 e 13 mil, conforme o assunto, e a maior passou de 900 mil.

**A versão 1 foi executada por Caio em 2026-12-03:** devolveu 100 Conversas, com os dois tipos (`so_fin` e `fin_e_humano`) e as transcrições completas, inclusive das conversas que a tabela concatenada perdia.

**A versão 2 foi executada por Caio em 2026-12-03:** devolveu 100 Conversas, com os dois tipos. Nenhuma transcrição traz "Nome da Pesquisa:", "<b>Question</b>" ou "Clique em Recomeçar", então os filtros funcionaram. Na revisão da V10, foi identificada uma Conversa de teste cujo autor não é "Preview User"; por isso a v3 também filtra a mensagem de prévia. O que ainda aparece:

- **Cerca de 10 Conversas não têm pergunta para verificar.** Começam com "Boa" ou "Boa 👍", que é a resposta de CSAT de um atendimento anterior abrindo uma Conversa nova, e o Fin só cumprimenta. Também aparecem "Dê sua opinião:: 10" e Conversas que terminam na fila sem resposta humana. Isso motivou a proposta de exclusão antes do sorteio; os resultados da validação estão abaixo.
- **Chamados offline** ("Chamado offline - Suporte ... ID Conversa Fin") chegam sem tags. São respostas do Fin por e-mail (brand "Fin - Ticket Off") e são válidas.
- **Nomes de clientes, de atendentes e de empresas não são mascarados.** O mascaramento cobre link, e-mail, CPF, CNPJ e telefone, mas não nomes. Isso vale para o cuidado com LGPD ao guardar ou exibir transcrições.
- **Há exemplos reais do que o Monitor deve pegar.** Na 215477024867600, o Fin indica o menu "Vendas > Produtos e Serviços", e a cliente responde que essa opção não aparece. Na 215476814786262, o Fin diz "vou encerrar este atendimento" sem resolver nada.

**A versão 3 foi executada por Caio no console do BigQuery em 2026-12-03:** devolveu 100 Conversas. Apareceram os tipos `so_fin` e `fin_e_humano`. Nenhuma Conversa da amostra continha "Isso é só uma prévia" ou o autor "Preview User".

Na revisão, quatro Conversas não tinham conteúdo para a Verificação:

- **Limitação conhecida da resposta com nome:** 215476802514160, 215476736921765 e 215477123410438. Além de cumprimento, pedido de atendente e opção de menu, o cliente só responde com o próprio nome; no último caso, também diz "eu aguardo".
- **Avaliação com comentário em texto:** 215476904522227. A única mensagem do cliente começa com "Dê sua opinião::" e inclui um comentário curto; o prefixo é removido como fragmento neutro, mas o comentário restante é classificado como conteúdo.

Também foram mantidos como Conversas com conteúdo dois casos de fronteira: 215476973770990 (continuação de um atendimento anterior) e 215477093032978 (reclamação sobre o atendimento, sem informar o assunto).

**Decisão de Caio (2026-12-03):** a query de referência v3 é aceita como está. A avaliação com comentário em texto passa a ser limitação conhecida, junto com a resposta com o nome, os números longos soltos e o botão "Obtenha mais ajuda". Não ajustar a regra nem a query; a revisão de 100 Conversas foi concluída com quatro casos residuais documentados.

### O que a amostra de 100 mostrou

1. **`BOT:` mistura o Fin com automações.** Além das respostas do Fin, que se apresenta como **"Cami"** ("Ajude Cami a entender como está se saindo"), entram como `BOT:` mensagens de workflow e textos fixos. Exemplos: "Você já está na fila para falar com nosso time!", "[Mensagem automática] Você ainda precisa de ajuda?", "Como foi a sua experiência de chat?", a oferta de renegociação ("Identifiquei que você tem condições especiais..."), a abertura de chamado ("✅ Seu chamado foi aberto com sucesso!") e "Responda com id suporte". A Verificação só deve julgar o Fin, então é preciso separar pelo `autor_nome` (query V2).
2. **Resumo de transbordo.** Antes de passar para o humano aparece um `BOT:` com "<b>Question</b> ... <b>Summary</b>", que é o resumo do caso gerado para o atendente. Ainda não se sabe se o cliente vê esse texto. Se não vir, ele não pode entrar na Verificação.
3. **As fontes do Fin estão no corpo da mensagem** (item 7). As respostas com citação terminam em `Sources:` com links nomeados pelo título do Artigo, por exemplo "Integração automática: como ativar em uma conta já cadastrada?". As citações no meio do texto trazem `data-article-id` e `title`. Porém **o mascaramento troca o id do Artigo na URL por `[CNPJ REMOVIDO]`**, porque o id de 14 dígitos casa com o padrão de CNPJ. Citações de fora de `ajuda.contaazul.com` viram `[LINK REMOVIDO]`. O título e o `data-article-id` sobrevivem.
4. **Pesquisas de NPS entram como Conversa com Fin.** Duas conversas da amostra são respostas a pesquisa ("Nome da Pesquisa: [Oficial_Pro] 2026 pNPS Ciclo 2") seguidas de agradecimento automático. Elas não têm tags. Sem tag também há conversas legítimas do Fin, com fontes citadas, então a tag não serve de filtro.
5. **Outros detalhes:**
   - Anexos e prints do cliente viram uma linha vazia (`CLIENTE: `), e o contexto se perde.
   - O HTML (`<b>`, `<ul>`, `<a>`, `<br>`) continua no texto.
   - Uma Conversa pode durar dias e juntar assuntos diferentes. Por exemplo, a 215476633851626 foi criada em 30/10, encerrada em 10/11 e tratou NFS-e e depois boleto.

### O que a V2/V3 mostrou (7 dias de partes, por `part_type` e autor)

1. **O nome do autor não separa o Fin dos workflows.** Todo `bot` se chama "Cami" (item 3). O `id` e o `email` também não separam (V6).
2. **O resumo de transbordo tem `part_type` próprio, `conversation_summary`.** São 4.178 partes em 4.124 conversas, todas no formato "Question / Summary", e mais 6 em `merged_primary_conversation`. No Intercom, esse resumo é escrito para o atendente. **Inferimos** que o cliente não o vê, mas não verificamos. A query de referência o exclui da transcrição.
3. **Os eventos do Fin sem corpo** marcam onde ele agiu. `ai_agent_event` tem 112.376 partes em 5.177 conversas. Também aparecem `custom_action_started` / `custom_action_finished`, `operator_workflow_event`, `fin_guidance_applied` e `quick_reply`.
4. **Notas internas:** as de `bot` são o Fin explicando os atributos que preencheu e erros da API do Fin; as de `admin` são macros. Ambas já saíam com `part_type != 'note'`.
5. **Partes `open` com corpo** são mensagens reais de cliente e de humano, mas também trazem respostas de CSAT ("Boa", "Ruim 👎", "Dê sua opinião:: ..."). Ficam na transcrição; a Verificação deve ignorá-las.
6. **"Preview User"** tem 139 partes em 39 conversas. São conversas de teste do Intercom e saem.
7. **NPS:** os corpos com "Nome da Pesquisa: [Oficial_Pro|Oficial_Mais] 2026 pNPS Ciclo 2" vêm de cliente e de admin. Um único autor, "Luane R.", aparece em 103 conversas. **Decidido por Caio em 2026-12-03:** a query exclui a conversa inteira quando algum corpo contém "Nome da Pesquisa:". Nada é alterado no BigQuery; o filtro fica só na query.
8. **Bots do próprio cliente no WhatsApp** aparecem como `CLIENTE:`, por exemplo "Agradecemos sua mensagem. Não estamos disponíveis...". Não há como filtrar pelos dados; a Verificação deve tratá-las como ruído.
9. **Voz** é rara (`call_summary`, `fin_voice_transcript_*`) e fica fora da transcrição, porque não tem `comment`.

### Versão anterior, sobre a tabela concatenada (descartada)

Perde 36% das Conversas com Fin (item 1). Fica registrada porque foi a que validou o cruzamento das tabelas e o formato do link.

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

## Queries de validação

Rodar no console do BigQuery ou pelo Metabase do Blue, quando o piloto for liberado.

### V9: Conversas sem conteúdo para a Verificação (executada em 2026-12-03)

**Decisão de Caio (2026-12-03):** excluir essas Conversas na query de referência, antes de `ORDER BY RAND() LIMIT 100`, mantendo até 100 Conversas classificadas como tendo conteúdo. Na etapa da V9, a exclusão ainda aguardava validação; após a revisão da V10, a regra foi incorporada à versão 3 da query de referência. A amostra da v3 teve quatro casos residuais sem conteúdo, aceitos e registrados abaixo como limitações conhecidas.

**Regra testada:** marcar uma Conversa somente se houver pelo menos uma parte visível do cliente e todas as suas partes visíveis forem textos inteiros reconhecidos como cumprimento ou CSAT, avaliação numérica, agradecimento ou pedido de atendente. A comparação ignora caixa, tags HTML e espaços nas extremidades, e aceita pontuação final limitada. Não busca palavras dentro de textos maiores. As expressões eram deliberadamente restritas.

Parte visível do cliente sem corpo, vazia, com imagem ou link impede a marcação: pode conter contexto ou anexo. Mensagens desconhecidas também impedem a marcação, mesmo que a Conversa termine na fila. Assim, o teste prioriza não excluir uma pergunta real, mas pode deixar passar Conversas sem conteúdo. Não usamos a ausência de resposta após a primeira pergunta como exclusão: `BOT:` mistura Fin e workflows, e uma pergunta sem resposta continua sendo conteúdo. Tampouco se tenta distinguir Fin de workflows.

**O que rodar:** a V9 reproduz o universo da query de referência v2, antes do sorteio, inclusive os filtros de encerramento, NPS e Preview User e a poda por `updated_at`. As linhas `total` contam as Conversas marcadas e não marcadas nos últimos 30 dias; `amostra` traz até 20 aleatórias de cada grupo; `exemplo_issue` mostra os IDs da issue que ainda estiverem no universo, mesmo que também saiam na amostra. Os trechos são apenas para revisão no console e podem conter nomes: não os copie para a issue, o PR ou este documento. Confira também a Conversa completa pelo ID quando o trecho não bastar.

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH partes AS (
  SELECT
    intercom_conversation_id,
    part_type,
    JSON_VALUE(author, '$.type') AS autor_tipo,
    JSON_VALUE(author, '$.name') AS autor_nome,
    REGEXP_REPLACE(body, r'</?p[^>]*>', '') AS corpo,
    created_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
excluidas AS (
  SELECT DISTINCT intercom_conversation_id
  FROM partes
  WHERE intercom_conversation_id IS NOT NULL
    AND (autor_nome = 'Preview User' OR corpo LIKE '%Nome da Pesquisa:%')
),
encerramentos AS (
  SELECT intercom_conversation_id, MAX(created_at) AS encerrada_at
  FROM partes
  WHERE part_type = 'close'
  GROUP BY 1
),
transcricoes AS (
  SELECT
    intercom_conversation_id,
    MAX(created_at) AS ultima_mensagem_at,
    STRING_AGG(
      CASE autor_tipo
        WHEN 'user' THEN 'CLIENTE: '
        WHEN 'bot' THEN 'BOT: '
        WHEN 'admin' THEN 'ATENDIMENTO HUMANO: '
        ELSE autor_tipo || ': '
      END || corpo,
      '\n' ORDER BY created_at
    ) AS transcricao
  FROM partes
  WHERE corpo IS NOT NULL
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
  GROUP BY 1
),
clientes AS (
  SELECT
    intercom_conversation_id,
    corpo,
    TRIM(NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC)) AS texto
  FROM partes
  WHERE autor_tipo = 'user'
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
),
classificacao AS (
  SELECT
    intercom_conversation_id,
    COUNT(*) > 0 AND COUNTIF(
      corpo IS NULL
      OR TRIM(corpo) = ''
      OR REGEXP_CONTAINS(LOWER(corpo), r'<\s*(img|a)\b')
      OR NOT COALESCE(REGEXP_CONTAINS(
        texto,
        r'^(boa(\s*👍)?|ruim(\s*👎)?|oi|olá|ola|bom dia|boa tarde|boa noite|dê sua opinião\s*::\s*[0-9]+|de sua opiniao\s*::\s*[0-9]+|obrigad[oa]|ok[ ,]+obrigad[oa]|deu certo[ ,]+obrigad[oa]|atendente|quero (um |uma )?atendente|quero falar com (um |uma )?atendente|falar com (um |uma )?atendente)[.! ]*$'
      ), FALSE)
    ) = 0 AS marcada
  FROM clientes
  GROUP BY 1
),
atributos AS (
  SELECT intercom_conversation_id, ai_agent_participated
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
universo AS (
  SELECT t.intercom_conversation_id, t.transcricao, COALESCE(c.marcada, FALSE) AS marcada
  FROM transcricoes t
  JOIN encerramentos e USING (intercom_conversation_id)
  JOIN atributos a USING (intercom_conversation_id)
  LEFT JOIN classificacao c USING (intercom_conversation_id)
  WHERE a.ai_agent_participated
    AND e.encerrada_at >= inicio
    AND e.encerrada_at >= t.ultima_mensagem_at
    AND t.intercom_conversation_id NOT IN (SELECT intercom_conversation_id FROM excluidas)
),
amostradas AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY marcada ORDER BY RAND()) AS posicao
  FROM universo
)
SELECT 'total' AS tipo, marcada, COUNT(*) AS total,
  CAST(NULL AS INT64) AS intercom_conversation_id, CAST(NULL AS STRING) AS trecho
FROM universo
GROUP BY marcada
UNION ALL
SELECT 'amostra', marcada, NULL, intercom_conversation_id, SUBSTR(transcricao, 1, 1000)
FROM amostradas
WHERE posicao <= 20
UNION ALL
SELECT 'exemplo_issue', marcada, NULL, intercom_conversation_id, SUBSTR(transcricao, 1, 1000)
FROM universo
WHERE intercom_conversation_id IN (
  215476914591054, 215476970638182, 215476773981414, 215476994977642,
  215476838539558, 215476787696144, 215477147855057, 215477132349514
)
ORDER BY tipo, marcada, intercom_conversation_id;
```

**Resultado da execução de Caio em 2026-12-03 (últimos 30 dias):**

| Marcada | Conversas |
| :--- | ---: |
| Sim | 1.945 |
| Não | 26.078 |

Foram marcadas 1.945 de 28.023 Conversas (6,9%). Na amostra de 100 da query de referência v2, cerca de 10% pareciam não ter conteúdo, indicando que a V9 marca menos do que a revisão inicial sugeria.

Na revisão de 20 marcadas, todas eram de fato sem conteúdo: cumprimentos; avaliações CSAT residuais sem continuação; ou pedido de atendente seguido apenas por mensagens de workflow. Não houve falso positivo. Na revisão de 20 não marcadas, não houve caso claro de Conversa sem conteúdo; 215476870161758 foi considerado limítrofe.

Dos oito exemplos da issue, quatro foram marcados: 215476773981414, 215476787696144, 215476914591054 e 215476970638182. Os quatro falsos negativos foram 215476838539558 (resposta curta fora da lista), 215476994977642 (avaliação numérica), 215477147855057 (opções de menu e pedido de atendente não listados) e 215477132349514 (mensagem com cumprimento, pedido de suporte e identificador).

**Conclusão da etapa V9:** a V9 não atendeu ao critério de cobertura. A V10 testou remoção de fragmentos neutros, ignorou partes do cliente com `body` NULL, preservou corpo vazio como conteúdo e acrescentou um diagnóstico dessas partes por `part_type`. As opções de menu frequentes após a mensagem de escolha foram inferidas dos dados, além das opções observadas na amostra. A revisão posterior da V10 está registrada abaixo.

### V10: remover fragmentos neutros e diagnosticar partes sem corpo (executada em 2026-12-03)

**O que cada saída responde:** `total` compara quantas Conversas dos últimos 30 dias seriam marcadas ou não; `amostra` mostra até 20 Conversas aleatórias por grupo; `exemplo_issue` mostra os oito IDs da issue que ainda estiverem no universo. `diagnostico_body_null` conta partes do cliente com `body` NULL por `part_type`. Os trechos das amostras e dos exemplos têm até 2.000 caracteres, podem conter nomes e devem ser revisados apenas no console do BigQuery — não os copie para a issue, o PR ou este documento.

O classificador remove fragmentos neutros em cada mensagem do cliente, inclusive quando aparecem junto a outros fragmentos. Usa limites com `(^|[^\p{L}])` e `([^\p{L}]|$)` para respeitar letras Unicode. Depois da remoção, só pontuação, espaços e emoji contam como neutros. Corpo exatamente vazio (`''`) e mensagens com possível imagem ou link continuam contando como conteúdo. Partes com `body` NULL são ignoradas na classificação, mas aparecem no diagnóstico. As opções de menu encontradas pelo menos três vezes logo após a mensagem do Fin que pede uma escolha entram dinamicamente como opções neutras; a lista observada na amostra também fica explícita na expressão.

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH RECURSIVE partes AS (
  SELECT
    id,
    intercom_conversation_id,
    part_type,
    JSON_VALUE(author, '$.type') AS autor_tipo,
    JSON_VALUE(author, '$.name') AS autor_nome,
    REGEXP_REPLACE(body, r'</?p[^>]*>', '') AS corpo,
    created_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
excluidas AS (
  SELECT DISTINCT intercom_conversation_id
  FROM partes
  WHERE intercom_conversation_id IS NOT NULL
    AND (autor_nome = 'Preview User' OR corpo LIKE '%Nome da Pesquisa:%')
),
encerramentos AS (
  SELECT intercom_conversation_id, MAX(created_at) AS encerrada_at
  FROM partes
  WHERE part_type = 'close'
  GROUP BY 1
),
transcricoes AS (
  SELECT
    intercom_conversation_id,
    MAX(created_at) AS ultima_mensagem_at,
    STRING_AGG(
      CASE autor_tipo
        WHEN 'user' THEN 'CLIENTE: '
        WHEN 'bot' THEN 'BOT: '
        WHEN 'admin' THEN 'ATENDIMENTO HUMANO: '
        ELSE autor_tipo || ': '
      END || corpo,
      '\n' ORDER BY created_at
    ) AS transcricao
  FROM partes
  WHERE corpo IS NOT NULL
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
  GROUP BY 1
),
partes_com_bot_anterior AS (
  SELECT
    *,
    LAST_VALUE(IF(autor_tipo = 'bot', corpo, NULL) IGNORE NULLS) OVER (
      PARTITION BY intercom_conversation_id
      ORDER BY created_at
      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    ) AS bot_anterior
  FROM partes
),
opcoes_menu AS (
  SELECT
    TRIM(REGEXP_REPLACE(
      NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS texto_opcao
  FROM partes_com_bot_anterior
  WHERE autor_tipo = 'user'
    AND corpo IS NOT NULL
    AND REGEXP_CONTAINS(
      NORMALIZE_AND_CASEFOLD(bot_anterior, NFKC),
      r'escolha uma das opções abaixo'
    )
  GROUP BY texto_opcao
  HAVING COUNT(*) >= 3
    AND LENGTH(texto_opcao) <= 80
    AND texto_opcao != ''
),
clientes AS (
  SELECT
    id,
    intercom_conversation_id,
    corpo,
    TRIM(NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC)) AS texto
  FROM partes
  WHERE autor_tipo = 'user'
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
),
limpeza AS (
  SELECT id, texto AS residuo
  FROM clientes
  WHERE corpo IS NOT NULL
  UNION ALL
  SELECT
    id,
    REGEXP_REPLACE(
      residuo,
      r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
      r'\1 \2'
    )
  FROM limpeza
  WHERE REGEXP_REPLACE(
    residuo,
    r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
    r'\1 \2'
  ) != residuo
),
limpeza_final AS (
  SELECT
    id,
    ARRAY_AGG(residuo ORDER BY LENGTH(residuo) LIMIT 1)[OFFSET(0)] AS residuo
  FROM limpeza
  GROUP BY id
),
residuos AS (
  SELECT
    c.*,
    COALESCE(l.residuo, c.texto) AS residuo,
    TRIM(REGEXP_REPLACE(
      COALESCE(l.residuo, c.texto),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS residuo_opcao
  FROM clientes c
    LEFT JOIN limpeza_final l USING (id)
),
mensagens AS (
  SELECT
    r.*,
    o.texto_opcao IS NOT NULL AS eh_opcao_menu
  FROM residuos r
  LEFT JOIN opcoes_menu o
    ON r.residuo_opcao = o.texto_opcao
),
classificacao AS (
  SELECT
    intercom_conversation_id,
    COUNT(*) > 0 AND COUNTIF(
      corpo IS NOT NULL AND (
        corpo = ''
        OR REGEXP_CONTAINS(corpo, r'<\s*(img|a)(?:\s|/|>)|https?://')
        OR (
          REGEXP_CONTAINS(residuo, r'[\p{L}\p{N}]')
          AND NOT eh_opcao_menu
        )
      )
    ) = 0 AS marcada
  FROM mensagens
  GROUP BY 1
),
atributos AS (
  SELECT intercom_conversation_id, ai_agent_participated
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
universo AS (
  SELECT
    t.intercom_conversation_id,
    t.transcricao,
    COALESCE(c.marcada, FALSE) AS marcada
  FROM transcricoes t
  JOIN encerramentos e USING (intercom_conversation_id)
  JOIN atributos a USING (intercom_conversation_id)
  LEFT JOIN classificacao c USING (intercom_conversation_id)
  WHERE a.ai_agent_participated
    AND e.encerrada_at >= inicio
    AND e.encerrada_at >= t.ultima_mensagem_at
    AND t.intercom_conversation_id NOT IN (
      SELECT intercom_conversation_id FROM excluidas
    )
),
amostradas AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY marcada ORDER BY RAND()) AS posicao
  FROM universo
),
diagnostico_body_null AS (
  SELECT part_type, COUNT(*) AS total
  FROM partes
  WHERE autor_tipo = 'user'
    AND corpo IS NULL
  GROUP BY part_type
)
SELECT
  'total' AS tipo,
  marcada,
  COUNT(*) AS total,
  CAST(NULL AS INT64) AS intercom_conversation_id,
  CAST(NULL AS STRING) AS trecho
FROM universo
GROUP BY marcada
UNION ALL
SELECT
  'amostra', marcada, NULL, intercom_conversation_id,
  SUBSTR(transcricao, 1, 2000)
FROM amostradas
WHERE posicao <= 20
UNION ALL
SELECT
  'exemplo_issue', marcada, NULL, intercom_conversation_id,
  SUBSTR(transcricao, 1, 2000)
FROM universo
WHERE intercom_conversation_id IN (
  215476914591054, 215476970638182, 215476773981414, 215476994977642,
  215476838539558, 215476787696144, 215477147855057, 215477132349514
)
UNION ALL
SELECT
  'diagnostico_body_null', CAST(NULL AS BOOL), total,
  CAST(NULL AS INT64), part_type
FROM diagnostico_body_null
ORDER BY tipo, marcada, intercom_conversation_id;
```

**Resultado da execução de Caio em 2026-12-03 (últimos 30 dias):**

| Marcada | Conversas |
| :--- | ---: |
| Sim | 2.375 |
| Não | 25.613 |

Foram marcadas 2.375 de 27.988 Conversas (8,5%; a V9 marcou 6,9%). `diagnostico_body_null` não retornou linhas: não houve partes do cliente com `body` NULL nos 60 dias consultados.

Na amostra de 20 marcadas, todas eram sem conteúdo e não houve falso positivo; as opções de menu identificadas a partir dos dados também não causaram falso positivo. Dos oito exemplos da issue, todos foram marcados. Na amostra de 20 não marcadas, dois casos eram sem conteúdo: 215476800433522 (resposta com o nome do cliente) e 215476800564412 (mensagens curtas de encerramento). Também foi encontrada a Conversa de teste 215477093175138, cuja mensagem do bot contém o aviso de prévia sem o autor "Preview User"; a V11 inclui esse texto no filtro de exclusão.

**Decisão de Caio (2026-12-03):** resposta com o nome do cliente continua sendo conteúdo. Muitas Conversas começam com o bot perguntando como prefere chamá-lo, sem que o cliente necessariamente responda com o nome; não haverá tratamento especial para essa pergunta. 215476800433522 é uma limitação conhecida, não um falso negativo a corrigir.

**Conclusão:** a regra foi validada na V10 e as frases de encerramento e o filtro para Conversas de teste foram validados na V11. A regra foi incorporada à query de referência v3, que foi executada e revisada por Caio; os resultados estão acima.

### V11: validar fragmentos de encerramento e filtro de prévias (executada em 2026-12-03)

**Saídas:** iguais às da V10 (`total`, `amostra`, `exemplo_issue`), sem o diagnóstico de partes com `body` NULL. O trecho da transcrição tem até 2.000 caracteres e deve ser revisado somente no console do BigQuery, pois pode conter nomes.

**Critério de revisão:** os oito exemplos originais da issue devem estar marcados, não deve haver falso positivo nas 20 Conversas marcadas e 215476800564412 também deve estar marcada. 215476800433522 permanece como conteúdo conforme decisão de Caio. A CTE `excluidas` remove ainda Conversas cujo bot tenha enviado a mensagem de prévia observada.

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH RECURSIVE partes AS (
  SELECT
    id,
    intercom_conversation_id,
    part_type,
    JSON_VALUE(author, '$.type') AS autor_tipo,
    JSON_VALUE(author, '$.name') AS autor_nome,
    REGEXP_REPLACE(body, r'</?p[^>]*>', '') AS corpo,
    created_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
excluidas AS (
  SELECT DISTINCT intercom_conversation_id
  FROM partes
  WHERE intercom_conversation_id IS NOT NULL
    AND (
      autor_nome = 'Preview User'
      OR corpo LIKE '%Nome da Pesquisa:%'
      OR (autor_tipo = 'bot' AND LOWER(corpo) LIKE '%isso é só uma prévia%')
    )
),
encerramentos AS (
  SELECT intercom_conversation_id, MAX(created_at) AS encerrada_at
  FROM partes
  WHERE part_type = 'close'
  GROUP BY 1
),
transcricoes AS (
  SELECT
    intercom_conversation_id,
    MAX(created_at) AS ultima_mensagem_at,
    STRING_AGG(
      CASE autor_tipo
        WHEN 'user' THEN 'CLIENTE: '
        WHEN 'bot' THEN 'BOT: '
        WHEN 'admin' THEN 'ATENDIMENTO HUMANO: '
        ELSE autor_tipo || ': '
      END || corpo,
      '\n' ORDER BY created_at
    ) AS transcricao
  FROM partes
  WHERE corpo IS NOT NULL
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
  GROUP BY 1
),
partes_com_bot_anterior AS (
  SELECT
    *,
    LAST_VALUE(IF(autor_tipo = 'bot', corpo, NULL) IGNORE NULLS) OVER (
      PARTITION BY intercom_conversation_id
      ORDER BY created_at
      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    ) AS bot_anterior
  FROM partes
),
opcoes_menu AS (
  SELECT
    TRIM(REGEXP_REPLACE(
      NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS texto_opcao
  FROM partes_com_bot_anterior
  WHERE autor_tipo = 'user'
    AND corpo IS NOT NULL
    AND REGEXP_CONTAINS(
      NORMALIZE_AND_CASEFOLD(bot_anterior, NFKC),
      r'escolha uma das opções abaixo'
    )
  GROUP BY texto_opcao
  HAVING COUNT(*) >= 3
    AND LENGTH(texto_opcao) <= 80
    AND texto_opcao != ''
),
clientes AS (
  SELECT
    id,
    intercom_conversation_id,
    corpo,
    TRIM(NORMALIZE_AND_CASEFOLD(REGEXP_REPLACE(corpo, r'<[^>]*>', ''), NFKC)) AS texto
  FROM partes
  WHERE autor_tipo = 'user'
    AND part_type NOT IN ('note', 'conversation_summary', 'merged_primary_conversation', 'close')
),
limpeza AS (
  SELECT id, texto AS residuo
  FROM clientes
  WHERE corpo IS NOT NULL
  UNION ALL
  SELECT
    id,
    REGEXP_REPLACE(
      residuo,
      r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|j[aá]\s+resolvi|resolvido|tudo\s+(?:certo|bem)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
      r'\1 \2'
    )
  FROM limpeza
  WHERE REGEXP_REPLACE(
    residuo,
    r'(^|[^\p{L}])(?:id\s*:\s*\p{N}+|d[eê]\s+sua\s+opini[aã]o|preciso\s+de\s+(?:suporte|ajuda)|atendimento\s+humano|falar\s+com\s+(?:um\s+|uma\s+)?(?:atendente|humano)|quero\s+(?:falar\s+com\s+)?(?:um\s+|uma\s+)?(?:atendente|humano|atendimento\s+humano)|j[aá]\s+resolvi|resolvido|tudo\s+(?:certo|bem)|seguir\s+para\s+a\s+fila|outras\s+d[uú]vidas|j[aá]\s+sou\s+cliente|financeiro\s+e\s+bancos|meu\s+plano\s+e\s+pagamento|acesso\s+e\s+usu[aá]rios|vendas,\s*compras,\s*estoque|boa(?:\s+(?:tarde|noite))?|bom\s+dia|ruim|ol[aá]|oi|obrigad[oa]s?|valeu|obg|deu\s+certo|ok|atendente|humano|sim|n[aã]o|\p{N}+)([^\p{L}]|$)',
    r'\1 \2'
  ) != residuo
),
limpeza_final AS (
  SELECT
    id,
    ARRAY_AGG(residuo ORDER BY LENGTH(residuo) LIMIT 1)[OFFSET(0)] AS residuo
  FROM limpeza
  GROUP BY id
),
residuos AS (
  SELECT
    c.*,
    COALESCE(l.residuo, c.texto) AS residuo,
    TRIM(REGEXP_REPLACE(
      COALESCE(l.residuo, c.texto),
      r'^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$',
      ''
    )) AS residuo_opcao
  FROM clientes c
  LEFT JOIN limpeza_final l USING (id)
),
mensagens AS (
  SELECT
    r.*,
    o.texto_opcao IS NOT NULL AS eh_opcao_menu
  FROM residuos r
  LEFT JOIN opcoes_menu o
    ON r.residuo_opcao = o.texto_opcao
),
classificacao AS (
  SELECT
    intercom_conversation_id,
    COUNT(*) > 0 AND COUNTIF(
      corpo IS NOT NULL AND (
        corpo = ''
        OR REGEXP_CONTAINS(corpo, r'<\s*(img|a)(?:\s|/|>)|https?://')
        OR (
          REGEXP_CONTAINS(residuo, r'[\p{L}\p{N}]')
          AND NOT eh_opcao_menu
        )
      )
    ) = 0 AS marcada
  FROM mensagens
  GROUP BY 1
),
atributos AS (
  SELECT intercom_conversation_id, ai_agent_participated
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE updated_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
),
universo AS (
  SELECT
    t.intercom_conversation_id,
    t.transcricao,
    COALESCE(c.marcada, FALSE) AS marcada
  FROM transcricoes t
  JOIN encerramentos e USING (intercom_conversation_id)
  JOIN atributos a USING (intercom_conversation_id)
  LEFT JOIN classificacao c USING (intercom_conversation_id)
  WHERE a.ai_agent_participated
    AND e.encerrada_at >= inicio
    AND e.encerrada_at >= t.ultima_mensagem_at
    AND t.intercom_conversation_id NOT IN (
      SELECT intercom_conversation_id FROM excluidas
    )
),
amostradas AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY marcada ORDER BY RAND()) AS posicao
  FROM universo
)
SELECT
  'total' AS tipo,
  marcada,
  COUNT(*) AS total,
  CAST(NULL AS INT64) AS intercom_conversation_id,
  CAST(NULL AS STRING) AS trecho
FROM universo
GROUP BY marcada
UNION ALL
SELECT
  'amostra', marcada, NULL, intercom_conversation_id,
  SUBSTR(transcricao, 1, 2000)
FROM amostradas
WHERE posicao <= 20
UNION ALL
SELECT
  'exemplo_issue', marcada, NULL, intercom_conversation_id,
  SUBSTR(transcricao, 1, 2000)
FROM universo
WHERE intercom_conversation_id IN (
  215476914591054, 215476970638182, 215476773981414, 215476994977642,
  215476838539558, 215476787696144, 215477147855057, 215477132349514,
  215476800564412
)
ORDER BY tipo, marcada, intercom_conversation_id;
```

**Resultado da execução de Caio em 2026-12-03 (últimos 30 dias):**

| Marcada | Conversas |
| :--- | ---: |
| Sim | 2.430 |
| Não | 25.580 |

Foram marcadas 2.430 de 28.010 Conversas (8,7%; a V10 marcou 8,5%). Os nove exemplos da issue ficaram marcados, inclusive 215476800564412.

Na amostra de 20 marcadas, 18 Conversas eram claramente sem conteúdo. As outras duas, 215476766921214 e 215477089884378, são casos de fronteira: a única mensagem relevante do cliente é um número longo solto, interpretado na conversa como número de chamado. Na amostra de 20 não marcadas, 215476888745398 não tinha conteúdo para a Verificação; a frase de espera e o botão "Obtenha mais ajuda" continuam como limitação da regra.

**Decisão de Caio (2026-12-03):** a regra da V11 é aceita como está. Números longos soltos e o botão "Obtenha mais ajuda" ficam como limitações conhecidas; não ajustar a regra nem as consultas nesta etapa.

**Etapa concluída:** a query de referência v3 foi executada por Caio e a amostra de 100 Conversas foi revisada em 2026-12-03. A consulta e a regra permanecem inalteradas; os casos residuais estão documentados como limitações aceitas.

**V1: origem das mensagens das conversas do Intercom com Fin** (executada; resultado no item 1)

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY);

WITH conversas_fin AS (
  SELECT CAST(intercom_conversation_id AS STRING) AS intercom_conversation_id
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
  WHERE ai_agent_participated
    AND updated_at >= inicio
),
origens AS (
  SELECT
    intercom_conversation_id,
    STRING_AGG(DISTINCT source ORDER BY source) AS origens
  FROM `contaazul-ssbi.silver_serve.zendesk_chatbot_messages`
  WHERE intercom_conversation_id IS NOT NULL
    AND created_at >= DATETIME_SUB(inicio, INTERVAL 30 DAY)
  GROUP BY 1
)
SELECT
  COALESCE(o.origens, 'sem mensagens') AS origem_das_mensagens,
  COUNT(*) AS conversas,
  ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct,
  ANY_VALUE(c.intercom_conversation_id) AS exemplo_id
FROM conversas_fin c
LEFT JOIN origens o USING (intercom_conversation_id)
GROUP BY 1
ORDER BY conversas DESC
```

**V2/V3: partes por tipo e autor** (executada em 2026-12-03 sobre `ingestion_intercom_conversation_parts`, numa versão que junta as duas; resultado na seção "O que a V2/V3 mostrou")

As versões originais abaixo foram substituídas.

**V2 (original): nome do Fin entre os autores `bot`**

```sql
SELECT actor_name, COUNT(*) AS mensagens
FROM `contaazul-ssbi.silver_serve.zendesk_chatbot_messages`
WHERE source = 'intercom' AND actor_type = 'bot'
  AND created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
GROUP BY 1 ORDER BY 2 DESC
```

**V3 (original): tipos de evento com corpo (existem notas internas?)**

```sql
SELECT part_type, JSON_VALUE(author, '$.type') AS autor, COUNT(*) AS eventos
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
WHERE body IS NOT NULL
  AND updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 7 DAY)
GROUP BY 1, 2 ORDER BY 3 DESC
```

**V4: latência das tabelas que a Execução lê**

```sql
SELECT 'conversation_parts' AS tabela,
  MAX(created_at) AS ultimo_evento,
  DATETIME_DIFF(CURRENT_DATETIME('America/Sao_Paulo'), MAX(created_at), MINUTE) AS atraso_min
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
WHERE updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 2 DAY)
UNION ALL
SELECT 'conversations',
  MAX(updated_at),
  DATETIME_DIFF(CURRENT_DATETIME('America/Sao_Paulo'), MAX(updated_at), MINUTE)
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
WHERE updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 2 DAY)
```

Rodar em dois ou três horários diferentes, porque um único valor mostra o atraso só naquele momento.

**Resultado (2026-12-03, uma medição):** `conversations` com atraso de 74 min (último evento às 15:08:02) e `conversation_parts` com 73 min (15:09:00).

**V5: respostas do Fin com link para a Central de Ajuda**

```sql
SELECT
  COUNTIF(REGEXP_CONTAINS(message_body, r'ajuda\.contaazul\.com')) AS com_link,
  COUNT(*) AS total
FROM `contaazul-ssbi.silver_serve.zendesk_chatbot_messages`
WHERE source = 'intercom' AND actor_type = 'bot'
  AND created_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
```

Já respondida pela amostra de 100 (item 7): as fontes estão no corpo.

**V6: o JSON `author` separa o Fin dos workflows?**

```sql
SELECT
  JSON_VALUE(author, '$.id') AS autor_id,
  JSON_VALUE(author, '$.email') AS autor_email,
  part_type,
  COUNT(*) AS partes,
  COUNT(DISTINCT intercom_conversation_id) AS conversas,
  COUNTIF(body LIKE '%Sources%' OR body LIKE '%data-article-id%') AS com_fonte,
  ARRAY_TO_STRING(ARRAY_AGG(SUBSTR(body, 1, 120) ORDER BY RAND() LIMIT 3), ' || ') AS exemplos
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
WHERE JSON_VALUE(author, '$.type') = 'bot'
  AND body IS NOT NULL
  AND updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 7 DAY)
GROUP BY 1, 2, 3
ORDER BY partes DESC
```

Se algum `autor_id` concentrar as respostas com fonte e outro concentrar as mensagens fixas de fila e CSAT, o id separa o Fin. Se houver um id só, o próximo passo é cruzar cada `comment` de bot com o `ai_agent_event` mais próximo na mesma conversa.

**Resultado (executada em 2026-12-03):** **há um único autor de bot**, `10112391` / `operator+x4vo131o@intercom.io`, em todas as partes: 141.574 `comment` em 15.169 conversas, 11.768 `note`, 4.170 `conversation_summary`, 10 `close`, 6 `merged_primary_conversation` e 1 `call_summary`. O id não separa o Fin dos workflows. Os exemplos de `comment` misturam resposta do Fin ("Entendo a sua dúvida! Esse prazo de visualização pode variar...") e texto de workflow ("Pra eu te direcionar da melhor forma, me conta: como você quer seguir? 👇").

Só 15 das 141.574 partes têm "Sources" ou `data-article-id`, o que é pouco perto da amostra de 100. Pode ser que a maioria das citações esteja em outro formato, como links para `ajuda.contaazul.com`, que o mascaramento reescreve como `ca-link://ajuda.contaazul.com`. A V7 conta isso também.

**V7: separar o Fin pela repetição do texto e pelo `ai_agent_event`**

```sql
DECLARE inicio DATETIME DEFAULT DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 7 DAY);

WITH partes AS (
  SELECT id, intercom_conversation_id, part_type, JSON_VALUE(author, '$.type') AS autor_tipo, body, created_at
  FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversation_parts`
  WHERE updated_at >= inicio
),
bot AS (
  SELECT * FROM partes
  WHERE part_type = 'comment' AND autor_tipo = 'bot' AND body IS NOT NULL
),
repeticao AS (
  -- workflow repete o mesmo texto em muitas conversas; resposta do Fin é escrita para cada uma
  SELECT body, COUNT(DISTINCT intercom_conversation_id) AS conversas_com_o_texto
  FROM bot GROUP BY 1
),
eventos_fin AS (
  SELECT intercom_conversation_id, created_at FROM partes WHERE part_type = 'ai_agent_event'
),
perto AS (
  SELECT b.id, COUNT(e.created_at) > 0 AS perto_de_ai_agent_event
  FROM bot b
  LEFT JOIN eventos_fin e
    ON e.intercom_conversation_id = b.intercom_conversation_id
   AND e.created_at BETWEEN DATETIME_SUB(b.created_at, INTERVAL 2 MINUTE) AND DATETIME_ADD(b.created_at, INTERVAL 2 MINUTE)
  GROUP BY 1
)
SELECT
  r.conversas_com_o_texto >= 20 AS texto_repetido,
  p.perto_de_ai_agent_event,
  COUNT(*) AS partes,
  COUNT(DISTINCT b.intercom_conversation_id) AS conversas,
  COUNTIF(b.body LIKE '%ajuda.contaazul.com%') AS com_link_ajuda,
  COUNTIF(b.body LIKE '%Sources%' OR b.body LIKE '%Fontes%' OR b.body LIKE '%data-article-id%') AS com_fonte,
  ARRAY_TO_STRING(ARRAY_AGG(SUBSTR(b.body, 1, 120) ORDER BY RAND() LIMIT 5), ' || ') AS exemplos
FROM bot b
JOIN repeticao r USING (body)
JOIN perto p USING (id)
GROUP BY 1, 2
ORDER BY 1, 2
```

O esperado é que o grupo "texto não repetido" concentre as respostas do Fin, e o grupo "texto repetido" as mensagens de workflow. Os exemplos de cada grupo mostram se o corte em 20 conversas e a janela de 2 minutos estão bons.

**Resultado (2026-12-03, 7 dias):**

| Texto repetido | Perto de `ai_agent_event` | Partes | Conversas | Link da Ajuda | Com fonte | O que há nos exemplos |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| não | sim | 22.696 | 4.959 | 439 | 11 | respostas do Fin |
| não | não | 26.947 | 8.638 | 121 | 4 | **mistura:** respostas do Fin ("Claro, te ajudo com isso") e workflows com variável ("Seu chamado foi aberto com sucesso! Número do...", "temos id suporte salvos como...") |
| sim | não | 72.229 | 13.848 | 0 | 0 | workflows: CSAT, confirmação de identidade, "Era isso que você estava procurando?" |
| sim | sim | 19.463 | 4.635 | 49 | 0 | workflows e boas-vindas ("Olá, eu sou a Cami...", "Consegui!", oferta de renegociação) |

A repetição do texto isola bem os workflows de texto fixo: são 91.692 partes e nenhuma com fonte. Porém os workflows com variável escapam, e o `ai_agent_event` não aparece perto de muitas respostas do Fin. Nenhum dos dois sinais separa o Fin de forma limpa. Caio decidiu manter tudo como `BOT:` (item 3).

**V8: preenchimento dos campos candidatos a filtro**

```sql
SELECT
  COUNT(*) AS conversas,
  COUNTIF(tags IS NOT NULL AND tags != '') AS com_tags,
  COUNTIF(brand IS NOT NULL) AS com_brand,
  COUNTIF(subjects IS NOT NULL) AS com_assunto,
  COUNTIF(subcategory IS NOT NULL) AS com_subcategoria,
  COUNTIF(fin_ai_agent_resolution_state IS NOT NULL) AS com_resolucao_fin,
  COUNTIF(conversation_rating IS NOT NULL) AS com_avaliacao,
  COUNT(DISTINCT subjects) AS assuntos_distintos,
  COUNT(DISTINCT subcategory) AS subcategorias_distintas,
  STRING_AGG(DISTINCT CAST(brand AS STRING), ', ') AS valores_brand,
  STRING_AGG(DISTINCT CAST(fin_ai_agent_resolution_state AS STRING), ', ') AS valores_resolucao
FROM `contaazul-ssbi.silver_serve.ingestion_intercom_conversations`
WHERE ai_agent_participated
  AND updated_at >= DATETIME_SUB(CURRENT_DATETIME('America/Sao_Paulo'), INTERVAL 30 DAY)
```

**Resultado (2026-12-03):** 49.086 Conversas com Fin em 30 dias.

| Campo | Preenchido | Valores |
| :--- | ---: | :--- |
| `tags` | 47.647 (97,1%) | não listados |
| `brand` | 49.086 (100%) | 12 valores, que misturam canal, produto e fila: Conta Azul - Pesquisas, Conta Azul (Fin default), Conta Azul, CS - Fin Ai, Chat Web \| FIN - CA Mais, Ouvidoria, CA de Bolso - IOS, CA de Bolso - Android, Fin - Ticket Off, CS - Conciex, Chat web \| CA PRO, WhatsApp - FIN AI |
| `subjects` | 36.091 (73,5%) | 7 distintos |
| `subcategory` | 36.507 (74,4%) | 39 distintos |
| `fin_ai_agent_resolution_state` | 46.039 (93,8%) | Assumed Resolution, Routed to team, Confirmed Resolution, Abandoned, Procedure Handoff |
| `conversation_rating` | 2.410 (4,9%) | — |
