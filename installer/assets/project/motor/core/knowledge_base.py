"""
knowledge_base.py — Base de Conocimiento Multi-Dominio
=======================================================
Sistema de conocimiento local con dominios dinamicos.
No hay dominios hardcodeados — todos se crean automaticamente.

Estructura en disco:
    ~/.motor_inteligente/
        knowledge/
            <dominio>/patterns.json   o facts.json
            domains.json              ← registro de dominios conocidos
        execution_log.jsonl           ← log global

API publica:
    add_pattern(domain, key, solution, tags, error_context) -> str
    add_fact(domain, key, fact, tags) -> str
    search(domain, key, tags, text_query) -> list[dict]
    cross_domain_search(tags, text_query, domains) -> dict[str, list]
    export_context(domain, tags, text_query, limit) -> str
    get_global_stats() -> dict
    list_domains() -> list[str]
    _load_all_domains() -> dict
    _ensure_domain(name, description) -> dict
"""

import json
import hashlib
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ── Configuracion (desde config central) ──────────────────────
from config import (
    KNOWLEDGE_DIR, LOG_FILE, DOMAINS_FILE
)
from core.file_lock import file_lock

# Dominios: completamente dinamicos (vacio al inicio)
DOMAINS: dict = {}


# ══════════════════════════════════════════════════════════════
#  GESTION DE DOMINIOS DINAMICOS
# ══════════════════════════════════════════════════════════════

def _load_all_domains() -> dict:
    """Devuelve todos los dominios conocidos desde disco (domains.json)."""
    all_domains = dict(DOMAINS)
    if DOMAINS_FILE.exists():
        try:
            extra = json.loads(DOMAINS_FILE.read_text(encoding="utf-8"))
            all_domains.update(extra)
        except Exception:
            pass
    return all_domains


