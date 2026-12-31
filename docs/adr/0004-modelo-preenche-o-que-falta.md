# 4. O modelo preenche o que as regras não leram

31/12/2026. Aceita. Amplia a [decisão 3](0003-modelo-local-e-opcional.md).

**Contexto.** As regras dependem da posição dos campos. Se a distribuidora mudar o desenho da conta, campos somem.
[Medimos](../avaliacao-modelo.md) o modelo local: 95,6% contra 100% das regras no formato conhecido.

**Decisão.** Quando falta um dado essencial ou a lista de cobranças, o modelo lê o texto da página e preenche só o que está vazio.
Valor lido pelas regras nunca é trocado. Todo valor do modelo precisa estar impresso na página e vai para revisão.
Ele continua sem calcular e sem decidir se há erro.

**Consequências.** A pessoa confere em vez de digitar. Continua desligado por padrão, porque sem placa de vídeo é lento.
