# 4. Sem coletor de erros e sem rastreamento distribuído na V1

30/12/2026. Aceita. Exceção ao padrão de engenharia.

**Contexto.** O padrão pede coletor de erros e OpenTelemetry, ou um registro do motivo de não ter. A V1 roda em uma máquina,
com uma API e um leitor, e os dados são sensíveis.

**Decisão.** Não incluir. Ficam os logs em JSON com o número do pedido, as métricas por rota e as checagens de saúde.

**Consequências.** Ninguém é avisado de um erro sozinho: é preciso olhar os logs ou esperar o relato, que traz o número do pedido.
Rever quando houver mais de uma máquina ou pessoas de fora usando.
