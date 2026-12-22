"""Biblioteca mínima para ler e validar fichas de tarefa e decisões (sem dependências).

Formato: arquivo Markdown que começa com um cabeçalho entre linhas '---',
uma chave por linha no formato 'chave: valor'. Listas usam '[a, b]'.
"""

import os
import re
from datetime import date

TASK_FIELDS = [
    "id",
    "projeto",
    "descricao",
    "responsavel",
    "prioridade",
    "status",
    "criada_em",
    "atualizada_em",
    "dependencias",
    "resultado_esperado",
    "evidencia",
    "pendencias",
]
TASK_STATUS = [
    "backlog",
    "planejada",
    "em_execucao",
    "em_revisao",
    "aguardando_aprovacao",
    "concluida",
    "bloqueada",
    "cancelada",
]
PRIORIDADES = ["P0", "P1", "P2", "P3"]
RESPONSAVEIS = [
    "fundador",
    "chief-of-staff",
    "cto",
    "cmo",
    "cfo",
    "cso",
    "revisor",
]
DECISION_FIELDS = ["id", "titulo", "data", "status", "aprovado_por", "fonte"]
DECISION_STATUS = ["proposta", "aprovada", "rejeitada", "substituida"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_front_matter(text: str):
    """Devolve (dict, corpo). dict vazio se não houver cabeçalho."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    meta = {}
    end = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end = i
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        meta[key.strip()] = value
    if end is None:
        return {}, text
    return meta, "\n".join(lines[end + 1 :])


def is_valid_date(value) -> bool:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def evidence_exists(value, root=None) -> bool:
    """Evidência aceita: link http(s) ou caminho de arquivo que existe no repositório."""
    if is_empty(value):
        return False
    value = str(value).strip()
    if value.startswith(("http://", "https://")):
        return True
    if root is None:
        return True
    return os.path.isfile(os.path.join(root, value))


def is_empty(value) -> bool:
    return value is None or str(value).strip() in ("", "[]", "-", "n/a", "N/A", "pendente", "TBD")


REQUIRED_TEXT = ("descricao", "responsavel", "resultado_esperado", "projeto")


def validate_task(meta: dict, root=None):
    """Valida uma ficha. Com ``root``, também confere se o arquivo de evidência existe."""
    errors = []
    for field in TASK_FIELDS:
        if field not in meta:
            errors.append(f"campo obrigatório ausente: {field}")
    for field in REQUIRED_TEXT:
        if field in meta and is_empty(meta[field]):
            errors.append(f"campo obrigatório vazio: {field}")
    if not re.match(r"^T-\d{4}$", meta.get("id", "")):
        errors.append("id deve seguir o formato T-0001")
    if meta.get("status") not in TASK_STATUS:
        errors.append(f"status inválido: {meta.get('status')!r} (use {', '.join(TASK_STATUS)})")
    if meta.get("prioridade") not in PRIORIDADES:
        errors.append(f"prioridade inválida: {meta.get('prioridade')!r} (use P0 a P3)")
    if meta.get("responsavel") and meta["responsavel"] not in RESPONSAVEIS:
        errors.append(f"responsável desconhecido: {meta['responsavel']!r}")
    for f in ("criada_em", "atualizada_em"):
        if f in meta and not is_valid_date(meta[f]):
            errors.append(f"{f} deve ser uma data válida AAAA-MM-DD")
    if meta.get("status") == "concluida":
        if is_empty(meta.get("evidencia")):
            errors.append("tarefa 'concluida' exige evidência (caminho de arquivo ou link)")
        elif not evidence_exists(meta.get("evidencia"), root):
            errors.append(f"evidência não encontrada no repositório: {meta.get('evidencia')}")
    if meta.get("status") == "bloqueada" and is_empty(meta.get("pendencias")):
        errors.append("tarefa 'bloqueada' exige o motivo em pendencias")
    return errors


def validate_decision(meta: dict):
    errors = []
    for field in DECISION_FIELDS:
        if field not in meta:
            errors.append(f"campo obrigatório ausente: {field}")
    if not re.match(r"^D-\d{4}$", meta.get("id", "")):
        errors.append("id deve seguir o formato D-0001")
    if meta.get("status") not in DECISION_STATUS:
        errors.append(f"status inválido: {meta.get('status')!r} (use {', '.join(DECISION_STATUS)})")
    if "data" in meta and not is_valid_date(meta["data"]):
        errors.append("data deve ser uma data válida AAAA-MM-DD")
    if meta.get("status") == "aprovada" and meta.get("aprovado_por") != "fundador":
        errors.append("só o fundador aprova decisões (aprovado_por: fundador)")
    return errors
