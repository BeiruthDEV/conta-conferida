# 2. Guardar o resultado como fotografia

30/12/2026. Aceita.

**Contexto.** Tela, PDF e simulação precisam mostrar os mesmos números, e uma análise antiga não pode mudar quando muda a tarifa ou a regra.

**Decisão.** Calcular cria um documento JSON imutável, com versão das regras, hash da tabela e hash do próprio conteúdo.
Tela e PDF só leem esse documento. Corrigir um campo sobe a versão da análise e gera outro resultado. Cálculos, achados e
cenários também ficam em tabelas, para consulta.

**Consequências.** Há repetição de dados no banco. Mudar o formato exige manter a leitura do antigo (`FORMATO` em `resultado.py`).
