# 3. Modelo de linguagem local e opcional

30/12/2026. Aceita.

**Contexto.** As contas têm dados pessoais, e enviá-los a serviço externo exige autorização. O leitor por regras acertou
100% dos campos nas contas reais publicadas ([avaliação](../avaliacao-leitor.md)).

**Decisão.** O modelo roda na máquina (Ollama) e só sugere o tipo de uma linha de descrição desconhecida, escolhendo de uma
lista fechada. A sugestão sempre passa pela pessoa. Nenhum número vem do modelo. Vem desligado.

**Consequências.** O sistema funciona inteiro sem ele. Um layout novo de conta não é resolvido pelo modelo: os campos vão para revisão.
