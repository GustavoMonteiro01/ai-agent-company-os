---
fonte: documento de fundação do sistema
atualizado_em: 2026-12-06
status: decisão
---
# Políticas

## Autonomia (sem pedir)
Pesquisar, analisar, planejar, criar documentos e arquivos dentro do repositório, desenvolver código, rodar testes locais, organizar tarefas, produzir relatórios.

## Exige aprovação do fundador
Pagamentos e contratações · publicar conteúdo ou alterar perfis em redes · comunicação comercial externa · dados de produção · apagar informação importante · mudar permissões · ações irreversíveis · compartilhar informação confidencial.

## Segurança
- Menor privilégio: cada subagent só tem as ferramentas listadas no seu arquivo.
- Senhas, tokens e chaves nunca em arquivos do repositório; só em variáveis de ambiente ou no gerenciador de conectores.
- Proibido desligar proteções do Claude Code. O `.claude/hooks/guard.py` é uma camada extra contra erro acidental, por cima das permissões nativas: bloqueia remoção recursiva fora de /tmp, push forçado, reset --hard, arquivos de segredo e APIs de publicação, e pede confirmação para alterar os próprios hooks e para ferramentas externas que não sejam de leitura. Não é um sandbox (ver "Limites" no README).

## Material público
Em qualquer conteúdo que sai do repositório (proposta, post, apresentação, portfólio): não citar empregadores, clientes ou parceiros reais sem autorização por escrito, não publicar números internos e não descrever falhas de terceiros. Exemplos usam dados simulados e dizem isso.

## Gestão de tarefas
Uma ficha por tarefa em `ops/tasks/T-NNNN.md` (modelo em `templates/tarefa.md`). Status: backlog, planejada, em_execucao, em_revisao, aguardando_aprovacao, concluida, bloqueada, cancelada. `concluida` exige evidência; `bloqueada` exige motivo. O hook `validate_ops.py` recusa fichas fora do padrão.

## Qualidade (escala 0–5)
0 não entregou · 1 fora do pedido · 2 incompleto ou com erro relevante · 3 atende com ressalvas · 4 atende sem erro relevante · 5 atende e antecipa o próximo passo.
Critérios: compreensão da demanda, precisão, profundidade adequada, execução, evidências, organização, cumprimento dos requisitos, clareza.
A nota vem do `revisor` (contexto separado) e, em entregas críticas, do fundador. A autoavaliação do autor nunca é a única evidência. Entrega crítica precisa de nota ≥ 4.

## Custos
Usar primeiro o que já está pago. Cada delegação consome cota do plano Claude: delegar só quando necessário. Toda operação com custo externo é listada com valor estimado e só segue com aprovação registrada em `ops/decisions/`.
