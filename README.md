<p align="center"><img src="docs/readme/abertura.svg" width="100%" alt="Conta conferida. Uma conta fictícia de maio de 2025: a linha de demanda é circulada em azul, o valor correto aparece (7.576,49 no lugar de 7.888,89) e sobram R$ 312,40 a conferir."></p>

<p align="center">
<a href="#em-ação"><img src="docs/readme/nav-acao.svg" width="23%" alt="Em ação"></a>
<a href="#como-funciona"><img src="docs/readme/nav-como.svg" width="23%" alt="Como funciona"></a>
<a href="#como-rodar"><img src="docs/readme/nav-rodar.svg" width="23%" alt="Como rodar"></a>
<a href="#referência"><img src="docs/readme/nav-referencia.svg" width="23%" alt="Referência"></a>
</p>

# Conta conferida

Confere contas de energia da Light (Rio de Janeiro), Grupo A, mercado cativo, modalidades Verde e Azul.
Recalcula cada linha com a tarifa oficial da ANEEL e mostra o que não fecha, com o trecho do PDF e a memória do cálculo.
Com 12 meses seguidos, também compara contratos.

Uma divergência é um ponto a conferir com a Light. Não é prova de erro nem garantia de devolução.

## Em ação

<p align="center"><img src="docs/readme/telas.webp" width="100%" alt="Quatro telas do produto em sequência: início, conferência dos dados lidos, resultados com duas cobranças a conferir e comparação de contratos."></p>

<details>
<summary>Telas no celular</summary>
<p align="center">
<img src="docs/telas/inicio-375.png" width="32%" alt="Tela inicial no celular, com o botão Enviar faturas.">
<img src="docs/telas/conferir-375.png" width="32%" alt="Conferência de uma conta no celular, alternando entre dados e documento.">
<img src="docs/telas/resultados-375.png" width="32%" alt="Resultados no celular, com R$ 496,60 acima do esperado.">
</p>
</details>

Todas as telas usam contas fictícias, as mesmas de [demonstracao/](demonstracao/).

## Como funciona

### Cada linha é refeita

<img src="docs/readme/por-dentro.svg" width="100%" alt="Linha de demanda: 200 kW vezes R$ 27,02 dá R$ 5.404,00 sem tributos; somando ICMS de R$ 1.818,36, PIS de R$ 63,34 e Cofins de R$ 290,79, o esperado é R$ 7.576,49. A conta trouxe R$ 7.888,89.">

As alíquotas são as declaradas na conta. O total impresso não entra no cálculo do esperado. Fórmulas e fontes: [regras](docs/regras.md).

### A fronteira dos 5%

<img src="docs/readme/ultrapassagem.svg" width="100%" alt="Com 100 kW contratados, 104,99 e 105,00 kW não geram adicional; 105,01 kW cobra 5,01 kW de ultrapassagem.">

<details>
<summary>Os testes dessa fronteira</summary>

`test_ultrapassagem_na_fronteira_de_5_por_cento` e `test_ultrapassagem_por_posto_na_azul_a_duas_vezes_a_tarifa`,
em [test_calculo.py](backend/testes/unidade/test_calculo.py).

</details>

### O PDF passa por um caminho isolado

<img src="docs/readme/caminho.svg" width="100%" alt="O envio entra numa fila no PostgreSQL; um processo leitor separado, sem internet, abre o PDF; a pessoa confere os campos em dúvida; o motor calcula com Decimal; o resultado é guardado como fotografia.">

```mermaid
flowchart LR
  A[Enviar PDFs] --> B[Conferir dados] --> C[Ver resultados] --> D[Comparar cenários]
  C --> E[Baixar relatório em PDF]
```

### Onde entra o modelo de linguagem

Regras leem o formato conhecido. Quando falta um dado essencial ou a lista de cobranças, um modelo local (`qwen3:8b`)
lê o texto da página e preenche só o que está vazio. Ele não calcula nem decide se há erro, o que ele escreve precisa estar
impresso na página, e a pessoa confere tudo. Vem desligado.

Medimos os dois em 10 contas reais que o modelo não tinha visto:

