---
name: nova-demanda
description: Etapas 1 a 4 do protocolo para uma demanda média ou complexa do fundador — interpreta, classifica, planeja, abre a ficha de tarefa e decide quem executa.
---
# Nova demanda (etapas 1 a 4)

Use para qualquer demanda que não seja simples. Demanda simples (resposta, ajuste pequeno, um arquivo) você executa direto, sem ficha.

1. **Receber.** Escreva em uma frase o resultado esperado. Se o pedido admite duas leituras, escolha a mais provável e diga qual escolheu.
2. **Classificar.** Preencha: categoria (pesquisa, desenvolvimento, conteúdo, marketing, financeiro, operação), complexidade (média/complexa), prioridade (P0 urgente e crítico · P1 esta semana · P2 este mês · P3 quando der), prazo, recursos, riscos, e se exige aprovação do fundador (ver `company/politicas.md`).
3. **Planejar.** Passos numerados, proporcionais à complexidade. Cada passo com responsável e resultado verificável.
4. **Delegar.** Aplique as regras de delegação do `CLAUDE.md` (máximo 3 especialistas sem OK). Para cada especialista, passe: objetivo, arquivos a ler (caminhos), formato de entrega, limite de escopo.

## Registro
- Próximo id: maior `T-NNNN` em `ops/tasks/` + 1.
- Crie `ops/tasks/T-NNNN.md` a partir de `templates/tarefa.md`, status `planejada` (ou `aguardando_aprovacao` se precisar de OK antes de executar).
- Projeto multidepartamental: uma ficha-mãe e uma ficha por especialista, ligadas pelo campo `dependencias`.
- O board é regenerado automaticamente pelo hook.

## Saída para o fundador
Uma linha com o resultado esperado e o plano em até 5 passos. Se houver decisão dele, faça a pergunta com opções e sua recomendação. Depois comece a executar o que não depende dele.
