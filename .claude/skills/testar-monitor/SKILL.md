---
name: testar-monitor
description: Testa um Monitor em Conversas sorteadas ou em IDs informados, sem gerar planilha, mede a taxa de acerto e sugere nova redação dos critérios. Use quando pedirem para testar um Monitor ou um Scorecard, ou conferir se os critérios funcionam.
---

# Testar Monitor

O teste roda o Monitor completo (sinalização, Verificação, Contradição e Scorecard), mas não gera arquivo: a pessoa confere cada resultado, marca como certo ou errado, e você mede a taxa de acerto e sugere nova redação. Vocabulário: `GLOSSARY.md`.

Rode os comandos da raiz do repositório. Se `python -m ferramentas` acusar módulo faltando, rode `python -m pip install --user -r requirements.txt`.

## 1. Preparar

Se a pessoa não disse qual Monitor, liste os de `monitores/` e pergunte. O teste aceita Monitor de qualquer status.

- **Amostra sorteada** (padrão): julga candidatas até juntar 10 sinalizadas e mostra também até 5 não sinalizadas, para conferir a sinalização nos dois sentidos.
- **IDs informados**: julga só as Conversas que a pessoa der, mesmo as que os filtros do Monitor deixariam de fora. Peça Conversas já encerradas, de antes de hoje e dos últimos 90 dias: o BigQuery recebe as Conversas com atraso de algumas horas, e a consulta só traz as encerradas. Os casos de `docs/conversas-de-referencia.md` servem aqui.

```
python -m ferramentas preparar-teste monitores/<slug>.md [--ids <id>,<id>,...]
```

Guarde a `pasta` que ele imprime.

## 2. Buscar as candidatas

Siga o passo 2 de `.claude/skills/executar-monitor/SKILL.md`, com a `pasta` do teste. No teste por IDs, `totalRows` menor que o número de IDs quer dizer que alguma não foi encontrada; o resultado lista quais. Explique à pessoa as causas possíveis: a Conversa ainda não foi encerrada ou foi reaberta, ainda não chegou ao BigQuery, foi encerrada há mais de 90 dias, o Fin não participou, ou é de teste, de NPS ou sem conteúdo.

## 3. Julgar

Dispare subagentes `general-purpose` com o mesmo prompt do passo 3 de `.claude/skills/executar-monitor/SKILL.md`, lotes de até 15 posições:

- **Amostra:** comece com 2 lotes, posições 0 a 30. Depois de cada onda, rode `python -m ferramentas situacao <pasta>` e mande lotes até `faltam` chegar a 0, as candidatas acabarem ou 90 Conversas terem sido julgadas. Se parar por esse limite, siga com as sinalizadas que houver e conte à pessoa que a taxa de sinalização ficou baixa.
- **IDs:** cubra todas as posições, de 0 a `totalRows`, numa só onda.

Mande lotes de novo para as `lacunas` que `situacao` mostrar.

## 4. Mostrar e marcar

```
python -m ferramentas resultado-teste <pasta>
```

Mostre cada Conversa, numerada, com o link e:

- se foi sinalizada e por quê; no teste por IDs, avise quando `passa_filtros` é falso, porque a Execução nem a julgaria;
- para as sinalizadas: Veredito, a justificativa, os Artigos de referência, a Contradição com os trechos, a Nota (e o critério crítico que a zerou, se houver) e a opção de cada critério do Scorecard com a justificativa.

Peça à pessoa que abra a Conversa no Intercom e marque o resultado. Pergunte com AskUserQuestion, até 4 Conversas por chamada. Cada pergunta traz o ID e o resultado em uma linha, e as opções:

- sinalizada: **Certo**, **Sinalização errada**, **Veredito ou Contradição errados**, **Scorecard errado** (a pessoa usa "Other" para dizer qual critério ou combinar erros);
- não sinalizada: **Certo**, **Devia ter sido sinalizada**.

Para cada erro, pergunte o que estaria certo, se a pessoa ainda não disse.

## 5. Taxa de acerto e sugestões

Mostre a taxa de acerto, Conversas certas sobre marcadas, com a base ("12 de 15, 80%"), e os erros por parte: sinalização, Veredito e Contradição, e cada critério do Scorecard.

Para cada parte com erro, compare a justificativa do julgamento com o que a pessoa disse e encontre a frase do texto que levou ao erro:

- **Sinalização:** os Critérios de sinalização, no corpo do Monitor.
- **Scorecard:** a descrição do critério, no corpo do Scorecard, e os rótulos das opções.
- **Veredito ou Contradição:** a Verificação é fixa para todos os Monitores ([ADR-0002](../../../docs/adr/0002-verificacao-fixa-contra-central-de-ajuda.md)), então não há redação do Monitor a mudar. Registre o caso para a pessoa, com o ID e o que ela disse estar certo, como candidato a Conversa de referência.

Sugira a nova redação como um antes e depois do trecho. Altere o arquivo só se a pessoa aceitar, rode `python -m ferramentas validar` e ofereça repetir o teste com `--ids` das Conversas que erraram, junto de algumas que acertaram.

## 6. Descartar

```
python -m ferramentas descartar-teste <pasta>
```

Cite Conversas só pelo `intercom_conversation_id` em tudo que for sair da sessão, porque as transcrições trazem nomes de clientes sem máscara.