| | Campos certos | Tempo por conta |
|---|---:|---:|
| Regras | 344 de 344 (100%) | menos de 1 s no PDF com texto |
| Modelo local | 329 de 344 (95,6%) | 24 a 41 s numa RTX 3060 |

Ele erra mais nas datas de leitura, e numa das contas trocou uma linha de energia reativa por números do histórico.
Por isso as regras vêm primeiro e nada do modelo é liberado sozinho.
[Resultados por campo, tentativas do ajuste e limites](docs/avaliacao-modelo.md).

## Como rodar

Precisa do Docker com Compose. Na pasta do projeto, crie o arquivo de configuração:

```sh
# Linux, macOS ou Git Bash
sh ferramentas/criar-env.sh
```

```powershell
# PowerShell
docker run --rm -v "${PWD}:/projeto" alpine sh /projeto/ferramentas/criar-env.sh
```

E suba o sistema:

```sh
docker compose up -d --build --wait
```

Abra <http://localhost:8080>. O `.env` sai com senhas aleatórias, e um arquivo que já existe nunca é trocado.
Para experimentar, crie um acesso e envie os 12 PDFs `conta-ficticia-2025-*.pdf` de [demonstracao/](demonstracao/).

Depois de reiniciar o computador, abra o Docker e rode `docker compose up -d --wait` de novo: os dados continuam lá.
Parar sem perder dados: `docker compose stop`. **`docker compose down -v` apaga tudo.**

### Desenvolver

Python 3.12 com [uv](https://docs.astral.sh/uv/) e Node 24 com pnpm.

```sh
docker run -d --name auditoria-teste-db -p 127.0.0.1:55433:5432 -e POSTGRES_USER=teste -e POSTGRES_PASSWORD=teste postgres:17.12-alpine

cd backend
uv sync
uv run ruff check . && uv run mypy && uv run lint-imports
uv run pytest testes/unidade
BANCO_URL_TESTE=postgresql+psycopg://teste:teste@localhost:55433/teste uv run pytest testes/integracao

cd ../frontend
pnpm install
pnpm run lint && pnpm run testes && pnpm run build
```

O banco dos testes é apagado a cada execução. Testes com contas reais só rodam onde existe a pasta `privado/`, que não vai para o Git.
Sem Tesseract instalado, três testes de imagem são pulados; na CI eles rodam.

## Referência

| Para | Leia |
| --- | --- |
| Usar o programa | [Guia](docs/guia.md) |
| Atualizar tarifas, backup, restauração, publicar em servidor | [Operação](docs/operacao.md) |
| Entender as fórmulas e fontes | [Regras](docs/regras.md) |
| Conferir energia reativa | [Medições por hora](docs/medicoes.md) |
| Integrar | [API](docs/api.md), [OpenAPI](docs/openapi.json) |
| Saber o que foi provado e o que falta | [Aceite](docs/aceite.md), [avaliação do leitor](docs/avaliacao-leitor.md), [modelo contra regras](docs/avaliacao-modelo.md) |
| Segurança e dados pessoais | [Segurança](docs/seguranca.md), [dados pessoais](docs/dados-pessoais.md) |
| Decisões técnicas | [ADRs](docs/adr/) |

## Stack e estrutura

Python 3.12 com FastAPI, PostgreSQL 17 e React com TypeScript.

| Pasta em `backend/auditoria` | Responsabilidade |
| --- | --- |
| `motor` | Cálculo, auditoria e simulação. Funções puras, só `Decimal` |
| `tarifas` | Tabela oficial da ANEEL, versionada |
| `leitura` | PDF e imagem para campos, com página, trecho e posição |
| `analises` | Contas, correções, fila e resultados |
| `relatorio` | PDF do resultado |
| `contas` | Acesso e sessões |

Um módulo só usa a interface pública do outro, e o `import-linter` verifica isso.

## Autoria

Feito por BeiruthDEV. O repositório ainda não define uma licença.

<img src="docs/readme/rodape.svg" width="100%" alt="Um ponto a conferir. Não é prova de erro nem garantia de devolução.">
