#!/usr/bin/env python3
"""Gera ops/BOARD.md (quadro de tarefas por status) a partir de ops/tasks/T-*.md.

Uso:
  python3 scripts/board.py            # regrava ops/BOARD.md
  python3 scripts/board.py --summary  # imprime resumo curto (hook SessionStart)
  python3 scripts/board.py --if-ops   # hook PostToolUse: só regrava se o arquivo editado estiver em ops/tasks/
  python3 scripts/board.py --check    # valida todas as fichas e decisões; código 1 se houver erro
"""

import glob
import json
import os
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from opslib import TASK_STATUS, parse_front_matter, validate_decision, validate_task  # noqa: E402

LABEL = {
    "backlog": "Backlog",
    "planejada": "Planejada",
    "em_execucao": "Em execução",
    "em_revisao": "Em revisão",
    "aguardando_aprovacao": "Aguardando aprovação",
    "concluida": "Concluída",
    "bloqueada": "Bloqueada",
    "cancelada": "Cancelada",
}


def load(pattern):
    items = []
    for path in sorted(glob.glob(os.path.join(ROOT, pattern))):
        with open(path, encoding="utf-8") as fh:
            meta, _ = parse_front_matter(fh.read())
        meta["_path"] = os.path.relpath(path, ROOT)
        items.append(meta)
    return items


def render(tasks):
    out = [
        "# Quadro de tarefas",
        "",
        "Gerado por `scripts/board.py`. Não edite à mão: edite as fichas em `ops/tasks/`.",
        "",
    ]
    for status in TASK_STATUS:
        group = [t for t in tasks if t.get("status") == status]
        if not group:
            continue
        out += [
            f"## {LABEL[status]} ({len(group)})",
            "",
            "| ID | Prioridade | Projeto | Responsável | Descrição | Atualizada |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for t in sorted(group, key=lambda t: (t.get("prioridade", "P9"), t.get("id", ""))):
            link = os.path.relpath(t["_path"], "ops")
            out.append(
                f"| [{t.get('id')}]({link}) | {t.get('prioridade', '')} | {t.get('projeto', '')} | "
                f"{t.get('responsavel', '')} | {t.get('descricao', '')} | {t.get('atualizada_em', '')} |"
            )
        out.append("")
    if not tasks:
        out.append("Nenhuma tarefa registrada.")
    return "\n".join(out) + "\n"


def write_board():
    tasks = load("ops/tasks/T-*.md")
    with open(os.path.join(ROOT, "ops", "BOARD.md"), "w", encoding="utf-8") as fh:
        fh.write(render(tasks))
    return tasks


def summary():
    tasks = load("ops/tasks/T-*.md")
    abertas = [t for t in tasks if t.get("status") not in ("concluida", "cancelada")]
    urgentes = [t for t in abertas if t.get("prioridade") in ("P0", "P1")]
    aprov = [t for t in abertas if t.get("status") == "aguardando_aprovacao"]
    lines = [
        f"[AI Company OS] {len(abertas)} tarefas abertas, {len(urgentes)} P0/P1, "
        f"{len(aprov)} aguardando aprovação do fundador."
    ]
    for t in sorted(urgentes, key=lambda t: (t.get("prioridade"), t.get("id")))[:5]:
        lines.append(
            f"- {t.get('id')} [{t.get('prioridade')}/{LABEL.get(t.get('status'), t.get('status'))}] "
            f"{t.get('descricao')}"
        )
    print("\n".join(lines))


def check():
    bad = 0
    for kind, pattern, validate in (
        ("tarefa", "ops/tasks/T-*.md", lambda m: validate_task(m, ROOT)),
        ("decisão", "ops/decisions/D-*.md", validate_decision),
    ):
        seen = {}
        for item in load(pattern):
            errors = list(validate(item))
            name = os.path.basename(item["_path"])
            if item.get("id") and not name.startswith(item["id"]):
                errors.append(f"id {item.get('id')} não bate com o nome do arquivo")
            if item.get("id") in seen:
                errors.append(f"{kind} com id repetido (também em {seen[item['id']]})")
            seen.setdefault(item.get("id"), item["_path"])
            for e in errors:
                print(f"{item['_path']}: {e}")
                bad += 1
    print("OK: todas as fichas e decisões são válidas." if not bad else f"{bad} erro(s).")
    return 1 if bad else 0


def main():
    args = sys.argv[1:]
    if "--summary" in args:
        summary()
    elif "--check" in args:
        sys.exit(check())
    elif "--if-ops" in args:
        try:
            data = json.load(sys.stdin)
        except json.JSONDecodeError:
            sys.exit(0)
        path = (data.get("tool_input") or {}).get("file_path", "")
        if "/ops/tasks/" in path or path.startswith("ops/tasks/"):
            write_board()
    else:
        write_board()
        print("ops/BOARD.md atualizado.")


if __name__ == "__main__":
    main()
