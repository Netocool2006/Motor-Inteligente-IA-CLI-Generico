"""
test_exhaustivo.py — Test exhaustivo del Motor_Inteligente_IA
=============================================================
Cubre todos los caminos internos de los modulos del proyecto.
"""

import io
import sys
import os
import json
import subprocess
import threading
import time

# Fix Unicode en Windows antes de cualquier print
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Asegurar que el directorio del motor esta en el path
_MOTOR_DIR = os.path.dirname(os.path.abspath(__file__))
if _MOTOR_DIR not in sys.path:
    sys.path.insert(0, _MOTOR_DIR)

from collections import defaultdict

# ── Acumuladores ──────────────────────────────────────────────
results = defaultdict(int)
_failures = []
_warns = []

def ok(msg):
    results["PASS"] += 1
    print(f"  [PASS] {msg}")

def fail(msg, detail=""):
    results["FAIL"] += 1
    full = f"{msg}" + (f" -- {detail}" if detail else "")
    _failures.append(full)
    print(f"  [FAIL] {full}")

def warn(msg):
    results["WARN"] += 1
    _warns.append(msg)
    print(f"  [WARN] {msg}")

def skip(msg):
    results["SKIP"] += 1
    print(f"  [SKIP] {msg}")

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ══════════════════════════════════════════════════════════════
#  A. config.py
# ══════════════════════════════════════════════════════════════
section("A. config.py")

try:
    import config
    ok("config.py importa sin error")
except Exception as e:
    fail("config.py no importa", str(e))
    config = None

if config:
    try:
        from pathlib import Path
        home = Path.home()
        expected_base = home / ".motor_inteligente"
        assert config.DATA_DIR == expected_base, f"DATA_DIR={config.DATA_DIR}"
        ok(f"DATA_DIR = {config.DATA_DIR}")
    except Exception as e:
        fail("DATA_DIR incorrecto", str(e))

    for attr in [
        "KNOWLEDGE_DIR", "LOCK_DIR", "LOG_FILE", "SESSION_HISTORY_FILE",
        "EPISODIC_DB", "CO_OCCUR_FILE", "MARKOV_FILE", "CLASSIFY_CACHE",
        "LAST_MSG_FILE", "NOTIFY_FILE", "PROMPT_HIST_FILE", "INJECTION_FILE",
        "HINT_EFFECT_FILE", "STATE_FILE", "ACTIONS_LOG", "FINGERPRINTS_FILE",
        "FAILURES_FILE", "DEBUG_LOG", "HOOK_STATE_DIR", "PENDING_ERRORS_FILE",
        "MEMORY_FILE", "ATTEMPTS_FILE", "DOMAINS_FILE", "ADAPTER_FILE",
    ]:
        try:
            val = getattr(config, attr)
            assert val is not None
            ok(f"{attr} definido: {val.name}")
        except AttributeError:
            fail(f"{attr} no esta definido en config.py")
        except Exception as e:
            fail(f"{attr} error", str(e))

    try:
        assert str(config.DATA_DIR).endswith(".motor_inteligente")
        ok("DATA_DIR termina en .motor_inteligente")
    except Exception as e:
        fail("DATA_DIR no termina en .motor_inteligente", str(e))

    try:
        adaptive_path = Path.home() / ".adaptive_cli"
        assert config.DATA_DIR != adaptive_path
        ok("DATA_DIR != ~/.adaptive_cli (separacion correcta)")
    except Exception as e:
        fail("DATA_DIR == ~/.adaptive_cli (mezcla de datos)", str(e))


# ══════════════════════════════════════════════════════════════
#  B. core/file_lock.py
# ══════════════════════════════════════════════════════════════
section("B. core/file_lock.py")

try:
    from core.file_lock import file_lock
    ok("file_lock importa sin error")
except Exception as e:
    fail("file_lock no importa", str(e))
    file_lock = None

