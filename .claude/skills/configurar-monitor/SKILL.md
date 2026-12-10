---
name: configurar-monitor
description: Cria, edita ou arquiva um Monitor, e cria ou edita o Scorecard dele, por entrevista, com teste antes de concluir. Use quando pedirem para criar, mudar, ajustar ou arquivar um Monitor ou um Scorecard.
---

# Configurar Monitor

Você entrevista a pessoa e grava os arquivos Markdown do Monitor em `monitores/<slug>.md` e do Scorecard em `scorecards/<slug>.md`. Os exemplos completos são `monitores/lancamentos-nao-aparecem.md` e `scorecards/atendimento-do-fin.md`, e o formato está no `README.md`, nas seções Monitor e Scorecard. Vocabulário: `GLOSSARY.md`.

Proponha um rascunho e peça ajustes, em vez de fazer perguntas em branco. Faça uma pergunta por vez.

## 1. Entender o pedido

- **Criar um Monitor:** siga os passos 2 a 5; o 3 só quando o Scorecard for novo.
- **Editar um Monitor:** liste os de `monitores/`, mostre a configuração do escolhido e pergunte o que muda. Edite como no passo 2, e no 3 se o Scorecard mudar, e siga para os passos 4 e 5.
- **Arquivar um Monitor:** mude só `status: arquivado`, rode `python -m ferramentas validar` e conte à pessoa que a Execução passa a recusá-lo. Não há teste.
- **Criar ou editar só um Scorecard:** siga os passos 3 a 5, testando com um Monitor que use o Scorecard.

## 2. Monitor

1. **Tema:** que Conversas o Monitor deve pegar. Pergunte se a pessoa tem IDs de exemplo, do que deve e do que não deve ser sinalizado, para o teste.
2. **Nome e slug:** o slug é o nome do arquivo, em minúsculas, sem acento e com hífens; confira que não existe em `monitores/`.
3. **Critérios de sinalização:** escreva o rascunho a partir do tema, no estilo do exemplo: quando sinalizar, cada critério numerado com a frase principal em negrito e o que conta para ele, e depois quando não sinalizar, com os casos vizinhos que confundem.
4. **Atendente:** `so_fin`, `fin_e_humano` ou `qualquer`.
5. **Filtros estruturados:** opcionais. Eles cortam Conversas antes do julgamento: deixam a Execução mais barata, mas um filtro errado perde Conversas que os Critérios de sinalização pegariam. Para mostrar os valores, rode o SQL que `python -m ferramentas consulta-filtros` imprime com `execute_sql_readonly` e `projectId: contaazul-ssbi`. Mostre só os valores de `assunto`, `subcategoria`, `resolucao_fin` e `tags` que têm a ver com o tema, com a contagem de Conversas dos últimos 30 dias, e sugira os que servem. Quando o tema tiver uma palavra típica nas mensagens do bot ou do humano, como "desconto" ou "nota fiscal", meça também por quais valores passam as Conversas que a usam, com o SQL de `python -m ferramentas consulta-filtros --tema "<expressão regular>"`. Isso mostra quanto do tema cada filtro pega e quanto perde, e a taxa de sinalização esperada: com menos de 10%, juntar 100 sinalizadas pede mais de 1.000 Conversas julgadas, o limite em que a Execução para e pergunta. Quando a taxa ficar baixa e o cliente costumar descrever o tema com certas palavras, sugira o filtro `texto`: uma lista de expressões regulares buscadas nas mensagens do cliente, sem diferenciar maiúsculas, como `[duplic, em dobro, "n[aã]o reconhe"]`. Ele perde as Conversas em que o cliente usa outras palavras, então prefira radicais curtos e variações com e sem acento.
6. **Scorecard:** liste os de `scorecards/` com os critérios e os Monitores que já usam cada um. Recomende reaproveitar quando os critérios servirem ao tema; senão, crie um no passo 3.
7. **Status:** `ativo`.

## 3. Scorecard

Antes de editar um Scorecard, procure em `monitores/` quem mais o usa. Se houver outros, conte à pessoa que a mudança vale para todos eles e ofereça criar um Scorecard novo, copiado deste, só para o Monitor dela.

1. **Nome e slug**, como no Monitor.
2. **Critérios:** para cada um, nome, peso de 0 a 100, se é crítico e as opções, com rótulo e valor (de 0 a 100, ou `nao_pontuado` para "não se aplica"). Um critério crítico precisa de uma opção de valor 0, que zera a Nota. "Veredito" é um nome reservado.
3. **Descrição de cada critério**, no corpo, numa seção `## <nome do critério>`: é a régua que o julgamento usa para escolher a opção, então diga o que leva a cada opção.
4. **Limite de aprovação**, de 0 a 100.
5. **Peso do Veredito** (`peso_veredito`), de 0 a 100: quanto a Verificação conta na Nota, relativo aos pesos dos critérios.

## 4. Gravar, validar e testar

1. Grave os arquivos e rode `python -m ferramentas validar`. Corrija até a validação passar; a configuração nunca fica inválida no fim.
2. Teste seguindo `.claude/skills/testar-monitor/SKILL.md`, com os IDs de exemplo da pessoa, se ela deu, ou com a amostra sorteada.
3. Aplique as sugestões de redação que a pessoa aceitar e teste de novo, até ela dizer que o resultado basta.

## 5. Concluir

Conte à pessoa os arquivos criados ou alterados e a taxa de acerto do último teste. Os arquivos ficam no computador dela: a skill não faz commit nem abre PR.
