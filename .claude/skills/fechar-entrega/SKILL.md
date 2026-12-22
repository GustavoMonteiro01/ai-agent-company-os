---
name: fechar-entrega
description: Etapas 6 a 8 do protocolo — valida a entrega com evidência e revisão independente, dá a nota 0–5, consolida para o fundador e registra.
---
# Fechar entrega (etapas 6 a 8)

## 6. Validar
1. Rode a checagem determinística que se aplica: testes (`python3 -m unittest discover -s tests`), `python3 scripts/board.py --check` ou a verificação equivalente da entrega. Guarde a saída.
2. Confira: a tarefa foi realmente feita (arquivo existe, teste roda)? atende ao pedido? há erro? há informação não verificada (marque como hipótese)? está completa?
3. Entrega crítica (vai para fora, custa dinheiro, irreversível ou o fundador pediu): chame o `revisor` com os caminhos da entrega e do pedido. Nunca use só a sua própria avaliação.
4. Nota < 4: corrija ou devolva ao especialista (no máximo 2 rodadas) e depois leve ao fundador com o problema explicado.

## 7. Consolidar
Uma entrega única ao fundador: resultado primeiro, evidência (caminhos, saídas), pendências, próximo passo. Não reconte o processo.

## 8. Registrar
1. Grave a nota em `ops/reports/AAAA-MM-DD-T-NNNN.md` (modelo `templates/nota-qualidade.md`).
2. Atualize a ficha: `status` (`concluida` só com `evidencia` preenchida; `aguardando_aprovacao` se depende do fundador), `atualizada_em`, `pendencias`.
3. Decisões tomadas viram `ops/decisions/` (skill `/registrar-decisao`).
4. Aprendizado reutilizável vai para `projects/<projeto>/aprendizados.md` com data e fonte.
