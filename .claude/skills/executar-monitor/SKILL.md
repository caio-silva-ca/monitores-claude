---
name: executar-monitor
description: Executa um Monitor de monitores/ e grava a Planilha da Execução (.xlsx). Use quando pedirem para executar ou rodar um Monitor.
---

# Executar Monitor

Uma **Execução** roda um único Monitor: busca as Conversas candidatas no BigQuery, julga os Critérios de sinalização até juntar o alvo de Conversas sinalizadas (100, salvo pedido), pontua cada uma no Scorecard e grava `<monitor>-<data-hora>.xlsx` na pasta atual. Vocabulário: `GLOSSARY.md`. Ainda não há Verificação nem Fila de revisão (issue #4).

Rode os comandos da raiz do repositório. Se `python -m ferramentas` acusar módulo faltando, rode `python -m pip install --user -r requirements.txt`.

## 1. Preparar

Se a pessoa não disse qual Monitor, liste os de `monitores/` com `status: ativo` e pergunte.

```
python -m ferramentas preparar monitores/<slug>.md [--alvo N]
```

O comando valida o Monitor e o Scorecard, recusa Monitor arquivado e cria a pasta da Execução com `consulta.sql`. Se recusar, mostre os erros à pessoa e pare. Guarde a `pasta` que ele imprime.

## 2. Buscar as candidatas

A consulta devolve milhares de transcrições. Elas não devem passar pelo seu contexto: só os subagentes leem as Conversas, uma por vez.

1. Leia `<pasta>/consulta.sql` e rode com `execute_sql_readonly`, `projectId: contaazul-ssbi` e `timeoutMs: 1000`. A consulta leva dezenas de segundos e usa `RAND()`, que impede o cache, então a resposta volta com `jobComplete: false`, o `jobId` e o `location`.
2. Chame `get_query_results` com esse `jobId`, `location`, `maxResults: 0` e `timeoutMs: 60000`, repetindo até `jobComplete: true`. O `totalRows` é o número de candidatas.
3. Registre:

   ```
   python -m ferramentas registrar <pasta> --job-id <jobId> --local <location> --candidatas <totalRows>
   ```

Se `totalRows` for 0, conte à pessoa que nenhuma Conversa passou pelos filtros do Monitor e pare.

## 3. Julgar em ondas

Cada subagente julga um **lote** de 25 posições do resultado, que já vem em ordem aleatória. Dispare os lotes de uma onda numa mesma mensagem, com o tipo `general-purpose`, até 5 por onda. O prompt de cada um é:

```
Julgue um lote de uma Execução de Monitor. Siga .claude/skills/executar-monitor/julgar-lote.md.
pasta: <pasta>
monitor: <caminho do Monitor>
scorecard: scorecards/<scorecard>.md
jobId: <jobId>
location: <location>
posicoes: <inicio> a <fim>   (fim exclusivo, no máximo <candidatas>)
```

Na primeira onda, mande 4 lotes a partir da posição 0. Depois de cada onda, rode:

```
python -m ferramentas situacao <pasta>
```

- Se houver `lacunas`, mande lotes só com essas posições na próxima onda.
- Estime a taxa de sinalização (`sinalizadas / julgadas`) e dimensione a próxima onda para cobrir o que `faltam`, com folga, a partir de `proxima_posicao`.
- A etapa termina quando `faltam` é 0 ou quando `esgotou` é verdadeiro e não há `lacunas`.

Se a taxa for tão baixa que juntar o alvo exigiria mais de 1.000 Conversas julgadas, pare e pergunte à pessoa se quer seguir, mostrando a estimativa.

## 4. Gravar a planilha

```
python -m ferramentas planilha <pasta>
```

Responda à pessoa com o caminho da planilha e os números do resumo: candidatas, julgadas, sinalizadas, aprovadas, Nota média e quantas o critério crítico zerou. Se a Execução terminou com menos sinalizadas que o alvo, diga que as candidatas acabaram. Cite Conversas só pelo `intercom_conversation_id`, porque as transcrições trazem nomes de clientes sem máscara.