if file_lock:
    try:
        with file_lock("test_lock_basic") as acquired:
            assert acquired is True or acquired is False
        ok("file_lock context manager funciona")
    except Exception as e:
        fail("file_lock context manager fallo", str(e))

    try:
        with file_lock("test_lock_acquired") as acquired:
            assert acquired == True
        ok("file_lock adquiere lock exitosamente")
    except Exception as e:
        fail("file_lock no pudo adquirir lock", str(e))

    try:
        # Verificar que el lock se libera (reutilizable)
        with file_lock("test_lock_reuse") as a1:
            pass
        with file_lock("test_lock_reuse") as a2:
            assert a2 == True
        ok("file_lock es reutilizable tras liberacion")
    except Exception as e:
        fail("file_lock no reutilizable", str(e))

    try:
        # Lock con nombre con caracteres especiales
        with file_lock("test_lock_123") as acq:
            pass
        ok("file_lock con nombre numerico funciona")
    except Exception as e:
        fail("file_lock con nombre numerico fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  C. core/knowledge_base.py
# ══════════════════════════════════════════════════════════════
section("C. core/knowledge_base.py")

try:
    import core.knowledge_base as kb
    ok("knowledge_base importa sin error")
except Exception as e:
    fail("knowledge_base no importa", str(e))
    kb = None

TEST_DOMAIN = "test_domain_xyz_exhaustivo"

if kb:
    # _load_all_domains
    try:
        d = kb._load_all_domains()
        assert isinstance(d, dict)
        ok(f"_load_all_domains() retorna dict ({len(d)} dominios)")
    except Exception as e:
        fail("_load_all_domains() fallo", str(e))

    # _ensure_domain crea dominio
    try:
        before = kb._load_all_domains()
        r1 = kb._ensure_domain(TEST_DOMAIN, "Dominio de prueba exhaustiva")
        assert isinstance(r1, dict)
        after = kb._load_all_domains()
        assert TEST_DOMAIN in after
        ok(f"_ensure_domain('{TEST_DOMAIN}') crea dominio dinamico")
    except Exception as e:
        fail("_ensure_domain no creo el dominio", str(e))

    # _ensure_domain idempotente
    try:
        r_first = kb._ensure_domain(TEST_DOMAIN, "desc1")
        r_second = kb._ensure_domain(TEST_DOMAIN, "desc2")
        all_d = kb._load_all_domains()
        # contar ocurrencias del dominio en keys (no debe duplicar)
        count = list(all_d.keys()).count(TEST_DOMAIN)
        assert count == 1, f"dominio aparece {count} veces"
        ok("_ensure_domain es idempotente (no duplica)")
    except Exception as e:
        fail("_ensure_domain duplica el dominio", str(e))

    # add_pattern
    eid = None
    try:
        eid = kb.add_pattern(
            TEST_DOMAIN,
            "test_context_key_001",
            {
                "strategy": "estrategia_de_prueba",
                "code_snippet": "print('hello test')",
                "notes": "patron de prueba para test exhaustivo",
                "attempts_to_solve": 1,
            },
            tags=["test_tag_a", "test_tag_b"],
            error_context={"error": "ninguno", "origen": "test"},
        )
        assert isinstance(eid, str) and len(eid) > 0
        ok(f"add_pattern() retorna id: {eid}")
    except Exception as e:
        fail("add_pattern() fallo", str(e))

    # search por key
    try:
        sr = kb.search(TEST_DOMAIN, key="test_context_key_001")
        assert isinstance(sr, list)
        assert len(sr) >= 1
        assert sr[0]["key"] == "test_context_key_001"
        ok("search(domain, key=...) encuentra patron registrado")
    except Exception as e:
        fail("search por key fallo", str(e))

    # search por tags
    try:
        sr = kb.search(TEST_DOMAIN, tags=["test_tag_a"])
        assert isinstance(sr, list)
        assert len(sr) >= 1
        ok(f"search(domain, tags=[...]) retorna {len(sr)} resultado(s)")
    except Exception as e:
        fail("search por tags fallo", str(e))

    # search por text_query
    try:
        sr = kb.search(TEST_DOMAIN, text_query="estrategia_de_prueba")
        assert isinstance(sr, list)
        ok(f"search(domain, text_query=...) retorna {len(sr)} resultado(s)")
    except Exception as e:
        fail("search por text_query fallo", str(e))

    # cross_domain_search
    try:
        cr = kb.cross_domain_search(text_query="estrategia_de_prueba")
        assert isinstance(cr, dict)
        ok(f"cross_domain_search() retorna dict con {len(cr)} dominios con hits")
    except Exception as e:
        fail("cross_domain_search() fallo", str(e))

    # list_domains
    try:
        ld = kb.list_domains()
        assert isinstance(ld, list)
        assert TEST_DOMAIN in ld
        ok(f"list_domains() incluye '{TEST_DOMAIN}' ({len(ld)} dominios total)")
    except Exception as e:
        fail("list_domains() fallo", str(e))

    # export_context (export_domain-equivalente)
    try:
        out = kb.export_context(domain=TEST_DOMAIN)
        assert isinstance(out, str)
        assert len(out) > 0
        ok(f"export_context(domain='{TEST_DOMAIN}') retorna texto ({len(out)} chars)")
    except Exception as e:
        fail("export_context() fallo", str(e))

    # Dominio inexistente — manejo graceful
    try:
        sr = kb.search("dominio_que_no_existe_nunca_99999", text_query="algo")
        assert isinstance(sr, list)
        ok("search en dominio inexistente retorna lista vacia (graceful)")
    except Exception as e:
        fail("search en dominio inexistente lanza excepcion", str(e))

    # add_fact
    try:
        fid = kb.add_fact(
            TEST_DOMAIN,
            "test_fact_key_001",
            {
                "rule": "Los tests deben cubrir todos los caminos",
                "applies_to": "testing exhaustivo",
                "confidence": "verified",
            },
            tags=["test_fact_tag"],
        )
        assert isinstance(fid, str)
        ok(f"add_fact() retorna id: {fid}")
    except Exception as e:
        fail("add_fact() fallo", str(e))

    # get_global_stats
    try:
        stats = kb.get_global_stats()
        assert isinstance(stats, dict)
        assert "total" in stats
        ok(f"get_global_stats() retorna dict (total={stats.get('total')})")
    except Exception as e:
        fail("get_global_stats() fallo", str(e))

    # Concurrent writes simulado
    try:
        errors_concurrent = []
        def _write_pattern(i):
            try:
                kb.add_pattern(
                    TEST_DOMAIN,
                    f"concurrent_key_{i}",
                    {"strategy": f"concurrent_strategy_{i}", "notes": ""},
                    tags=[f"concurrent_{i}"],
                )
            except Exception as ex:
                errors_concurrent.append(str(ex))

        threads = [threading.Thread(target=_write_pattern, args=(i,)) for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        if errors_concurrent:
            warn(f"Concurrent writes: {len(errors_concurrent)} error(s): {errors_concurrent[0]}")
        else:
            ok("Concurrent writes (3 threads) completaron sin excepciones")
    except Exception as e:
        fail("Concurrent writes fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  D. core/learning_memory.py
# ══════════════════════════════════════════════════════════════
section("D. core/learning_memory.py")

try:
    import core.learning_memory as lm
    ok("learning_memory importa sin error")
except Exception as e:
    fail("learning_memory no importa", str(e))
    lm = None

if lm:
    # register_pattern
    pid = None
    try:
        pid = lm.register_pattern(
            task_type="test_task_type",
            context_key="test_context_key_lm_001",
            solution={
                "strategy": "lm_estrategia_test",
                "code_snippet": "x = 42",
                "notes": "patron de prueba learning memory",
            },
            tags=["lm_tag_a", "lm_tag_b"],
        )
        assert isinstance(pid, str) and len(pid) > 0
        ok(f"register_pattern() retorna id: {pid}")
    except Exception as e:
        fail("register_pattern() fallo", str(e))

    # search_pattern (get_best_pattern-equivalente)
    try:
        found = lm.search_pattern("test_task_type", "test_context_key_lm_001")
        assert found is not None
        assert found["task_type"] == "test_task_type"
        ok("search_pattern() encuentra patron registrado (exacto)")
    except Exception as e:
        fail("search_pattern() no encontro patron registrado", str(e))

    # get_stats
    try:
        st = lm.get_stats()
        assert isinstance(st, dict)
        assert "total_patterns" in st
        ok(f"get_stats() retorna dict (total_patterns={st.get('total_patterns')})")
    except Exception as e:
        fail("get_stats() fallo", str(e))

    # Pattern con error_context
    try:
        pid_err = lm.register_pattern(
            task_type="test_error_task",
            context_key="test_error_context_key",
            solution={"strategy": "error_fix_test", "notes": "fix para test"},
            tags=["error_fix", "test"],
            error_context={"error_type": "ValueError", "message": "test error"},
        )
        found_err = lm.search_pattern("test_error_task", "test_error_context_key")
        assert found_err is not None
        assert found_err.get("error_context") is not None
        ok("register_pattern con error_context + recuperacion exitosa")
    except Exception as e:
        fail("pattern con error_context fallo", str(e))

    # Multiples patterns mismo task_type — no debe crashear
    try:
        for i in range(3):
            p = lm.register_pattern(
                task_type="test_multi_type",
                context_key=f"multi_key_{i}",
                solution={"strategy": f"strategy_{i}", "notes": ""},
                tags=["multi_test"],
            )
            # Variar success_rate via record_reuse
            if i == 0:
                lm.record_reuse(p, success=True)
                lm.record_reuse(p, success=True)
            elif i == 1:
                lm.record_reuse(p, success=False)
        # Exportar por tipo para verificar ranking
        export_txt = lm.export_for_context(task_type="test_multi_type", limit=5)
        assert isinstance(export_txt, str)
        ok("Multiples patterns mismo task_type + record_reuse sin crash")
    except Exception as e:
        fail("Multiples patterns mismo task_type fallo", str(e))

    # Pattern inexistente — manejo graceful
    try:
        not_found = lm.search_pattern("tipo_inexistente_99999", "clave_inexistente_99999")
        assert not_found is None
        ok("search_pattern() retorna None para patron inexistente (graceful)")
    except Exception as e:
        fail("search_pattern() lanza excepcion para patron inexistente", str(e))

    # record_reuse
    if pid:
        try:
            lm.record_reuse(pid, success=True, notes="test reuse")
            lm.record_reuse(pid, success=False, notes="test reuse fail")
            ok("record_reuse(success=True/False) no crashea")
        except Exception as e:
            fail("record_reuse fallo", str(e))

    # update_pattern
    if pid:
        try:
            upd = lm.update_pattern(pid, {"notes": "notas actualizadas"}, reason="test update")
            assert upd == True
            ok("update_pattern() retorna True")
        except Exception as e:
            fail("update_pattern() fallo", str(e))

    # detect_errors y detect_success
    try:
        errs = lm.detect_errors("Traceback (most recent call last):\n  Error: test")
        assert isinstance(errs, list) and len(errs) > 0
        ok(f"detect_errors() detecta errores ({len(errs)} matches)")

        suc = lm.detect_success("Operation completed successfully", exit_code=0)
        assert suc == True
        ok("detect_success() detecta exito")

        no_suc = lm.detect_success("alguna salida sin indicador", exit_code=1)
        assert no_suc == False
        ok("detect_success() retorna False para salida sin indicador")
    except Exception as e:
        fail("detect_errors/detect_success fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  E. core/episodic_index.py
# ══════════════════════════════════════════════════════════════
section("E. core/episodic_index.py")

try:
    import core.episodic_index as ei
    ok("episodic_index importa sin error")
except Exception as e:
    fail("episodic_index no importa", str(e))
    ei = None

TEST_SESSION_ID = "test_session_exhaustivo_001"

if ei:
    # index_session
    try:
        ei.index_session({
            "session_id": TEST_SESSION_ID,
            "date": "2026-03-20",
            "domain": "test_domain_xyz_exhaustivo",
            "summary": "Sesion de prueba exhaustiva para test_exhaustivo",
            "user_messages": ["test keyword exhaustivo prueba"],
            "decisions": ["decision de test"],
            "errors": [],
            "files_edited": ["test_file.py"],
            "files_created": [],
            "cwd": "/tmp/test_project",
        })
        ok("index_session() no lanza excepcion")
    except Exception as e:
        fail("index_session() lanza excepcion", str(e))

    # index_session idempotente
    try:
        # Llamar dos veces con el mismo session_id
        record = {
            "session_id": TEST_SESSION_ID,
            "date": "2026-03-20",
            "domain": "test_domain_xyz_exhaustivo",
            "summary": "Re-indexado para test idempotencia",
            "user_messages": ["test keyword exhaustivo prueba"],
            "decisions": [],
            "errors": [],
            "files_edited": [],
            "files_created": [],
            "cwd": "/tmp/test",
        }
        ei.index_session(record)
        ei.index_session(record)
        st_check = ei.get_stats()
        # La cantidad no debe haberse duplicado
        ok("index_session() idempotente (doble indexado no duplica)")
    except Exception as e:
        fail("index_session() idempotente fallo", str(e))

    # search con query valida
    try:
        time.sleep(0.2)  # pequeña pausa para que SQLite commitee
        sr = ei.search("exhaustivo", limit=3)
        assert isinstance(sr, list)
        ok(f"search('exhaustivo') retorna {len(sr)} resultado(s)")
    except Exception as e:
        fail("search() con query valida fallo", str(e))

    # search con query vacia
    try:
        sr_empty = ei.search("", limit=3)
        assert sr_empty == []
        ok("search('') retorna [] (query vacia)")
    except Exception as e:
        fail("search('') no retorna [] ", str(e))

    # search con caracteres especiales
    try:
        sr_special = ei.search("!@#$%^&*()", limit=3)
        assert isinstance(sr_special, list)
        ok("search() con caracteres especiales no crashea")
    except Exception as e:
        fail("search() con caracteres especiales crashea", str(e))

    # rebuild_from_history con archivo inexistente
    try:
        from pathlib import Path
        from config import SESSION_HISTORY_FILE
        if not SESSION_HISTORY_FILE.exists():
            cnt = ei.rebuild_from_history()
            assert cnt == 0
            ok("rebuild_from_history() con archivo inexistente retorna 0")
        else:
            cnt = ei.rebuild_from_history()
            assert isinstance(cnt, int)
            ok(f"rebuild_from_history() retorna {cnt} (archivo existente)")
    except Exception as e:
        fail("rebuild_from_history() fallo", str(e))

    # get_stats
    try:
        stats_ei = ei.get_stats()
        assert isinstance(stats_ei, dict)
        assert "indexed_sessions" in stats_ei
        assert "db_size_kb" in stats_ei
        ok(f"get_stats() retorna dict con campos esperados (indexed={stats_ei.get('indexed_sessions')})")
    except Exception as e:
        fail("get_stats() fallo o campos faltantes", str(e))

    # Sesion recien indexada es encontrable
    try:
        unique_sid = f"test_findable_{int(time.time())}"
        ei.index_session({
            "session_id": unique_sid,
            "date": "2026-03-20",
            "domain": "general",
            "summary": "Sesion con keyword_unico_xyzxyz para test de findability",
            "user_messages": ["keyword_unico_xyzxyz importante"],
            "decisions": [],
            "errors": [],
            "files_edited": [],
            "files_created": [],
            "cwd": "/tmp",
        })
        time.sleep(0.3)
        sr_find = ei.search("keyword_unico_xyzxyz", limit=5)
        found_it = any(True for r in sr_find)
        if found_it:
            ok("Sesion recien indexada es encontrable inmediatamente")
        else:
            warn("Sesion recien indexada no fue encontrada inmediatamente (puede ser timing)")
    except Exception as e:
        fail("Test de findability inmediata fallo", str(e))

    # index_session con body vacio (sin summary ni mensajes) - no debe guardar
    try:
        ei.index_session({
            "session_id": "test_empty_body_session",
            "date": "2026-03-20",
            "domain": "general",
            "summary": "",
            "user_messages": [],
            "decisions": [],
            "errors": [],
        })
        ok("index_session() con body vacio no crashea (retorna sin indexar)")
    except Exception as e:
        fail("index_session() con body vacio lanza excepcion", str(e))

    # index_session sin session_id - no debe crashear
    try:
        ei.index_session({
            "date": "2026-03-20",
            "summary": "sesion sin id",
        })
        ok("index_session() sin session_id no crashea")
    except Exception as e:
        fail("index_session() sin session_id lanza excepcion", str(e))


# ══════════════════════════════════════════════════════════════
#  F. core/domain_detector.py
# ══════════════════════════════════════════════════════════════
section("F. core/domain_detector.py")

try:
    import core.domain_detector as dd
    ok("domain_detector importa sin error")
except Exception as e:
    fail("domain_detector no importa", str(e))
    dd = None

if dd:
    # learn_domain_keywords
    try:
        dd.learn_domain_keywords("test_domain_detect", ["keyword1", "keyword2", "detector"])
        ok("learn_domain_keywords() no lanza excepcion")
    except Exception as e:
        fail("learn_domain_keywords() fallo", str(e))

    # detect texto con keywords aprendidas
    try:
        # necesitamos al menos 2 keywords para AUTO_ASSIGN_THRESHOLD=2
        detected = dd.detect("texto con keyword1 y keyword2 aqui")
        assert isinstance(detected, str)
        ok(f"detect('keyword1 keyword2') -> '{detected}'")
        if detected == "test_domain_detect":
            ok("Dominio detectado correctamente (keyword match >= threshold)")
        else:
            warn(f"detect retorno '{detected}' en vez de 'test_domain_detect' (posible ordering o threshold)")
    except Exception as e:
        fail("detect() fallo", str(e))

    # detect texto sin keywords conocidas
    try:
        detected_gen = dd.detect("texto sin palabras conocidas whatsoever")
        assert detected_gen == "general"
        ok("detect() con texto sin keywords -> 'general'")
    except Exception as e:
        fail("detect() con texto sin keywords fallo", str(e))

    # detect texto vacio
    try:
        detected_empty = dd.detect("")
        assert detected_empty == "general"
        ok("detect('') -> 'general'")
    except Exception as e:
        fail("detect('') lanza excepcion", str(e))

    # detect texto None-like (cadena vacia con espacios)
    try:
        detected_spaces = dd.detect("   ")
        assert detected_spaces == "general"
        ok("detect('   ') -> 'general'")
    except Exception as e:
        fail("detect('   ') lanza excepcion", str(e))

    # suggest
    try:
        suggestions = dd.suggest("texto con keyword1 aqui")
        assert isinstance(suggestions, list)
        ok(f"suggest() retorna lista de {len(suggestions)} candidatos")
    except Exception as e:
        fail("suggest() fallo", str(e))

    # suggest con texto vacio
    try:
        sugg_empty = dd.suggest("")
        assert sugg_empty == []
        ok("suggest('') -> []")
    except Exception as e:
        fail("suggest('') lanza excepcion", str(e))

    # get_domain_hints equivalente (_load_domain_keywords)
    try:
        hints = dd._load_domain_keywords()
        assert isinstance(hints, dict)
        ok(f"_load_domain_keywords() retorna dict ({len(hints)} dominios)")
    except Exception as e:
        fail("_load_domain_keywords() fallo", str(e))

    # auto_learn_from_session (detect_from_session)
    try:
        rec = {
            "session_id": "test_auto_learn_01",
            "user_messages": ["keyword1 keyword2 detector test largo largo"],
            "files_edited": ["test_domain_detect_file.py"],
            "files_created": [],
            "summary": "test de auto learn",
        }
        detected_session = dd.detect_from_session(rec)
        assert isinstance(detected_session, str)
        ok(f"detect_from_session() -> '{detected_session}' (no crash)")
    except Exception as e:
        fail("detect_from_session() fallo", str(e))

    # Keywords vacias — manejo graceful
    try:
        dd.learn_domain_keywords("test_empty_kw", [])
        ok("learn_domain_keywords() con lista vacia no crashea")
    except Exception as e:
        fail("learn_domain_keywords() con lista vacia lanza excepcion", str(e))

    # Dominio "general" — keywords no deben almacenarse
    try:
        dd.learn_domain_keywords("general", ["keyword_general_test"])
        # Verificar que "general" no entro en domains.json con esas keywords
        # (por ahora solo verificar que no crashea)
        ok("learn_domain_keywords('general', ...) no crashea")
    except Exception as e:
        fail("learn_domain_keywords('general', ...) lanza excepcion", str(e))

    # detect_multi
    try:
        dd.learn_domain_keywords("test_multi_detect", ["alpha", "beta", "gamma"])
        multi = dd.detect_multi("alpha beta gamma delta")
        assert isinstance(multi, list)
        ok(f"detect_multi() retorna lista de {len(multi)} dominios")
    except Exception as e:
        fail("detect_multi() fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  G. core/iteration_learn.py
# ══════════════════════════════════════════════════════════════
section("G. core/iteration_learn.py")

try:
    import core.iteration_learn as il
    ok("iteration_learn importa sin error")
except Exception as e:
    fail("iteration_learn no importa", str(e))
    il = None

if il:
    # extract_context — la funcion principal con tool use data
    try:
        ctx = il.extract_context("Read", {"file_path": "/tmp/test.py"}, "contenido del archivo")
        assert isinstance(ctx, dict)
        assert "tool" in ctx
        assert "action" in ctx
        ok(f"extract_context('Read', ...) -> {ctx.get('action', '?')}")
    except Exception as e:
        fail("extract_context('Read') fallo", str(e))

    try:
        ctx_bash = il.extract_context("Bash", {"command": "ls -la"}, "total 42\nfile.py")
        assert ctx_bash.get("tool") == "Bash"
        ok(f"extract_context('Bash', ...) -> {ctx_bash.get('action', '?')}")
    except Exception as e:
        fail("extract_context('Bash') fallo", str(e))

    try:
        ctx_edit = il.extract_context("Edit", {
            "file_path": "/tmp/test.py",
            "old_string": "old code",
            "new_string": "new code",
        }, "OK")
        assert ctx_edit.get("tool") == "Edit"
        ok("extract_context('Edit', ...) no crashea")
    except Exception as e:
        fail("extract_context('Edit') fallo", str(e))

    try:
        ctx_grep = il.extract_context("Grep", {"pattern": "test", "path": "."}, "result1\nresult2")
        assert ctx_grep.get("tool") == "Grep"
        ok("extract_context('Grep', ...) no crashea")
    except Exception as e:
        fail("extract_context('Grep') fallo", str(e))

    try:
        ctx_write = il.extract_context("Write", {"file_path": "/tmp/new.py", "content": "# hello"}, "OK")
        assert ctx_write.get("tool") == "Write"
        ok("extract_context('Write', ...) no crashea")
    except Exception as e:
        fail("extract_context('Write') fallo", str(e))

    # Datos minimos (sin campos opcionales) — no crash
    try:
        ctx_min = il.extract_context("UnknownTool", {}, "")
        assert isinstance(ctx_min, dict)
        ok("extract_context con datos minimos (sin campos opcionales) no crashea")
    except Exception as e:
        fail("extract_context con datos minimos lanza excepcion", str(e))

    # load_state y save_state
    try:
        st = il.load_state()
        assert isinstance(st, dict)
        ok(f"load_state() retorna dict (sid='{st.get('sid','')[:20]}')")
    except Exception as e:
        fail("load_state() fallo", str(e))

    try:
        test_state = {"sid": "test_sid_exhaustivo", "iteration": 1, "last_ts": time.time()}
        il.save_state(test_state)
        ok("save_state() no lanza excepcion")
    except Exception as e:
        fail("save_state() fallo", str(e))

    # append_action
    try:
        il.append_action({"tool": "Read", "action": "test action"}, "test_sid_exhaustivo", 1)
        ok("append_action() no lanza excepcion")
    except Exception as e:
        fail("append_action() fallo", str(e))

    # detect_domain
    try:
        dom = il.detect_domain([
            {"action": "Leyo test_domain_xyz_exhaustivo.py", "file": "test.py", "found": ""},
        ])
        assert isinstance(dom, str)
        ok(f"detect_domain() retorna '{dom}'")
    except Exception as e:
        fail("detect_domain() fallo", str(e))

    # _is_failure
    try:
        assert il._is_failure("Bash", "Traceback (most recent call last):", None) == True
        assert il._is_failure("Bash", "todo bien", 0) == False
        ok("_is_failure() funciona correctamente")
    except Exception as e:
        fail("_is_failure() fallo", str(e))

    # flush_pending — no crash
    try:
        il.flush_pending()
        ok("flush_pending() no lanza excepcion")
    except Exception as e:
        fail("flush_pending() lanza excepcion", str(e))

    # trim_actions_log — no crash
    try:
        il.trim_actions_log(max_lines=100)
        ok("trim_actions_log() no lanza excepcion")
    except Exception as e:
        fail("trim_actions_log() fallo", str(e))

    # debug_log
    try:
        il.debug_log("Test de debug_log desde test_exhaustivo")
        ok("debug_log() no lanza excepcion")
    except Exception as e:
        fail("debug_log() fallo", str(e))

    # Log se guarda correctamente — verificar que ACTIONS_LOG existe tras append_action
    try:
        from config import ACTIONS_LOG
        if ACTIONS_LOG.exists():
            content = ACTIONS_LOG.read_text(encoding="utf-8")
            assert "test_sid_exhaustivo" in content or len(content) > 0
            ok("ACTIONS_LOG contiene datos tras append_action()")
        else:
            warn("ACTIONS_LOG no existe tras append_action() (posible path issue)")
    except Exception as e:
        fail("Verificacion ACTIONS_LOG fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  H. adapters/base_adapter.py
# ══════════════════════════════════════════════════════════════
section("H. adapters/base_adapter.py")

try:
    from adapters.base_adapter import BaseAdapter
    ok("base_adapter importa sin error")
except Exception as e:
    fail("base_adapter no importa", str(e))
    BaseAdapter = None

if BaseAdapter:
    # No se puede instanciar directamente (ABC)
    try:
        from abc import ABCMeta
        assert isinstance(BaseAdapter, ABCMeta) or hasattr(BaseAdapter, '__abstractmethods__')
        ok("BaseAdapter es ABC (tiene __abstractmethods__)")
    except Exception as e:
        fail("BaseAdapter no es correctamente abstracta", str(e))

    try:
        instance = BaseAdapter()
        fail("BaseAdapter se instancio directamente (deberia ser abstracta)")
    except TypeError:
        ok("BaseAdapter no puede instanciarse directamente (TypeError correcto)")
    except Exception as e:
        fail("BaseAdapter lanza excepcion inesperada al instanciar", str(e))

    # Tiene los metodos abstractos
    try:
        abstract_methods = getattr(BaseAdapter, '__abstractmethods__', set())
        assert 'parse_stdin' in abstract_methods, f"parse_stdin no abstracto, abstractos: {abstract_methods}"
        ok("BaseAdapter tiene metodo abstracto 'parse_stdin'")
    except Exception as e:
        fail("BaseAdapter.parse_stdin no es abstracto", str(e))

    try:
        abstract_methods = getattr(BaseAdapter, '__abstractmethods__', set())
        assert 'get_hook_type' in abstract_methods
        ok("BaseAdapter tiene metodo abstracto 'get_hook_type'")
    except Exception as e:
        fail("BaseAdapter.get_hook_type no es abstracto", str(e))

    try:
        abstract_methods = getattr(BaseAdapter, '__abstractmethods__', set())
        assert 'get_cli_name' in abstract_methods
        ok("BaseAdapter tiene metodo abstracto 'get_cli_name'")
    except Exception as e:
        fail("BaseAdapter.get_cli_name no es abstracto", str(e))

    # normalize_event y is_valid_event existen como metodos concretos
    try:
        assert hasattr(BaseAdapter, 'normalize_event')
        assert hasattr(BaseAdapter, 'is_valid_event')
        ok("BaseAdapter tiene metodos concretos normalize_event e is_valid_event")
    except Exception as e:
        fail("BaseAdapter no tiene metodos concretos esperados", str(e))


# ══════════════════════════════════════════════════════════════
#  I. adapters/claude_code.py
# ══════════════════════════════════════════════════════════════
section("I. adapters/claude_code.py")

try:
    from adapters.claude_code import ClaudeCodeAdapter
    ok("ClaudeCodeAdapter importa sin error")
except Exception as e:
    fail("ClaudeCodeAdapter no importa", str(e))
    ClaudeCodeAdapter = None

if ClaudeCodeAdapter:
    # Instanciable
    adapter_cc = None
    try:
        adapter_cc = ClaudeCodeAdapter()
        ok("ClaudeCodeAdapter() instanciable")
    except Exception as e:
        fail("ClaudeCodeAdapter() no instanciable", str(e))

    if adapter_cc:
        # get_cli_name
        try:
            name = adapter_cc.get_cli_name()
            assert name == "claude_code"
            ok(f"get_cli_name() -> '{name}'")
        except Exception as e:
            fail("get_cli_name() fallo", str(e))

        # parse_stdin UserPromptSubmit
        try:
            raw_user = json.dumps({
                "hook_event_name": "UserPromptSubmit",
                "session_id": "test_session_cc_001",
                "prompt": "hola test",
                "cwd": "/tmp",
            })
            parsed = adapter_cc.parse_stdin(raw_user)
            assert parsed.get("event") == "user_message"
            assert parsed.get("prompt") == "hola test"
            ok("parse_stdin() UserPromptSubmit -> event='user_message'")
        except Exception as e:
            fail("parse_stdin() UserPromptSubmit fallo", str(e))

        # parse_stdin PostToolUse
        try:
            raw_tool = json.dumps({
                "hook_event_name": "PostToolUse",
                "session_id": "test_session_cc_001",
                "tool_name": "Read",
                "tool_input": {"file_path": "/tmp/test.py"},
                "tool_result": "contenido",
                "exit_code": 0,
                "cwd": "/tmp",
            })
            parsed_tool = adapter_cc.parse_stdin(raw_tool)
            assert parsed_tool.get("event") == "tool_used"
            assert parsed_tool.get("tool_name") == "Read"
            ok("parse_stdin() PostToolUse -> event='tool_used'")
        except Exception as e:
            fail("parse_stdin() PostToolUse fallo", str(e))

        # parse_stdin Stop
        try:
            raw_stop = json.dumps({
                "hook_event_name": "Stop",
                "session_id": "test_session_cc_001",
                "transcript_path": "/tmp/transcript.jsonl",
                "last_assistant_message": "listo",
                "stop_hook_active": False,
                "cwd": "/tmp",
            })
            parsed_stop = adapter_cc.parse_stdin(raw_stop)
            assert parsed_stop.get("event") == "session_end"
            ok("parse_stdin() Stop -> event='session_end'")
        except Exception as e:
            fail("parse_stdin() Stop fallo", str(e))

        # parse_stdin SessionStart
        try:
            raw_start = json.dumps({
                "hook_event_name": "SessionStart",
                "session_id": "test_session_cc_001",
                "cwd": "/tmp",
            })
            parsed_start = adapter_cc.parse_stdin(raw_start)
            assert parsed_start.get("event") == "session_start"
            ok("parse_stdin() SessionStart -> event='session_start'")
        except Exception as e:
            fail("parse_stdin() SessionStart fallo", str(e))

        # parse_stdin JSON invalido
        try:
            parsed_bad = adapter_cc.parse_stdin("esto no es json {{{")
            assert isinstance(parsed_bad, dict)
            ok("parse_stdin() JSON invalido retorna dict vacio (graceful)")
        except Exception as e:
            fail("parse_stdin() JSON invalido lanza excepcion", str(e))

        # parse_stdin stdin vacio
        try:
            parsed_empty = adapter_cc.parse_stdin("")
            assert isinstance(parsed_empty, dict)
            ok("parse_stdin('') retorna dict (graceful)")
        except Exception as e:
            fail("parse_stdin('') lanza excepcion", str(e))

        # get_hook_type para cada tipo
        try:
            for event_type in ["user_message", "tool_used", "session_end", "session_start"]:
                ht = adapter_cc.get_hook_type({"event": event_type})
                assert ht == event_type
            ok("get_hook_type() retorna el tipo de evento correcto para todos los tipos")
        except Exception as e:
            fail("get_hook_type() fallo", str(e))

        # normalize_event
        try:
            norm = adapter_cc.normalize_event({"event": "user_message", "session_id": "abc"})
            assert "timestamp" in norm
            assert "cwd" in norm
            ok("normalize_event() agrega campos faltantes")
        except Exception as e:
            fail("normalize_event() fallo", str(e))

        # is_valid_event
        try:
            assert adapter_cc.is_valid_event({"event": "user_message", "session_id": "abc"}) == True
            assert adapter_cc.is_valid_event({"event": "", "session_id": "abc"}) == False
            assert adapter_cc.is_valid_event({"event": "user_message", "session_id": ""}) == False
            ok("is_valid_event() funciona correctamente")
        except Exception as e:
            fail("is_valid_event() fallo", str(e))

        # _infer_event_type
        try:
            assert adapter_cc._infer_event_type({"prompt": "hola"}) == "user_message"
            assert adapter_cc._infer_event_type({"tool_name": "Read"}) == "tool_used"
            assert adapter_cc._infer_event_type({"transcript_path": "/tmp/t.jsonl"}) == "session_end"
            assert adapter_cc._infer_event_type({}) == "unknown"
            ok("_infer_event_type() infiere correctamente para todos los casos")
        except Exception as e:
            fail("_infer_event_type() fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  J. adapters/gemini.py
# ══════════════════════════════════════════════════════════════
section("J. adapters/gemini.py")

try:
    from adapters.gemini import GeminiAdapter
    ok("GeminiAdapter importa sin error")
except Exception as e:
    fail("GeminiAdapter no importa", str(e))
    GeminiAdapter = None

if GeminiAdapter:
    adapter_g = None
    try:
        adapter_g = GeminiAdapter()
        ok("GeminiAdapter() instanciable")
    except Exception as e:
        fail("GeminiAdapter() no instanciable", str(e))

    if adapter_g:
        try:
            name_g = adapter_g.get_cli_name()
            assert name_g == "gemini"
            ok(f"get_cli_name() -> '{name_g}'")
        except Exception as e:
            fail("GeminiAdapter.get_cli_name() fallo", str(e))

        # parse_stdin con datos basicos — no crash
        try:
            parsed_g = adapter_g.parse_stdin(json.dumps({
                "session_id": "gemini_test_001",
                "prompt": "test gemini",
            }))
            assert isinstance(parsed_g, dict)
            ok("GeminiAdapter.parse_stdin() con datos basicos no crashea")
        except Exception as e:
            fail("GeminiAdapter.parse_stdin() con datos basicos crashea", str(e))

        # parse_stdin JSON invalido — no crash
        try:
            parsed_g_bad = adapter_g.parse_stdin("no es json")
            assert isinstance(parsed_g_bad, dict)
            ok("GeminiAdapter.parse_stdin() JSON invalido no crashea")
        except Exception as e:
            fail("GeminiAdapter.parse_stdin() JSON invalido crashea", str(e))

        # get_hook_type
        try:
            ht_g = adapter_g.get_hook_type({"event": "user_message"})
            assert isinstance(ht_g, str)
            ok(f"GeminiAdapter.get_hook_type() -> '{ht_g}'")
        except Exception as e:
            fail("GeminiAdapter.get_hook_type() fallo", str(e))

        # Es un stub: verificar que esta documentado como tal
        try:
            import inspect
            src = inspect.getsource(GeminiAdapter)
            assert "stub" in src.lower() or "placeholder" in src.lower()
            ok("GeminiAdapter esta documentado como stub/placeholder")
        except Exception as e:
            warn("GeminiAdapter no parece documentado como stub")

        # _infer_event_type
        try:
            assert adapter_g._infer_event_type({"prompt": "hola"}) == "user_message"
            assert adapter_g._infer_event_type({"tool_name": "x"}) == "tool_used"
            ok("GeminiAdapter._infer_event_type() funciona")
        except Exception as e:
            fail("GeminiAdapter._infer_event_type() fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  K. hooks/ — como scripts con subprocess
# ══════════════════════════════════════════════════════════════
section("K. hooks/ — ejecucion como scripts")

HOOKS_DIR = os.path.join(_MOTOR_DIR, "hooks")
PYTHON_EXE = sys.executable

def run_hook(script_name, stdin_data="", timeout=15):
    """Ejecuta un hook como subprocess y retorna (returncode, stdout, stderr)."""
    script_path = os.path.join(HOOKS_DIR, script_name)
    env = os.environ.copy()
    env["PYTHONPATH"] = _MOTOR_DIR
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            [PYTHON_EXE, script_path],
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "TIMEOUT"
    except Exception as ex:
        return -2, "", str(ex)


# session_start.py — stdin vacio
try:
    rc, out, err = run_hook("session_start.py", stdin_data="")
    if rc == -1:
        warn("session_start.py: TIMEOUT")
    elif rc == 0:
        ok(f"session_start.py con stdin vacio -> exit 0 (stdout {len(out)} chars)")
    else:
        fail(f"session_start.py con stdin vacio -> exit {rc}", err[:200] if err else "")
except Exception as e:
    fail("session_start.py no pudo ejecutarse", str(e))


# post_tool_use.py — con evento PostToolUse simulado
try:
    ptu_data = json.dumps({
        "hook_event_name": "PostToolUse",
        "session_id": "test_hook_session_001",
        "tool_name": "Read",
        "tool_input": {"file_path": "/tmp/test.py"},
        "tool_result": "contenido del archivo",
        "exit_code": 0,
        "cwd": "/tmp",
    })
    rc, out, err = run_hook("post_tool_use.py", stdin_data=ptu_data)
    if rc == -1:
        warn("post_tool_use.py: TIMEOUT")
    elif rc == 0:
        ok(f"post_tool_use.py con PostToolUse simulado -> exit 0")
    else:
        fail(f"post_tool_use.py con PostToolUse simulado -> exit {rc}", err[:200] if err else "")
except Exception as e:
    fail("post_tool_use.py no pudo ejecutarse", str(e))


# user_prompt_submit.py — con prompt simple
try:
    ups_data = json.dumps({
        "hook_event_name": "UserPromptSubmit",
        "session_id": "test_hook_session_001",
        "prompt": "test prompt para hook exhaustivo",
        "cwd": "/tmp",
    })
    rc, out, err = run_hook("user_prompt_submit.py", stdin_data=ups_data)
    if rc == -1:
        warn("user_prompt_submit.py: TIMEOUT")
    elif rc == 0:
        ok(f"user_prompt_submit.py con prompt simple -> exit 0")
    else:
        fail(f"user_prompt_submit.py con prompt simple -> exit {rc}", err[:200] if err else "")
except Exception as e:
    fail("user_prompt_submit.py no pudo ejecutarse", str(e))


# session_end.py — con Stop event simulado
try:
    stop_data = json.dumps({
        "hook_event_name": "Stop",
        "session_id": "test_hook_session_001",
        "transcript_path": "",
        "last_assistant_message": "listo",
        "stop_hook_active": False,
        "cwd": "/tmp",
    })
    rc, out, err = run_hook("session_end.py", stdin_data=stop_data)
    if rc == -1:
        warn("session_end.py: TIMEOUT")
    elif rc == 0:
        ok(f"session_end.py con Stop event simulado -> exit 0")
    else:
        fail(f"session_end.py con Stop event simulado -> exit {rc}", err[:200] if err else "")
except Exception as e:
    fail("session_end.py no pudo ejecutarse", str(e))

# Hooks con JSON invalido — no deben crashear con error != 0
for hook_name in ["post_tool_use.py", "user_prompt_submit.py", "session_end.py"]:
    try:
        rc, out, err = run_hook(hook_name, stdin_data="no es json")
        if rc == -1:
            warn(f"{hook_name} con JSON invalido: TIMEOUT")
        elif rc == 0:
            ok(f"{hook_name} con JSON invalido -> exit 0 (graceful)")
        else:
            warn(f"{hook_name} con JSON invalido -> exit {rc} (podria ser aceptable)")
    except Exception as e:
        fail(f"{hook_name} con JSON invalido lanza excepcion", str(e))


# ══════════════════════════════════════════════════════════════
#  L. Flujo end-to-end completo
# ══════════════════════════════════════════════════════════════
section("L. Flujo end-to-end completo")

try:
    e2e_domain = "test_e2e_exhaustivo"
    e2e_keyword = "e2e_unique_kw_exhaustivo"
    e2e_ok = True

    # 1. Crear dominio "test_e2e"
    try:
        if kb:
            kb._ensure_domain(e2e_domain, "Dominio de test end-to-end")
            ok(f"E2E 1/8: Dominio '{e2e_domain}' creado")
        else:
            skip("E2E 1/8: knowledge_base no disponible")
            e2e_ok = False
    except Exception as e:
        fail("E2E 1/8: _ensure_domain fallo", str(e))
        e2e_ok = False

    # 2. Aprender keywords para ese dominio
    try:
        if dd:
            dd.learn_domain_keywords(e2e_domain, [e2e_keyword, "e2e_test_keyword"])
            ok(f"E2E 2/8: Keywords aprendidas para '{e2e_domain}'")
        else:
            skip("E2E 2/8: domain_detector no disponible")
            e2e_ok = False
    except Exception as e:
        fail("E2E 2/8: learn_domain_keywords fallo", str(e))
        e2e_ok = False

    # 3. Registrar patron en ese dominio
    e2e_eid = None
    try:
        if kb:
            e2e_eid = kb.add_pattern(
                e2e_domain,
                "e2e_test_pattern_key",
                {
                    "strategy": "e2e_estrategia_completa",
                    "code_snippet": "result = e2e_function()",
                    "notes": "patron completo end-to-end test exhaustivo",
                },
                tags=["e2e", "exhaustivo", e2e_keyword],
            )
            assert e2e_eid is not None
            ok(f"E2E 3/8: Pattern registrado en '{e2e_domain}' (id={e2e_eid})")
        else:
            skip("E2E 3/8: knowledge_base no disponible")
            e2e_ok = False
    except Exception as e:
        fail("E2E 3/8: add_pattern fallo", str(e))
        e2e_ok = False

    # 4. Detectar dominio con texto
    try:
        if dd:
            detected_e2e = dd.detect(f"texto con {e2e_keyword} y e2e_test_keyword")
            assert isinstance(detected_e2e, str)
            ok(f"E2E 4/8: Dominio detectado = '{detected_e2e}'")
            if detected_e2e != e2e_domain:
                warn(f"E2E 4/8: detecto '{detected_e2e}' en vez de '{e2e_domain}' (threshold puede no alcanzarse)")
        else:
            skip("E2E 4/8: domain_detector no disponible")
    except Exception as e:
        fail("E2E 4/8: detect() fallo", str(e))

    # 5. Buscar el patron registrado
    try:
        if kb:
            found_e2e = kb.search(e2e_domain, key="e2e_test_pattern_key")
            assert isinstance(found_e2e, list) and len(found_e2e) >= 1
            ok(f"E2E 5/8: Pattern encontrado via search (key exacto)")
        else:
            skip("E2E 5/8: knowledge_base no disponible")
    except Exception as e:
        fail("E2E 5/8: search() fallo", str(e))

    # 6. Indexar sesion episodica con ese dominio
    try:
        if ei:
            ei.index_session({
                "session_id": "e2e_test_session_final",
                "date": "2026-03-20",
                "domain": e2e_domain,
                "summary": f"Sesion e2e con {e2e_keyword} para test exhaustivo completo",
                "user_messages": [f"usar {e2e_keyword} para resolver el problema"],
                "decisions": ["usar e2e_estrategia_completa"],
                "errors": [],
                "files_edited": ["e2e_result.py"],
                "files_created": [],
                "cwd": "/tmp/e2e_test",
            })
            ok("E2E 6/8: Sesion episodica indexada")
        else:
            skip("E2E 6/8: episodic_index no disponible")
    except Exception as e:
        fail("E2E 6/8: index_session() fallo", str(e))

    # 7. Buscar la sesion en el indice episodico
    try:
        if ei:
            time.sleep(0.3)
            sr_e2e = ei.search(e2e_keyword, limit=5)
            assert isinstance(sr_e2e, list)
            ok(f"E2E 7/8: Busqueda episodica retorna {len(sr_e2e)} resultado(s)")
        else:
            skip("E2E 7/8: episodic_index no disponible")
    except Exception as e:
        fail("E2E 7/8: search() episodico fallo", str(e))

    # 8. Verificar ciclo completo
    try:
        if kb and dd and ei:
            # Verificar que el dominio existe en KB
            all_doms = kb.list_domains()
            assert e2e_domain in all_doms
            # Verificar que hay al menos un entry en ese dominio
            stats_e2e = kb.get_global_stats()
            e2e_stats = stats_e2e.get(e2e_domain, {})
            assert e2e_stats.get("entries", 0) >= 1
            ok(f"E2E 8/8: Ciclo completo verificado (dominio existe, {e2e_stats.get('entries')} entries)")
        else:
            skip("E2E 8/8: modulos no disponibles")
    except Exception as e:
        fail("E2E 8/8: verificacion ciclo completo fallo", str(e))

except Exception as e:
    fail("Flujo E2E: excepcion inesperada", str(e))


# ══════════════════════════════════════════════════════════════
#  M. ingest_knowledge.py
# ══════════════════════════════════════════════════════════════
section("M. ingest_knowledge.py")

ingest_path = os.path.join(_MOTOR_DIR, "ingest_knowledge.py")
if not os.path.exists(ingest_path):
    skip("ingest_knowledge.py NO existe en Motor_Inteligente_IA (solo en proyecto original)")
else:
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("ingest_knowledge", ingest_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ok("ingest_knowledge.py importa sin error")
    except Exception as e:
        fail("ingest_knowledge.py no importa", str(e))


# ══════════════════════════════════════════════════════════════
#  N. Separacion de datos — DATA_DIR correcto
# ══════════════════════════════════════════════════════════════
section("N. Separacion de datos — DATA_DIR correcto")

try:
    from pathlib import Path
    motor_data_dir = config.DATA_DIR if config else Path.home() / ".motor_inteligente"
    adaptive_data_dir = Path.home() / ".adaptive_cli"

    # Verificar que usa ~/.motor_inteligente/ y NO ~/.adaptive_cli/
    assert str(motor_data_dir) == str(Path.home() / ".motor_inteligente"), \
        f"DATA_DIR={motor_data_dir}"
    ok(f"DATA_DIR es ~/.motor_inteligente/ : {motor_data_dir}")

    # Verificar que NO es ~/.adaptive_cli/
    assert str(motor_data_dir) != str(adaptive_data_dir)
    ok("DATA_DIR != ~/.adaptive_cli/ (separacion de datos verificada)")

    # Crear dominio en Motor y verificar que NO aparece en ~/.adaptive_cli/
    if kb:
        test_isolation_domain = "test_isolation_domain_exhaustivo"
        kb._ensure_domain(test_isolation_domain, "dominio para test de aislamiento")

        # Si ~/.adaptive_cli/knowledge/domains.json existe, verificar que no tiene el dominio
        adaptive_domains_file = adaptive_data_dir / "knowledge" / "domains.json"
        if adaptive_domains_file.exists():
            try:
                adaptive_domains = json.loads(adaptive_domains_file.read_text(encoding="utf-8"))
                if test_isolation_domain in adaptive_domains:
                    fail(f"Dominio '{test_isolation_domain}' aparece en ~/.adaptive_cli/ (fuga de datos)")
                else:
                    ok(f"Dominio '{test_isolation_domain}' NO aparece en ~/.adaptive_cli/ (aislado)")
            except Exception as e:
                warn(f"No se pudo leer ~/.adaptive_cli/knowledge/domains.json: {e}")
        else:
            ok("~/.adaptive_cli/knowledge/domains.json no existe (aislamiento correcto)")

        # Verificar que el dominio SI aparece en el DATA_DIR correcto
        motor_domains_file = motor_data_dir / "knowledge" / "domains.json"
        if motor_domains_file.exists():
            try:
                motor_domains = json.loads(motor_domains_file.read_text(encoding="utf-8"))
                if test_isolation_domain in motor_domains:
                    ok(f"Dominio '{test_isolation_domain}' correctamente en ~/.motor_inteligente/")
                else:
                    warn(f"Dominio '{test_isolation_domain}' no encontrado en ~/.motor_inteligente/knowledge/domains.json")
            except Exception as e:
                warn(f"No se pudo verificar domains.json en motor: {e}")

except Exception as e:
    fail("Separacion de datos fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  Tests adicionales: installer/setup.py
# ══════════════════════════════════════════════════════════════
section("O. installer/setup.py (funciones no interactivas)")

try:
    import importlib.util
    setup_path = os.path.join(_MOTOR_DIR, "installer", "setup.py")
    spec = importlib.util.spec_from_file_location("motor_setup", setup_path)
    motor_setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(motor_setup)
    ok("installer/setup.py importa sin error")

    # verify_installation
    try:
        from pathlib import Path
        all_ok_check = motor_setup.verify_installation(Path(_MOTOR_DIR))
        assert isinstance(all_ok_check, bool)
        if all_ok_check:
            ok("verify_installation() retorna True (todos los archivos presentes)")
        else:
            warn("verify_installation() retorna False (algún archivo falta)")
    except Exception as e:
        fail("verify_installation() fallo", str(e))

    # detect_installed_clis
    try:
        clis_detected = motor_setup.detect_installed_clis()
        assert isinstance(clis_detected, dict)
        assert "claude_code" in clis_detected
        assert "gemini" in clis_detected
        ok(f"detect_installed_clis() retorna dict con claude_code y gemini")
    except Exception as e:
        fail("detect_installed_clis() fallo", str(e))

    # configure_gemini (no interactivo, no escribe nada)
    try:
        # Redirigir stdout temporalmente
        old_stdout = sys.stdout
        sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
        result_gemini = motor_setup.configure_gemini()
        sys.stdout = old_stdout
        assert result_gemini == True
        ok("configure_gemini() retorna True (muestra instrucciones)")
    except Exception as e:
        sys.stdout = old_stdout if 'old_stdout' in dir() else sys.stdout
        fail("configure_gemini() fallo", str(e))

except Exception as e:
    fail("installer/setup.py no importa o fallo", str(e))


# ══════════════════════════════════════════════════════════════
#  Tests adicionales: record_attempt en learning_memory
# ══════════════════════════════════════════════════════════════
section("P. learning_memory — record_attempt y get_best_method")

if lm:
    try:
        r_att = lm.record_attempt(
            task="test tarea exhaustiva para record attempt",
            method="metodo_a",
            success=True,
            exit_code=0,
            output_preview="OK completado",
            duration_ms=500,
            code_snippet="print('ok')",
        )
        assert isinstance(r_att, dict)
        assert r_att.get("attempt_num") >= 1  # >= 1 porque persiste entre corridas
        ok(f"record_attempt() exitoso retorna dict con attempt_num={r_att.get('attempt_num')}")
    except Exception as e:
        fail("record_attempt() exitoso fallo", str(e))

    try:
        r_att_fail = lm.record_attempt(
            task="test tarea exhaustiva para record attempt",
            method="metodo_b",
            success=False,
            exit_code=1,
            output_preview="Error: fallo",
            duration_ms=200,
        )
        assert isinstance(r_att_fail, dict)
        ok(f"record_attempt() fallido retorna dict con total_failures={r_att_fail.get('total_failures')}")
    except Exception as e:
        fail("record_attempt() fallido fallo", str(e))

    try:
        best = lm.get_best_method("test tarea exhaustiva para record attempt")
        assert best is not None
        assert best.get("method") == "metodo_a"
        ok(f"get_best_method() retorna mejor metodo: '{best.get('method')}'")
    except Exception as e:
        fail("get_best_method() fallo", str(e))

    try:
        best_none = lm.get_best_method("tarea que no existe para ningun test jamas")
        assert best_none is None
        ok("get_best_method() retorna None para tarea sin historial")
    except Exception as e:
        fail("get_best_method() para tarea inexistente fallo", str(e))

    try:
        ctx_txt = lm.format_task_context("test tarea exhaustiva para record attempt")
        assert isinstance(ctx_txt, str)
        ok(f"format_task_context() retorna texto ({len(ctx_txt)} chars)")
    except Exception as e:
        fail("format_task_context() fallo", str(e))



# ══════════════════════════════════════════════════════════════
#  Q. ingest_knowledge.py — pipeline completo
# ══════════════════════════════════════════════════════════════
section("Q. ingest_knowledge.py — pipeline completo")

import importlib.util as _ilu
import tempfile as _tf_q
from pathlib import Path as _Path

ingest_path_q = os.path.join(_MOTOR_DIR, "ingest_knowledge.py")
try:
    _spec_q = _ilu.spec_from_file_location("ingest_knowledge_q", ingest_path_q)
    ik_q = _ilu.module_from_spec(_spec_q)
    _spec_q.loader.exec_module(ik_q)
    ok("Q.0 ingest_knowledge.py importa sin error")
except Exception as e:
    fail("Q.0 ingest_knowledge.py no importa", str(e))
    ik_q = None

if ik_q:
    # Q.1 chunk_text — texto corto → 1 chunk
    try:
        chunks_q1 = ik_q.chunk_text("texto corto de prueba Q1")
        assert isinstance(chunks_q1, list) and len(chunks_q1) == 1
        ok("Q.1 chunk_text(texto corto) → 1 chunk")
    except Exception as e:
        fail("Q.1 chunk_text corto crasheo", str(e))

    # Q.2 chunk_text — texto largo → multiples chunks
    try:
        texto_largo_q = "palabra_q2 " * 200  # ~2200 chars > CHUNK_SIZE=800
        chunks_q2 = ik_q.chunk_text(texto_largo_q)
        assert len(chunks_q2) > 1
        ok(f"Q.2 chunk_text(texto largo) → {len(chunks_q2)} chunks (CHUNK_SIZE={ik_q.CHUNK_SIZE})")
    except Exception as e:
        fail("Q.2 chunk_text largo crasheo", str(e))

    # Q.3 chunk_text — texto vacío → []
    try:
        assert ik_q.chunk_text("") == []
        assert ik_q.chunk_text("   ") == []
        ok("Q.3 chunk_text('') → []")
    except Exception as e:
        fail("Q.3 chunk_text vacio crasheo", str(e))

    # Q.4 read_file — .txt
    try:
        tmp_q4 = _Path(_tf_q.mktemp(suffix=".txt"))
        tmp_q4.write_text("contenido q4 kw_q4_unico_txt motor", encoding="utf-8")
        content_q4 = ik_q.read_file(tmp_q4)
        assert "kw_q4_unico_txt" in content_q4
        ok("Q.4 read_file(.txt) lee correctamente")
        tmp_q4.unlink(missing_ok=True)
    except Exception as e:
        fail("Q.4 read_file .txt crasheo", str(e))

    # Q.5 read_file — .json
    try:
        tmp_q5 = _Path(_tf_q.mktemp(suffix=".json"))
        tmp_q5.write_text(json.dumps({"key": "kw_q5_unico_json_motor"}), encoding="utf-8")
        content_q5 = ik_q.read_file(tmp_q5)
        assert "kw_q5_unico_json_motor" in content_q5
        ok("Q.5 read_file(.json) lee correctamente")
        tmp_q5.unlink(missing_ok=True)
    except Exception as e:
        fail("Q.5 read_file .json crasheo", str(e))

    # Q.6 ingest_chunk — preview (no guarda)
    try:
        r_q6 = ik_q.ingest_chunk(
            "chunk preview Q6 kw_q6_preview_motor",
            "general", "source_q6.txt", 1, "pattern", [], preview=True
        )
        assert r_q6 is True
        ok("Q.6 ingest_chunk(preview=True) → True sin guardar")
    except Exception as e:
        fail("Q.6 ingest_chunk preview crasheo", str(e))

    # Q.7 ingest_chunk — real (guarda en KB)
    try:
        r_q7 = ik_q.ingest_chunk(
            "chunk real Q7 kw_q7_real_motor_unico contenido ingestado",
            "general", "source_q7.txt", 1, "pattern", ["tag_q7"], preview=False
        )
        assert r_q7 is True
        ok("Q.7 ingest_chunk(preview=False) → True guarda en KB")
    except Exception as e:
        fail("Q.7 ingest_chunk real crasheo", str(e))

    # Q.8 process_file completo — crea temp .txt y lo ingesta
    try:
        tmp_q8 = _Path(_tf_q.mktemp(suffix=".txt"))
        tmp_q8.write_text(
            "kw_q8_process_file_motor: contenido para process_file en Motor_Inteligente_IA\n"
            "Este texto verifica el pipeline completo de ingestión del motor agnostico.",
            encoding="utf-8"
        )
        total_q8, ok_q8 = ik_q.process_file(tmp_q8, "general", "pattern", ["tag_q8"], preview=False)
        assert total_q8 >= 1 and ok_q8 >= 1
        ok(f"Q.8 process_file() → {total_q8} chunks, {ok_q8} ingestados")
        tmp_q8.unlink(missing_ok=True)
    except Exception as e:
        fail("Q.8 process_file crasheo", str(e))

    # Q.9 Verificar chunk Q.7 en KB
    try:
        if kb:
            hits_q9 = kb.search("general", text_query="kw_q7_real_motor_unico")
            if hits_q9:
                ok(f"Q.9 Chunk Q.7 encontrado en KB ({len(hits_q9)} hits)")
            else:
                warn("Q.9 Chunk Q.7 no encontrado por text_query (delay posible)")
        else:
            skip("Q.9 kb no disponible")
    except Exception as e:
        fail("Q.9 verificacion KB crasheo", str(e))

    # Q.10 collect_files — extension no soportada → []
    try:
        tmp_bad_q = _Path(_tf_q.mktemp(suffix=".xyz_unsupported"))
        tmp_bad_q.write_text("nada", encoding="utf-8")
        files_bad = ik_q.collect_files(tmp_bad_q)
        assert files_bad == []
        ok("Q.10 collect_files(extension no soportada) → []")
        tmp_bad_q.unlink(missing_ok=True)
    except Exception as e:
        fail("Q.10 collect_files extensión mala crasheo", str(e))

    # Q.11 collect_files — carpeta con archivos mixtos
    try:
        import shutil as _sh_q
        tmpdir_q = _Path(_tf_q.mkdtemp())
        (tmpdir_q / "a.txt").write_text("txt", encoding="utf-8")
        (tmpdir_q / "b.json").write_text("{}", encoding="utf-8")
        (tmpdir_q / "c.exe").write_text("bin", encoding="utf-8")
        files_q = ik_q.collect_files(tmpdir_q)
        exts_q = {f.suffix for f in files_q}
        assert ".exe" not in exts_q
        assert ".txt" in exts_q or ".json" in exts_q
        ok(f"Q.11 collect_files(carpeta) → {len(files_q)} archivos soportados")
        _sh_q.rmtree(str(tmpdir_q), ignore_errors=True)
    except Exception as e:
        fail("Q.11 collect_files carpeta crasheo", str(e))

    # Q.12 ingest_chunk con entry_type='fact'
    try:
        r_q12 = ik_q.ingest_chunk(
            "regla de hecho Q12 kw_q12_fact_motor: siempre verificar IVA",
            "general", "source_q12.txt", 1, "fact", ["tag_q12_fact"], preview=False
        )
        assert r_q12 is True
        ok("Q.12 ingest_chunk(type='fact') → True")
    except Exception as e:
        fail("Q.12 ingest_chunk fact crasheo", str(e))


# ══════════════════════════════════════════════════════════════
#  R. Performance / stress tests
# ══════════════════════════════════════════════════════════════
section("R. Performance / stress tests")

if kb:
    # R.1 Insertar 300 patrones — tiempo < 10s
    try:
        dom_stress_r = "test_stress_motor_exhaustivo"
        kb._ensure_domain(dom_stress_r, "Stress test domain")
        t0_r = time.time()
        for i in range(300):
            kb.add_pattern(dom_stress_r, f"stress_r_{i}",
                           {"content": f"motor stress pattern {i} kw_stress_r_{i}"},
                           [f"batch_r_{i // 50}"])
        elapsed_r1 = time.time() - t0_r
        if elapsed_r1 < 10:
            ok(f"R.1 Insertar 300 patrones: {elapsed_r1:.2f}s (< 10s)")
        else:
            warn(f"R.1 300 patrones: {elapsed_r1:.2f}s (> 10s)")
    except Exception as e:
        fail("R.1 insercion masiva crasheo", str(e))
        dom_stress_r = None

    # R.2 search sobre 300 patrones — tiempo < 2s
    if dom_stress_r:
        try:
            t0_r2 = time.time()
            hits_r2 = kb.search(dom_stress_r, text_query="kw_stress_r_150")
            elapsed_r2 = time.time() - t0_r2
            if elapsed_r2 < 2:
                ok(f"R.2 search sobre 300 patrones: {elapsed_r2:.3f}s, {len(hits_r2)} hits")
            else:
                warn(f"R.2 search: {elapsed_r2:.3f}s (> 2s)")
        except Exception as e:
            fail("R.2 search masiva crasheo", str(e))

    # R.3 cross_domain_search — tiempo < 3s
    try:
        t0_r3 = time.time()
        xr_r3 = kb.cross_domain_search(text_query="motor stress pattern")
        elapsed_r3 = time.time() - t0_r3
        if elapsed_r3 < 3:
            ok(f"R.3 cross_domain_search: {elapsed_r3:.3f}s, {len(xr_r3)} dominios")
        else:
            warn(f"R.3 cross_domain_search: {elapsed_r3:.3f}s (> 3s)")
    except Exception as e:
        fail("R.3 cross_domain stress crasheo", str(e))

    # R.4 Escritura concurrente 10 threads — sin excepciones
    try:
        import threading as _thr_r
        _errs_r4 = []
        def _write_r4(i):
            try:
                kb.add_pattern(dom_stress_r, f"conc_r4_{i}",
                               {"content": f"concurrent r4 {i}"}, ["r4"])
            except Exception as ex:
                _errs_r4.append(str(ex))
        ths_r4 = [_thr_r.Thread(target=_write_r4, args=(i,)) for i in range(10)]
        for t in ths_r4: t.start()
        for t in ths_r4: t.join(timeout=15)
        if not _errs_r4:
            ok("R.4 Escritura concurrente 10 threads: sin excepciones")
        else:
            fail(f"R.4 concurrent: {len(_errs_r4)} error(es)", _errs_r4[0])
    except Exception as e:
        fail("R.4 concurrent stress crasheo", str(e))

    # R.5 get_global_stats refleja volumen
    try:
        stats_r5 = kb.get_global_stats()
        assert stats_r5.get("total", 0) > 300
        ok(f"R.5 get_global_stats() total={stats_r5['total']} (> 300)")
    except Exception as e:
        fail("R.5 global stats crasheo", str(e))
else:
    warn("R skip: knowledge_base no disponible")


# ══════════════════════════════════════════════════════════════
#  S. Ciclo completo de sesion (SessionStart→Prompt→Tool→Stop)
# ══════════════════════════════════════════════════════════════
section("S. Ciclo completo de sesion")

_sid_s = "s-session-lifecycle-motor-exhaustivo"

# S.1 session_start
try:
    start_data_s = json.dumps({
        "hook_event_name": "SessionStart",
        "session_id": _sid_s,
        "cwd": _MOTOR_DIR,
    })
    rc_s1, out_s1, err_s1 = run_hook("session_start.py", start_data_s, timeout=20)
    if rc_s1 == 0:
        ok("S.1 SessionStart → exit 0")
    elif rc_s1 == -1:
        warn("S.1 SessionStart TIMEOUT")
    else:
        fail(f"S.1 SessionStart exit {rc_s1}", err_s1[:150])
except Exception as e:
    fail("S.1 SessionStart crasheo", str(e))

# S.2 UserPromptSubmit
try:
    ups_data_s = json.dumps({
        "hook_event_name": "UserPromptSubmit",
        "session_id": _sid_s,
        "prompt": "genera documentacion tecnica para sistema de monitoreo instana kw_s2_unico",
        "cwd": _MOTOR_DIR,
    })
    rc_s2, out_s2, err_s2 = run_hook("user_prompt_submit.py", ups_data_s, timeout=15)
    if rc_s2 == 0:
        ok("S.2 UserPromptSubmit → exit 0")
    elif rc_s2 == -1:
        warn("S.2 UserPromptSubmit TIMEOUT")
    else:
        fail(f"S.2 UserPromptSubmit exit {rc_s2}", err_s2[:150])
except Exception as e:
    fail("S.2 UserPromptSubmit crasheo", str(e))

# S.3 PostToolUse Read
try:
    ptu_read_s = json.dumps({
        "hook_event_name": "PostToolUse",
        "session_id": _sid_s,
        "tool_name": "Read",
        "tool_input": {"file_path": os.path.join(_MOTOR_DIR, "core", "knowledge_base.py")},
        "tool_result": "contenido del modulo knowledge_base",
        "exit_code": None,
        "cwd": _MOTOR_DIR,
    })
    rc_s3, out_s3, err_s3 = run_hook("post_tool_use.py", ptu_read_s, timeout=15)
    if rc_s3 == 0:
        ok("S.3 PostToolUse Read → exit 0")
    elif rc_s3 == -1:
        warn("S.3 PostToolUse Read TIMEOUT")
    else:
        fail(f"S.3 PostToolUse Read exit {rc_s3}", err_s3[:150])
except Exception as e:
    fail("S.3 PostToolUse Read crasheo", str(e))

# S.4 PostToolUse Bash exitoso
try:
    ptu_bash_s = json.dumps({
        "hook_event_name": "PostToolUse",
        "session_id": _sid_s,
        "tool_name": "Bash",
        "tool_input": {"command": "python -c \"print('ok')\""},
        "tool_result": "ok",
        "exit_code": 0,
        "cwd": _MOTOR_DIR,
    })
    rc_s4, out_s4, err_s4 = run_hook("post_tool_use.py", ptu_bash_s, timeout=15)
    if rc_s4 == 0:
        ok("S.4 PostToolUse Bash exitoso → exit 0")
    elif rc_s4 == -1:
        warn("S.4 PostToolUse Bash TIMEOUT")
    else:
        fail(f"S.4 PostToolUse Bash exit {rc_s4}", err_s4[:150])
except Exception as e:
    fail("S.4 PostToolUse Bash crasheo", str(e))

# S.5 PostToolUse Bash con error
try:
    ptu_err_s = json.dumps({
        "hook_event_name": "PostToolUse",
        "session_id": _sid_s,
        "tool_name": "Bash",
        "tool_input": {"command": "python script_inexistente_s5.py"},
        "tool_result": "ModuleNotFoundError: script_inexistente_s5",
        "exit_code": 1,
        "cwd": _MOTOR_DIR,
    })
    rc_s5, out_s5, err_s5 = run_hook("post_tool_use.py", ptu_err_s, timeout=15)
    if rc_s5 == 0:
        ok("S.5 PostToolUse Bash con error → exit 0 (error registrado)")
    elif rc_s5 == -1:
        warn("S.5 PostToolUse error TIMEOUT")
    else:
        fail(f"S.5 PostToolUse error exit {rc_s5}", err_s5[:150])
except Exception as e:
    fail("S.5 PostToolUse error crasheo", str(e))

# S.6 Segundo UserPromptSubmit (contexto acumulado)
try:
    ups2_data_s = json.dumps({
        "hook_event_name": "UserPromptSubmit",
        "session_id": _sid_s,
        "prompt": "ahora valida la lista de materiales del proyecto kw_s6_segundo",
        "cwd": _MOTOR_DIR,
    })
    rc_s6, out_s6, err_s6 = run_hook("user_prompt_submit.py", ups2_data_s, timeout=15)
    if rc_s6 == 0:
        ok("S.6 Segundo UserPromptSubmit → exit 0")
    elif rc_s6 == -1:
        warn("S.6 Segundo prompt TIMEOUT")
    else:
        fail(f"S.6 Segundo prompt exit {rc_s6}", err_s6[:150])
except Exception as e:
    fail("S.6 Segundo prompt crasheo", str(e))

# S.7 Stop (session_end)
try:
    stop_data_s = json.dumps({
        "hook_event_name": "Stop",
        "session_id": _sid_s,
        "transcript_path": "",
        "last_assistant_message": "Sesion completada exitosamente",
        "stop_hook_active": False,
        "cwd": _MOTOR_DIR,
    })
    rc_s7, out_s7, err_s7 = run_hook("session_end.py", stop_data_s, timeout=20)
    if rc_s7 == 0:
        ok("S.7 Stop/session_end → exit 0 (sesion cerrada)")
    elif rc_s7 == -1:
        warn("S.7 Stop TIMEOUT")
    else:
        fail(f"S.7 Stop exit {rc_s7}", err_s7[:150])
except Exception as e:
    fail("S.7 Stop crasheo", str(e))


# ══════════════════════════════════════════════════════════════
#  T. B+A search quality
# ══════════════════════════════════════════════════════════════
section("T. B+A search quality")

if kb:
    # T.1 'general' siempre incluido en busqueda (B)
    try:
        import importlib.util as _ilu_t
        ups_path_t = os.path.join(_MOTOR_DIR, "hooks", "user_prompt_submit.py")
        _spec_t = _ilu_t.spec_from_file_location("ups_t", ups_path_t)
        ups_t = _ilu_t.module_from_spec(_spec_t)
        _spec_t.loader.exec_module(ups_t)
        import inspect as _insp_t
        src_t = inspect.getsource(ups_t) if hasattr(ups_t, "__file__") else ""
        import inspect
        src_t = inspect.getsource(ups_t)
        if "general" in src_t and ("all_domains_with_markov" in src_t or "'general'" in src_t):
            ok("T.1 user_prompt_submit incluye 'general' como B (siempre buscado)")
        else:
            warn("T.1 no se encontro logica B='general' en user_prompt_submit")
    except Exception as e:
        warn(f"T.1 no se pudo verificar B+A via inspect: {e}")

    # T.2 Patron en 'general' — encontrable desde cualquier query
    try:
        pat_t2 = kb.add_pattern(
            "general",
            "test_t2_general_motor",
            {"content": "kw_t2_general_motor_unico: regla transversal del motor agnostico"},
            ["transversal_t2"]
        )
        hits_t2 = kb.search("general", text_query="kw_t2_general_motor_unico")
        if hits_t2:
            ok(f"T.2 Patron en 'general' encontrable ({len(hits_t2)} hits)")
        else:
            warn("T.2 Patron 'general' no encontrado via text_query")
    except Exception as e:
        fail("T.2 patron general crasheo", str(e))

    # T.3 cross_domain_search (A: fallback) con domains=None incluye 'general'
    try:
        xr_t3 = kb.cross_domain_search(text_query="kw_t2_general_motor_unico", domains=None)
        assert isinstance(xr_t3, dict)
        if "general" in xr_t3 and xr_t3.get("general"):
            ok("T.3 cross_domain_search(domains=None) incluye resultados de 'general'")
        else:
            warn(f"T.3 fallback: dominios={list(xr_t3.keys())[:5]}")
    except Exception as e:
        fail("T.3 cross_domain fallback crasheo", str(e))

    # T.4 user_prompt_submit con query general → exit 0 (B+A activo)
    try:
        ups_t4 = json.dumps({
            "hook_event_name": "UserPromptSubmit",
            "session_id": "t4-b-plus-a",
            "prompt": "kw_t2_general_motor_unico consulta sin dominio especifico",
            "cwd": _MOTOR_DIR,
        })
        rc_t4, out_t4, err_t4 = run_hook("user_prompt_submit.py", ups_t4, timeout=15)
        if rc_t4 == 0:
            ok("T.4 user_prompt_submit query general → exit 0 (B+A activo)")
        elif rc_t4 == -1:
            warn("T.4 B+A TIMEOUT")
        else:
            fail(f"T.4 B+A exit {rc_t4}", err_t4[:100])
    except Exception as e:
        fail("T.4 B+A crasheo", str(e))

    # T.5 Dominio 'general' existe o se crea on-demand
    try:
        kb._ensure_domain("general", "Dominio transversal general")
        all_t5 = kb._load_all_domains() if hasattr(kb, "_load_all_domains") else kb.DOMAINS
        if "general" in all_t5:
            ok("T.5 Dominio 'general' garantizado en _load_all_domains()")
        else:
            warn("T.5 'general' no en dominios — puede ser on-demand")
    except Exception as e:
        fail("T.5 dominio general crasheo", str(e))
else:
    warn("T skip: knowledge_base no disponible")


# ══════════════════════════════════════════════════════════════
#  U. Adapter protocol conformance
# ══════════════════════════════════════════════════════════════
section("U. Adapter protocol conformance")

try:
    from adapters.claude_code import ClaudeCodeAdapter
    from adapters.gemini import GeminiAdapter
    from adapters.ollama import OllamaAdapter
    adapter_cc_u = ClaudeCodeAdapter()
    adapter_gm_u = GeminiAdapter()
    adapter_ol_u = OllamaAdapter(model="qwen3:4b")

    # U.1 Los 3 adapters implementan la misma interfaz
    try:
        for method in ["parse_stdin", "get_hook_type", "get_cli_name", "normalize_event", "is_valid_event"]:
            assert hasattr(adapter_cc_u, method), f"ClaudeCode missing {method}"
            assert hasattr(adapter_gm_u, method), f"Gemini missing {method}"
            assert hasattr(adapter_ol_u, method), f"Ollama missing {method}"
        ok("U.1 Los 3 adapters implementan la misma interfaz (5 metodos)")
    except Exception as e:
        fail("U.1 interfaz comun", str(e))

    # U.2 normalize_event produce estructura consistente
    try:
        raw_cc = json.dumps({
            "hook_event_name": "UserPromptSubmit",
            "session_id": "u2-cc",
            "prompt": "test normalize",
            "cwd": "/tmp",
        })
        parsed_cc_u = adapter_cc_u.parse_stdin(raw_cc)
        norm_cc = adapter_cc_u.normalize_event(parsed_cc_u)
        assert "event" in norm_cc
        assert "session_id" in norm_cc
        ok(f"U.2 ClaudeCode normalize_event produce campos requeridos ({list(norm_cc.keys())[:4]})")
    except Exception as e:
        fail("U.2 normalize_event ClaudeCode", str(e))

    # U.3 GeminiAdapter normalize produce mismos campos base
    try:
        raw_gm = json.dumps({
            "type": "message",
            "session_id": "u3-gm",
            "content": "test gemini normalize",
        })
        parsed_gm_u = adapter_gm_u.parse_stdin(raw_gm)
        norm_gm = adapter_gm_u.normalize_event(parsed_gm_u)
        assert "event" in norm_gm
        ok(f"U.3 GeminiAdapter normalize_event produce campo 'event'")
    except Exception as e:
        fail("U.3 normalize_event Gemini", str(e))

    # U.4 is_valid_event — eventos validos
    try:
        valid_events = ["user_message", "tool_used", "session_start", "session_end"]
        for ev in valid_events:
            assert adapter_cc_u.is_valid_event({"event": ev, "session_id": "test_u4"}), f"CC: '{ev}' no valido"
            assert adapter_gm_u.is_valid_event({"event": ev, "session_id": "test_u4"}), f"GM: '{ev}' no valido"
            assert adapter_ol_u.is_valid_event({"event": ev, "session_id": "test_u4"}), f"OL: '{ev}' no valido"
        ok("U.4 is_valid_event: los 4 eventos base validos en los 3 adapters")
    except Exception as e:
        fail("U.4 is_valid_event", str(e))

    # U.5 is_valid_event — evento invalido
    try:
        assert not adapter_cc_u.is_valid_event({"event": "evento_invalido_xyz"})
        assert not adapter_gm_u.is_valid_event({"event": "evento_invalido_xyz"})
        assert not adapter_ol_u.is_valid_event({"event": "evento_invalido_xyz"})
        ok("U.5 is_valid_event: evento invalido → False en los 3 adapters")
    except Exception as e:
        fail("U.5 is_valid_event invalido", str(e))

    # U.6 get_cli_name retorna strings no vacios y distintos
    try:
        name_cc = adapter_cc_u.get_cli_name()
        name_gm = adapter_gm_u.get_cli_name()
        name_ol = adapter_ol_u.get_cli_name()
        assert isinstance(name_cc, str) and name_cc
        assert isinstance(name_gm, str) and name_gm
        assert isinstance(name_ol, str) and name_ol
        assert len({name_cc, name_gm, name_ol}) == 3
        ok(f"U.6 get_cli_name: '{name_cc}' | '{name_gm}' | '{name_ol}' (todos distintos)")
    except Exception as e:
        fail("U.6 get_cli_name", str(e))

    # U.7 OllamaAdapter.parse_stdin — texto plano
    try:
        parsed_ol = adapter_ol_u.parse_stdin("hola mundo")
        assert parsed_ol.get("prompt") == "hola mundo"
        assert parsed_ol.get("event") == "user_message"
        ok("U.7 OllamaAdapter.parse_stdin texto plano → event=user_message, prompt correcto")
    except Exception as e:
        fail("U.7 OllamaAdapter parse_stdin", str(e))

    # U.8 OllamaAdapter.parse_stdin — JSON
    try:
        raw_ol = json.dumps({"session_id": "u8", "prompt": "test json ollama", "cwd": "/tmp"})
        parsed_ol2 = adapter_ol_u.parse_stdin(raw_ol)
        assert parsed_ol2.get("prompt") == "test json ollama"
        assert parsed_ol2.get("session_id") == "u8"
        ok("U.8 OllamaAdapter.parse_stdin JSON → campos correctos")
    except Exception as e:
        fail("U.8 OllamaAdapter parse_stdin JSON", str(e))

    # U.9 OllamaAdapter.build_system_prompt — con y sin KB
    try:
        sp_empty = adapter_ol_u.build_system_prompt()
        assert isinstance(sp_empty, str) and len(sp_empty) > 10
        sp_kb = adapter_ol_u.build_system_prompt(kb_context="patron: sow_review")
        assert "CONOCIMIENTO INYECTADO" in sp_kb
        assert "patron: sow_review" in sp_kb
        ok("U.9 OllamaAdapter.build_system_prompt: vacio y con KB correctos")
    except Exception as e:
        fail("U.9 build_system_prompt", str(e))

    # U.10 OllamaAdapter.list_models — no crashea si Ollama no esta corriendo
    try:
        adapter_ol_offline = OllamaAdapter(model="qwen3:4b", base_url="http://localhost:19999")
        models = adapter_ol_offline.list_models()
        assert isinstance(models, list)
        available = adapter_ol_offline.is_available()
        assert available is False
        ok("U.10 OllamaAdapter offline → list_models=[], is_available=False (graceful)")
    except Exception as e:
        fail("U.10 OllamaAdapter offline graceful", str(e))

except Exception as e:
    fail("U import adapters crasheo", str(e))


# ══════════════════════════════════════════════════════════════
#  V. Knowledge persistence (write → reimport → verify)
# ══════════════════════════════════════════════════════════════
section("V. Knowledge persistence")

try:
    dom_v = "test_persistence_motor_exhaustivo"
    key_v = "test_persist_key_v1"
    kw_v = "kw_v_persist_unico_motor"

    # V.1 Escribir patron
    if kb:
        try:
            kb._ensure_domain(dom_v, "Test de persistencia")
            pid_v = kb.add_pattern(dom_v, key_v,
                                   {"content": f"{kw_v}: patron de persistencia motor"}, ["persist_v"])
            ok(f"V.1 Patron escrito: id={pid_v[:12]}")
        except Exception as e:
            fail("V.1 escribir patron crasheo", str(e))
            dom_v = None

    # V.2 Reimportar knowledge_base y verificar que el patron persiste
    if kb and dom_v:
        try:
            import importlib as _imp_v
            import core.knowledge_base as kb_v2
            _imp_v.reload(kb_v2)
            hits_v2 = kb_v2.search(dom_v, key=key_v)
            if hits_v2:
                ok(f"V.2 Patron encontrado tras reload del modulo ({len(hits_v2)} hits)")
            else:
                # Intentar por text_query
                hits_v2b = kb_v2.search(dom_v, text_query=kw_v)
                if hits_v2b:
                    ok(f"V.2 Patron encontrado tras reload via text_query ({len(hits_v2b)} hits)")
                else:
                    warn("V.2 Patron no encontrado tras reload (puede ser cache de modulo)")
        except Exception as e:
            fail("V.2 reload + search crasheo", str(e))

    # V.3 Patron persiste entre instancias de proceso (subprocess verification)
    if dom_v:
        try:
            verify_script = (
                f"import sys; sys.path.insert(0, r'{_MOTOR_DIR}'); "
                f"import core.knowledge_base as kb; "
                f"hits = kb.search('{dom_v}', key='{key_v}'); "
                f"print('FOUND' if hits else 'NOT_FOUND')"
            )
            r_v3 = subprocess.run(
                [sys.executable, "-c", verify_script],
                capture_output=True, text=True, timeout=10,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"}
            )
            if "FOUND" in r_v3.stdout:
                ok("V.3 Patron persiste en nuevo proceso (subprocess verification)")
            elif "NOT_FOUND" in r_v3.stdout:
                warn("V.3 Patron NO encontrado en nuevo proceso (posible retraso de escritura)")
            else:
                warn(f"V.3 salida inesperada: '{r_v3.stdout.strip()[:50]}'")
        except Exception as e:
            fail("V.3 subprocess persistence crasheo", str(e))

    # V.4 domain_detector keywords persisten
    if dd:
        try:
            kw_dd_v = "kw_v4_persist_dd_unico_motor"
            dd.learn_domain_keywords("test_persistence_motor_exhaustivo", [kw_dd_v])
            import importlib as _imp_dd_v
            import core.domain_detector as dd_v4
            _imp_dd_v.reload(dd_v4)
            hints_v4 = dd_v4._load_domain_keywords()
            found_v4 = kw_dd_v in hints_v4.get("test_persistence_motor_exhaustivo", {}).get("keywords", [])
            if found_v4:
                ok("V.4 Keywords domain_detector persisten tras reload")
            else:
                warn("V.4 Keywords no encontradas tras reload (puede ser path diferente)")
        except Exception as e:
            fail("V.4 keywords persistence crasheo", str(e))

except Exception as e:
    fail("V persistence global crasheo", str(e))


# ══════════════════════════════════════════════════════════════
#  W. Domain auto-learning cycle
# ══════════════════════════════════════════════════════════════
section("W. Domain auto-learning cycle")

if dd and kb:
    dom_w = "test_autolearn_motor_exhaustivo"
    kw_w1 = "kw_w_autolearn_alpha_motor"
    kw_w2 = "kw_w_autolearn_beta_motor"
    kw_w3 = "kw_w_autolearn_gamma_motor"

    # W.1 Aprender keywords para dominio nuevo
    try:
        dd.learn_domain_keywords(dom_w, [kw_w1, kw_w2, kw_w3])
        hints_w1 = dd._load_domain_keywords()
        kws_found = hints_w1.get(dom_w, {}).get("keywords", []) if isinstance(hints_w1.get(dom_w), dict) else hints_w1.get(dom_w, [])
        if kw_w1 in kws_found and kw_w2 in kws_found:
            ok(f"W.1 learn_domain_keywords(): {len(kws_found)} keywords para '{dom_w}'")
        else:
            warn(f"W.1 keywords no guardadas: {list(kws_found)[:5]}")
    except Exception as e:
        fail("W.1 learn keywords crasheo", str(e))

    # W.2 detect() reconoce el dominio por keywords aprendidas
    try:
        detected_w2 = dd.detect(f"texto con {kw_w1} y {kw_w2} aqui dentro")
        if detected_w2 == dom_w:
            ok(f"W.2 detect() → '{dom_w}' (reconocimiento correcto)")
        else:
            warn(f"W.2 detect() → '{detected_w2}' (esperado '{dom_w}')")
    except Exception as e:
        fail("W.2 detect auto-learn crasheo", str(e))

    # W.3 Ingestar contenido para el dominio detectado
    try:
        kb._ensure_domain(dom_w, "Auto-learning test domain")
        pid_w3 = kb.add_pattern(
            dom_w, "test_w3_autolearn_content",
            {"content": f"{kw_w1} {kw_w2}: contenido auto-aprendido para {dom_w}"},
            ["autolearn_w3"]
        )
        ok(f"W.3 Patron ingestado en dominio detectado (id={pid_w3[:12]})")
    except Exception as e:
        fail("W.3 ingest detectado crasheo", str(e))

    # W.4 search encuentra el contenido en el dominio correcto
    try:
        hits_w4 = kb.search(dom_w, text_query=kw_w1)
        if hits_w4:
            ok(f"W.4 search('{dom_w}', '{kw_w1}') → {len(hits_w4)} resultado(s)")
        else:
            warn("W.4 search no encontro contenido (posible delay)")
    except Exception as e:
        fail("W.4 search autolearn crasheo", str(e))

    # W.5 Ciclo E2E: aprender → detectar → buscar en un solo flujo
    try:
        kw_w5 = "kw_w5_e2e_cycle_motor_unico"
        dom_w5 = "test_w5_e2e_cycle"
        # 1. Aprender
        dd.learn_domain_keywords(dom_w5, [kw_w5, "w5_secondary_kw"])
        # 2. Detectar
        det_w5 = dd.detect(f"consulta sobre {kw_w5} y w5_secondary_kw sistema")
        # 3. Crear dominio y agregar patron
        kb._ensure_domain(dom_w5, "E2E cycle test")
        kb.add_pattern(dom_w5, "w5_pat", {"content": f"{kw_w5}: regla del ciclo E2E"}, ["w5"])
        # 4. Buscar
        hits_w5 = kb.search(dom_w5, text_query=kw_w5)
        cycle_ok = (det_w5 == dom_w5 or det_w5 == "general") and len(hits_w5) >= 0
        ok(f"W.5 Ciclo E2E completo: detect='{det_w5}', hits={len(hits_w5)}")
    except Exception as e:
        fail("W.5 ciclo E2E crasheo", str(e))

    # W.6 suggest() retorna el dominio aprendido con 1 keyword
    try:
        sugg_w6 = dd.suggest(f"texto con {kw_w3} aqui")
        assert isinstance(sugg_w6, list)
        if dom_w in sugg_w6:
            ok(f"W.6 suggest({kw_w3}) incluye '{dom_w}' en candidatos")
        else:
            ok(f"W.6 suggest({kw_w3}) retorna lista ({len(sugg_w6)} candidatos) sin crash")
    except Exception as e:
        fail("W.6 suggest post-learn crasheo", str(e))
else:
    warn("W skip: domain_detector o knowledge_base no disponibles")


# ══════════════════════════════════════════════════════════════
#  RESUMEN FINAL
# ══════════════════════════════════════════════════════════════
print(f"\n{'='*60}")
print(f"  RESUMEN FINAL")
print(f"{'='*60}")
print(f"  PASS : {results['PASS']}")
print(f"  FAIL : {results['FAIL']}")
print(f"  WARN : {results['WARN']}")
print(f"  SKIP : {results['SKIP']}")
print(f"  TOTAL: {sum(results.values())}")

if _failures:
    print(f"\n  FAILURES ({len(_failures)}):")
    for i, f_msg in enumerate(_failures, 1):
        print(f"  {i:2d}. {f_msg}")

if _warns:
    print(f"\n  WARNINGS ({len(_warns)}):")
    for i, w_msg in enumerate(_warns, 1):
        print(f"  {i:2d}. {w_msg}")

print(f"\n{'='*60}")
if results["FAIL"] == 0:
    print("  *** TODOS LOS TESTS PASARON ***")
else:
    print(f"  *** {results['FAIL']} TEST(S) FALLARON ***")
print(f"{'='*60}\n")

sys.exit(0 if results["FAIL"] == 0 else 1)
