# Avaliação cega do leitor

Medição única feita em 30/12/2026 com o código congelado em [avaliacao-protocolo.md](avaliacao-protocolo.md)
(o hash foi conferido na hora). Dados **reais**: contas públicas da Light, publicadas por órgãos no PNCP.
A referência foi transcrita à mão pelas imagens antes de rodar o leitor, e as somas de cada conta fecham em R$ 0,00.

## Resultado

| Amostra | Modalidade | Contas | Acertos antes da revisão | Erro liberado | Enviado à revisão |
| --- | --- | --- | --- | --- | --- |
| Arquivo publicado, com texto | Azul | 4 | 564/564 (100%) | 0 | 0 |
| Arquivo publicado, com texto | Verde | 4 | 531/531 (100%) | 0 | 3 |
| Arquivo publicado, digitalizado | Verde | 2 | 255/255 (100%) | 0 | 14 |
| Digitalização simulada | Azul | 4 | 540/564 (95,7%) | 0 | 45 |
| Digitalização simulada | Verde | 4 | 524/531 (98,7%) | 0 | 18 |

- Critério: 95% ou mais e zero campo crítico errado liberado, nas duas modalidades. **Aprovado.**
- Uma conta isolada ficou abaixo de 95%: Azul de 07/2023 na digitalização simulada (144/153, 94,1%). Os 9 erros foram todos para revisão.
- Tempo por conta: 0,05 s com texto; 7,5 a 10 s digitalizada (Docker, 16 processadores, quatro medições ao mesmo tempo).
- Layout: um só, `light-nf3e-2024`, usado pela Light de 2020 a 2025 nestas contas.

## Limites

São 10 contas de 3 unidades consumidoras. A digitalização da modalidade Azul foi simulada, porque não encontramos
conta Azul pública já digitalizada. Os números valem para esta amostra e não devem ser estendidos a outros modelos
de conta, fotos de celular ou cópias ruins.

## Por campo

Acertos sobre o total, e quantos foram à revisão.

