"""
config.py — Configuracion central del Motor_Inteligente_IA
==========================================================
Todos los paths y constantes globales del proyecto.
"""
from pathlib import Path

DATA_DIR              = Path.home() / ".motor_inteligente"
KNOWLEDGE_DIR         = DATA_DIR / "knowledge"
LOCK_DIR              = DATA_DIR / "locks"
LOG_FILE              = DATA_DIR / "execution_log.jsonl"
SESSION_HISTORY_FILE  = DATA_DIR / "session_history.json"
EPISODIC_DB           = DATA_DIR / "episodic_index.db"

# Estado de los hooks
CO_OCCUR_FILE         = DATA_DIR / "domain_cooccurrence.json"
MARKOV_FILE           = DATA_DIR / "domain_markov.json"
CLASSIFY_CACHE        = DATA_DIR / "classify_cache.json"
LAST_MSG_FILE         = DATA_DIR / "last_user_message.txt"
NOTIFY_FILE           = DATA_DIR / "last_learning.txt"
PROMPT_HIST_FILE      = DATA_DIR / "prompt_history.jsonl"
INJECTION_FILE        = DATA_DIR / "last_injection.json"
HINT_EFFECT_FILE      = DATA_DIR / "hint_effectiveness.json"

# Iteracion
STATE_FILE            = DATA_DIR / "iteration_state.json"
ACTIONS_LOG           = DATA_DIR / "iteration_actions.jsonl"
FINGERPRINTS_FILE     = DATA_DIR / "iter_fingerprints.json"
FAILURES_FILE         = DATA_DIR / "pattern_failures.json"
DEBUG_LOG             = DATA_DIR / "hook_debug.log"

# Post-tool state
HOOK_STATE_DIR        = DATA_DIR / "hook_state"
PENDING_ERRORS_FILE   = HOOK_STATE_DIR / "pending_errors.json"

# Memory
MEMORY_FILE           = DATA_DIR / "learned_patterns.json"
ATTEMPTS_FILE         = DATA_DIR / "task_attempts.json"

# Dominios dinamicos
DOMAINS_FILE          = KNOWLEDGE_DIR / "domains.json"

# Adapter activo
ADAPTER_FILE          = DATA_DIR / "adapter.json"

# Clasificacion del mensaje actual (para post_tool_use)
MSG_TYPE_FILE         = HOOK_STATE_DIR / "msg_type.json"
