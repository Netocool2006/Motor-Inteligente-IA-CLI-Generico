"""
learning_memory.py — Motor de Memoria Adaptativa
=================================================
Sistema de aprendizaje incremental local que registra:
- Patrones de interaccion exitosos
- Errores encontrados y sus soluciones
- Contexto de ejecucion

Flujo: intentar -> fallar -> corregir -> registrar -> reutilizar
"""

import json
import re
import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import (
    MEMORY_FILE, ATTEMPTS_FILE, LOG_FILE,
)
from core.file_lock import file_lock

CONFIDENCE_THRESHOLD  = 0.6
ERROR_FIX_WINDOW_SECS = 600   # 10 min para correlacionar error -> fix
MAX_PENDING_ERRORS    = 15

ERROR_PATTERNS = [
    r"Traceback \(most recent call last\)",
    r"Error:|ERROR:|Exception:",
    r"ModuleNotFoundError|ImportError|FileNotFoundError",
    r"Permission denied|command not found",
    r"exit code [1-9]",
    r"No such file or directory",
    r"SyntaxError|TypeError|ValueError|KeyError|AttributeError",
    r"FAILED|FAIL|fatal:",
    r"Cannot|cannot|Could not|could not",
    r"refused|denied|timeout|timed out",
]

SUCCESS_PATTERNS = [
    r"exit code 0",
    r"OK|completado|exitosa|correcto|successfully",
    r"Running on http://",
    r"created|installed|updated|saved|done",
    r"\d+ (?:files?|archivos?|rows?|items?|results?)",
]


def _ensure_dirs():
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)


def _load_memory() -> dict:
    """Carga la base de patrones aprendidos (con lock)."""
    _ensure_dirs()
    with file_lock("learned_patterns"):
        if MEMORY_FILE.exists():
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    return {
        "version": "1.0",
        "patterns": {},
        "tag_index": {},
        "stats": {
            "total_patterns": 0,
            "total_reuses": 0,
            "total_ai_calls_saved": 0,
        },
    }


def _atomic_replace(tmp_path, dest_path):
    """Replace atómico cross-platform. Fallback para WinError 5 (archivo bloqueado)."""
    try:
        tmp_path.replace(dest_path)
    except OSError:
        import shutil
        try:
            shutil.copy2(str(tmp_path), str(dest_path))
        except Exception:
            dest_path.write_text(tmp_path.read_text(encoding="utf-8"), encoding="utf-8")
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def _save_memory(mem: dict):
    _ensure_dirs()
    with file_lock("learned_patterns"):
        tmp = MEMORY_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(mem, f, indent=2, ensure_ascii=False)
        _atomic_replace(tmp, MEMORY_FILE)


def _pattern_id(task_type: str, context_key: str) -> str:
    raw = f"{task_type}::{context_key}"
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _normalize_key(text: str) -> str:
    """Normaliza un comando/tarea para matching."""
    t = text.strip().lower()
    t = re.sub(r'["\'].*?["\']', '""', t)
    t = re.sub(r'\b\d+\b', 'N', t)
    t = re.sub(r'[/\\]\S+', '/PATH', t)
    t = re.sub(r'\s+', ' ', t)
    return t.strip()


def _similarity(a: str, b: str) -> float:
    """Similitud Jaccard sobre bigramas. Rapido y sin dependencias."""
    def bigrams(s):
        return set(s[i:i+2] for i in range(len(s) - 1))
    ba, bb = bigrams(a), bigrams(b)
    if not ba and not bb:
        return 1.0
    if not ba or not bb:
        return 0.0
    return len(ba & bb) / len(ba | bb)


def _append_log(entry: dict):
    _ensure_dirs()
    entry["timestamp"] = datetime.now(timezone.utc).isoformat()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ── API Publica ────────────────────────────────────────────────