| Campo | Publicado | Revisão | Digitalização simulada | Revisão |
| --- | --- | --- | --- | --- |
| `aliquota_cofins` | 10/10 | 0 | 7/8 | 1 |
| `aliquota_icms` | 49/49 | 0 | 39/39 | 0 |
| `aliquota_pis` | 10/10 | 0 | 8/8 | 0 |
| `base_cof` | 10/10 | 0 | 7/8 | 1 |
| `base_icms` | 49/49 | 0 | 39/39 | 0 |
| `base_pis` | 10/10 | 0 | 8/8 | 0 |
| `competencia` | 10/10 | 0 | 8/8 | 0 |
| `composicao` | 139/139 | 0 | 115/116 | 3 |
| `demanda_contratada_FORA_PONTA` | 4/4 | 0 | 4/4 | 0 |
| `demanda_contratada_PONTA` | 4/4 | 0 | 3/4 | 1 |
| `demanda_contratada_UNICO` | 6/6 | 0 | 4/4 | 0 |
| `dias` | 12/12 | 0 | 8/8 | 0 |
| `icms` | 49/49 | 0 | 39/39 | 0 |
| `leitura_anterior` | 10/10 | 0 | 8/8 | 0 |
| `leitura_atual` | 10/10 | 0 | 8/8 | 0 |
| `medicao_DEMANDA_ATIVA_FORA_PONTA` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_FORA_PONTA_anterior` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_FORA_PONTA_atual` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_FORA_PONTA_constante` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_PONTA` | 4/4 | 0 | 3/4 | 2 |
| `medicao_DEMANDA_ATIVA_PONTA_anterior` | 4/4 | 0 | 4/4 | 2 |
| `medicao_DEMANDA_ATIVA_PONTA_atual` | 4/4 | 0 | 4/4 | 2 |
| `medicao_DEMANDA_ATIVA_PONTA_constante` | 4/4 | 0 | 4/4 | 2 |
| `medicao_DEMANDA_ATIVA_UNICO` | 6/6 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_UNICO_anterior` | 6/6 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_UNICO_atual` | 6/6 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_ATIVA_UNICO_constante` | 6/6 | 1 | 4/4 | 3 |
| `medicao_DEMANDA_REATIVA_FORA_PONTA` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_FORA_PONTA_anterior` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_FORA_PONTA_atual` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_FORA_PONTA_constante` | 4/4 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_PONTA` | 4/4 | 0 | 3/4 | 1 |
| `medicao_DEMANDA_REATIVA_PONTA_anterior` | 4/4 | 0 | 3/4 | 1 |
| `medicao_DEMANDA_REATIVA_PONTA_atual` | 4/4 | 0 | 3/4 | 1 |
| `medicao_DEMANDA_REATIVA_PONTA_constante` | 4/4 | 0 | 3/4 | 1 |
| `medicao_DEMANDA_REATIVA_UNICO` | 6/6 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_UNICO_anterior` | 6/6 | 0 | 4/4 | 0 |
| `medicao_DEMANDA_REATIVA_UNICO_atual` | 6/6 | 2 | 4/4 | 2 |
| `medicao_DEMANDA_REATIVA_UNICO_constante` | 6/6 | 2 | 4/4 | 0 |
| `medicao_ENERGIA_ATIVA_FORA_PONTA` | 10/10 | 0 | 8/8 | 1 |
| `medicao_ENERGIA_ATIVA_FORA_PONTA_anterior` | 10/10 | 0 | 8/8 | 1 |
| `medicao_ENERGIA_ATIVA_FORA_PONTA_atual` | 10/10 | 0 | 8/8 | 1 |
| `medicao_ENERGIA_ATIVA_FORA_PONTA_constante` | 10/10 | 0 | 8/8 | 1 |
| `medicao_ENERGIA_ATIVA_PONTA` | 10/10 | 0 | 8/8 | 0 |
| `medicao_ENERGIA_ATIVA_PONTA_anterior` | 10/10 | 1 | 8/8 | 1 |
| `medicao_ENERGIA_ATIVA_PONTA_atual` | 10/10 | 2 | 8/8 | 2 |
| `medicao_ENERGIA_ATIVA_PONTA_constante` | 10/10 | 3 | 8/8 | 1 |
| `medicao_ENERGIA_REATIVA_FORA_PONTA` | 10/10 | 0 | 5/8 | 3 |
| `medicao_ENERGIA_REATIVA_FORA_PONTA_anterior` | 10/10 | 0 | 5/8 | 3 |
| `medicao_ENERGIA_REATIVA_FORA_PONTA_atual` | 10/10 | 0 | 5/8 | 3 |
| `medicao_ENERGIA_REATIVA_FORA_PONTA_constante` | 10/10 | 0 | 5/8 | 3 |
| `medicao_ENERGIA_REATIVA_PONTA` | 10/10 | 0 | 7/8 | 1 |
| `medicao_ENERGIA_REATIVA_PONTA_anterior` | 10/10 | 1 | 7/8 | 1 |
| `medicao_ENERGIA_REATIVA_PONTA_atual` | 10/10 | 0 | 7/8 | 2 |
| `medicao_ENERGIA_REATIVA_PONTA_constante` | 10/10 | 2 | 7/8 | 4 |
| `medicao_no_secundario` | 10/10 | 0 | 8/8 | 1 |
| `modalidade` | 10/10 | 0 | 8/8 | 0 |
| `municipio` | 10/10 | 2 | 5/8 | 3 |
| `pis_cofins` | 49/49 | 0 | 39/39 | 0 |
| `posto` | 49/49 | 0 | 39/39 | 2 |
| `preco` | 49/49 | 0 | 38/39 | 1 |
| `proxima_leitura` | 10/10 | 0 | 8/8 | 0 |
| `quantidade` | 49/49 | 0 | 39/39 | 0 |
| `referencia` | 4/4 | 0 | 0/0 | 0 |
| `soma_pis_cofins` | 10/10 | 0 | 8/8 | 0 |
| `subgrupo` | 10/10 | 0 | 8/8 | 0 |
| `tarifa` | 49/49 | 0 | 39/39 | 0 |
| `tipo` | 139/139 | 0 | 115/116 | 3 |
| `total_impresso` | 10/10 | 0 | 8/8 | 0 |
| `total_nota` | 10/10 | 0 | 8/8 | 0 |
| `unidade` | 49/49 | 0 | 39/39 | 0 |
| `valor` | 139/139 | 1 | 115/116 | 2 |
| `valor_cofins` | 10/10 | 0 | 8/8 | 0 |
| `valor_icms` | 10/10 | 0 | 8/8 | 0 |
| `valor_pis` | 10/10 | 0 | 8/8 | 0 |
| `vencimento` | 10/10 | 0 | 8/8 | 0 |