def _ensure_domain(name: str, description: str = "") -> dict:
    """
    Garantiza que el dominio existe en disco.
    Si no existe, lo crea automaticamente.
    Retorna el dict completo de todos los dominios.
    """
    all_domains = _load_all_domains()
    if name not in all_domains:
        new_entry = {
            "description": description or f"Dominio auto-creado: {name}",
            "file": "patterns.json",
            "entry_type": "pattern",
            "auto_created": True,
        }
        KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
        current_extra = {}
        if DOMAINS_FILE.exists():
            try:
                current_extra = json.loads(DOMAINS_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        current_extra[name] = new_entry
        DOMAINS_FILE.write_text(
            json.dumps(current_extra, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        all_domains[name] = new_entry
        _append_log({"event": "domain_created", "domain": name,
                     "description": new_entry["description"]})

    (KNOWLEDGE_DIR / name).mkdir(parents=True, exist_ok=True)
    return all_domains


def _ensure_dirs():
    """Crea directorios para todos los dominios conocidos."""
    for domain in _load_all_domains():
        (KNOWLEDGE_DIR / domain).mkdir(parents=True, exist_ok=True)


def list_domains() -> list:
    """Retorna la lista de dominios conocidos (dinamicos)."""
    return list(_load_all_domains().keys())


# ══════════════════════════════════════════════════════════════
#  ACCESO A ARCHIVOS DE DOMINIO
# ══════════════════════════════════════════════════════════════

def _domain_path(domain: str) -> Path:
    """Ruta del archivo de datos del dominio. Crea el dominio si no existe."""
    all_domains = _ensure_domain(domain)
    return KNOWLEDGE_DIR / domain / all_domains[domain]["file"]


def _load_domain(domain: str) -> dict:
    all_domains = _ensure_domain(domain)
    path = _domain_path(domain)
    with file_lock(f"kb_{domain}"):
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    return {
        "domain": domain,
        "description": all_domains[domain]["description"],
        "entries": {},
        "tag_index": {},
        "stats": {"total_entries": 0, "total_lookups": 0, "total_hits": 0},
    }


def _save_domain(domain: str, data: dict):
    _ensure_dirs()
    path = _domain_path(domain)
    with file_lock(f"kb_{domain}"):
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        # Retry para WinError 5 (Access Denied en rename atomico en Windows)
        for _attempt in range(5):
            try:
                tmp.replace(path)
                break
            except OSError:
                if _attempt == 4:
                    raise
                import time as _t
                _t.sleep(0.01 * (2 ** _attempt))


def _entry_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:12]


# ══════════════════════════════════════════════════════════════
#  LOG
# ══════════════════════════════════════════════════════════════

MAX_LOG_LINES = 5000


def _append_log(entry: dict):
    _ensure_dirs()
    entry["timestamp"] = datetime.now(timezone.utc).isoformat()
    with file_lock("execution_log"):
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > MAX_LOG_LINES:
                with open(LOG_FILE, "w", encoding="utf-8") as f:
                    f.writelines(lines[-MAX_LOG_LINES:])
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════
#  PATTERNS — soluciones tecnicas
# ══════════════════════════════════════════════════════════════

def add_pattern(
    domain: str,
    key: str,
    solution: dict,
    tags: list = None,
    error_context: dict = None,
) -> str:
    """
    Registra un patron tecnico (selector, script, workaround, solucion a error).

    Args:
        domain:        Nombre del dominio (se crea automaticamente si no existe).
        key:           Identificador semantico del patron.
        solution:      Dict con la solucion:
            {
                "strategy": "nombre de la estrategia",
                "code_snippet": "codigo que funciono",
                "notes": "notas sobre por que funciono / que no funciono",
                "attempts_to_solve": 2,
            }
        tags:          Lista de tags para indexar y buscar.
        error_context: Contexto del error que origino este patron (opcional).
    """
    data = _load_domain(domain)
    eid = _entry_id(f"{domain}::{key}")
    now = datetime.now(timezone.utc).isoformat()

    data["entries"][eid] = {
        "id": eid,
        "type": "pattern",
        "key": key,
        "solution": solution,
        "tags": tags or [],
        "error_context": error_context,
        "created_at": now,
        "updated_at": now,
        "stats": {
            "lookups": 0,
            "reuses": 0,
            "success_rate": 1.0,
            "last_accessed": now,
            "access_count": 0,
        },
    }
    data["stats"]["total_entries"] += 1

    for tag in (tags or []):
        data["tag_index"].setdefault(tag, []).append(eid)

    _save_domain(domain, data)
    _append_log({"event": "pattern_added", "domain": domain, "key": key, "id": eid})
    return eid


# ══════════════════════════════════════════════════════════════
#  FACTS — conocimiento declarativo
# ══════════════════════════════════════════════════════════════

def add_fact(
    domain: str,
    key: str,
    fact: dict,
    tags: list = None,
) -> str:
    """
    Registra un hecho / regla de conocimiento declarativo.

    fact = {
        "rule": "descripcion de la regla o hecho",
        "applies_to": "contexto donde aplica",
        "examples": [
            {"input": "...", "output": "...", "context": "..."},
        ],
        "exceptions": "casos donde NO aplica",
        "source": "origen del conocimiento",
        "confidence": "verified | observed | inferred",
    }
    """
    data = _load_domain(domain)
    eid = _entry_id(f"{domain}::{key}")
    now = datetime.now(timezone.utc).isoformat()

    data["entries"][eid] = {
        "id": eid,
        "type": "fact",
        "key": key,
        "fact": fact,
        "tags": tags or [],
        "created_at": now,
        "updated_at": now,
        "stats": {
            "lookups": 0,
            "cited_in_tasks": 0,
            "last_accessed": now,
            "access_count": 0,
        },
    }
    data["stats"]["total_entries"] += 1

    for tag in (tags or []):
        data["tag_index"].setdefault(tag, []).append(eid)

    _save_domain(domain, data)
    _append_log({"event": "fact_added", "domain": domain, "key": key, "id": eid})
    return eid


# ══════════════════════════════════════════════════════════════
#  BUSQUEDA
# ══════════════════════════════════════════════════════════════

def search(
    domain: str,
    key: str = None,
    tags: list = None,
    text_query: str = None,
) -> list:
    """
    Busca en UN dominio.

    - key:        busqueda exacta por ID derivado del key
    - tags:       busqueda por tags
    - text_query: busqueda fuzzy en keys, tags y contenido
    """
    data = _load_domain(domain)
    results = []

    # Exacta por key
    if key:
        eid = _entry_id(f"{domain}::{key}")
        if eid in data["entries"]:
            entry = data["entries"][eid]
            entry["stats"]["lookups"] += 1
            entry["stats"]["access_count"] = entry["stats"].get("access_count", 0) + 1
            entry["stats"]["last_accessed"] = datetime.now(timezone.utc).isoformat()
            data["stats"]["total_hits"] += 1
            data["stats"]["total_lookups"] += 1
            _save_domain(domain, data)
            return [entry]

    # Por tags
    if tags:
        seen = set()
        for tag in tags:
            for eid in data["tag_index"].get(tag, []):
                if eid not in seen and eid in data["entries"]:
                    results.append(data["entries"][eid])
                    seen.add(eid)

    # Fuzzy por texto
    if text_query:
        query_lower = text_query.lower()
        query_words = set(re.split(r'\s+', query_lower))
        query_words = {w for w in query_words if len(w) >= 3}
        if query_words:
            existing_ids = {r["id"] for r in results}
            for eid, entry in data["entries"].items():
                if eid in existing_ids:
                    continue
                searchable = " ".join([
                    entry.get("key", ""),
                    " ".join(entry.get("tags", [])),
                    json.dumps(entry.get("solution", entry.get("fact", {})),
                               ensure_ascii=False),
                ]).lower()
                if any(word in searchable for word in query_words):
                    results.append(entry)

        # Ordenar por relevancia con decaimiento temporal
        if results:
            now_ts = datetime.now(timezone.utc)

            def _relevance_key(e):
                stats = e.get("stats", {})
                sr = stats.get("success_rate", 1.0)
                last = stats.get("last_accessed")
                if last:
                    try:
                        days = max(0, (now_ts - datetime.fromisoformat(last)).days)
                        decay = __import__("math").exp(-0.01 * days)
                    except Exception:
                        decay = 1.0
                else:
                    decay = 1.0
                return sr * decay

            results.sort(key=_relevance_key, reverse=True)

    # Actualizar last_accessed
    now_iso = datetime.now(timezone.utc).isoformat()
    for entry in results:
        eid = entry.get("id")
        if eid and eid in data["entries"]:
            data["entries"][eid]["stats"]["last_accessed"] = now_iso
            data["entries"][eid]["stats"]["access_count"] = (
                data["entries"][eid]["stats"].get("access_count", 0) + 1
            )

    data["stats"]["total_lookups"] += 1
    if results:
        data["stats"]["total_hits"] += 1
    _save_domain(domain, data)
    return results


def cross_domain_search(
    tags: list = None,
    text_query: str = None,
    domains: list = None,
) -> dict:
    """
    Busca en MULTIPLES dominios simultaneamente.
    Retorna {domain: [entries]} para cada dominio con resultados.
    """
    target_domains = domains or list(_load_all_domains().keys())
    results = {}

    for domain in target_domains:
        domain_results = search(domain, tags=tags, text_query=text_query)
        if domain_results:
            results[domain] = domain_results

    _append_log({
        "event": "cross_domain_search",
        "tags": tags,
        "text_query": text_query,
        "domains_searched": target_domains,
        "hits_per_domain": {d: len(r) for d, r in results.items()},
    })

    return results


# ══════════════════════════════════════════════════════════════
#  EXPORTACION — para inyectar como contexto en el CLI activo
# ══════════════════════════════════════════════════════════════

def export_context(
    domain: str = None,
    tags: list = None,
    text_query: str = None,
    limit: int = 10,
) -> str:
    """
    Genera texto legible para inyectar en el prompt del CLI.
    Si domain=None, busca en todos los dominios.
    """
    if domain:
        entries = search(domain, tags=tags, text_query=text_query)
        all_results = {domain: entries}
    else:
        all_results = cross_domain_search(tags=tags, text_query=text_query)

    if not any(all_results.values()):
        return "No se encontraron entradas relevantes en la base de conocimiento."

    all_domains = _load_all_domains()
    lines = ["=== BASE DE CONOCIMIENTO ===", ""]

    for dom, entries in all_results.items():
        if not entries:
            continue
        dom_desc = all_domains.get(dom, {}).get("description", dom)
        lines.append(f"-- {dom.upper()} ({dom_desc}) --")
        for entry in entries[:limit]:
            if entry["type"] == "pattern":
                sol = entry["solution"]
                lines.append(f"  [{entry['key']}]")
                lines.append(f"    Estrategia: {sol.get('strategy', 'N/A')}")
                if sol.get("code_snippet"):
                    lines.append(f"    Codigo: {sol['code_snippet'][:300]}")
                if sol.get("notes"):
                    lines.append(f"    Nota: {sol['notes']}")
                lines.append(f"    Exito: {entry['stats'].get('success_rate', 'N/A')}")

            elif entry["type"] == "fact":
                fact = entry["fact"]
                lines.append(f"  [{entry['key']}]")
                lines.append(f"    Regla: {fact.get('rule', 'N/A')}")
                if fact.get("applies_to"):
                    lines.append(f"    Aplica a: {fact['applies_to']}")
                if fact.get("examples"):
                    for ex in fact["examples"][:3]:
                        lines.append(
                            f"    Ejemplo: {ex.get('input', '?')} -> "
                            f"{ex.get('output', '?')} ({ex.get('context', '')})"
                        )
                if fact.get("exceptions"):
                    lines.append(f"    Excepcion: {fact['exceptions']}")
                conf = fact.get("confidence", "unknown")
                lines.append(f"    Confianza: {conf}")
            lines.append("")

    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════
#  STATS
# ══════════════════════════════════════════════════════════════

def get_global_stats() -> dict:
    """Estadisticas de todos los dominios."""
    stats = {}
    for domain in _load_all_domains():
        data = _load_domain(domain)
        stats[domain] = {
            "entries": data["stats"]["total_entries"],
            "lookups": data["stats"]["total_lookups"],
            "hits": data["stats"].get("total_hits", 0),
        }
    stats["total"] = sum(s["entries"] for s in stats.values())
    return stats


# ══════════════════════════════════════════════════════════════
#  CLI rapido
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso:")
        print("  python knowledge_base.py stats")
        print("  python knowledge_base.py domains")
        print("  python knowledge_base.py search <domain> [--tags tag1,tag2] [--query texto]")
        print("  python knowledge_base.py cross-search [--tags tag1,tag2] [--query texto]")
        print("  python knowledge_base.py export [domain] [--tags tag1,tag2] [--query texto]")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "stats":
        print(json.dumps(get_global_stats(), indent=2))

    elif cmd == "domains":
        domains = _load_all_domains()
        for name, info in domains.items():
            print(f"  {name}: {info.get('description', '')[:60]}")

    elif cmd == "search" and len(sys.argv) >= 3:
        domain = sys.argv[2]
        tags = None
        query = None
        i = 3
        while i < len(sys.argv):
            if sys.argv[i] == "--tags" and i + 1 < len(sys.argv):
                tags = [t.strip() for t in sys.argv[i + 1].split(",")]
                i += 2
            elif sys.argv[i] == "--query" and i + 1 < len(sys.argv):
                query = sys.argv[i + 1]
                i += 2
            else:
                i += 1
        results = search(domain, tags=tags, text_query=query)
        for r in results:
            print(json.dumps(r, indent=2, ensure_ascii=False))

    elif cmd == "cross-search":
        tags = None
        query = None
        i = 2
        while i < len(sys.argv):
            if sys.argv[i] == "--tags" and i + 1 < len(sys.argv):
                tags = [t.strip() for t in sys.argv[i + 1].split(",")]
                i += 2
            elif sys.argv[i] == "--query" and i + 1 < len(sys.argv):
                query = sys.argv[i + 1]
                i += 2
            else:
                i += 1
        results = cross_domain_search(tags=tags, text_query=query)
        for domain, entries in results.items():
            print(f"\n-- {domain} --")
            for r in entries:
                content = r.get("fact", r.get("solution", {}))
                print(f"  [{r['key']}] {content.get('rule', content.get('strategy', ''))}")

    elif cmd == "export":
        domain = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
        tags = None
        query = None
        i = 3 if domain else 2
        while i < len(sys.argv):
            if sys.argv[i] == "--tags" and i + 1 < len(sys.argv):
                tags = [t.strip() for t in sys.argv[i + 1].split(",")]
                i += 2
            elif sys.argv[i] == "--query" and i + 1 < len(sys.argv):
                query = sys.argv[i + 1]
                i += 2
            else:
                i += 1
        print(export_context(domain, tags=tags, text_query=query))

    else:
        print(f"Comando desconocido: {cmd}")
