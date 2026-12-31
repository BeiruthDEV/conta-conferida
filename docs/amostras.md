# Amostras necessárias para homologar a V1

Coloque os arquivos em `privado/`. Essa pasta é ignorada pelo Git e nunca é
enviada a serviço externo.

| Pasta | O que colocar |
| --- | --- |
| `privado/desenvolvimento/` | Faturas usadas para ajustar a leitura. |
| `privado/avaliacao/` | Pelo menos 4 faturas reservadas, com Verde e Azul. Não são abertas durante o desenvolvimento. |
| `privado/referencia/` | Contrato, memória de massa (medições por hora) e a referência revisada campo a campo. |

## Mínimo necessário

1. **12 faturas mensais seguidas** da mesma unidade, Grupo A, mercado cativo, sem
   geração solar. Precisam ser da mesma distribuidora.
2. **As duas modalidades**, Verde e Azul. Se a série anual for toda Verde, basta
   somar faturas Azul de outra unidade da mesma distribuidora (e vice-versa).
3. **4 faturas reservadas** para a avaliação cega, cobrindo as duas modalidades.
   Diga quais são ou coloque direto em `privado/avaliacao/`.
4. **Contrato** (demanda contratada por posto, tensão, vigência e aditivos).
5. **Memória de massa**, se houver cobrança de reativos. Sem ela, essa parte
   aparece como "não foi possível verificar".

## O que ocultar e o que manter

Oculte com tarja preta sobre a página e exporte de novo para PDF, para que o
texto não continue por baixo da tarja:

- nome, CPF ou CNPJ, inscrição estadual, endereço, e-mail e telefone;
- código de barras, linha digitável, Pix, débito automático e chave da nota;
- número do cliente, da instalação e do medidor.

No lugar do número da instalação, escreva um código fixo por unidade, como
`UC-01`, igual em todas as faturas daquela unidade.

**Não oculte** distribuidora, UF, subgrupo, modalidade, tensão, datas de leitura,
competência, demanda contratada e medida, consumos, reativos, tarifas, bases,
alíquotas, tributos, valores, créditos, descontos, itens municipais e total.
