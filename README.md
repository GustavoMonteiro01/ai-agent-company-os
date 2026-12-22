# AI Agent Company OS

![testes](https://github.com/GustavoMonteiro01/ai-agent-company-os/actions/workflows/testes.yml/badge.svg)

Uma "empresa" operada por **agentes de IA no Claude Code**. O fundador (humano) dá a demanda e aprova. Um **Chief of Staff** interpreta, planeja, executa o simples e delega aos especialistas (**CTO, CMO, CFO, CSO**). Um **agente revisor**, separado de quem produziu, dá nota às entregas críticas.

O foco não é dar "personalidade" à IA, e sim **execução rastreável**: toda tarefa vira uma ficha com esquema validado, toda decisão fica registrada e há travas automáticas contra erros comuns.

## Ideias de controle aplicadas a agentes
Inspiradas em controles comuns em empresas reguladas, numa escala de projeto pessoal:
- **registro de cada tarefa:** responsável declarado, datas e evidência em `ops/` (é um registro em arquivo versionado no Git, não um log à prova de alteração);
- **segregação de funções:** o agente que produz não é o que revisa;
- **aprovação antes de ações irreversíveis**, gasto ou comunicação externa;
- **menor privilégio:** cada agente só tem as ferramentas listadas no seu arquivo.

## O que este projeto demonstra

| Tema | Como aparece aqui |
|---|---|
| Orquestração de agentes | Protocolo de 8 etapas, regras de delegação, subagents com menor privilégio |
| Guarda-corpos determinísticos | Hooks em Python com analisador léxico de shell próprio: bloqueiam comando destrutivo, acesso a segredo e publicação direta, e pedem confirmação para ferramentas externas que não sejam de leitura |
| Governança de dados e decisões | Fichas de tarefa e decisões com esquema validado (campos, datas reais, evidência que existe) |
| Qualidade verificável | Tarefa "concluída" exige evidência; um agente revisor separado dá nota de 0 a 5 em 8 critérios |
| Engenharia | Python só com biblioteca padrão, testes automatizados, ruff e CI em Python 3.10 a 3.13 |

## Como funciona

```mermaid
flowchart TD
    F[Fundador<br/>demanda] --> CoS[Chief of Staff<br/>classifica]
    CoS -->|simples| EX[Executa direto]
    CoS -->|média ou complexa| ND["/nova-demanda<br/>planeja e abre ficha"]
    ND --> ESP["Especialistas<br/>cto · cmo · cfo · cso"]
    ESP --> FE["/fechar-entrega<br/>valida e registra"]
    EX --> ENT[Entrega com evidência]
    FE --> R["revisor<br/>nota 0 a 5"]
    R --> ENT
    H[[Hooks de segurança]] -.->|bloqueiam ou pedem confirmação| ESP
```

## Guarda-corpos (hooks)

`.claude/hooks/guard.py` roda antes de cada ferramenta:

| Situação | Ação |
|---|---|
| `rm -r` fora de `/tmp` (ou `/tmp` inteiro), em qualquer posição do comando: depois de `sudo`, `env`, `xargs`, `then`; dentro de `( )`, `{ }`, `$(...)`, crases, `<(...)`, `bash -c`, `eval`, `su -c`, `ssh host '...'`, `watch '...'`, heredoc ou here-string enviados a um shell; escrito com `\rm`, `r''m`, `$'\x72m'`, `{r,}m` ou quebra de linha com `\` | Bloqueia |
| `find -delete`, `find -exec rm` | Bloqueia |
| `git push` forçado ou que apaga branch (`-f`, `-uf`, `--forc`, `+ref`, `:ref`), `reset --hard` (também `--har`), `clean -f`, `checkout`/`restore` da árvore inteira (`.`, `./`, `:/`), `checkout`/`switch` forçado, `stash drop/clear`, `commit -n`, `branch -D` | Bloqueia |
| Arquivo de segredo: `.env` (também `.e*`, `*.env`, `--env-file=.env`, `@.env`), `*.key`, `*.pem`, chaves SSH, `credentials*.json`, `secrets/`; pela ferramenta de leitura, de edição, de busca ou pelo Bash. `.env.example` é liberado | Bloqueia |
| `dd of=...`, `mkfs`, `shred`, `wipefs` com alvo; `--no-verify`, `--dangerously*`, `chmod -R 777` | Bloqueia |
| Chamada direta a APIs de publicação em redes sociais | Bloqueia |
| Comando com aninhamento acima de 10 níveis | Bloqueia |
| Alterar os próprios hooks ou o `settings.json`, por ferramenta de edição ou por Bash (`rm`, `sed -i`, `>`); `cat`, `git diff` e afins seguem livres | Pede confirmação humana |
| Shell executando o que chega por pipe (`... \| bash`) | Pede confirmação humana |
| Ferramenta MCP externa cujo nome não é de leitura (começa com `get`, `list`, `search`... sem verbo de escrita e sem ação composta como `get_and_delete`) | Pede confirmação humana |
| Entrada malformada | Bloqueia (falha fechada) |

O comando Bash passa por um **analisador léxico próprio** no formato do shell (aspas, escapes, comentários, operadores, redirecionamentos, heredocs, substituições). Por isso o que é texto continua livre: `git commit -m "corrige (bug)"`, mensagem de commit em heredoc citando `git reset --hard`, `ls # depois rm -rf x`, `pytest > /tmp/saida.txt 2>&1`, `jq '.env' a.json`, `git rm -r --cached x`.

`.claude/hooks/validate_ops.py` recusa ficha fora do padrão, data inexistente, campo obrigatório vazio, tarefa "concluída" sem evidência ou com evidência que não existe no repositório, e decisão "aprovada" por quem não é o fundador. O `board.py --check` também acusa ID repetido.

Cada linha da tabela tem teste, inclusive os desvios encontrados nas revisões e uma lista de comandos do dia a dia que precisam continuar passando.

## Limites conhecidos
- **O guard é uma lista de bloqueio de melhor esforço, não um sandbox.** Ele pega erro acidental e os desvios testados. O que só se revela na execução passa: comando montado em variável (`c=rm; $c -rf x`), curinga no nome do comando (`/bin/r? -rf x`), script gravado em disco e executado depois, outra linguagem (`python -c "import shutil..."`), `cd` para dentro de uma pasta antes de apagar algo nela. A barreira principal continua sendo as permissões nativas do Claude Code e o ambiente onde ele roda.
- **A lista de comandos conferidos não é exaustiva.** Ela cobre os casos testados; um comando raro que execute texto de outra forma (ou um `case` dentro de `$(...)`) pode passar.
- **Prefere bloquear a mais.** `echo rm -rf x` e `rm -rf "$DIR"` são bloqueados, mesmo sem perigo real, porque o guard não sabe o valor da variável. `cp .env.example .env` também é bloqueado de propósito: criar o `.env` fica com o humano.
- **"Só o fundador aprova" é uma convenção validada por esquema**, não uma assinatura: o hook confere o campo `aprovado_por`, não a identidade de quem escreveu.
- **A classificação de MCP é pelo nome da ferramenta.** Um servidor que chame de `get_x` algo que altera dados passa sem confirmação.
- Fichas gravadas por fora do Claude Code (editor, Bash) não passam pelo hook; o `board.py --check` no CI pega esses casos.
- Os agentes só trabalham com uma sessão aberta. Não há execução contínua.
- As permissões e hooks de `.claude/settings.json` valem no Claude Code local.

## Estrutura

| Pasta | O que guarda |
|---|---|
| `CLAUDE.md` | papel e protocolo do Chief of Staff |
| `.claude/agents/` | cto, cmo, cfo, cso, revisor |
| `.claude/skills/` | nova-demanda, fechar-entrega, registrar-decisao |
| `.claude/hooks/` + `settings.json` | travas de segurança e validação de fichas |
| `.claude/rules/` | regras de segurança e de memória |
| `company/` | identidade e políticas (inclui regra para material público) |
| `projects/exemplo/` | projeto de demonstração com uma tabela entregue (dados simulados) |
| `ops/` | tarefas, decisões, relatórios de revisão e `BOARD.md` gerado automaticamente |
| `templates/` | modelos de tarefa, decisão, agente e nota de qualidade |
| `scripts/` | `board.py` (quadro e validação) e `opslib.py` |
| `tests/` | testes dos hooks, da validação e do quadro |

## Como usar

1. Clone o repositório e abra a pasta no Claude Code.
2. Confirme a confiança na pasta (necessário para as permissões e hooks valerem).
3. Escreva a demanda normalmente. Para demandas maiores: `/nova-demanda` e depois `/fechar-entrega`.
4. Acompanhe em `ops/BOARD.md`.

```bash
python3 -m unittest discover -s tests -v   # testes dos hooks, da validação e do quadro
python3 scripts/board.py --check           # valida todas as fichas e decisões
```

## Como foi feito
Desenhei a organização (papéis, protocolo de 8 etapas, regras de aprovação e de memória) e uso o sistema nos meus projetos pessoais; esta é a versão genérica, sem dados deles. O código foi escrito em par com o Claude Code: eu defino a regra, reviso e decido o que entra, e cada mudança passa pelo CI e por um agente revisor separado.

## Licença
MIT
