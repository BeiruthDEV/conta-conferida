# Medições por hora

Para conferir o reativo excedente, peça à Light a **memória de massa** do período, com energia ativa e reativa
por hora, e converta para este formato. O envio fica em "Ver resultados", junto da cobrança de reativo.

CSV em UTF-8, separado por `;`, uma linha por hora:

```csv
fim;posto;janela_capacitiva;ativa_kwh;reativa_kvarh;demanda_kw
2025-01-01T01:00;fora_ponta;sim;41,2;-3,5;44
2025-01-02T18:00;ponta;nao;58,0;31,4;61
```

| Coluna | Conteúdo |
| --- | --- |
| `fim` | Fim da hora, `AAAA-MM-DDTHH:MM`, de 01 a 24. `2025-01-01T24:00` é a última hora do dia 1º |
| `posto` | `ponta` ou `fora_ponta` |
| `janela_capacitiva` | `sim` nas 6 horas da madrugada definidas pela Light; `nao` no resto |
| `ativa_kwh` | Energia ativa da hora |
| `reativa_kvarh` | Positivo é indutivo; negativo é capacitivo |
| `demanda_kw` | Maior demanda da hora, em intervalos de 15 minutos |

Aceita vírgula ou ponto decimal. Limites: 9.600 horas e 2 MB por arquivo. A verificação só acontece se o arquivo
cobrir o ciclo inteiro da conta; hora faltando mantém a cobrança como não verificada.
