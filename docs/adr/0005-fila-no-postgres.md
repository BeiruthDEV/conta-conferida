# 5. Fila de leitura no próprio PostgreSQL

30/12/2026. Aceita.

**Contexto.** Ler um PDF leva de milissegundos a vários segundos e pode travar. Não pode acontecer dentro da API.

**Decisão.** A tabela `arquivo` é a fila. O leitor reserva um arquivo por vez com `SKIP LOCKED`, lê em um processo filho com
limite de tempo e tenta até três vezes. Se o leitor cair, a reserva vence e o arquivo volta para a fila.

**Consequências.** Nenhum serviço a mais para instalar. A leitura começa até 1 segundo depois do envio. Para muito volume,
sobem mais leitores antes de pensar em outra fila.
