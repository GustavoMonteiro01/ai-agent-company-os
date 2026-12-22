---
name: registrar-decisao
description: Registra uma decisão em ops/decisions/D-NNNN.md com contexto, alternativas e quem aprovou, para manter rastreabilidade.
---
# Registrar decisão

1. Próximo id: maior `D-NNNN` em `ops/decisions/` + 1.
2. Copie `templates/decisao.md` e preencha: título, data, `status` (`proposta` até o fundador aprovar; `aprovada` só com `aprovado_por: fundador`), `fonte` (mensagem, conversa ou documento de onde veio).
3. Corpo: contexto (2 a 3 frases), decisão, alternativas consideradas e por que não, consequências, como desfazer.
4. Se substitui uma decisão anterior, marque a antiga como `substituida` e cite a nova.
5. Atualize os arquivos de memória afetados para apontar para a decisão, sem repetir o texto dela.
