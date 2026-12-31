# Protocolo de medição do modelo de linguagem

Escrito antes de qualquer medição.

**Pergunta.** Quanto um modelo local acerta ao ler uma conta da Light **sem conhecer o modelo da conta**, comparado às regras escritas para ela?

**Entrada do modelo.** Só o texto da página, linha a linha. Nenhuma posição, exemplo ou dica vinda das contas de teste.

**Gabarito.** A transcrição manual que já existia para a avaliação das regras.

**Ajuste.** Instrução e formato são ajustados só nas 7 contas de desenvolvimento. Depois o código é congelado.

**Teste.** As 10 contas reservadas (Verde e Azul). O modelo nunca as viu; elas são medidas uma vez.

**Campos comparados**, os mesmos para os dois leitores: competência, datas de leitura, vencimento, total impresso, subgrupo,
modalidade, alíquotas de PIS e Cofins, demandas contratadas, medições de consumo e demanda, e por linha de cobrança
de energia e demanda: tipo, posto, quantidade, preço e valor.

**O que é publicado.** Acerto exato por campo e total, quantos valores o modelo devolveu que não estão na página
(e foram descartados), e o tempo por conta. Os números saem como vierem.

**Limite.** São 10 contas de 3 unidades. Uma linha que o modelo não encontrar conta como erro em todos os seus campos.
