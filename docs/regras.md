# Regras de cálculo

Versão das regras no código: `2026.12.5` (`backend/auditoria/motor/calculo.py`). Escopo: Light, Grupo A,
mercado cativo, Verde e Azul. Toda mudança de fórmula sobe essa versão, e ela fica gravada em cada resultado.

Fontes lidas em 28/12/2026, salvo indicação. Texto da REN 1.000: <https://www2.aneel.gov.br/cedoc/ren20211000.html>.
Vigência da REN 1.000: desde 01/01/2022. Contas anteriores seguem a mesma fórmula, conferida nas contas reais.

## Tarifas e bandeiras

| | |
| --- | --- |
| Fonte | ANEEL, dados abertos: tarifas homologadas e acionamento de bandeiras |
| Recorte no projeto | `backend/oficial/`, Light, vigências de 01/04/2019 em diante |
| Unidade | R$/kW e R$/MWh, sem tributos. A conta mostra R$/kWh (÷ 1.000) |
| Resoluções conferidas uma a uma | REH 3.310/2024, REH 3.474/2025, REH 3.571/2026 |
| Mudança no meio do ciclo | média ponderada pelos dias de cada vigência (arts. 173, § 2º, e 307) |
| Tarifa ausente ou em conflito | não se estima: a linha fica "não foi possível verificar" |
| Testes | `test_tarifa_proporcional_aos_dias`, `test_periodo_sem_tarifa_nao_e_estimado`, `test_sobreposicao_de_tarifas_nao_e_resolvida_por_palpite` |

O ciclo vai do dia seguinte à leitura anterior até a leitura atual.

## Consumo

- Fonte: REN 1.000, arts. 173, 305 e 307.
- `quantidade = kWh medidos × fator de perdas`, em kWh inteiros.
- Perdas (só quando a medição é no secundário): 1,025 abaixo de 69 kV e 1,01 a partir de 69 kV.
- Se a cobrança tem esse acréscimo e a conta não avisa "Perda de transformação", a divergência aparece com certeza média e diz onde corrigir (`test_perda_sem_aviso_explica_em_vez_de_acusar`).
- `sem tributos = corta em centavos(quantidade × (TUSD + TE + adicional da bandeira))`.
- Exceção: quando a conta divide o consumo entre duas bandeiras pela leitura, só a quantidade somada é conferida.
- Testes: `test_perda_de_transformacao_por_tensao`, `test_cada_linha_regulada_fecha_no_centavo` (contas reais).

## Demanda

- Fonte: REN 1.000, art. 294, II.
- `kW faturados = maior entre a demanda medida (com perdas) e a contratada`, por posto na Azul e única na Verde.
- Exceções: período de testes, rural e sazonal têm regra própria, por isso a linha não é afirmada.
- Testes: `test_periodo_de_testes_nao_aplica_regra_geral`, `test_toda_cobranca_regulada_fecha_em_zero`.

## Ultrapassagem

- Fonte: REN 1.000, art. 301.
- Só existe quando `medida > 1,05 × contratada`. A base é **todo** o excesso, a 2 vezes a tarifa.
- Com 100 kW contratados: 104,99 e 105,00 não têm adicional; 105,01 cobra 5,01 kW.
- Testes: `test_ultrapassagem_na_fronteira_de_5_por_cento`, `test_ultrapassagem_por_posto_na_azul_a_duas_vezes_a_tarifa`.

## Reativo excedente

- Fonte: REN 1.000, arts. 302 (energia), 303 e 304 (demanda e tarifa de referência).
- Por hora: `excedente = 0,92 × √(kWh² + kvarh²) − kWh`, quando positivo.
- Na janela capacitiva (6 horas seguidas da madrugada) só conta o capacitivo; no resto do dia, só o indutivo.
- Tarifa: TE do subgrupo B1 na bandeira verde, sem adicional de bandeira. A demanda reativa usa a tarifa fora de ponta da Azul.
- Sem medições por hora, a linha aparece como não verificada. A quantidade ainda é comparada com o registrador de energia reativa
  impresso na conta (`registrador × perdas`), que já vem como excedente: a igualdade vale em 88 de 88 leituras de contas reais.
  Se forem diferentes, há divergência. Se forem iguais, falta provar a soma feita dentro do medidor.
  Nunca se deduz de média mensal. Formato do arquivo: [medicoes.md](medicoes.md).
- Testes: `test_reativo_na_fronteira_de_092`, `test_reativo_conta_so_o_tipo_da_janela`, `test_reativo_sem_serie_horaria_fica_parcial`, `test_reativo_cobrado_acima_do_registrador_e_apontado`, `test_reativo_com_serie_horaria_fica_verificado`.

## Tributos

