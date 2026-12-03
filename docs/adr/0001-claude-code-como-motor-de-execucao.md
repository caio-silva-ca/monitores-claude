# Claude Code como motor de execução, com Execuções independentes

Os Monitores substituem os Monitores nativos do Fin, mas não existe aplicação, job agendado nem chamada direta à API da Anthropic. Tudo roda como skills do Claude Code, na sessão de quem dispara: criar/editar, testar e executar um Monitor. O avaliador é o próprio Claude da sessão. As conversas são lidas do BigQuery via Blue. O repo guarda só as skills e as configurações de Monitores e Scorecards (Markdown, que entram via PR). Cada Execução roda um Monitor e grava um .xlsx novo na pasta onde a skill está rodando, fora do git. Escolhemos assim para entregar rápido, sem infraestrutura.

## Consequences

Não há estado entre Execuções. A mesma Conversa pode ser avaliada em várias Execuções, inclusive com Vereditos diferentes. Não há reaproveitamento da Verificação entre Monitores e não há reavaliação após editar um Monitor: a próxima Execução simplesmente usa a configuração nova. A Fila de revisão vive dentro de cada planilha. Deduplicação, uma Verificação por Conversa e reavaliação ficam para quando houver um armazenamento compartilhado.

## Considered Options

- Job sem UI configurado por arquivos e gravando no BigQuery: descartado em favor de skills operadas pela própria equipe de autoatendimento.
- Resultados em bases do Notion e depois numa planilha persistente por Monitor numa pasta compartilhada: descartados para agilizar o projeto.
