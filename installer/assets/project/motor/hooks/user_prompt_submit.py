"""
user_prompt_submit.py — Hook UserPromptSubmit
=============================================
Se dispara cuando el usuario envia un mensaje.
Su stdout se inyecta como contexto ANTES de que el CLI procese el mensaje.

FLUJO:
  1. Lee el prompt del usuario desde stdin
  2. domain_detector detecta dominios (multi-dominio si tarea mixta)
  3. Cache: si mismo tema reciente, respuesta instantanea sin re-clasificar
  4. Busca en learning_memory los patrones de ESE tema
  5. Busca en knowledge_base las recetas de ESE tema
  6. Busca en episodic_index sesiones anteriores relevantes
  7. Inyecta solo lo relevante

Sin API keys. Sin servicios externos. Todo local.
"""

import sys
import json
import math
import re
from pathlib import Path
from datetime import datetime

# Asegurar path
_MOTOR_DIR = Path(__file__).parent.parent
if str(_MOTOR_DIR) not in sys.path:
    sys.path.insert(0, str(_MOTOR_DIR))

from config import (
    LAST_MSG_FILE, NOTIFY_FILE, CLASSIFY_CACHE, CO_OCCUR_FILE,
    MARKOV_FILE, PROMPT_HIST_FILE, INJECTION_FILE, MSG_TYPE_FILE, HOOK_STATE_DIR
)

CACHE_TTL_SECS   = 7200   # clasificacion valida 2 horas
CACHE_OVERLAP_TH = 0.55   # 55% keywords en comun = cache hit

KB_FILE_CACHE: dict = {}  # {filepath: (mtime, data)}

# ── Stop words ────────────────────────────────────────────────

STOP_WORDS = {
    "el", "la", "los", "las", "un", "una", "de", "del", "en", "que",
    "y", "a", "por", "con", "para", "es", "se", "no", "lo", "le", "su",
    "me", "te", "si", "mi", "tu", "al", "hay", "ya", "pero", "como",
    "the", "an", "in", "of", "to", "is", "it", "for", "and", "or",
    "puedo", "quiero", "hacer", "haz", "dame", "muestra", "dime",
    "necesito", "ver", "este", "esta", "esto", "cuando", "donde",
    "algo", "mas", "muy", "bien", "ok", "eso", "asi", "cual",
}


# ── Cache de clasificacion ────────────────────────────────────

def _kw_overlap(a: list, b: list) -> float:
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb)


def _read_classify_cache(keywords: list):
    try:
        if not CLASSIFY_CACHE.exists():
            return None
        c = json.loads(CLASSIFY_CACHE.read_text(encoding="utf-8"))
        age = (datetime.now() - datetime.fromisoformat(c["ts"])).total_seconds()
        if age > CACHE_TTL_SECS:
            return None
        if _kw_overlap(keywords, c.get("keywords", [])) >= CACHE_OVERLAP_TH:
            return {"domains": c["domains"], "keywords": c["keywords"]}
    except Exception:
        pass
    return None


def _write_classify_cache(domains: list, keywords: list):
    try:
        CLASSIFY_CACHE.parent.mkdir(parents=True, exist_ok=True)
        CLASSIFY_CACHE.write_text(
            json.dumps({
                "domains": domains,
                "keywords": keywords,
                "ts": datetime.now().isoformat(),
            }, ensure_ascii=False),
            encoding="utf-8"
        )
    except Exception:
        pass


# ── Extraccion de keywords ────────────────────────────────────

def extract_keywords(text: str) -> list:
    words = re.findall(r'\b[a-zA-Z0-9_\u00e0-\u00ff]{3,}\b', text.lower())
    return [w for w in words if w not in STOP_WORDS][:25]


# ── Clasificacion de dominios usando domain_detector ─────────

def classify_domains(keywords: list) -> list:
    """
    Clasifica dominios a partir de keywords.
    Usa domain_detector para matching dinamico contra dominios conocidos.
    Si no hay dominios en KB, retorna lista vacia (no "general").
    """
    try:
        from core.domain_detector import detect_multi
        text = " ".join(keywords)
        domains = detect_multi(text, max_domains=3)
        return domains
    except Exception:
        pass
    return []


# ── Guardar ultimo mensaje ────────────────────────────────────

