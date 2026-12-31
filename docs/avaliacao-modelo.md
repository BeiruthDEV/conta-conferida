# Modelo de linguagem contra as regras

Medição única feita em 31/12/2026, conforme o [protocolo](avaliacao-modelo-protocolo.md), com o código já em commit.
Dados reais: 10 contas da Light (4 Azul e 6 Verde) publicadas por órgãos públicos, que o modelo não tinha visto.
Modelo `qwen3:8b` no Ollama 0.14.3, numa RTX 3060 de 12 GB.

| Campo | Regras | Modelo |
|---|---:|---:|
| Competência, vencimento, total, subgrupo, modalidade, PIS e Cofins | 70/70 | 70/70 |
| Data da leitura anterior | 10/10 | 7/10 |
| Data da leitura atual | 10/10 | 9/10 |
| Data da próxima leitura | 10/10 | 6/10 |
| Demanda e consumo medidos ou contratados | 48/48 | 47/48 |
| Cobranças: quantidade | 49/49 | 47/49 |
| Cobranças: preço | 49/49 | 48/49 |
| Cobranças: valor | 49/49 | 47/49 |
| Cobranças: tipo e horário | 49/49 | 48/49 |
| **Total** | **344/344 (100%)** | **329/344 (95,6%)** |

Nas 7 contas usadas no ajuste, o modelo fez 213/222 (95,9%) e as regras 220/222 (99,1%).

## O que se aprende

- **Para o formato conhecido, regra é melhor.** Acerta mais, responde em menos de 1 s no PDF com texto
  (cerca de 8 s no digitalizado) e não precisa de placa de vídeo. O modelo levou de 24 a 41 s por conta.
- **O modelo nunca viu este formato por posição** e mesmo assim leu quase tudo. Serve para preencher o que as regras não acharam.
- **Ele erra em silêncio.** Na conta de fevereiro de 2025 trocou a linha de reativo por números do histórico (9 no lugar de 276).
  O número existe na página, então a conferência contra o texto não pega. Por isso nada dele é liberado sem revisão.
- A conferência contra o texto descartou 2 valores que não estavam impressos.
- Datas de leitura são o ponto fraco.

## O que mudou o resultado no ajuste

| Tentativa | Acerto no desenvolvimento |
|---|---:|
| Uma pergunta só | respostas inválidas, em repetição |
| Instrução ajustada, com opção para outras cobranças | 78,8% |
| Três perguntas (cabeçalho, medidor, cobranças) | 50,9% |
| Três perguntas, com a unidade antes da quantidade | 83,3% |
| Mais a regra "na Verde a demanda não tem horário", no código | 95,9% |

## Limites

- São 10 contas de um só formato. Os números não dizem como ele se sai em outra distribuidora ou em foto.
- O gabarito foi transcrito à mão e já tinha servido à avaliação das regras.
- Depois da medição, o código ganhou a ligação com o sistema (unidade, descrição e preenchimento do que falta).
  Instruções, formatos de resposta e campos comparados não mudaram.
- As contas não estão no repositório, então só quem as tiver reproduz a medição:
  `MODELO_URL=http://... python -m testes.medir_modelo avaliacao`.
