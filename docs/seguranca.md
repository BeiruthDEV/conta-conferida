# Segurança

| Risco | Proteção | Teste |
| --- | --- | --- |
| Ver dados de outra pessoa | Toda consulta filtra pelo dono; o que não é seu responde 404 | `test_outra_pessoa_recebe_nao_encontrado_em_todas_as_rotas` |
| Entrar sem login | Tudo é fechado por padrão | `test_sem_login_nada_responde` |
| Senha vazada ou adivinhada | argon2id, erro igual para e-mail inexistente, limite de tentativas | `test_login_nao_revela_quem_existe_e_tem_limite` |
| Roubo de sessão | Cookie HttpOnly, Secure e SameSite; no banco só o hash; expira em 12 h ou 1 h parada | `test_cookie_protegido_e_sair_encerra_no_servidor`, `test_sessao_parada_ou_velha_nao_vale` |
| Pedido forjado por outro site | Confere a origem em toda alteração | `test_pedido_de_outro_site_e_recusado` |
| PDF malicioso | Aberto em processo à parte, sem internet, com limite de tempo e páginas; tipo conferido pelo conteúdo | `test_leitura_que_quebra_tenta_tres_vezes_e_libera_os_outros`, `test_nome_do_arquivo_nunca_vira_caminho` |
| Instrução escondida no PDF | O texto é só dado; o modelo recebe descrições de linhas e só escolhe um tipo de uma lista | `test_texto_do_pdf_nunca_vira_instrucao` |
| Campo inesperado | Recusado | `test_campos_extras_sao_recusados` |
| Dado em log | Lista fechada de campos permitidos | `test_log_nao_leva_dado_da_conta` |
| Página adulterada | CSP sem script de fora, `nosniff`, sem uso em iframe | `test_cabecalhos_de_seguranca` |

Os contêineres rodam sem root, com disco só de leitura e sem privilégios extras. Banco, API e leitor não têm saída para a internet.

## Exceções aceitas

- **GHSA-rr9w-vmjp-9cg9 (Pillow, `ImageMath`), 30/12/2026.** Ainda não há versão corrigida no PyPI. O programa não usa
  `ImageMath`. Reavaliar a cada atualização do Dependabot e tirar a exceção da CI quando sair a correção.
- **Sem confirmação de e-mail nem recuperação de senha.** Não há serviço de envio na V1. Quem perde a senha perde o acesso.