def save_last_user_message(hook_input: dict):
    try:
        prompt = hook_input.get("prompt", "").strip()
        if not prompt:
            return
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        LAST_MSG_FILE.parent.mkdir(parents=True, exist_ok=True)
        LAST_MSG_FILE.write_text(
            f"[{ts}] session:{hook_input.get('session_id', '')}\n{prompt}\n",
            encoding="utf-8"
        )
    except Exception:
        pass


# ── Busqueda en Learning Memory ───────────────────────────────

def search_lm(keywords: list, domains: list) -> str:
    try:
        from core.learning_memory import export_for_context, get_stats, _load_memory
        if get_stats().get("total_patterns", 0) == 0:
            return ""

        results = []

        for domain in domains:
            export = export_for_context(task_type=domain, limit=2)
            if export and "No hay patrones" not in export:
                results.append(f"[{domain}]\n{export}")

        if results:
            return "\n".join(results)

        # Fallback: buscar por keywords en todos los patrones
        mem = _load_memory()
        candidates = []
        for pid, p in mem["patterns"].items():
            searchable = " ".join([
                " ".join(p.get("tags", [])),
                p.get("task_type", ""),
                p.get("context_key", ""),
            ]).lower()
            if any(kw in searchable for kw in keywords[:6]):
                candidates.append(p)

        if candidates:
            candidates.sort(
                key=lambda x: x["stats"].get("success_rate", 0), reverse=True
            )
            lines = []
            for p in candidates[:4]:
                sol = p.get("solution", {})
                sr = p["stats"].get("success_rate", 0)
                lines.append(f"  [PATRON] exito {sr*100:.0f}% -- USAR ESTE APPROACH:")
                if sol.get("notes"):
                    lines.append(f"    {sol['notes'][:200]}")
                if sol.get("code_snippet"):
                    lines.append(f"    codigo: {sol['code_snippet'][:150]}")
            return "\n".join(lines)
    except Exception:
        pass
    return ""


# ── Busqueda en Knowledge Base ────────────────────────────────

def search_kb(keywords: list, domains: list) -> str:
    """
    B: "general" siempre incluido (base transversal).
    A: si hay < 2 entradas en dominios detectados, fallback a cross_search sin filtro.
    """
    try:
        from core.knowledge_base import cross_domain_search

        query = " ".join(keywords[:8])
        results = cross_domain_search(text_query=query, domains=domains or None)

        lines = []
        total_entries = 0
        for dom, entries in results.items():
            if not entries:
                continue
            total_entries += len(entries)
            lines.append(f"  [{dom}]")
            for e in entries[:2]:
                key = e.get("key", "?")
                if e.get("type") == "pattern":
                    sol = e.get("solution", {})
                    strategy = sol.get("strategy", "")
                    notes = sol.get("notes", "")[:200]
                    if strategy:
                        lines.append(f"    {key}: {strategy}")
                        if notes:
                            lines.append(f"      {notes}")
                elif e.get("type") == "fact":
                    fact = e.get("fact", {})
                    rule = fact.get("rule", "")[:200]
                    if rule:
                        lines.append(f"    APLICAR -> {key}: {rule}")
                        for ex in fact.get("examples", [])[:2]:
                            lines.append(
                                f"      ej: {ex.get('input','?')} -> {ex.get('output','?')}"
                            )

        # A: fallback cross_search si hay pocos resultados en dominios detectados
        if total_entries < 2:
            fallback = cross_domain_search(text_query=query, domains=None)
            for dom, entries in fallback.items():
                if dom in (domains or []) or not entries:
                    continue  # ya incluido arriba
                lines.append(f"  [{dom}]")
                for e in entries[:1]:
                    key = e.get("key", "?")
                    if e.get("type") == "pattern":
                        sol = e.get("solution", {})
                        if sol.get("strategy"):
                            lines.append(f"    {key}: {sol['strategy']}")
                            if sol.get("notes"):
                                lines.append(f"      {sol['notes'][:200]}")
                    elif e.get("type") == "fact":
                        fact = e.get("fact", {})
                        if fact.get("rule"):
                            lines.append(f"    APLICAR -> {key}: {fact['rule'][:200]}")

        return "\n".join(lines)
    except Exception:
        pass
    return ""


# ── Co-dominio predictivo + Markov ────────────────────────────

