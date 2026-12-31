# Aceite da V1

**Estado: em verificação final.** Falta concluir a instalação limpa da versão final. O critério da Verde foi aprovado com uma
decisão do responsável pelo projeto, explicada em [A conta Verde](#a-conta-verde).

Medições de 30/12/2026, em Windows 11 com Docker Desktop. "Real" são contas públicas da Light, publicadas por órgãos no
Portal Nacional de Contratações Públicas (PNCP). "Fictício" são contas inventadas, usadas só em teste e demonstração.

## Critérios obrigatórios

| Área | Exigido | Observado | Dados | Estado |
| --- | --- | --- | --- | --- |
| Cálculo, Azul | 1 conta real inteira a R$ 0,00 por linha e no total | 4 contas inteiras a R$ 0,00: 03/2020, 08/2020, 05/2021 e 11/2023 | Real | **Aprovado** |
| Cálculo, Verde | 1 conta real inteira a R$ 0,00 por linha e no total | 2 contas a R$ 0,00 por linha e no total (08 e 09/2023), com o reativo vindo do registrador do medidor, não das medições por hora | Real | **Aprovado por decisão** |
| Leitura | 4 PDFs reservados, as duas modalidades, 95% ou mais, zero campo crítico errado liberado | 8 PDFs com texto: 1.095/1.095. 2 digitalizados: 255/255. Zero erro liberado | Real | **Aprovado** |
| Auditoria | 20 adulterados e 20 controles; achar todos; até 1 falso alerta | 23/23 achados e localizados; 0 falso alerta em 20 controles | Fictício | **Aprovado** |
| Simulação | Reproduzir o contrato atual; alternativas conferidas à parte | Referência reproduzida; melhor demanda igual à da força bruta | Fictício | **Aprovado** |
| Produto | Instalação limpa, fluxo completo, reabertura, isolamento, PDF | Ver [Produto](#produto) | Fictício | Ver tabela |

## A conta Verde

As 34 contas Verde reais que temos cobram reativo excedente. A regra (REN 1.000, arts. 302 e 304) calcula esse valor hora a
hora, e a conta só traz a soma do mês, no registrador do medidor.

Com esse registrador, as contas de 08/2023 (R$ 47.947,62) e 09/2023 (R$ 51.549,47) fecham a R$ 0,00 em cada linha e no total,
com tarifa e impostos recalculados (`test_contas_verde_fecham_com_o_registrador_do_medidor`).

**Decisão.** Em 30/12/2026, o responsável pelo projeto aceitou o registrador impresso como prova suficiente para este critério.

**O que continua sem prova.** A soma feita dentro do medidor: R$ 53,71 em 08/2023 e R$ 244,80 em 09/2023. Por isso o programa não
mudou: sem as medições por hora, a linha aparece como parcial, com o aviso "Precisamos das medições por hora para verificar esta
cobrança". O cálculo por hora está pronto e foi testado só com dados fictícios.

**Busca por uma Verde sem reativo.** Buscas na web e nos anexos públicos do PNCP: 949 arquivos e 1.108 páginas digitalizadas lidas na primeira
rodada, sem nenhuma conta Verde nova. Uma segunda rodada, com 1.573 páginas,
foi interrompida antes do fim quando a decisão acima a tornou desnecessária. Até ali, nenhuma conta tinha aparecido.

## Cálculo com contas reais

| Conjunto | Contas | Resultado | Teste |
| --- | --- | --- | --- |
| Transcritas à mão | 13 Verde e 4 Azul | 80 linhas reguladas a R$ 0,00; soma dos lançamentos igual ao total nas 17 | `test_contas_reais.py` |
| Do PDF ao cálculo, sem ajuda | 8 Verde e 19 Azul | 117 linhas reguladas a R$ 0,00 | `test_pdfs_reais.py` |
| Alertas nas 27 contas lidas do PDF | 27 | 2 contas com alerta (11 e 12/2021): a demanda cobrada é menor que a contratada impressa. Divergência verdadeira | `test_pdfs_reais.py` |

O que ficou de fora, sem esconder:

- **Seguradas pelo leitor para revisão:** Azul 08, 09 e 10/2022, 04 e 06/2023 cobram 2,5% de perdas sem o aviso impresso; Azul 01/2020 tem um item desconhecido; Verde 08/2024 não traz consumo medido.
- **Centavos dentro da margem documentada:** Azul 04/2021 difere 2 centavos na iluminação pública e 06/2021 difere 1 centavo numa retenção. Os motivos estão em [regras.md](regras.md).
- **Só a quantidade conferida:** Azul 02/2020, em que a Light dividiu o consumo entre duas bandeiras pela leitura.

O total impresso não entra no cálculo do esperado (`test_total_impresso_nao_influencia_o_esperado`).

## Leitura

Método em [avaliacao-protocolo.md](avaliacao-protocolo.md); números por campo, modalidade e layout em [avaliacao-leitor.md](avaliacao-leitor.md).
O código do leitor foi congelado antes da medição (SHA-256 `09dece9c…b2ccf81`) e não mudou depois.

| | Azul | Verde |
| --- | --- | --- |
| PDF com texto | 564/564 | 531/531 |
| PDF digitalizado publicado | não encontramos | 255/255 |
| Digitalização simulada | 540/564 (95,7%) | 524/531 (98,7%) |
| Erro liberado sem revisão | 0 | 0 |

São 10 contas de 3 unidades e um só modelo de conta. Os números não valem para fotos nem para outros modelos.

## Auditoria

Gabarito calculado fora do motor, em `backend/testes/dados/casos_auditoria.json`. Verde e Azul, 10/2024 a 05/2026.

| Pedido | Caso |
| --- | --- |
| Tarifa errada com total coerente | `tarifa inexistente, total coerente`, `tarifa da Verde na Azul` |
| Duplicidade | consumo, demanda e iluminação em dobro |
| Crédito com sinal invertido | `crédito somado`, com e sem iluminação |
| Imposto em dobro | ICMS e PIS/Cofins, à parte e dentro do preço |
| Troca de posto | consumo e demanda |
| Diferenças que se anulam | `diferenças que se anulam` |
| Vigência errada | anterior, futura e virada ignorada |
| Ultrapassagem indevida | em 105,00%, dentro da tolerância e sobre base maior |

## Produto

| Requisito | Prova | Estado |
| --- | --- | --- |
| Quatro passos, do zero, só pelo navegador | `percurso` a 375, 768 e 1440 px: 12 contas, resultado, PDF e cenários, sem erro no console | Aprovado |
| Conta digitada sem PDF | soma e recálculo de R$ 36.815,71 pela tela; `test_conta_digitada_sem_pdf_passa_pelo_mesmo_calculo` | Aprovado |
| Lote com arquivo ruim | `test_lote_misto_um_arquivo_ruim_nao_para_os_outros`, `test_arquivo_com_problema_diz_qual` | Aprovado |
| Isolamento entre usuários | `test_outra_pessoa_recebe_nao_encontrado_em_todas_as_rotas` | Aprovado |
| Exclusão dos documentos e derivados | `test_excluir_apaga_pdf_imagens_e_resultados` | Aprovado |
| Correção cria versão nova | `test_corrigir_cria_versao_nova_e_guarda_a_antiga` | Aprovado |
| Tarifa nova não muda análise antiga | `test_atualizar_a_tabela_nao_muda_resultado_antigo` | Aprovado |
| PDF e tela da mesma versão | `test_relatorio_em_pdf_e_a_mesma_versao`; [exemplo](../demonstracao/relatorio-exemplo.pdf) lido página a página | Aprovado |
| Sem ponto flutuante | `test_a_api_nunca_devolve_dinheiro_em_ponto_flutuante`; nenhuma coluna `real` ou `double precision` no banco | Aprovado |
| Modelo fora do ar | `test_modelo_fora_do_ar_preserva_o_lote` | Aprovado |
| Texto do PDF não vira instrução | `test_texto_do_pdf_nunca_vira_instrucao` | Aprovado |
| Dados sobrevivem a desligamento | o computador reiniciou com o sistema no ar: 27 acessos, 233 contas, 13 resultados e 479 arquivos continuavam lá | Aprovado |
| Teclado, foco, contraste e rótulos | axe-core: 0 violações nas três larguras; 24 paradas de teclado, todas com foco visível | Aprovado |

A interface passou por **inspeção automática**. Nenhuma pessoa leiga testou o fluxo.

Capturas, só com dados fictícios: [inicial](telas/inicio.png), [conferir](telas/conferir.png), [resultados](telas/resultados.png),
[cenários](telas/cenarios.png), [resultados a 768 px](telas/resultados-768.png) e, a 375 px, [inicial](telas/inicio-375.png),
[conferir](telas/conferir-375.png) e [resultados](telas/resultados-375.png).

## Limites conhecidos

- Só Light, Grupo A, mercado cativo, Verde e Azul. O resto é recusado antes do cálculo.
- As alíquotas de ICMS, PIS e Cofins são as declaradas na conta.
- Iluminação pública conferida só no município do Rio, até 12/2025, com exceções listadas em [regras.md](regras.md).
- Para simular a Azul a partir da Verde, falta a demanda máxima de cada posto, que a conta Verde não traz.
- O modelo de linguagem é opcional e roda no próprio computador. Sugere o tipo de linhas desconhecidas e preenche o que as
  regras não leram, sempre para revisão ([medição](avaliacao-modelo.md): 95,6% contra 100% das regras). Desligado por padrão.
- A biblioteca Pillow tem um aviso de segurança sem correção publicada, numa função que não usamos ([seguranca.md](seguranca.md)).
