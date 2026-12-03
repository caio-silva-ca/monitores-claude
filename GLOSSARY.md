# Monitores

Avaliação automática da qualidade das conversas de atendimento da Conta Azul (Fin e atendentes humanos), usada pela equipe de autoatendimento no lugar dos Monitores nativos do Fin.

## Language

**Conversa**:
Um atendimento no Intercom entre um cliente e um ou mais **Atendentes**, do início ao encerramento.
_Avoid_: Ticket, chamado, atendimento

**Atendente**:
Quem responde ao cliente numa **Conversa**: o **Fin** ou um humano.
_Avoid_: Agente, colega, operador

**Fin**:
O agente de IA da Intercom que atende clientes antes ou no lugar de um humano.
_Avoid_: Bot, IA

**Monitor**:
Uma seleção nomeada de **Conversas** a avaliar, sempre com um **Scorecard**. Só seleciona **Conversas** em que o **Fin** participou.
_Avoid_: Regra, filtro, alerta

**Critério de sinalização**:
Uma regra em linguagem natural, julgada como sim ou não, que decide se uma **Conversa** entra num **Monitor**.
_Avoid_: Critério de captura, regra, condição

**Execução**:
Uma rodada de um único **Monitor**, disparada por uma pessoa, em que ele seleciona e avalia até 100 **Conversas**, sorteadas entre as encerradas nos últimos 30 dias. Não depende de **Execuções** anteriores.
_Avoid_: Job, rodada, processamento

**Scorecard**:
A régua com que um **Monitor** pontua cada **Conversa** que seleciona. Um mesmo **Scorecard** pode servir a vários **Monitores**.
_Avoid_: Cartão de pontuação, checklist, rubrica

**Nota**:
A pontuação de uma **Conversa** num **Scorecard**, já incluindo o **Veredito** como critério crítico.
_Avoid_: Score, pontuação geral

**Central de Ajuda**:
O acervo público de **Artigos** da Conta Azul em ajuda.contaazul.com, que é a referência do que é uma resposta correta.
_Avoid_: Base de conhecimento, KB, FAQ

**Artigo**:
Uma página da **Central de Ajuda**.
_Avoid_: Documento, fonte

## Verificação

**Verificação**:
A conferência das respostas do **Fin** numa **Conversa** contra a **Central de Ajuda**, que resulta num **Veredito**. Acontece em toda **Conversa** avaliada. As respostas do humano não são verificadas; delas só se observa a **Contradição**.
_Avoid_: Checagem, validação, fact-check

**Veredito**:
O resultado de uma **Verificação**, para a **Conversa** inteira: **Correta**, **Parcialmente correta**, **Incorreta** ou **Sem cobertura**.
_Avoid_: Nota, status, resultado

**Sem cobertura**:
O **Veredito** de quando nenhum **Artigo** trata do assunto da **Conversa**, de modo que não dá para julgar a resposta. Aponta uma lacuna da **Central de Ajuda**, não um erro do **Atendente**.
_Avoid_: Inconclusivo, N/A

**Artigo de referência**:
Um **Artigo** que a **Verificação** usou para embasar o **Veredito**.
_Avoid_: Fonte, artigo utilizado, citação

**Contradição**:
Quando, numa **Conversa** com **Fin** e humano, o humano diz ao cliente algo que contradiz o que o **Fin** disse. Torna o **Veredito** **Incorreta**, seja quem for que estava certo, porque o cliente recebeu duas versões.
_Avoid_: Divergência, conflito, inconsistência

## Revisão humana

**Planilha da Execução**:
O arquivo que cada **Execução** gera com seus resultados: uma aba com uma linha por **Conversa** avaliada e uma aba de **Fila de revisão**. É independente das planilhas de outras **Execuções**.
_Avoid_: Planilha do Monitor, relatório, base, dashboard

**Fila de revisão**:
A aba da **Planilha da Execução** com as **Conversas** que aguardam um **Revisor** porque o **Veredito** foi **Parcialmente correta** ou **Incorreta**.
_Avoid_: Backlog, inbox, triagem

**Revisor**:
A pessoa da equipe de autoatendimento que trabalha a **Fila de revisão**.
_Avoid_: Auditor, analista, QA

**Veredito revisado**:
O **Veredito** confirmado ou corrigido por um **Revisor**. Quando existe, prevalece sobre o **Veredito** original.
_Avoid_: Override, correção, veredito final

**Causa**:
O motivo que o **Revisor** atribui a uma resposta errada, por exemplo um **Artigo** desatualizado, um **Artigo** faltando ou uma orientação errada do **Fin**.
_Avoid_: Tipo de issue, motivo, categoria