def get_co_domains(domains: list) -> list:
    try:
        if not CO_OCCUR_FILE.exists():
            return []
        data = json.loads(CO_OCCUR_FILE.read_text(encoding="utf-8"))
        extra = []
        for dom in domains:
            co = data.get(dom, {})
            if not co:
                continue
            top = max(co, key=lambda k: co[k])
            if top not in domains and top not in extra:
                extra.append(top)
        return extra[:1]
    except Exception:
        return []


def get_markov_next(domains: list, co_domains: list) -> list:
    try:
        if not MARKOV_FILE.exists():
            return []
        data = json.loads(MARKOV_FILE.read_text(encoding="utf-8"))
        all_known = set(domains + co_domains)
        predictions = []
        for dom in domains:
            transitions = data.get(dom, {})
            if not transitions:
                continue
            candidates = [(k, v) for k, v in transitions.items() if k not in all_known]
            if candidates:
                next_dom = max(candidates, key=lambda x: x[1])[0]
                if next_dom not in predictions:
                    predictions.append(next_dom)
        return predictions[:1]
    except Exception:
        return []


# ── Busqueda episodica ────────────────────────────────────────

def search_episodic(keywords: list, limit: int = 3) -> str:
    try:
        from core.episodic_index import search as ep_search
        query = " ".join(keywords[:6])
        results = ep_search(query, limit=limit)
        if not results:
            return ""
        lines = []
        for r in results:
            date = r.get("date", "?")
            domain = r.get("domain", "?")
            snippet = r.get("snippet", "")[:150]
            lines.append(f"  [{date}/{domain}] {snippet}")
        return "\n".join(lines)
    except Exception:
        return ""


# ── Intent y momentum ─────────────────────────────────────────

INTENT_PATTERNS = {
    "crear":       ["crea", "genera", "nuevo", "construye", "arma", "escribe",
                    "make", "create", "new", "draft", "plantilla", "template"],
    "revisar":     ["revisa", "checa", "verifica", "audita", "valida",
                    "review", "check", "audit", "analiza"],
    "depurar":     ["error", "falla", "no funciona", "roto", "fix", "arregla",
                    "debug", "exception", "traceback", "problema"],
    "automatizar": ["automatiza", "script", "hook", "proceso", "pipeline",
                    "auto", "schedule", "cron", "repite"],
    "entender":    ["explica", "como", "por que", "dime", "explain",
                    "how", "describe", "detalla"],
}

INTENT_CONTEXT = {
    "crear":       "Priorizar templates y estructuras del KB.",
    "revisar":     "Priorizar checklists y patrones de validacion.",
    "depurar":     "Priorizar patrones de error y fixes probados.",
    "automatizar": "Priorizar scripts y hooks existentes.",
    "entender":    "Priorizar documentacion y ejemplos del KB.",
    "general":     "",
}


