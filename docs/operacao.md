# Operação

Rode os comandos na pasta do projeto. No Windows, use o Git Bash.

## Atualizar as tarifas

A ANEEL publica novas tarifas da Light em março. Sem a tabela nova, contas do período seguinte aparecem como "não foi possível verificar".

1. Baixe os dois CSVs de <https://dadosabertos.aneel.gov.br>:
   - conjunto **Tarifas de aplicação das distribuidoras de energia elétrica**, arquivo `tarifas-homologadas-distribuidoras-energia-eletrica.csv` (cerca de 90 MB);
   - conjunto **Bandeiras tarifárias**, arquivo `bandeira-tarifaria-acionamento.csv`.
2. Ponha os dois em `dados/aneel/` e importe:

   ```sh
   docker compose run --rm -v "$PWD/dados/aneel:/aneel:ro" preparar python -m auditoria.tarifas \
     /aneel/tarifas-homologadas-distribuidoras-energia-eletrica.csv /aneel/bandeira-tarifaria-acionamento.csv
   ```

| Saída | Significado |
| --- | --- |
| `Versão nova` | Entra em uso nas análises criadas daqui em diante |
| `Versão já existente` | Mesmo arquivo. Nada muda |
| código 3 | Há duas tarifas diferentes para o mesmo dia. A versão fica guardada e **não** entra em uso |

Análises antigas continuam na versão em que foram feitas. A pessoa troca quando quiser, na tela de resultados, e o resultado anterior é preservado.

## Backup e restauração

```sh
sh ferramentas/backup.sh
sh ferramentas/restaurar.sh backups/AAAA-MM-DD_HHMMSS --substituir-tudo
```

O backup leva o banco e os PDFs, com o sistema no ar. A restauração confere as somas, **apaga os dados atuais** e põe os do backup no lugar.
A pasta `backups/` contém dados pessoais: guarde cifrada e fora da máquina. Guarde o `.env` em separado.
Agende o primeiro comando todo dia e teste a restauração a cada mudança de versão.

O que foi apagado por uma pessoa continua nos backups antigos. Apague-os em até 30 dias.

## Modelo local (opcional)

Faz duas coisas: sugere o tipo de uma linha com descrição desconhecida e, quando as regras deixam dados essenciais ou as
cobranças sem ler, preenche o que falta. Tudo vai para conferência. Sem ele, a pessoa digita. Nada sai da máquina.
Acerto e erros medidos em [avaliacao-modelo.md](avaliacao-modelo.md).

```sh
docker compose --profile modelo up -d modelo
docker compose exec modelo ollama pull qwen3:8b
```

São cerca de 5 GB. Depois, no `.env`, tire o `#` de `MODELO_URL` e rode `docker compose up -d`.
Com placa NVIDIA, suba usando também `compose.gpu.yaml`. Medimos de 24 a 41 s por conta numa RTX 3060.

```sh
docker compose -f compose.yaml -f compose.gpu.yaml --profile modelo up -d
```

Sem placa de vídeo é bem mais lento, e não medimos quanto. Se uma pergunta passar de `MODELO_TEMPO_S` (120 s), o modelo cair
ou responder errado, o lote continua sem ele.

## Publicar em um servidor

O sistema escuta só em `127.0.0.1:8080`. Ponha na frente um proxy com HTTPS (Caddy, Nginx ou o do provedor) apontando para essa porta e ajuste o `.env`:

```sh
ORIGEM_PUBLICA=https://contas.exemplo.com.br
```

Fora de `localhost`, o sistema não inicia com endereço `http`: o cookie de acesso exige HTTPS. O proxy da frente precisa limitar o corpo a 16 MB ou mais.
Este caminho com domínio e certificado reais ainda não foi testado; o Compose local foi.

Antes de abrir para outras pessoas: backup agendado, política de privacidade publicada e um canal de contato. Qualquer pessoa com o endereço pode criar acesso.

## Acompanhar

| O quê | Como |
| --- | --- |
| Saúde | `docker compose ps` mostra `healthy` nos serviços |
| Logs em JSON | `docker compose logs -f api leitor`. Não trazem conteúdo da conta |
| Um erro que alguém relatou | Procure no log o número do pedido que aparece na tela |
| Métricas | `docker compose exec api python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/metricas').read().decode())"` |

As métricas não são acessíveis de fora.

## Atualizar o programa

Faça o backup, traga o código novo e rode `docker compose up -d --build --wait`. As migrações do banco rodam sozinhas antes da API.
Para voltar atrás, restaure o backup com o código antigo.
