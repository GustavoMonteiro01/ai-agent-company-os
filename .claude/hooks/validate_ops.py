#!/usr/bin/env python3
"""Valida fichas de tarefa e decisões ANTES de serem gravadas (hook PreToolUse).

Aplica-se a Write/Edit/MultiEdit em ops/tasks/T-*.md e ops/decisions/D-*.md.
Calcula como o arquivo ficaria depois da edição e recusa (código 2) se:
- faltar campo obrigatório, status ou prioridade forem inválidos;
- a tarefa for marcada 'concluida' sem evidência ou com evidência que não existe;
- alguma data for inválida (ex.: 2026-02-30) ou um campo obrigatório estiver vazio;
- a decisão for marcada 'aprovada' por alguém que não seja o fundador.
Como recusa antes de gravar, o arquivo continua como estava.
"""

import json
import os
import re
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from opslib import parse_front_matter, validate_decision, validate_task  # noqa: E402

TASK_RE = re.compile(r"(^|/)ops/tasks/T-\d{4}[^/]*\.md$")
DEC_RE = re.compile(r"(^|/)ops/decisions/D-\d{4}[^/]*\.md$")


def resulting_content(tool: str, tin: dict, path: str):
    if tool == "Write":
        return tin.get("content", "")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    edits = tin.get("edits") if tool == "MultiEdit" else [tin]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if e.get("replace_all"):
            text = text.replace(old, new)
        else:
            text = text.replace(old, new, 1)
    return text


def main():
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        print("Recusado: entrada do hook malformada.", file=sys.stderr)
        sys.exit(2)
    tool = data.get("tool_name", "")
    if tool not in ("Write", "Edit", "MultiEdit"):
        sys.exit(0)
    tin = data.get("tool_input", {}) or {}
    path = tin.get("file_path", "")
    is_task, is_dec = bool(TASK_RE.search(path)), bool(DEC_RE.search(path))
    if not (is_task or is_dec):
        sys.exit(0)
    meta, _ = parse_front_matter(resulting_content(tool, tin, path))
    errors = validate_task(meta, ROOT) if is_task else validate_decision(meta)
    if errors:
        kind = "ficha de tarefa" if is_task else "decisão"
        print(
            f"Recusado: {kind} inválida em {os.path.basename(path)}:\n- "
            + "\n- ".join(errors)
            + "\nCorrija e grave de novo. Veja templates/.",
            file=sys.stderr,
        )
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
