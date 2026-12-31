# Dados pessoais (LGPD)

| Dado | Onde fica | Para quê | Até quando |
| --- | --- | --- | --- |
| E-mail e hash da senha | tabela `usuario` | Acesso | Exclusão do acesso |
| Hash da sessão | `sessao` | Manter o login | 12 horas |
| PDF original e imagens das páginas | volume `arquivos` | Leitura e evidência | Exclusão do arquivo, da análise ou do acesso |
| Nome do arquivo | `arquivo` | Mostrar na tela | Igual ao PDF |
| Número da instalação | `unidade`, só como hash com segredo | Saber se as contas são da mesma unidade | Exclusão da análise |
| Campos lidos e trechos | `fatura`, `campo` | Cálculo e conferência | Exclusão do arquivo ou da análise |
| Correções (quem, quando, antes e depois) | `revisao` | Rastreabilidade | Exclusão da análise |
| Resultados e simulações | `resultado`, `calculo`, `achado`, `simulacao` | Relatório | Exclusão de qualquer conta usada neles |
| Medições por hora | `medicao_horaria` | Conferir reativo | Troca do arquivo ou exclusão da análise |
| Hash de IP ou e-mail | `limite_de_uso` | Limitar tentativas | Fim da janela, com limpeza de hora em hora |

- O leitor não procura nem grava em campo próprio nome, CPF, CNPJ ou endereço. Eles continuam dentro do PDF e das imagens.
- Nada é enviado a terceiros. O modelo opcional roda na própria máquina.
- Exclusão é imediata no banco e no disco. Teste: `test_excluir_apaga_pdf_imagens_e_resultados`.
- Backups guardam o que já foi apagado até serem descartados (30 dias, ver [operação](operacao.md)).
- Os logs não têm conteúdo da conta, e-mail nem nome de arquivo.

Quem publicar o sistema para outras pessoas passa a ser o controlador: precisa definir a base legal, a política de privacidade e o contato do encarregado.
