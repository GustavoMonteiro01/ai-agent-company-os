#!/usr/bin/env python3
"""Trava de segurança (hook PreToolUse do Claude Code).

É uma camada EXTRA contra erro acidental, por cima das permissões nativas do
Claude Code. Não é um sandbox: o que só se revela na execução (variável montada,
script gravado em disco, outra linguagem, curinga no nome do comando) passa.
Os limites estão no README.

O comando Bash é lido por um analisador léxico próprio, no formato do shell:
aspas, escapes, `$'...'`, continuação de linha, comentários, operadores
(; && || | & ( ) e quebra de linha), redirecionamentos, heredocs, `$(...)`,
crases e expansão de chaves. Cada comando simples é conferido inteiro, em
qualquer posição (depois de sudo, env, xargs, then...).

Bloqueia (código 2):
- remoção recursiva fora de /tmp; `find -delete` e `find -exec rm`;
- git push forçado ou que apaga branch, reset --hard, clean -f, checkout/restore da
  árvore inteira, checkout/switch forçado, stash drop/clear;
- arquivos de segredo (.env, *.pem, *.key, id_rsa, credentials*.json, secrets/),
  inclusive por curinga (.e*, *.env), em `--opcao=arquivo` e em `@arquivo`;
- dd com of=, mkfs, shred e wipefs com alvo; --no-verify, --dangerously*, chmod -R 777;
- chamadas diretas a APIs de publicação em redes sociais.

Pede confirmação humana ("ask") para alterar os próprios hooks ou o settings.json,
por ferramenta de edição ou por Bash, e para ferramenta MCP externa que não seja
claramente de leitura.

Entrada malformada é BLOQUEADA (falha fechada). Só biblioteca padrão.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys

# --------------------------------------------------------------------------- regras

SECRET_PATH = re.compile(
    r"(^|/)(\.env(\.[^/]*)?|[^/]*\.pem|[^/]*\.key|id_(rsa|ed25519|ecdsa|dsa)[^/]*|credentials[^/]*\.json"
    r"|secrets(/.*)?|\.ssh(/.*)?)$",
    re.IGNORECASE,
)
EXEMPLO_DE_SEGREDO = re.compile(r"\.env\.(example|sample|template|dist)$", re.IGNORECASE)
NOMES_DE_SEGREDO = [
    ".env",
    ".env.local",
    ".env.production",
    "prod.env",
    "id_rsa",
    "id_ed25519",
    "server.key",
    "cert.pem",
]
SECRET_GLOB = re.compile(r"\.env|\.pem|\.key\b|id_rsa|credentials[^/]*\.json|(^|/)secrets(/|$)", re.I)

PUBLISH_HOSTS = re.compile(
    r"(graph\.facebook\.com|graph\.instagram\.com|open\.tiktokapis\.com|open-api\.tiktok\.com"
    r"|googleapis\.com/upload/youtube|youtube\.googleapis\.com)",
    re.IGNORECASE,
)

# Arquivos que definem as próprias travas.
PROTECTED_CONFIG = re.compile(r"(^|/)\.claude/(hooks(/|$)|settings(\.local)?\.json$)")
PROTECTED_BASH = re.compile(r"(^|/)(\.claude(/|$)|guard\.py$|validate_ops\.py$|settings(\.local)?\.json$)")
SO_LEITURA = set("cat less more head tail grep rg ls wc diff stat file tree jq sha256sum md5sum python python3".split())
GIT_SO_LEITURA = set("diff log show status add commit blame ls-files grep".split())

# MCP: segue sem perguntar só se o nome começa por verbo de leitura (list_x, get_x ou
# servidor_get_x), não tem verbo de escrita e não é ação composta (list_and_delete).
READ_VERBS = set(
    """
    get list search read fetch find describe view show check count preview
    estimate whoami status lookup
    """.split()
)
WRITE_VERBS = set(
    """
    create update delete remove send post publish write put patch set add
    replace run execute exec apply upload share pay purchase buy cancel trash
    move rename import merge deploy schedule reply forward activate archive restore edit
    insert drop grant invite approve submit commit push transfer refund charge
    destroy reset modify purge revoke clear wipe erase kill stop disable enable start
    launch sync generate render book order sign accept decline mark label pause resume
    duplicate copy connect disconnect attach detach assign unassign link unlink upsert
    save store toggle trigger fire invoke call request mutate overwrite truncate
    """.split()
)
CONJUNCOES = {"and", "then", "or", "plus", "out"}  # "out": check_out é checkout, não leitura
INTERNAL_SERVERS = {"memory", "claude-code-remote", "Claude_Docs"}

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Recebem um comando inteiro como texto: o texto é conferido como comando.
EXECUTAM_TEXTO = {"su", "ssh", "watch", "script", "env", "trap", "parallel"}
# Prefixos que só preparam a execução do comando seguinte (sudo bash, env X=1 sh...).
PREFIXOS = set("sudo doas env nohup time timeout nice ionice stdbuf command exec builtin".split())
# Comandos cujos argumentos são só texto (não leem arquivo).
ARGUMENTOS_SAO_TEXTO = set("echo printf test [ [[".split())
# Comandos cujo primeiro argumento é padrão ou filtro; os demais são arquivos.
PADRAO_PRIMEIRO = set("grep egrep fgrep rg ag ack jq".split())
# Programas com subcomando "rm" que não é o rm do sistema (git rm, npm rm, docker rm...).
TEM_SUBCOMANDO_RM = set("git npm pnpm yarn docker podman helm kubectl brew pip conda gh cargo poetry uv".split())
SHELL_KEYWORDS = set("if then else elif fi do done while until for case esac { } ! time in".split())
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}

OPERADORES = ["<<<", "<<-", "&&", "||", ";;", "|&", ">>", "<<", "<&", ">&", "&>", ">|", *";&|()<>\n"]
REDIRECIONAMENTOS = {"<<<", "<<-", ">>", "<<", "<&", ">&", "&>", ">|", "<", ">"}
MAX_PROFUNDIDADE = 10

PEDIR_CONFIRMACAO: list[str] = []


def block(reason: str) -> None:
    print(
        f"Bloqueado pela trava de segurança: {reason}. "
        "Se for realmente necessário, peça ao fundador para executar ou aprovar.",
        file=sys.stderr,
    )
    sys.exit(2)


def ask(reason: str) -> None:
    saida = {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}
    print(json.dumps({"hookSpecificOutput": saida}))
    sys.exit(0)


# --------------------------------------------------------------- analisador léxico


DELIMITADOR_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z0-9_]+)\1")


def _ler_ate_fechar(cmd: str, i: int) -> tuple[str, int]:
    """Lê o miolo de `$(` ... `)` a partir de i, respeitando aninhamento, aspas e heredoc.

    O corpo de um heredoc é texto: um `1)` dentro da mensagem de commit não fecha o `$(`.
    """
    profundidade, j, aspas = 1, i, None
    pendentes: list[str] = []
    while j < len(cmd):
        c = cmd[j]
        if c == "\n" and pendentes and not aspas:
            j += 1
            for delimitador in pendentes:  # pula as linhas do corpo até o delimitador
                while j < len(cmd):
                    fim = cmd.find("\n", j)
                    fim = len(cmd) if fim < 0 else fim
                    linha, j = cmd[j:fim], fim + 1
                    if linha.strip() == delimitador:
                        break
            pendentes = []
            continue
        if not aspas and cmd.startswith("<<", j) and not cmd.startswith("<<<", j):
            achado = DELIMITADOR_HEREDOC.match(cmd, j)
            if achado:
                pendentes.append(achado.group(2))
                j = achado.end()
                continue
        if aspas:
            if c == "\\" and aspas == '"':
                j += 2
                continue
            if c == aspas:
                aspas = None
        elif c in "'\"":
            aspas = c
        elif c == "\\":
            j += 2
            continue
        elif c == "(":
            profundidade += 1
        elif c == ")":
            profundidade -= 1
            if profundidade == 0:
                return cmd[i:j], j + 1
        j += 1
    return cmd[i:], len(cmd)  # sem fechar: analisa o resto mesmo assim


def _substituicoes_em(texto: str) -> list[str]:
    """`$(...)` e crases dentro de um trecho que o shell expande (heredoc sem aspas)."""
    achadas, i = [], 0
    while i < len(texto):
        if texto.startswith("$(", i):
            miolo, i = _ler_ate_fechar(texto, i + 2)
            achadas.append(miolo)
        elif texto[i] == "`":
            fim = texto.find("`", i + 1)
            fim = len(texto) if fim < 0 else fim
            achadas.append(texto[i + 1 : fim])
            i = fim + 1
        else:
            i += 1
    return achadas


class Lexico:
    """Quebra um comando em palavras e operadores como o shell, sem executar nada."""

    def __init__(self, cmd: str) -> None:
        self.cmd = cmd
        self.i = 0
        self.tokens: list[tuple[str, str]] = []  # ("w", palavra) ou ("op", operador)
        self.substituicoes: list[str] = []
        self._palavra: list[str] = []
        self._em_palavra = False
        self._com_aspas = False
        self._espera_delimitador = False
        self._heredocs: list[tuple[str, bool]] = []  # (delimitador, corpo expande?)
        self.corpos_heredoc: list[str] = []

    def _fechar_palavra(self) -> None:
        if self._em_palavra:
            texto = "".join(self._palavra)
            if self._espera_delimitador:
                self._heredocs.append((texto, not self._com_aspas))
                self._espera_delimitador = False
            else:
                self.tokens.append(("w", texto))
        self._palavra, self._em_palavra, self._com_aspas = [], False, False

    def _juntar(self, texto: str, aspas: bool = False) -> None:
        self._palavra.append(texto)
        self._em_palavra = True
        self._com_aspas = self._com_aspas or aspas

    def _pular_heredocs(self) -> None:
        cmd = self.cmd
        for delimitador, expande in self._heredocs:
            corpo = []
            while self.i < len(cmd):
                fim = cmd.find("\n", self.i)
                fim = len(cmd) if fim < 0 else fim
                linha = cmd[self.i : fim]
                self.i = fim + 1
                if linha.lstrip("\t") == delimitador:
                    break
                corpo.append(linha)
                if expande:
                    self.substituicoes += _substituicoes_em(linha)
            else:
                # Delimitador nunca apareceu: não era heredoc de verdade (ex.: `<<` aritmético em
                # (( x << 2 ))). O que foi engolido volta a ser conferido como comando.
                self.substituicoes.append("\n".join(corpo))
            self.corpos_heredoc.append("\n".join(corpo))
        self._heredocs = []

    def _crase(self) -> None:
        fim = self.cmd.find("`", self.i + 1)
        fim = len(self.cmd) if fim < 0 else fim
        self.substituicoes.append(self.cmd[self.i + 1 : fim])
        self._juntar("`...`")
        self.i = fim + 1

    def _substituicao(self) -> None:
        miolo, self.i = _ler_ate_fechar(self.cmd, self.i + 2)
        self.substituicoes.append(miolo)
        self._juntar(f"$({miolo})")

    def _aspas_duplas(self) -> None:
        cmd, n = self.cmd, len(self.cmd)
        self.i += 1
        self._juntar("", aspas=True)
        while self.i < n and cmd[self.i] != '"':
            c = cmd[self.i]
            if c == "\\" and self.i + 1 < n and cmd[self.i + 1] in '"\\$`\n':
                if cmd[self.i + 1] != "\n":
                    self._juntar(cmd[self.i + 1])
                self.i += 2
            elif cmd.startswith("$(", self.i):
                self._substituicao()
            elif c == "`":
                self._crase()
            else:
                self._juntar(c)
                self.i += 1
        self.i += 1

    def _ansi_c(self) -> None:
        """$'\\x72m' é decodificado como o bash faria (vira rm)."""
        cmd = self.cmd
        j = self.i + 2
        while j < len(cmd) and cmd[j] != "'":
            j += 2 if cmd[j] == "\\" else 1
        bruto = cmd[self.i + 2 : j]
        try:
            texto = bruto.encode("latin-1", "backslashreplace").decode("unicode_escape")
        except UnicodeDecodeError:
            texto = bruto
        self._juntar(texto, aspas=True)
        self.i = j + 1

    def _operador(self) -> None:
        op = next(o for o in OPERADORES if self.cmd.startswith(o, self.i))
        if op in REDIRECIONAMENTOS and self._em_palavra and "".join(self._palavra).isdigit():
            self._palavra, self._em_palavra = [], False  # 2>/dev/null: o 2 é descritor
        self._fechar_palavra()
        self.tokens.append(("op", op))
        self.i += len(op)
        if op in ("<<", "<<-"):
            self._espera_delimitador = True
        if op == "\n":
            self._pular_heredocs()

    def analisar(self) -> Lexico:
        cmd, n = self.cmd, len(self.cmd)
        while self.i < n:
            c = cmd[self.i]
            if cmd.startswith("\\\n", self.i):  # continuação de linha
                self.i += 2
            elif c == "\\":
                self._juntar(cmd[self.i + 1 : self.i + 2], aspas=True)
                self.i += 2
            elif c == "'":
                fim = cmd.find("'", self.i + 1)
                fim = n if fim < 0 else fim
                self._juntar(cmd[self.i + 1 : fim], aspas=True)
                self.i = fim + 1
            elif c == '"':
                self._aspas_duplas()
            elif cmd.startswith("$'", self.i):
                self._ansi_c()
            elif cmd.startswith('$"', self.i):
                self.i += 1
            elif cmd.startswith("$(", self.i):
                self._substituicao()
            elif c == "`":
                self._crase()
            elif c == "#" and not self._em_palavra:  # comentário só no início de palavra
                fim = cmd.find("\n", self.i)
                self.i = n if fim < 0 else fim
            elif c in " \t\r":
                self._fechar_palavra()
                self.i += 1
            elif c in ";&|()<>\n":
                self._operador()
            else:
                self._juntar(c)
                self.i += 1
        self._fechar_palavra()
        return self


def _expandir_chaves(palavra: str, limite: int = 64) -> list[str]:
    """{r,}m vira [rm, m], como a expansão de chaves do bash."""
    achado = re.search(r"\{([^{}]*,[^{}]*)\}", palavra)
    if not achado:
        return [palavra]
    resultado: list[str] = []
    for opcao in achado.group(1).split(","):
        resultado += _expandir_chaves(palavra[: achado.start()] + opcao + palavra[achado.end() :], limite)
        if len(resultado) >= limite:
            break
    return resultado[:limite]


def comandos_simples(tokens: list[tuple[str, str]]):
    """Agrupa as palavras em comandos simples, com o separador que veio antes de cada um.

    O alvo de redirecionamento vira um comando à parte, com separador igual ao operador.
    """
    atual: list[str] = []
    antes, separador = "", ""
    alvo = ""
    for tipo, texto in tokens:
        if tipo == "op":
            if texto in REDIRECIONAMENTOS and texto not in ("<<", "<<-"):
                alvo = texto
                continue
            if texto in REDIRECIONAMENTOS:
                continue
            alvo = ""  # <(...) é substituição de processo: o que vem dentro é comando
            if atual:
                yield atual, antes
                atual = []
            separador = texto
            antes = separador
            continue
        if alvo:
            yield [texto], alvo
            alvo = ""
            continue
        atual += _expandir_chaves(texto)
    if atual:
        yield atual, antes


# ------------------------------------------------------------------- conferências


def is_secret_token(token: str) -> bool:
    for parte in re.split(r"[=:,]", token):
        parte = parte.lstrip("@<>(").rstrip(";)")
        if not parte or EXEMPLO_DE_SEGREDO.search(parte):
            continue
        if SECRET_PATH.search(parte):
            return True
        base = parte.rsplit("/", 1)[-1]
        literais = re.sub(r"\[[^\]]*\]|[*?]", "", base)
        if base != literais and len(literais) >= 2:  # curinga como .e* ou *.env
            nomes = NOMES_DE_SEGREDO if base.startswith(".") else [x for x in NOMES_DE_SEGREDO if x[0] != "."]
            if any(fnmatch.fnmatchcase(nome, base) for nome in nomes):
                return True
    return False


def _citados_como_arquivo(args: list[str]) -> list[str]:
    """Palavras que podem ser arquivo. Fica de fora o que cita .env sem ler o conteúdo."""
    if args[0] == "git" and "check-ignore" in args:
        return []
    if "venv" in args and args[args.index("venv") - 1] == "-m":
        return []
    nome, inicio = _nome_do_comando(args)
    if nome in ARGUMENTOS_SAO_TEXTO:  # echo .env >> .gitignore, test -f .env
        return []
    if nome in PADRAO_PRIMEIRO:  # grep TOKEN .env: TOKEN é padrão, .env é arquivo
        padroes, k, padrao_em_opcao = set(), inicio + 1, False
        while k < len(args) and args[k].startswith("-") and args[k] != "--":
            if args[k] in ("-e", "--regexp") and k + 1 < len(args):
                padroes.add(k + 1)  # -e PADRAO
                k += 1
            elif args[k] in ("-f", "--file"):  # -f ARQUIVO: o arquivo continua conferido
                k += 1
                padrao_em_opcao = True
            elif args[k] in ("-m", "-A", "-B", "-C", "--max-count"):
                k += 1
            padrao_em_opcao = padrao_em_opcao or (k < len(args) and args[k].startswith("--file="))
            k += 1
        if not padroes and not padrao_em_opcao:
            padroes.add(k + 1 if k < len(args) and args[k] == "--" else k)
        return [a for i, a in enumerate(args) if i not in padroes]
    return [  # tar --exclude=.env e tar --exclude .env
        a for i, a in enumerate(args) if not a.startswith("--exclude") and (i == 0 or args[i - 1] != "--exclude")
    ]


def check_rm(args: list[str]) -> None:
    flags = "".join(a[1:] for a in args[1:] if a.startswith("-") and not a.startswith("--"))
    longa = any(len(a) >= 3 and "--recursive".startswith(a) for a in args[1:])  # --rec também vale
    if not ("r" in flags.lower() or longa):
        return
    targets = [a for a in args[1:] if not a.startswith("-")]
    if not targets:
        block("remoção recursiva sem alvo explícito")
    for target in targets:
        alvo = re.sub(r"^(\$TMPDIR|\$\{TMPDIR\})/", "/tmp/", target)
        normalizado = os.path.normpath(alvo)
        if not normalizado.startswith("/tmp/") or re.match(r"^/tmp/[*?\[]", normalizado):
            block(f"remoção recursiva fora de /tmp ou de /tmp inteiro ({target})")


def _arvore_inteira(caminho: str) -> bool:
    return caminho in (":/", ":/.", "*", ":(top)") or os.path.normpath(caminho) == "."


def _flag_curta_com(args: list[str], letras: str) -> bool:
    return any(a.startswith("-") and not a.startswith("--") and set(letras) & set(a[1:]) for a in args)


def _opcao_longa(args: list[str], *nomes: str) -> bool:
    """O git aceita abreviação de opção longa: --har vale --hard, --forc vale --force."""
    for a in args:
        chave = a.split("=", 1)[0]
        if chave.startswith("--") and len(chave) >= 5 and any(n.startswith(chave) for n in nomes):
            return True
    return False


def check_git(args: list[str]) -> None:
    rest = args[1:]
    while rest and rest[0].startswith("-"):  # opções globais antes do subcomando
        rest = rest[2:] if rest[0] in GIT_OPTS_WITH_VALUE else rest[1:]
    if not rest:
        return
    sub, rest = rest[0], rest[1:]
    if sub == "push" and (
        _flag_curta_com(rest, "fd")
        or _opcao_longa(rest, "--force", "--force-with-lease", "--force-if-includes", "--delete", "--mirror")
        or any(a.startswith(("--force", "+")) for a in rest)
        or any(a.startswith(":") and len(a) > 1 for a in rest)
    ):
        block("git push forçado ou que apaga branch")
    if sub == "reset" and _opcao_longa(rest, "--hard"):
        block("git reset --hard")
    if sub == "clean" and (_flag_curta_com(rest, "f") or _opcao_longa(rest, "--force")):
        block("git clean -f")
    if sub == "commit" and (_flag_curta_com(rest, "n") or _opcao_longa(rest, "--no-verify")):
        block("git commit sem os hooks de verificação (-n)")
    apaga = _flag_curta_com(rest, "d") or _opcao_longa(rest, "--delete")
    forca = _flag_curta_com(rest, "f") or _opcao_longa(rest, "--force")
    if sub == "branch" and ("-D" in rest or (apaga and forca)):
        block("apagar branch à força")
    so_index = sub == "restore" and "--staged" in rest and not ({"--worktree", "-W"} & set(rest))
    if sub in ("restore", "checkout") and any(_arvore_inteira(a) for a in rest) and not so_index:
        block(f"git {sub} da árvore inteira descarta alterações locais")
    if sub in ("checkout", "switch") and (
        _flag_curta_com(rest, "f") or any(a in ("--force", "--discard-changes") for a in rest)
    ):
        block(f"git {sub} forçado descarta alterações locais")
    if sub == "stash" and rest[:1] in (["drop"], ["clear"]):
        block("git stash drop/clear apaga trabalho guardado")


def check_find(args: list[str], profundidade: int) -> None:
    if "-delete" in args:
        block("find -delete")
    for flag in ("-exec", "-execdir", "-ok", "-okdir"):
        if flag in args:
            inner = args[args.index(flag) + 1 :]
            inner = inner[: inner.index(";")] if ";" in inner else inner
            if inner and inner[0].rsplit("/", 1)[-1] == "rm":
                block("find -exec rm apaga vários arquivos de uma vez")
            check_args([a for a in inner if a not in ("{}", "+")], profundidade)


def shell_c_argument(args: list[str]) -> str | None:
    """Devolve o texto passado a `bash -c`, `bash -lc`, `sh -c -- texto`, `bash -c -x texto`."""
    for i, a in enumerate(args[1:], start=1):
        if a.startswith("-") and not a.startswith("--") and "c" in a[1:]:
            resto, j = args[i + 1 :], 0
            while j < len(resto) and resto[j].startswith(("-", "+")):
                j += 2 if resto[j] in ("-o", "+o", "-O", "+O") else 1
                if resto[j - 1] == "--":
                    break
            return resto[j] if j < len(resto) else ""
    return None


def _nome_do_comando(args: list[str]) -> tuple[str, int]:
    """Nome e posição do comando de fato, depois de sudo, env, timeout 5, X=1..."""
    i = 0
    while i < len(args) and (
        args[i].rsplit("/", 1)[-1] in PREFIXOS or args[i].startswith("-") or "=" in args[i] or args[i].isdigit()
    ):
        i += 1
    return (args[i].rsplit("/", 1)[-1], i) if i < len(args) else ("", i)


def _shell_le_entrada(args: list[str]) -> bool:
    """bash/sh sem -c e sem arquivo de script: executa o que chegar pela entrada padrão."""
    args = [a for a in args if a not in SHELL_KEYWORDS]  # { bash; }
    nome, i = _nome_do_comando(args)
    if nome not in SHELLS:
        return False  # `ls | grep sh` não é shell lendo da entrada
    resto, j = args[i + 1 :], 0
    while j < len(resto) and resto[j].startswith(("-", "+")):
        if "c" in resto[j][1:] and not resto[j].startswith("--"):
            return False
        if "s" in resto[j][1:] and not resto[j].startswith("--"):
            return True  # -s: lê da entrada mesmo com argumentos depois
        j += 2 if resto[j] in ("-o", "+o", "-O", "+O") else 1
    return j >= len(resto)


def _so_leitura(args: list[str]) -> bool:
    nome = args[0].rsplit("/", 1)[-1]
    if nome == "git":
        resto = [a for a in args[1:] if not a.startswith("-")]
        return bool(resto) and resto[0] in GIT_SO_LEITURA
    return nome in SO_LEITURA


def check_args(args: list[str], profundidade: int = 0) -> None:
    """Confere um comando simples. Procura comandos perigosos em QUALQUER posição."""
    args = [a for a in args if a not in SHELL_KEYWORDS]
    if not args:
        return
    if any(is_secret_token(a) for a in _citados_como_arquivo(args)):
        block("comando cita arquivo de segredo (.env, chave, credenciais)")
    if _nome_do_comando(args)[0] not in ARGUMENTOS_SAO_TEXTO | PADRAO_PRIMEIRO and any(
        a == "--no-verify" or a.startswith("--dangerously") for a in args
    ):
        block("comando desliga proteção")
    if any(PROTECTED_BASH.search(a) for a in args) and not _so_leitura(args):
        PEDIR_CONFIRMACAO.append("O comando pode alterar os hooks ou o settings.json das travas.")
    for i, token in enumerate(args):
        nome, resto = token.rsplit("/", 1)[-1], args[i:]
        if nome in SHELLS:
            inner = shell_c_argument(resto)
            if inner is not None:
                check_bash(inner, profundidade + 1)
        elif nome == "eval":
            check_bash(" ".join(args[i + 1 :]), profundidade + 1)
        elif nome == "find":
            check_find(resto, profundidade)
        elif nome == "rm" and not (i > 0 and args[i - 1].rsplit("/", 1)[-1] in TEM_SUBCOMANDO_RM):
            check_rm(resto)
        elif nome in EXECUTAM_TEXTO:
            for texto in resto[1:]:
                if " " in texto:
                    check_bash(texto, profundidade + 1)
        elif nome == "git":
            check_git(resto)
        elif nome == "dd" and any(a.startswith("of=") for a in resto[1:]):
            block("dd gravando direto num destino")
        elif (nome.startswith("mkfs") or nome in ("shred", "wipefs")) and any(not a.startswith("-") for a in resto[1:]):
            block(f"comando destrutivo ({nome})")
        elif nome == "chmod" and "777" in resto and any(a in ("-R", "--recursive") for a in resto):
            block("chmod -R 777")


def check_bash(command: object, profundidade: int = 0) -> None:
    if not isinstance(command, str):
        block("comando em formato inesperado")
    if profundidade > MAX_PROFUNDIDADE:
        block("comando aninhado demais para conferir")
    if PUBLISH_HOSTS.search(command.replace('"', "").replace("'", "")):
        block("chamada direta a API de publicação (Instagram, TikTok ou YouTube)")
    lexico = Lexico(command).analisar()
    for miolo in lexico.substituicoes:
        check_bash(miolo, profundidade + 1)
    simples = list(comandos_simples(lexico.tokens))
    for args, _ in simples:
        check_args(args, profundidade)
    # Shell lendo da entrada padrão: confere o heredoc e a here-string; por pipe, pergunta.
    if any(_shell_le_entrada(args) for args, _ in simples):
        for texto in lexico.corpos_heredoc + [a[0] for a, antes in simples if antes == "<<<"]:
            check_bash(texto, profundidade + 1)
        # Vale também para grupo depois do pipe: `| (bash)` e `| { bash; }`.
        if any(tipo == "op" and texto in ("|", "|&") for tipo, texto in lexico.tokens):
            for args, _ in simples:
                if args[0] in ("echo", "printf"):  # o texto enviado está no próprio comando
                    check_bash(" ".join(args[1:]), profundidade + 1)
            PEDIR_CONFIRMACAO.append("Um shell vai executar o que chegar pelo pipe.")


def check_mcp(tool: str) -> None:
    parts = tool.split("__")
    server, action = (parts[1] if len(parts) > 2 else ""), parts[-1]
    if server in INTERNAL_SERVERS:
        return
    action = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", action)  # trelloReadBoard -> trello_Read_Board
    tokens = [t for t in re.split(r"[_\-]", action.lower()) if t]
    leitura = bool(tokens) and (
        tokens[0] in READ_VERBS or (len(tokens) > 1 and tokens[1] in READ_VERBS and tokens[0] not in WRITE_VERBS)
    )
    if leitura and not any(t in WRITE_VERBS or t in CONJUNCOES for t in tokens):
        return
    ask(f"A ferramenta {tool} pode alterar algo fora do projeto. Exige aprovação do fundador.")


def main() -> None:
    try:
        conferir()
    except SystemExit:
        raise
    except Exception as erro:  # erro inesperado na própria trava: falha fechada, nunca libera
        block(f"erro interno da trava ({type(erro).__name__}); falha fechada")


def conferir() -> None:
    try:
        data = json.load(sys.stdin)
        tool = data.get("tool_name", "")
        tin = data.get("tool_input") or {}
        if not isinstance(tool, str) or not isinstance(tin, dict):
            raise TypeError
    except (json.JSONDecodeError, AttributeError, TypeError, UnicodeDecodeError):
        block("entrada do hook malformada (falha fechada)")

    if tool == "Bash":
        check_bash(tin.get("command", ""))
    elif tool in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit"):
        bruto = str(tin.get("file_path") or tin.get("notebook_path") or "")
        path = os.path.normpath(bruto) if bruto else ""
        if SECRET_PATH.search(path) and not EXEMPLO_DE_SEGREDO.search(path):
            block(f"acesso a arquivo de segredo ({path})")
        if tool != "Read" and PROTECTED_CONFIG.search(path):
            PEDIR_CONFIRMACAO.append("Alterar os hooks ou o settings.json muda as travas de segurança.")
    elif tool in ("Grep", "Glob"):
        # No Grep, "pattern" é o texto procurado (pode ser "process.env"); só o caminho importa.
        campos = ("path", "glob") if tool == "Grep" else ("path", "pattern")
        for valor in (str(tin.get(k) or "") for k in campos):
            # {env} e {a,b} do glob viram as alternativas antes da conferência
            for alternativa in _expandir_chaves(re.sub(r"\{([^{},]*)\}", r"\1", valor)):
                if alternativa and (SECRET_GLOB.search(alternativa) or is_secret_token(alternativa)):
                    block("busca em arquivo de segredo")
    elif tool.startswith("mcp__"):
        check_mcp(tool)
    if PEDIR_CONFIRMACAO:
        ask(PEDIR_CONFIRMACAO[0] + " Exige aprovação do fundador.")
    sys.exit(0)


if __name__ == "__main__":
    main()
