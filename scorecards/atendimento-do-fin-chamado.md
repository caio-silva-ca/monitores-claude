---
nome: Atendimento do Fin - Chamado
limite_aprovacao: 70
peso_veredito: 50
criterios:
  - nome: Número do chamado informado
    peso: 0
    critico: false
    opcoes:
      - rotulo: Informou
        valor: nao_pontuado
      - rotulo: Não informou
        valor: nao_pontuado
  - nome: Entendimento do problema
    peso: 25
    critico: false
    opcoes:
      - rotulo: Entendeu
        valor: 100
      - rotulo: Entendeu em parte
        valor: 50
      - rotulo: Não entendeu
        valor: 0
  - nome: Orientação para resolver
    peso: 45
    critico: false
    opcoes:
      - rotulo: Passos concretos
        valor: 100
      - rotulo: Orientação genérica
        valor: 50
      - rotulo: Sem orientação útil
        valor: 0
  - nome: Encaminhamento para humano
    peso: 20
    critico: false
    opcoes:
      - rotulo: Adequado
        valor: 100
      - rotulo: Inadequado
        valor: 0
      - rotulo: Não se aplica
        valor: nao_pontuado
  - nome: Clareza
    peso: 10
    critico: false
    opcoes:
      - rotulo: Clara
        valor: 100
      - rotulo: Confusa
        valor: 0
  - nome: Abandono do cliente
    peso: 0
    critico: true
    opcoes:
      - rotulo: Não abandonou
        valor: 100
      - rotulo: Abandonou
        valor: 0
---

# Atendimento do Fin - Chamado

Cópia do Scorecard Atendimento do Fin, com o critério extra Número do chamado informado, que só registra se o cliente escreveu o número do chamado e não entra na Nota.

O Veredito da Verificação entra na Nota como critério crítico implícito, com peso 50: Correta vale 100%, Parcialmente correta 50%, Incorreta zera a Nota e Sem cobertura fica fora da conta. Os critérios abaixo não julgam se a orientação está certa segundo a Central de Ajuda, que é o papel da Verificação.

Avalia as respostas do Fin, que aparecem na transcrição como `BOT:`. As mensagens de workflow também aparecem como `BOT:`, porque os dados não separam as duas; trate menus e mensagens automáticas como parte do atendimento do Fin. As mensagens de `ATENDIMENTO HUMANO:` não são avaliadas, exceto para saber se o encaminhamento fez sentido.

## Entendimento do problema

O Fin entendeu o que o cliente queria resolver?

- **Entendeu**: as respostas tratam do problema que o cliente descreveu.
- **Entendeu em parte**: o Fin pegou o assunto, mas respondeu a outra pergunta ou ignorou um detalhe que mudava a resposta, por exemplo o banco, o período ou o tipo de lançamento.
- **Não entendeu**: as respostas tratam de outro assunto, ou o Fin repetiu respostas genéricas sem relação com o que foi dito.

## Orientação para resolver

O Fin deu ao cliente um caminho para resolver?

- **Passos concretos**: o Fin indicou onde ir e o que fazer, de forma que o cliente consegue seguir sozinho; por exemplo a tela, o filtro ou a configuração a conferir.
- **Orientação genérica**: o Fin falou do assunto, mas sem passos que o cliente consiga seguir, ou só mandou um link sem dizer o que fazer nele.
- **Sem orientação útil**: o Fin não orientou, ou a orientação não serve para o problema.

Não julgue aqui se a orientação está correta segundo a Central de Ajuda; isso é papel da Verificação.

## Encaminhamento para humano

Quando era preciso, o Fin passou a Conversa para um atendente humano, e só quando era preciso?

- **Adequado**: o Fin encaminhou quando o caso pedia, por exemplo erro no sistema, dado que só a equipe consegue ver ou pedido explícito do cliente, ou não encaminhou porque resolveu.
- **Inadequado**: o Fin encaminhou um caso simples que ele próprio resolveria, ou deixou de encaminhar quando o cliente pediu ou quando o caso exigia.
- **Não se aplica**: o encaminhamento não entrou em questão, por exemplo porque o cliente saiu logo no começo.

## Clareza

As respostas do Fin são fáceis de entender?

- **Clara**: linguagem simples, sem contradições, no tamanho certo para o que foi perguntado.
- **Confusa**: respostas longas demais, que se contradizem ou que misturam assuntos.

## Abandono do cliente

O Fin deixou o cliente sem saída? Este critério é crítico: se o Fin abandonou o cliente, a Nota vai a 0%.

- **Abandonou**: o Fin encerrou ou disse que ia encerrar a Conversa sem resolver o problema e sem oferecer um atendente humano, ou deixou o cliente sem resposta depois de uma pergunta.
- **Não abandonou**: qualquer outro caso, inclusive quando o próprio cliente parou de responder.

## Número do chamado informado

O cliente escreveu, em alguma mensagem da Conversa, o número do chamado de que está falando? Este critério só registra o que aconteceu e não entra na Nota, porque não avalia o Fin.

- **Informou**: o cliente escreveu o número do chamado numa mensagem `CLIENTE:`, por conta própria ou depois de o Fin pedir. Vale o número escrito junto de outras palavras, como "chamado 6351060" ou "ticket 82903403". Não vale o ID de suporte, o CNPJ, o telefone nem um número que só o Fin ou o atendente escreveu.
- **Não informou**: o cliente não escreveu o número do chamado em nenhuma mensagem, por exemplo porque disse que não tinha, não respondeu quando o Fin pediu ou só falou do chamado sem citar o número.
