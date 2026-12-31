# API

Contrato completo em [openapi.json](openapi.json). Todas as rotas começam com `/api`.

- **Acesso:** cookie de sessão. Toda alteração exige o cabeçalho `Origin` igual ao endereço do sistema.
- **Números:** dinheiro, quantidades e tarifas são texto decimal (`"7576.49"`). Nunca converta para ponto flutuante.
- **Datas:** `AAAA-MM-DD`; mês da conta, `AAAA-MM`.
- **O que não é seu** responde 404, como se não existisse.

| Rota | O que faz |
| --- | --- |
| `POST /usuarios`, `POST /sessoes`, `DELETE /sessoes/atual`, `GET /eu` | Criar acesso, entrar, sair, ver quem está logado |
| `POST /eu/exclusao` | Apagar o acesso e todos os dados. Pede a senha |
| `GET` e `POST /analises` | Listar (por cursor) e criar |
| `GET`, `PATCH` e `DELETE /analises/{id}` | Ver, renomear e apagar |
| `POST /analises/{id}/arquivos` | Enviar PDFs. Responde 202; a leitura é assíncrona. Acompanhe em `GET /analises/{id}` |
| `POST /arquivos/{id}/reprocessar`, `DELETE /arquivos/{id}` | Ler de novo, apagar |
| `GET /arquivos/{id}/original`, `GET /arquivos/{id}/paginas/{n}` | PDF e imagem da página |
| `POST /analises/{id}/faturas` | Conta digitada |
| `GET`, `PATCH` e `DELETE /faturas/{id}` | Ver, corrigir campos e apagar |
| `POST /faturas/{id}/mesma-unidade` | Confirmar que a conta é da unidade da análise |
| `DELETE /faturas/{id}/linhas/{n}`, `GET /faturas/{id}/revisoes` | Apagar uma linha, ver o histórico |
| `PUT /analises/{id}/medicoes`, `PUT /analises/{id}/demandas` | Medições por hora e demandas por posto |
| `POST /analises/{id}/tarifas` | Passar a análise para a tabela oficial mais nova |
| `POST /analises/{id}/resultados` | Calcular. Repetir sem mudanças devolve o mesmo resultado |
| `GET /resultados/{id}`, `GET /resultados/{id}/relatorio.pdf` | A mesma fotografia, em JSON e em PDF |
| `POST /resultados/{id}/simulacoes` | Simular um contrato escolhido |

Erro:

```json
{ "erro": { "codigo": "nao_encontrado", "mensagem": "Não encontramos o que você pediu.", "request_id": "…" } }
```

O mesmo número vai no cabeçalho `X-Request-ID`. Em 429, `Retry-After` diz quantos segundos esperar.

Fora de `/api`, só na rede interna: `/saude/vivo`, `/saude/pronto` e `/metricas`.