- Fontes: LC 87/1996, art. 13, § 1º, I (ICMS por dentro); STF, Tema 69 (ICMS fora da base de PIS/Cofins); LC estaduais 210/2023 e 217/2023 (adicional do FECP no Rio).
- As alíquotas são **as declaradas na conta**. O programa não tem alíquota fixa e não as deduz do total.
- `bruto = sem tributos ÷ ((1 − ICMS) × (1 − PIS − Cofins))`; ICMS sobre o bruto; PIS e Cofins sobre o bruto menos o ICMS.
- Contas antigas com PIS/Cofins também sobre o ICMS: `bruto = sem tributos ÷ (1 − ICMS − PIS − Cofins)`. A conta mostra isso quando as duas bases impressas são iguais.
- Testes: `test_tributos_por_dentro_arredondados_um_a_um`, `test_arredondamento_de_cada_epoca`.

## Arredondamento

O art. 657 da REN 1.000 pede cálculo sem arredondar nem cortar. A Light arredonda linha por linha. O programa
reproduz a prática da Light, para que uma diferença de centavos não vire falso alerta, e avisa isso no relatório.
A prática foi identificada nas **linhas** de contas reais, nunca pelo total. Ver [ADR 1](adr/0001-arredondamento-da-light.md).

| Conta de | kWh e kW com perdas | Bruto | ICMS, PIS, Cofins |
| --- | --- | --- | --- |
| nov/2023 em diante | corta para inteiro | não arredonda | arredonda cada um, meio para cima |
| até out/2023 | arredonda para inteiro | corta em centavos | corta cada um |

Até out/2023, quando a bandeira muda no meio do ciclo, a demanda é calculada em trechos, um por bandeira
(`test_demanda_antiga_sai_em_trechos_quando_a_bandeira_muda`). Só uma conta real mostrou esse caso.

## Multa e juros

- Fonte: REN 1.000, art. 343. Multa de 2%; juros de 1% ao mês, por dia de atraso.
- Base: total da nota anterior, em duas partes (demanda e o resto), cada uma arredondada.
- Sem a conta anterior, o valor é transcrito. A atualização pelo IPCA é sempre transcrita: a conta não diz qual índice usou.
- Teste: `test_multa_e_juros_fecham_com_a_conta_anterior`.

## Retenções de órgãos públicos

- Fonte: IN RFB 1.234/2012, Anexo I. Consulta em 30/12/2026 em <https://www.normaslegais.com.br/legislacao/AnexoI-Instrucao-Normativa-1234-2012.htm> (cópia; o portal da Receita não abriu a tabela).
- Energia (código 6147): IRPJ 1,2%, CSLL 1%, Cofins 3%, PIS 0,65%. Demanda (código 6190): IRPJ 4,8% e as mesmas demais.
- A norma não define o arredondamento: diferença de 1 centavo não é apontada.
- Se a conta não separa energia e demanda, o valor é transcrito.
- Testes: `test_retencao_separa_energia_e_demanda`, `test_retencao_sem_separacao_fica_transcrita`.

## Iluminação pública do Rio de Janeiro

- Fontes: Lei municipal 5.132/2009, art. 4º, e anexo da Lei 6.311/2017 (<https://www.legisweb.com.br/legislacao/?id=354806>); IPCA-E do IBGE (SIDRA, tabela 3065).
- Cadastrada para contas de 03/2020 a 12/2025, só no município do Rio.
- `valor = fixo da faixa + coeficiente × tarifa B4a do mês anterior, com tributos e bandeira`. O fixo sobe todo ano pelo IPCA-E.
- Precisa da conta do mês anterior. A alíquota impressa tem duas casas: a tolerância sai dessa imprecisão, calculada conta a conta.
- Não é afirmada em 03 a 06/2020, 04/2023 e 03 a 09/2024, porque a data de mudança do ICMS da iluminação não foi confirmada.
- A Lei 9.049/2025 muda a regra a partir de 2026 e não está cadastrada: o valor é transcrito. O mesmo vale para outros municípios.
- Testes: `test_iluminacao_do_rio`, `test_faixa_da_iluminacao_muda_so_depois_do_limite`, `test_meses_com_icms_incerto_nao_sao_afirmados`.

## Simulação

- Mesmo motor da conferência, com as medições, tarifas e alíquotas de cada mês.
- Mínimo contratado: 30 kW (REN 1.000, art. 148). Verde só abaixo de 69 kV (art. 220).
- Azul a partir da Verde só com a demanda máxima de cada posto; Verde a partir da Azul usa a maior das duas.
- Exige 12 meses seguidos e válidos. Cobranças divergentes não entram na economia.
- Testes: `test_melhor_demanda_e_a_da_forca_bruta`, `test_reaplicar_o_contrato_atual_reproduz_a_referencia`, `test_azul_a_partir_da_verde_exige_maximas_por_posto`.

## O que o programa não confere

| Item | O que ele faz |
| --- | --- |
| Grupo B, mercado livre, geração solar | recusa antes de calcular |
| Crédito sem origem, atualização pelo IPCA, item desconhecido | transcreve e mostra como não verificado |
| ICMS sobre demanda contratada e não usada (Súmula 391 do STJ, Tema 176 do STF) | não avalia: é discussão jurídica, não erro de cálculo |
