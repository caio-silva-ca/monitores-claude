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

Nas justificativas, descreva o que aconteceu com suas palavras: sem nomes de pessoas ou empresas, e-mails, telefones ou documentos.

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
      ]
    }
  ]
}
```

As não sinalizadas levam `"criterios": []`. Grave o ID como texto. Depois, confira o arquivo com:

```
python -m ferramentas situacao <pasta>
```

Se o comando acusar erro no seu lote, corrija o arquivo e rode de novo.

## 4. Responder

Responda só com uma linha: o arquivo gravado, quantas Conversas julgou e quantas sinalizou. Não inclua trechos das transcrições.