def search_pattern(
    task_type: str,
    context_key: str,
    tags: Optional[list] = None,
) -> Optional[dict]:
    """
    Busca un patron aprendido que coincida con la tarea actual.

    Returns:
        PatternEntry si encuentra match, None si es territorio nuevo.
    """
    mem = _load_memory()
    pid = _pattern_id(task_type, context_key)

    # 1) Busqueda exacta por ID
    if pid in mem["patterns"]:
        pattern = mem["patterns"][pid]
        pattern["stats"]["lookups"] += 1
        pattern["stats"]["last_lookup"] = datetime.now(timezone.utc).isoformat()
        _save_memory(mem)
        _append_log({
            "event": "pattern_hit",
            "pattern_id": pid,
            "task_type": task_type,
            "context_key": context_key,
        })
        return pattern

    # 2) Busqueda difusa por tags (requiere 2+ tags en comun)
    GENERIC_TAGS = {"bash", "cmd", "powershell", "auto_learned", "error_fix", "shell"}
    if tags:
        specific_tags = [t for t in tags if t not in GENERIC_TAGS]
        if specific_tags:
            tag_counts: dict = {}
            for tag in specific_tags:
                for cid in mem.get("tag_index", {}).get(tag, []):
                    tag_counts[cid] = tag_counts.get(cid, 0) + 1
            strong = [
                mem["patterns"][cid]
                for cid, count in tag_counts.items()
                if count >= 2 and cid in mem["patterns"]
            ]
            if strong:
                best = max(strong, key=lambda p: p["stats"].get("success_rate", 0))
                if best["stats"].get("success_rate", 0) >= CONFIDENCE_THRESHOLD:
                    _append_log({
                        "event": "pattern_fuzzy_hit",
                        "matched_pattern": best["id"],
                        "search_tags": tags,
                    })
                    return best

    # 3) Busqueda por similitud de texto (score > 0.8)
    normalized = _normalize_key(context_key)
    best_match = None
    best_score = 0.0
    for p in mem["patterns"].values():
        score = _similarity(normalized, _normalize_key(p.get("context_key", "")))
        if score > 0.8 and score > best_score:
            best_score = score
            best_match = p
    if best_match and best_match["stats"].get("success_rate", 0) >= CONFIDENCE_THRESHOLD:
        _append_log({
            "event": "pattern_similarity_hit",
            "matched_pattern": best_match["id"],
            "similarity_score": round(best_score, 4),
        })
        return best_match

    # 4) No hay patron -> territorio nuevo
    _append_log({
        "event": "pattern_miss",
        "task_type": task_type,
        "context_key": context_key,
    })
    return None


def register_pattern(
    task_type: str,
    context_key: str,
    solution: dict,
    tags: Optional[list] = None,
    error_context: Optional[dict] = None,
) -> str:
    """
    Registra un nuevo patron aprendido.

    Args:
        task_type:    Categoria de la tarea.
        context_key:  Contexto especifico.
        solution:     Dict con la solucion (strategy, code_snippet, notes, etc.)
        tags:         Tags para indexar.
        error_context: Info del error que origino el aprendizaje (opcional).
    """
    mem = _load_memory()
    pid = _pattern_id(task_type, context_key)
    now = datetime.now(timezone.utc).isoformat()

    entry = {
        "id": pid,
        "task_type": task_type,
        "context_key": context_key,
        "solution": solution,
        "tags": tags or [],
        "error_context": error_context,
        "created_at": now,
        "updated_at": now,
        "stats": {
            "lookups": 0,
            "reuses": 0,
            "success_rate": 1.0,
            "last_lookup": None,
            "last_reuse": None,
        },
    }

    mem["patterns"][pid] = entry
    mem["stats"]["total_patterns"] += 1

    for tag in (tags or []):
        if tag not in mem["tag_index"]:
            mem["tag_index"][tag] = []
        if pid not in mem["tag_index"][tag]:
            mem["tag_index"][tag].append(pid)

    _save_memory(mem)
    _append_log({
        "event": "pattern_registered",
        "pattern_id": pid,
        "task_type": task_type,
        "solution_strategy": solution.get("strategy", "unknown"),
    })
    return pid