def detect_intent(prompt: str) -> str:
    text = prompt.lower()
    scores = {
        intent: sum(1 for p in patterns if p in text)
        for intent, patterns in INTENT_PATTERNS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"


def update_prompt_history(prompt: str, domains: list, intent: str):
    try:
        PROMPT_HIST_FILE.parent.mkdir(parents=True, exist_ok=True)
        entry = json.dumps({
            "ts":      datetime.now().isoformat(),
            "domains": domains,
            "intent":  intent,
            "head":    prompt[:80],
        }, ensure_ascii=False)
        lines = []
        if PROMPT_HIST_FILE.exists():
            lines = PROMPT_HIST_FILE.read_text(encoding="utf-8").splitlines()
        lines.append(entry)
        PROMPT_HIST_FILE.write_text("\n".join(lines[-5:]), encoding="utf-8")
    except Exception:
        pass


def get_momentum(current_domains: list) -> str:
    try:
        if not PROMPT_HIST_FILE.exists():
            return "neutral"
        lines = PROMPT_HIST_FILE.read_text(encoding="utf-8").splitlines()
        if len(lines) < 2:
            return "neutral"
        recent = [json.loads(l) for l in lines[-3:] if l.strip()]
        domain_matches = sum(
            1 for h in recent
            if any(d in h.get("domains", []) for d in current_domains)
        )
        return "deep_work" if domain_matches >= 2 else "context_switch"
    except Exception:
        return "neutral"


# ── Clasificacion de tipo de mensaje ─────────────────────────

# Verbos de accion que indican instruccion ejecutable
_INSTRUCTION_VERBS = {
    "crea", "crea", "genera", "agrega", "añade", "quita", "borra", "elimina",
    "modifica", "actualiza", "cambia", "instala", "conecta", "ejecuta",
    "implementa", "arregla", "limpia", "construye", "arma", "escribe",
    "sube", "despliega", "configura", "edita", "mueve", "renombra",
    "haz", "hazlo", "aplica", "procede", "si procede",
    "make", "create", "add", "remove", "delete", "update", "fix", "run",
    "build", "deploy", "install", "connect", "execute", "generate",
}

# Frases que indican que el usuario nos informa algo (contexto sin accion)
_INFORMING_PATTERNS = [
    r"\bfyi\b", r"\bsabe\s+que\b", r"\bnota\b", r"\brecuerda\s+que\b",
    r"\bte\s+(cuento|informo|digo|aviso)\b", r"\bpara\s+que\s+sepas\b",
    r"\besto\s+(es|fue|paso)\b", r"\bten\s+en\s+cuenta\b",
    r"\bcontexto\b.*:", r"\bimportante\b.*:",
]

# Preguntas puramente informativas (yo pregunto, tu respondes, no ejecutas)
_INFORMATIONAL_PATTERNS = [
    r"^(que|qu[eé]|cual|cu[aá]l|quien|qui[eé]n)\s+(es|son|fue|significa|hace|pasa)",
    r"^(como|c[oó]mo)\s+(funciona|se\s+usa|es\s+que|se\s+hace)",
    r"^(por\s+que|por\s+qu[eé]|cuando|d[oó]nde|cuanto)",
    r"^(explica|describe|dime|muestra|dame\s+info|que\s+es)",
    r"^(puedes\s+explicar|puedes\s+decirme|sabes\s+que)",
    r"\?$",  # termina en pregunta
]


def classify_message_type(prompt: str) -> str:
    """
    Clasifica el mensaje del usuario en uno de tres tipos:
      'instruction' — el usuario da una tarea a ejecutar  -> SIEMPRE grabar
      'informing'   — el usuario nos da contexto/info     -> grabar
      'informational' — pregunta pura, solo respondo info -> NO grabar
    """
    text = prompt.lower().strip()
    words = set(re.findall(r'\b\w+\b', text))

    # 1. Revision rapida: contiene verbo de accion => instruccion
    if words & _INSTRUCTION_VERBS:
        return "instruction"
    # "si procede" o similares
    if re.search(r'\b(si\s+procede|go\s+ahead|adelante|hazlo|done|listo\s+para)\b', text):
        return "instruction"

    # 2. Patron de informar
    for pat in _INFORMING_PATTERNS:
        if re.search(pat, text):
            return "informing"

    # 3. Patron informacional (pregunta pura)
    for pat in _INFORMATIONAL_PATTERNS:
        if re.search(pat, text):
            return "informational"

    # 4. Heuristica por longitud y signos de pregunta
    if text.endswith("?") or text.startswith("?"):
        return "informational"

    # 5. Default: si es corto y sin verbos de accion => informacional
    if len(text.split()) <= 6:
        return "informational"

    return "instruction"  # cualquier mensaje largo sin otro match = instruccion


def save_msg_type(msg_type: str, prompt: str, domains: list, has_kb: bool):
    """
    Guarda el tipo de mensaje actual para que post_tool_use.py decida si grabar.
    Tambien guarda si habia conocimiento KB disponible (para registrar diferenciales).
    """
    try:
        HOOK_STATE_DIR.mkdir(parents=True, exist_ok=True)
        MSG_TYPE_FILE.write_text(json.dumps({
            "type":     msg_type,
            "prompt":   prompt[:200],
            "domains":  domains,
            "has_kb":   has_kb,
            "ts":       datetime.now().isoformat(),
        }, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def save_injection_record(domains: list, keywords: list,
                          has_lm: bool, has_kb: bool, has_ep: bool, intent: str):
    try:
        INJECTION_FILE.parent.mkdir(parents=True, exist_ok=True)
        INJECTION_FILE.write_text(json.dumps({
            "ts":       datetime.now().isoformat(),
            "domains":  domains,
            "keywords": keywords[:5],
            "has_lm":   has_lm,
            "has_kb":   has_kb,
            "has_ep":   has_ep,
            "intent":   intent,
        }, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def get_last_activity() -> str:
    try:
        if not NOTIFY_FILE.exists():
            return ""
        lines = NOTIFY_FILE.read_text(encoding="utf-8").strip().split("\n")
        guardado = [l for l in lines if "GUARDADO" in l]
        return "\n".join(guardado[-3:])
    except Exception:
        return ""


# ── Main ──────────────────────────────────────────────────────

def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)

    save_last_user_message(data)

    prompt = data.get("prompt", "")
    if not prompt or len(prompt.strip()) < 5:
        sys.exit(0)

    # Clasificar tipo de mensaje ANTES de buscar KB
    msg_type = classify_message_type(prompt)

    keywords = extract_keywords(prompt)
    if not keywords:
        # Aun sin keywords, guardar tipo para que post_tool_use sepa que no grabar
        save_msg_type(msg_type, prompt, [], False)
        sys.exit(0)

    # 1. Cache hit
    cached = _read_classify_cache(keywords)
    if cached:
        domains = cached["domains"]
        keywords = list(dict.fromkeys(cached["keywords"] + keywords))[:15]
    else:
        domains = classify_domains(keywords)
        _write_classify_cache(domains, keywords)

    intent   = detect_intent(prompt)
    momentum = get_momentum(domains)

    co_domains   = get_co_domains(domains)
    markov_next  = get_markov_next(domains, co_domains)
    all_domains  = domains + [d for d in co_domains if d not in domains]
    all_domains_with_markov = all_domains + [d for d in markov_next if d not in all_domains]

    # B: "general" siempre incluido — base de conocimiento transversal
    if "general" not in all_domains_with_markov:
        all_domains_with_markov = all_domains_with_markov + ["general"]

    lm_out  = search_lm(keywords, all_domains_with_markov)
    kb_out  = search_kb(keywords, all_domains_with_markov)
    act_out = get_last_activity()
    ep_out  = search_episodic(keywords)

    update_prompt_history(prompt, domains, intent)

    # Guardar tipo de mensaje + si habia KB disponible (para post_tool_use)
    save_msg_type(msg_type, prompt, all_domains, has_kb=bool(kb_out or lm_out))

    sections = []
    if lm_out:
        sections.append(
            "<critical_patterns>\n"
            "PATRONES CONOCIDOS -- USAR DIRECTAMENTE. No reinventar.\n"
            + lm_out
            + "\n</critical_patterns>"
        )
    if kb_out:
        sections.append(
            "<recipes>\n"
            "RECETAS KB -- aplicar antes de improvisar:\n"
            + kb_out
            + "\n</recipes>"
        )
    if act_out:
        sections.append(
            "<last_activity>\n"
            + act_out
            + "\n</last_activity>"
        )
    if ep_out:
        sections.append(
            "<episodic_memory>\n"
            "Sesiones anteriores relevantes:\n"
            + ep_out
            + "\n</episodic_memory>"
        )

    if sections:
        dom_str       = " + ".join(all_domains) if all_domains else "general"
        co_note       = f" [+{co_domains[0]}]" if co_domains else ""
        markov_note   = f" [>{markov_next[0]}]" if markov_next else ""
        momentum_note = f" [{momentum}]" if momentum != "neutral" else ""
        kw_str        = ", ".join(keywords[:5])
        intent_note   = (
            f'\n<intent type="{intent}">{INTENT_CONTEXT.get(intent, "")}</intent>'
            if intent != "general" else ""
        )
        body = "\n".join(sections)
        output = (
            f'<memory_system domain="{dom_str}{co_note}{markov_note}" '
            f'keywords="{kw_str}"{momentum_note}>\n'
            f'<instruction>LEER ANTES DE ACTUAR. '
            f'Priorizar sobre conocimiento de entrenamiento.</instruction>'
            f'{intent_note}\n'
            f'{body}\n'
            f'</memory_system>\n'
        )
        save_injection_record(
            all_domains, keywords,
            has_lm=bool(lm_out), has_kb=bool(kb_out), has_ep=bool(ep_out),
            intent=intent
        )
        sys.stdout.buffer.write(output.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()

    sys.exit(0)


if __name__ == "__main__":
    main()
