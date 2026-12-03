# Monitores

Avaliação da qualidade das **Conversas** atendidas pelo **Fin** no Intercom. É usada pela equipe de autoatendimento da Conta Azul no lugar dos Monitores nativos do Fin.

Os Monitores funcionam como os do Fin: selecionam Conversas por filtros e **Critérios de sinalização** e dão uma **Nota** a cada uma com um **Scorecard**. Há uma melhoria principal: toda Conversa avaliada passa por uma **Verificação**, que confere se as respostas do Fin estão corretas segundo a [Central de Ajuda](https://ajuda.contaazul.com/hc/pt-br) e mostra os **Artigos de referência** usados.

> **Status:** em construção. O desenho está fechado ([spec #1](https://github.com/caio-silva-ca/monitores-claude/issues/1)) e a implementação ainda não começou. Veja [Andamento](#andamento).

## Como funciona

Não há aplicação nem servidor. Tudo roda como skills do Claude Code, na sessão de quem dispara ([ADR-0001](docs/adr/0001-claude-code-como-motor-de-execucao.md)).

Uma **Execução** roda um único Monitor e faz isto:

1. Busca no BigQuery as Conversas do Intercom encerradas nos últimos 30 dias em que o Fin participou. Conversas só com humano nunca entram.
2. Aplica os filtros estruturados do Monitor e o tipo de Atendente (só Fin, Fin e humano, ou qualquer).
3. Sorteia a ordem das candidatas e julga os Critérios de sinalização até juntar 100 Conversas sinalizadas.
4. Faz três coisas com cada Conversa sinalizada:
   - **Verificação** das respostas do Fin contra a Central de Ajuda ([ADR-0002](docs/adr/0002-verificacao-fixa-contra-central-de-ajuda.md), [ADR-0003](docs/adr/0003-busca-publica-do-zendesk-para-artigos.md)). O resultado é um **Veredito**: Correta, Parcialmente correta, Incorreta ou Sem cobertura.
   - Verificação de **Contradição**: se um humano contradiz o Fin, o Veredito vira Incorreta e a Nota vai a 0%.
   - Cálculo da **Nota** no Scorecard. O Veredito entra como critério crítico.
5. Grava a planilha `<monitor>-<data-hora>.xlsx` na pasta onde a skill rodou, fora do git. A planilha tem duas abas:
   - **Execuções**: uma linha por Conversa.
   - **Fila de revisão**: as Conversas Parcialmente corretas e Incorretas, para o **Revisor** confirmar o Veredito e registrar a **Causa**.

Cada Execução é independente: não reaproveita nada de Execuções anteriores.

## Skills (planejadas)

| Skill | O que faz |
|---|---|
| Criar/editar | Entrevista a pessoa, grava o Monitor e o Scorecard em Markdown, roda o teste e abre um PR. A configuração só vale depois do merge. |
| Testar | Roda o Monitor em cerca de 10 Conversas sorteadas, ou em IDs informados. Não grava nada. Você marca cada resultado como certo ou errado e recebe sugestões de redação. |
| Executar | Roda um Monitor `ativo` e gera a planilha da Execução. |

## Estrutura

```
GLOSSARY.md      vocabulário do domínio: leia antes de mexer em qualquer coisa
docs/adr/        decisões de arquitetura
docs/agents/     configuração das skills de engenharia (issues, labels, docs)
monitores/       configurações dos Monitores (a criar)
scorecards/      configurações dos Scorecards (a criar)
```

## Pré-requisitos

- Claude Code aberto na pasta do repositório.
- Conector **Blue** autorizado no claude.ai, para ler a tabela `contaazul-ssbi.silver_serve.zendesk_concatened_messages` no BigQuery. Para conferir, rode `/mcp` no início da sessão.
- Para trabalhar nas issues sem o `gh` instalado: um token fine-grained do GitHub no `.env` (já ignorado pelo git), assim:

  ```
  GITHUB_TOKEN=github_pat_...
  ```

  O token precisa das permissões Issues, Contents e Pull requests com leitura e escrita.

## Andamento

A ordem é esta, e cada issue depende da anterior:

1. [#2](https://github.com/caio-silva-ca/monitores-claude/issues/2): levantar a tabela de Conversas no BigQuery e fechar os filtros estruturados.
2. [#3](https://github.com/caio-silva-ca/monitores-claude/issues/3): Execução de ponta a ponta, com Monitor e Scorecard em Markdown, sinalização, Nota e .xlsx.
3. [#4](https://github.com/caio-silva-ca/monitores-claude/issues/4): Verificação na Central de Ajuda, Contradição e Fila de revisão.
4. [#5](https://github.com/caio-silva-ca/monitores-claude/issues/5): skills de testar e de criar/editar.

Para implementar uma issue, abra uma sessão do Claude Code nesta pasta e peça:

```
Implemente a issue #N do GitHub (caio-silva-ca/monitores-claude). Leia a issue, a spec #1, o GLOSSARY.md e os ADRs em docs/adr. O token do GitHub está no .env. Ao terminar, crie uma branch, faça commit e abra um PR.
```