def record_reuse(pattern_id: str, success: bool, notes: str = ""):
    """Registra que se reutilizo un patron y si funciono."""
    mem = _load_memory()
    if pattern_id not in mem["patterns"]:
        return

    pattern = mem["patterns"][pattern_id]
    stats = pattern["stats"]
    now = datetime.now(timezone.utc).isoformat()

    stats["reuses"] += 1
    stats["last_reuse"] = now

    alpha = 0.3
    current_rate = stats["success_rate"]
    new_value = 1.0 if success else 0.0
    stats["success_rate"] = round(alpha * new_value + (1 - alpha) * current_rate, 4)

    if success:
        mem["stats"]["total_reuses"] += 1
        mem["stats"]["total_ai_calls_saved"] += 1

    pattern["updated_at"] = now
    _save_memory(mem)

    _append_log({
        "event": "pattern_reuse",
        "pattern_id": pattern_id,
        "success": success,
        "new_success_rate": stats["success_rate"],
        "notes": notes,
    })


def update_pattern(pattern_id: str, solution_updates: dict, reason: str = "") -> bool:
    """Actualiza la solucion de un patron existente."""
    mem = _load_memory()
    if pattern_id not in mem["patterns"]:
        return False

    pattern = mem["patterns"][pattern_id]
    if "history" not in pattern:
        pattern["history"] = []
    pattern["history"].append({
        "previous_solution": pattern["solution"].copy(),
        "changed_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
    })

    pattern["solution"].update(solution_updates)
    pattern["updated_at"] = datetime.now(timezone.utc).isoformat()
    _save_memory(mem)

    _append_log({
        "event": "pattern_updated",
        "pattern_id": pattern_id,
        "reason": reason,
    })
    return True


def get_stats() -> dict:
    """Estadisticas globales del sistema de memoria."""
    mem = _load_memory()
    patterns = mem["patterns"]

    if not patterns:
        return {"message": "Sin patrones registrados aun", **mem["stats"]}

    success_rates = [p["stats"]["success_rate"] for p in patterns.values()]
    most_reused = max(patterns.values(), key=lambda p: p["stats"]["reuses"])

    return {
        **mem["stats"],
        "avg_success_rate": round(sum(success_rates) / len(success_rates), 4),
        "most_reused_pattern": {
            "id": most_reused["id"],
            "task_type": most_reused["task_type"],
            "reuses": most_reused["stats"]["reuses"],
        },
        "patterns_by_type": _count_by_key(patterns, "task_type"),
    }


def export_for_context(task_type: str = None, limit: int = 10) -> str:
    """
    Exporta patrones relevantes en formato texto para inyectar como
    contexto en el prompt del CLI activo.
    """
    mem = _load_memory()
    patterns = list(mem["patterns"].values())

    if task_type:
        patterns = [p for p in patterns if p["task_type"] == task_type]

    patterns.sort(
        key=lambda p: (p["stats"]["success_rate"], p["stats"]["reuses"]),
        reverse=True,
    )
    patterns = patterns[:limit]

    if not patterns:
        return f"No hay patrones aprendidos para '{task_type or 'cualquier tipo'}'."

    lines = [
        "=== PATRONES APRENDIDOS (memoria local) ===",
        f"Total disponibles: {len(patterns)}",
        "",
    ]
    for p in patterns:
        sol = p["solution"]
        lines.append(f"## [{p['task_type']}] {p['context_key']}")
        lines.append(f"   Estrategia: {sol.get('strategy', 'N/A')}")
        if sol.get("code_snippet"):
            lines.append(f"   Codigo: {sol['code_snippet'][:200]}")
        if sol.get("notes"):
            lines.append(f"   Nota: {sol['notes']}")
        lines.append(
            f"   Exito: {p['stats']['success_rate']*100:.0f}% "
            f"| Reusos: {p['stats']['reuses']} "
            f"| Tags: {', '.join(p.get('tags', []))}"
        )
        lines.append("")

    return "\n".join(lines)


# Alias para compatibilidad
export_for_claude_context = export_for_context


# ══════════════════════════════════════════════════════════════
#  TASK ATTEMPTS
# ══════════════════════════════════════════════════════════════

