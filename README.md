# Monitores

Avaliação da qualidade das **Conversas** atendidas pelo **Fin** no Intercom. É usada pela equipe de autoatendimento da Conta Azul no lugar dos Monitores nativos do Fin.

Os Monitores funcionam como os do Fin: selecionam Conversas por filtros e **Critérios de sinalização** e dão uma **Nota** a cada uma com um **Scorecard**. Há uma melhoria principal: toda Conversa avaliada passa por uma **Verificação**, que confere se as respostas do Fin estão corretas segundo a [Central de Ajuda](https://ajuda.contaazul.com/hc/pt-br) e mostra os **Artigos de referência** usados.

> **Status:** pronto para uso. As três skills, de configurar, testar e executar um Monitor, estão prontas, e a [spec #1](https://github.com/caio-silva-ca/monitores-claude/issues/1) foi concluída. Para começar, veja [Como começar](#como-começar).

## Em resumo

Tudo acontece numa conversa com o Claude, sem tela nova e sem programação:

1. **Criar um Monitor.** Você diz o que quer acompanhar, por exemplo "conversas sobre nota fiscal". O Claude faz uma entrevista e monta o Monitor: os critérios, escritos em português, que decidem quais Conversas entram, e a régua (Scorecard) com que elas são avaliadas. Dá para reaproveitar uma régua que já existe.
2. **Testar antes de usar.** O Claude roda o Monitor em 10 Conversas sinalizadas e 5 não sinalizadas, ou nas Conversas que você indicar, e mostra o resultado de cada uma. Você marca o que ficou certo ou errado, e ele mostra a taxa de acerto e sugere uma redação melhor para os critérios. O teste não gera planilha.
3. **Rodar quando quiser.** O Claude sorteia Conversas do último mês e usa a IA para julgar os critérios até juntar 100 que se encaixam no Monitor. Antes, filtros simples e sem IA (assunto, subcategoria, resolução do Fin, tags, palavras nas mensagens do cliente) já reduzem a lista, e as Conversas em que o cliente não perguntou nada ficam de fora.
4. **Receber a planilha.** Cada rodada gera uma planilha com a Nota de cada Conversa, se o Fin respondeu certo segundo a Central de Ajuda (com o artigo e o motivo), se um atendente humano contradisse o Fin e uma aba só com os casos que precisam de revisão humana.

## Como funciona

Não há aplicação nem servidor. Tudo roda como skills do Claude Code, na sessão de quem dispara ([ADR-0001](docs/adr/0001-claude-code-como-motor-de-execucao.md)).

Uma **Execução** roda um único Monitor e faz isto:

1. Busca no BigQuery as Conversas do Intercom encerradas nos últimos 30 dias em que o Fin participou, a partir da query de referência de [docs/conversas-no-bigquery.md](docs/conversas-no-bigquery.md). Ficam de fora:
   - Conversas só com humano;
   - Conversas de teste e respostas à pesquisa de NPS;
   - Conversas sem conteúdo, em que o cliente só cumprimenta, agradece, avalia ou pede um atendente ([#6](https://github.com/caio-silva-ca/monitores-claude/issues/6)).
2. Aplica os filtros estruturados do Monitor e o tipo de Atendente (só Fin, Fin e humano, ou qualquer).
3. Sorteia a ordem das candidatas e julga os Critérios de sinalização até juntar 100 Conversas sinalizadas.
4. Faz três coisas com cada Conversa sinalizada:
   - **Verificação** das respostas do Fin contra a Central de Ajuda ([ADR-0002](docs/adr/0002-verificacao-fixa-contra-central-de-ajuda.md), [ADR-0003](docs/adr/0003-busca-publica-do-zendesk-para-artigos.md)). O resultado é um **Veredito**: Correta, Parcialmente correta, Incorreta ou Sem cobertura.
   - Verificação de **Contradição**: se um humano contradiz o Fin, o Veredito vira Incorreta e a Nota vai a 0%. Complementar o Fin, ou oferecer numa negociação uma condição melhor que a dele, não é Contradição.
   - Cálculo da **Nota** no Scorecard. O Veredito entra como critério crítico.
5. Grava a planilha `<monitor>-<data-hora>.xlsx` na pasta onde a skill rodou, fora do git. A planilha tem duas abas:
   - **Execuções**: uma linha por Conversa.
   - **Fila de revisão**: as Conversas Parcialmente corretas e Incorretas, para o **Revisor** confirmar o Veredito e registrar a **Causa**.

Cada Execução é independente: não reaproveita nada de Execuções anteriores.

## Skills

| Skill | O que faz | Como pedir |
|---|---|---|
| Configurar | Cria, edita ou arquiva um Monitor e o Scorecard dele por entrevista, valida os arquivos e roda o teste. Não faz commit nem abre PR. | "crie um Monitor de conversas sobre nota fiscal" |
| Testar | Roda o Monitor em 10 Conversas sinalizadas e 5 não sinalizadas, sorteadas, ou nos IDs informados. Não gera planilha. Você marca cada resultado como certo ou errado e recebe a taxa de acerto e sugestões de redação. Os IDs precisam ser de Conversas já encerradas, de antes de hoje. | "teste o Monitor lancamentos-nao-aparecem" ou "teste o Monitor X com os IDs ..." |
| Executar | Roda um Monitor `ativo` e gera a planilha da Execução. Por padrão junta 100 Conversas sinalizadas; dá para pedir menos. | "execute o Monitor lancamentos-nao-aparecem" ou "... com alvo 20" |

**Custo.** Cada Conversa julgada gasta cerca de 9 mil tokens da conta de quem roda. Uma Execução com alvo 20 julgou 75 Conversas e gastou cerca de 650 mil tokens. Com o alvo padrão de 100, uma Execução julga de 300 a 700 Conversas, conforme a taxa de sinalização do Monitor. Um teste por IDs gasta cerca de 100 mil tokens para cada 5 Conversas.

## Como começar

As skills ficam no próprio repositório, em `.claude/skills/`, e não há nada para instalar à parte: quem abre o Claude Code na pasta do repositório já tem as três. Como tudo roda na sessão de quem dispara ([ADR-0001](docs/adr/0001-claude-code-como-motor-de-execucao.md)), cada pessoa prepara o próprio computador e a própria conta uma vez:

1. Clone o repositório:

   ```
   git clone https://github.com/caio-silva-ca/monitores-claude.git
   ```

2. Prepare o computador e a conta, como em [Pré-requisitos](#pré-requisitos).
3. Abra o Claude Code na pasta `monitores-claude` e peça, por exemplo, "teste o Monitor lancamentos-nao-aparecem".

Para receber as atualizações das skills e dos Monitores, rode `git pull` na pasta.

**Os Monitores que você cria ficam só no seu computador.** A skill de configurar grava os arquivos em `monitores/` e `scorecards/`, mas não faz commit. Para a equipe usar um Monitor seu, ele precisa entrar no repositório por um PR; peça ao Claude "abra um PR com o Monitor X" ou fale com quem mantém o repositório.

## Estrutura

```
GLOSSARY.md                      vocabulário do domínio: leia antes de mexer em qualquer coisa
docs/conversas-no-bigquery.md    Conversas no BigQuery: query de referência e validações
docs/conversas-de-referencia.md  Conversas com resultado esperado, para conferir a Verificação
docs/adr/                        decisões de arquitetura
docs/agents/                     configuração das skills de engenharia (issues, labels, docs)
.github/copilot-instructions.md  instruções para o Copilot trabalhar no repositório
.claude/skills/executar-monitor/ skill de Execução e instruções dos subagentes que julgam as Conversas
.claude/skills/testar-monitor/   skill de teste de um Monitor
.claude/skills/configurar-monitor/ skill de criar, editar e arquivar Monitores e Scorecards
monitores/                       configurações dos Monitores
scorecards/                      configurações dos Scorecards
ferramentas/                     validação, Nota, consulta, busca na Central de Ajuda e planilha (python -m ferramentas)
tests/                           testes (python -m unittest)
```

### Monitor

Markdown com frontmatter, em `monitores/<slug>.md`. O corpo traz os Critérios de sinalização.

```yaml
nome: Lançamentos não aparecem
scorecard: atendimento-do-fin   # arquivo scorecards/atendimento-do-fin.md
atendente: qualquer             # so_fin, fin_e_humano ou qualquer
status: ativo                   # ativo ou arquivado
filtros:                        # opcionais; cada um aceita uma lista de valores
  assunto: [Financeiro]         # também: subcategoria, resolucao_fin, tags
  texto: [duplic, em dobro]     # expressões regulares buscadas nas mensagens do cliente, sem diferenciar maiúsculas
```

Uma Conversa passa quando atende a todos os filtros. Dentro de um filtro, basta um dos valores.

### Scorecard

Markdown com frontmatter, em `scorecards/<slug>.md`. O corpo traz uma seção `## <nome do critério>` com a descrição de cada critério.

```yaml
nome: Atendimento do Fin
limite_aprovacao: 70
peso_veredito: 50           # peso do Veredito da Verificação na Nota, de 0 a 100
criterios:
  - nome: Clareza
    peso: 10                # de 0 a 100, relativo aos outros
    critico: false          # crítico com a opção de 0% zera a Nota
    opcoes:                 # pelo menos 2
      - {rotulo: Clara, valor: 100}
      - {rotulo: Confusa, valor: 0}
      - {rotulo: Não se aplica, valor: nao_pontuado}
```

A Nota é a média das opções ponderada pelos pesos, sem os critérios não pontuados; 100×60 + 50×30 + 100×10 sobre 100 dá 85%. O Veredito entra como mais um critério crítico, com o peso `peso_veredito`: Correta vale 100%, Parcialmente correta 50%, Incorreta zera a Nota e Sem cobertura fica fora da conta. Com Contradição, o Veredito é Incorreta. Para conferir os arquivos, rode `python -m ferramentas validar`.

## Pré-requisitos

- Claude Code aberto na pasta do repositório.
- **Python 3.10 ou mais novo.** Instale pela Microsoft Store ou pelo [python.org](https://www.python.org/downloads/). Para conferir, rode no terminal:

  ```
  python --version
  where.exe python
  ```

  O primeiro comando mostra a versão. O segundo lista os Pythons instalados, e o primeiro da lista é o que o terminal usa. Ter mais de um instalado não atrapalha, desde que as dependências estejam no que aparece primeiro.
- **As dependências do Python**, listadas em `requirements.txt`. Na primeira Execução, a skill pede permissão e as instala sozinha. Para instalar à mão:

  ```
  python -m pip install --user -r requirements.txt
  ```

- **O conector Google Cloud BigQuery** autorizado no claude.ai da pessoa, com leitura no projeto `contaazul-ssbi`, para ler as tabelas `silver_serve.ingestion_intercom_conversation_parts` e `ingestion_intercom_conversations`. Para conferir, rode `/mcp` no início da sessão.
- Para trabalhar nas issues sem o `gh` instalado: um token fine-grained do GitHub no `.env` (já ignorado pelo git), assim:

  ```
  GITHUB_TOKEN=github_pat_...
  ```

  O token precisa das permissões Issues, Contents e Pull requests com leitura e escrita.

## Andamento

A [spec #1](https://github.com/caio-silva-ca/monitores-claude/issues/1) foi entregue nesta ordem:

1. ✅ [#2](https://github.com/caio-silva-ca/monitores-claude/issues/2): levantar a tabela de Conversas no BigQuery e fechar os filtros estruturados.
   - ✅ [#6](https://github.com/caio-silva-ca/monitores-claude/issues/6): tirar do sorteio as Conversas sem conteúdo. Na amostra de 100, elas caíram de cerca de 10 para 4; os casos que restam estão documentados como limitações conhecidas.
2. ✅ [#3](https://github.com/caio-silva-ca/monitores-claude/issues/3): Execução de ponta a ponta, com Monitor e Scorecard em Markdown, sinalização, Nota e .xlsx.
3. ✅ [#4](https://github.com/caio-silva-ca/monitores-claude/issues/4): Verificação na Central de Ajuda, Contradição e Fila de revisão.
4. ✅ [#5](https://github.com/caio-silva-ca/monitores-claude/issues/5): skills de testar e de criar/editar.

Para implementar uma issue nova, abra uma sessão do Claude Code nesta pasta e peça:

```
Implemente a issue #N do GitHub (caio-silva-ca/monitores-claude). Leia a issue, a spec #1, o GLOSSARY.md e os ADRs em docs/adr. O token do GitHub está no .env. Ao terminar, crie uma branch, faça commit e abra um PR.
```
