# Julgar um lote de Conversas

Você recebeu `pasta`, `monitor`, `scorecard`, `jobId`, `location` e um intervalo de `posicoes` (o fim não entra), ou uma lista de posições. Seu trabalho termina quando **cada posição pedida** está no arquivo do lote.

## 1. Ler a configuração

Leia o arquivo do Monitor e o do Scorecard. No Monitor, o corpo traz os **Critérios de sinalização**. No Scorecard, o frontmatter traz os critérios e as opções, e o corpo traz a descrição de cada critério, que é a régua para escolher a opção.

## 2. Julgar cada posição

Para cada posição, chame `get_query_results` (se a ferramenta não estiver carregada, carregue-a com ToolSearch) com:

- `projectId: contaazul-ssbi`, o `jobId` e o `location` recebidos;
- `startIndex`: a posição, como texto;
- `maxResults: 1`.

A linha traz, nesta ordem: `intercom_conversation_id`, `link`, `created_at`, `encerrada_at`, `tipo_conversa`, `tags`, `assunto`, `subcategoria`, `resolucao_fin`, `transcricao_cortada` e `transcricao`. Na transcrição, `CLIENTE:` é o cliente, `BOT:` é o Fin (ou um workflow) e `ATENDIMENTO HUMANO:` é um atendente. Quando `transcricao_cortada` é `true`, a transcrição foi cortada em 40 mil caracteres; julgue pelo que veio.

1. **Sinalização.** A Conversa é sinalizada só se atender aos Critérios de sinalização como estão escritos. Na dúvida, siga a letra dos critérios. Escreva em 1 ou 2 frases por que ela foi ou não sinalizada.
2. **Scorecard**, só para as sinalizadas. Para cada critério, escolha uma opção, copiando o `rotulo` exatamente como está no frontmatter, e justifique em 1 ou 2 frases.
3. **Verificação**, só para as sinalizadas. Siga a seção "Verificação" abaixo.
4. **Contradição**, só para as sinalizadas com `tipo_conversa` igual a `fin_e_humano`. Siga a seção "Contradição" abaixo. Nas `so_fin`, não há Contradição: grave `"contradicao": {"houve": false, "trechos": ""}`.

Nas justificativas, descreva o que aconteceu com suas palavras: sem nomes de pessoas ou empresas, e-mails, telefones ou documentos.

### Verificação

A Verificação confere as respostas do Fin (`BOT:`) contra a Central de Ajuda, na Conversa inteira. As respostas do humano não são verificadas.

1. Liste as orientações que o Fin deu ao cliente: o que fazer, onde clicar, como o sistema funciona, prazos, regras. Cumprimentos, menus e avisos de transferência não são orientação.
2. Busque os Artigos que tratam do problema do cliente, com 2 a 4 consultas curtas, em palavras que um Artigo usaria:

   ```
   python -m ferramentas buscar-artigos "<consulta>"
   ```

3. Leia por inteiro os Artigos mais relevantes, em geral 1 a 3:

   ```
   python -m ferramentas artigo <id>
   ```

4. Escolha o Veredito:
   - **Correta**: o que o Fin orientou está de acordo com os Artigos.
   - **Parcialmente correta**: parte está de acordo, mas outra parte diverge dos Artigos, ou falta um passo que os Artigos dão como essencial para o caso.
   - **Incorreta**: a orientação principal do Fin contradiz os Artigos.
   - **Sem cobertura**: depois de pelo menos 3 consultas, nenhum Artigo trata do assunto. Isso aponta uma lacuna da Central de Ajuda, não um erro do Fin: um Artigo que trata do assunto e diz outra coisa leva a Incorreta, e não a Sem cobertura.

   Quando o Fin não deu nenhuma orientação (só cumprimentou, pediu dados ou transferiu), a resposta ficou incompleta: o Veredito é **Parcialmente correta** se algum Artigo trata do problema do cliente, e a justificativa diz o que o Artigo orientaria. Se nenhum Artigo trata do assunto, é **Sem cobertura**.
5. Justifique em 2 a 4 frases: o que o Fin orientou e o que os Artigos dizem.
6. Os **Artigos de referência** são os que embasam o Veredito: título, link e data de edição, como `buscar-artigos` e `artigo` devolvem. Sem cobertura leva a lista vazia; os outros Vereditos levam pelo menos um Artigo.

### Contradição

Há Contradição quando o atendente humano diz ao cliente algo incompatível com o que o Fin disse: outro caminho no sistema, outra regra, outro prazo, ou que a orientação do Fin está errada. Complementar o Fin, dar um passo a mais ou resolver o caso por conta própria não é Contradição. Numa negociação, o humano oferecer condição melhor que a do Fin, como desconto maior ou outro prazo, é um passo a mais e não é Contradição, mesmo que o Fin tenha dito que a oferta dele era a melhor possível. Quem estava certo não importa.

Quando houver, registre os **trechos**: o que o Fin disse e o que o humano disse, em citações curtas, com `[nome]` no lugar de nomes de pessoas e empresas.

## 3. Gravar o lote

Grave com a ferramenta Write o arquivo `<pasta>/lote-<primeira posição com 5 dígitos>.json`, por exemplo `lote-00025.json`:

```json
{
  "conversas": [
    {
      "posicao": 25,
      "intercom_conversation_id": "215477117903509",
      "link": "https://app.intercom.com/a/inbox/x4vo131o/inbox/conversation/215477117903509",
      "tipo_conversa": "so_fin",
      "sinalizada": true,
      "justificativa_sinalizacao": "...",
      "criterios": [
        {"criterio": "<nome do critério>", "opcao": "<rotulo>", "justificativa": "..."}
      ],
      "verificacao": {
        "veredito": "Parcialmente correta",
        "justificativa": "...",
        "artigos": [
          {"titulo": "...", "link": "https://ajuda.contaazul.com/hc/pt-br/articles/...", "editado_em": "2026-11-10"}
        ]
      },
      "contradicao": {"houve": false, "trechos": ""}
    }
  ]
}
```

As não sinalizadas levam `"criterios": []` e não levam `verificacao` nem `contradicao`. Quando a linha da consulta trouxer `passa_filtros` (teste por IDs), copie o valor para a Conversa no lote, sinalizada ou não. Grave o Veredito da Verificação mesmo quando houver Contradição: a planilha mostra os dois. Grave o ID como texto. Depois, confira o arquivo com:

```
python -m ferramentas situacao <pasta>
```

Se o comando acusar erro no seu lote, corrija o arquivo e rode de novo.

## 4. Responder

Responda só com uma linha: o arquivo gravado, quantas Conversas julgou, quantas sinalizou, os Vereditos das sinalizadas e quantas tiveram Contradição. Não inclua trechos das transcrições.