def _load_attempts() -> dict:
    if ATTEMPTS_FILE.exists():
        try:
            return json.loads(ATTEMPTS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_attempts(data: dict):
    ATTEMPTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = ATTEMPTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    _atomic_replace(tmp, ATTEMPTS_FILE)


def _task_key(task_description: str) -> str:
    t = task_description.strip().lower()
    t = re.sub(r'["\'].*?["\']', '', t)
    t = re.sub(r'\s+', ' ', t)
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def record_attempt(
    task: str,
    method: str,
    success: bool,
    exit_code: int = -1,
    output_preview: str = "",
    duration_ms: int = 0,
    code_snippet: str = "",
    error_messages: list = None,
) -> dict:
    """Registra un intento de resolver una tarea (fallido o exitoso)."""
    key = _task_key(task)
    now = datetime.now(timezone.utc).isoformat()

    with file_lock("task_attempts"):
        db = _load_attempts()
        if key not in db:
            db[key] = {
                "task": task,
                "created_at": now,
                "attempts": [],
                "best_method": None,
            }

        entry = db[key]
        attempt_num = len(entry["attempts"]) + 1

        attempt = {
            "num": attempt_num,
            "method": method,
            "success": success,
            "exit_code": exit_code,
            "output_preview": output_preview[:200],
            "error_messages": (error_messages or [])[:5],
            "code_snippet": code_snippet[:500],
            "duration_ms": duration_ms,
            "timestamp": now,
            "score": 0.0,
        }

        if success:
            speed_score = max(0, 1.0 - (duration_ms / 30000))
            attempt["score"] = round(speed_score, 4)

        entry["attempts"].append(attempt)

        successful = [a for a in entry["attempts"] if a["success"]]
        failed = [a for a in entry["attempts"] if not a["success"]]

        if successful:
            method_stats: dict = {}
            for a in entry["attempts"]:
                m = a["method"]
                if m not in method_stats:
                    method_stats[m] = {
                        "successes": 0, "failures": 0, "total_score": 0,
                        "last": a["timestamp"], "best_attempt": a,
                    }
                if a["success"]:
                    method_stats[m]["successes"] += 1
                    method_stats[m]["total_score"] += a["score"]
                    if a["score"] >= method_stats[m]["best_attempt"].get("score", 0):
                        method_stats[m]["best_attempt"] = a
                else:
                    method_stats[m]["failures"] += 1
                method_stats[m]["last"] = a["timestamp"]

            best_name = None
            best_rank = (-1.0, -1.0)
            for m, st in method_stats.items():
                total = st["successes"] + st["failures"]
                sr = st["successes"] / total if total > 0 else 0
                avg = st["total_score"] / st["successes"] if st["successes"] > 0 else 0
                if (sr, avg) > best_rank:
                    best_rank = (sr, avg)
                    best_name = m

            if best_name:
                best = method_stats[best_name]
                entry["best_method"] = {
                    "method": best_name,
                    "success_rate": best_rank[0],
                    "avg_score": best_rank[1],
                    "successes": best["successes"],
                    "failures": best["failures"],
                    "code_snippet": best["best_attempt"].get("code_snippet", ""),
                    "last_used": best["last"],
                }

        entry["updated_at"] = now
        entry["total_attempts"] = len(entry["attempts"])
        entry["total_successes"] = len(successful)
        entry["total_failures"] = len(failed)
        entry["failed_methods"] = list({a["method"] for a in failed})

        _save_attempts(db)

    return {
        "attempt_num": attempt_num,
        "total_attempts": len(entry["attempts"]),
        "total_successes": len(successful),
        "total_failures": len(failed),
        "best_method": entry.get("best_method"),
        "failed_methods": entry.get("failed_methods", []),
    }


def get_best_method(task: str) -> Optional[dict]:
    """Retorna el mejor metodo probado para una tarea, o None si no hay historial."""
    key = _task_key(task)
    db = _load_attempts()
    entry = db.get(key)

    if not entry or not entry.get("best_method"):
        normalized = task.strip().lower()
        for v in db.values():
            if v.get("best_method") and _similarity(normalized, v["task"].lower()) > 0.6:
                entry = v
                break

    if not entry or not entry.get("best_method"):
        return None

    best = entry["best_method"]
    return {
        "method": best["method"],
        "success_rate": best.get("success_rate", 0),
        "avg_score": best.get("avg_score", 0),
        "code_snippet": best.get("code_snippet", ""),
        "successes": best.get("successes", 0),
        "failed_methods": entry.get("failed_methods", []),
        "total_attempts": entry.get("total_attempts", 0),
        "total_successes": entry.get("total_successes", 0),
        "total_failures": entry.get("total_failures", 0),
        "task": entry.get("task", task),
    }


def format_task_context(task: str) -> str:
    """Genera texto de contexto indicando metodos probados y cuales fallaron."""
    best = get_best_method(task)
    if not best:
        return ""

    lines = ["HISTORIAL DE INTENTOS PARA ESTA TAREA:"]

    if best["failed_methods"]:
        lines.append(f"  METODOS QUE NO FUNCIONARON ({best['total_failures']} fallos):")
        for fm in best["failed_methods"]:
            lines.append(f"    X {fm}  <-- NO usar, ya fallo antes")

    lines.append(
        f"  MEJOR METODO PROBADO ({best['successes']} exitos, "
        f"tasa: {best['success_rate']*100:.0f}%):"
    )
    lines.append(f"    -> {best['method']}")
    if best["code_snippet"]:
        lines.append(f"    Codigo que funciono:\n    {best['code_snippet'][:300]}")

    lines.append(
        f"  INSTRUCCION: Usa '{best['method']}' directamente. "
        "NO intentes los metodos fallidos."
    )
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════
#  ERROR -> FIX CORRELATION
# ══════════════════════════════════════════════════════════════

def detect_errors(output: str) -> list:
    """Detecta patrones de error en el output de un comando."""
    errors = []
    for pattern in ERROR_PATTERNS:
        matches = re.findall(pattern, str(output), re.IGNORECASE)
        if matches:
            errors.extend(matches[:3])
    return errors


def detect_success(output: str, exit_code: int = None) -> bool:
    """Detecta si el output indica exito."""
    if exit_code == 0:
        return True
    for pattern in SUCCESS_PATTERNS:
        if re.search(pattern, str(output), re.IGNORECASE):
            return True
    return False


# ── Utilidades internas ────────────────────────────────────────

def _count_by_key(patterns: dict, key: str) -> dict:
    counts = {}
    for p in patterns.values():
        val = p.get(key, "unknown")
        counts[val] = counts.get(val, 0) + 1
    return counts


# ── CLI rapido ─────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python learning_memory.py [stats|export|search <type> <key>|list|attempts <tarea>|context <tarea>]")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "stats":
        print(json.dumps(get_stats(), indent=2, ensure_ascii=False))

    elif cmd == "export":
        task_filter = sys.argv[2] if len(sys.argv) > 2 else None
        print(export_for_context(task_filter))

    elif cmd == "search":
        if len(sys.argv) < 4:
            print("Uso: python learning_memory.py search <task_type> <context_key>")
            sys.exit(1)
        result = search_pattern(sys.argv[2], sys.argv[3])
        if result:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print("No se encontro patron. Territorio nuevo.")

    elif cmd == "list":
        mem = _load_memory()
        for pid, p in mem["patterns"].items():
            print(f"  {pid}  {p['task_type']:20s}  {p['context_key'][:40]:40s}  "
                  f"exito:{p['stats']['success_rate']*100:.0f}%  "
                  f"reusos:{p['stats']['reuses']}")

    elif cmd == "attempts":
        if len(sys.argv) < 3:
            print("Uso: python learning_memory.py attempts \"descripcion de tarea\"")
            sys.exit(1)
        result = get_best_method(sys.argv[2])
        if result:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print("Sin historial de intentos para esa tarea.")

    elif cmd == "context":
        if len(sys.argv) < 3:
            print("Uso: python learning_memory.py context \"descripcion de tarea\"")
            sys.exit(1)
        print(format_task_context(sys.argv[2]) or "Sin historial para esa tarea.")

    else:
        print(f"Comando desconocido: {cmd}")
