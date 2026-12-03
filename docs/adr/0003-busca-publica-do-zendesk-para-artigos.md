# Artigos de referência via busca pública do Zendesk em tempo de execução

A Central de Ajuda (ajuda.contaazul.com, Zendesk, cerca de 4.400 artigos e 3M de tokens) não cabe no contexto do Claude, então a Verificação precisa recuperar Artigos antes de julgar. Usamos a API pública de busca do Zendesk (`/api/v2/help_center/articles/search.json?locale=pt-br`) no momento da Verificação, com o Claude gerando as consultas. Isso evita manter cópia e índice do acervo, ao custo de menos controle sobre a relevância e de não sabermos qual versão do Artigo embasou um Veredito antigo.

## Considered Options

- Cópia local sincronizada diariamente, com índice próprio (embeddings ou busca textual): mais controle e reprodutibilidade, mas exige infraestrutura que o motor de execução escolhido (ADR-0001) não tem.
