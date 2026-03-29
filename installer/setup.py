"""
setup.py — Instalador interactivo del Motor_Inteligente_IA
==========================================================
Script interactivo que:
1. Detecta que CLIs estan instalados (claude, gemini, etc.)
2. Pregunta al usuario que CLI quiere configurar
3. Configura los hooks para ese CLI
4. Guarda ~/.motor_inteligente/adapter.json con el CLI elegido
5. Para Claude Code: crea/modifica .claude/settings.json con los hooks
6. Para Gemini: muestra instrucciones manuales
7. Muestra resumen de lo configurado
"""

import sys
import json
import subprocess
import shutil
from pathlib import Path

# Asegurar path para importar config
_MOTOR_DIR = Path(__file__).parent.parent
if str(_MOTOR_DIR) not in sys.path:
    sys.path.insert(0, str(_MOTOR_DIR))

from config import DATA_DIR, ADAPTER_FILE


# ══════════════════════════════════════════════════════════════
#  DETECCION DE CLIs
# ══════════════════════════════════════════════════════════════

def _run_version(cmd: str) -> str:
    """Ejecuta '<cmd> --version' y retorna el output, o "" si no existe."""
    try:
        result = subprocess.run(
            [cmd, "--version"],
            capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip() or result.stderr.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
        return ""


def detect_installed_clis() -> dict:
    """
    Detecta CLIs instalados que el Motor puede soportar.

    Returns:
        {"claude_code": "Claude 1.x.x", "gemini": "", ...}
        Valor vacio = no instalado.
    """
    clis = {
        "claude_code": {
            "cmd": "claude",
            "display": "Claude Code (Anthropic)",
            "version": "",
        },
        "gemini": {
            "cmd": "gemini",
            "display": "Gemini CLI (Google) - stub",
            "version": "",
        },
    }

    for cli_id, info in clis.items():
        version = _run_version(info["cmd"])
        if not version:
            # Intentar con 'claude-code' como alternativa
            if cli_id == "claude_code":
                version = _run_version("claude-code")
        info["version"] = version

    return clis


# ══════════════════════════════════════════════════════════════
#  CONFIGURACION DE HOOKS
# ══════════════════════════════════════════════════════════════

def configure_claude_code(motor_dir: Path, cwd: Path) -> bool:
    """
    Configura hooks de Claude Code en el directorio de trabajo.

    Busca o crea .claude/settings.json en el directorio actual (o home).
    Agrega los hooks del Motor apuntando al directorio correcto.
    """
    # Determinar donde crear la config de Claude
    claude_dir = cwd / ".claude"
    settings_file = claude_dir / "settings.json"

    claude_dir.mkdir(parents=True, exist_ok=True)

    # Cargar settings existentes o empezar desde cero
    settings = {}
    if settings_file.exists():
        try:
            settings = json.loads(settings_file.read_text(encoding="utf-8"))
        except Exception:
            settings = {}

    # Rutas de los hooks (absolutas para funcionar desde cualquier directorio)
    hooks_dir = motor_dir / "hooks"

    hooks_config = {
        "hooks": {
            "SessionStart": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python \"{hooks_dir / 'session_start.py'}\""
                        }
                    ]
                }
            ],
            "PostToolUse": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python \"{hooks_dir / 'post_tool_use.py'}\""
                        }
                    ]
                }
            ],
            "UserPromptSubmit": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python \"{hooks_dir / 'user_prompt_submit.py'}\""
                        }
                    ]
                }
            ],
            "Stop": [
                {
                    "matcher": "",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"python \"{hooks_dir / 'session_end.py'}\""
                        }
                    ]
                }
            ],
        }
    }

    # Mergear con settings existentes (preservar otras configuraciones)
    existing_hooks = settings.get("hooks", {})
    for event, hook_list in hooks_config["hooks"].items():
        if event not in existing_hooks:
            existing_hooks[event] = hook_list
        else:
            # Verificar si el Motor ya esta configurado
            motor_cmd = str(hooks_dir)
            already_configured = any(
                any(motor_cmd in h.get("command", "")
                    for h in hook_group.get("hooks", []))
                for hook_group in existing_hooks[event]
                if isinstance(hook_group, dict)
            )
            if not already_configured:
                existing_hooks[event].extend(hook_list)

    settings["hooks"] = existing_hooks

    try:
        settings_file.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        print(f"  [OK] Hooks configurados en: {settings_file}")
        return True
    except Exception as e:
        print(f"  [ERROR] No se pudo escribir {settings_file}: {e}")
        return False


def configure_gemini() -> bool:
    """Muestra instrucciones manuales para Gemini (no hay hooks automaticos)."""
    print()
    print("  Gemini CLI — Configuracion manual:")
    print("  ====================================")
    print("  Gemini CLI no expone un sistema de hooks documentado.")
    print("  El Motor no puede inyectarse automaticamente.")
    print()
    print("  Opciones disponibles:")
    print("  1. Ejecutar el Motor manualmente antes de cada sesion:")
    print(f"     python \"{_MOTOR_DIR / 'hooks' / 'session_start.py'}\"")
    print()
    print("  2. Monitorear el stub adapter en adapters/gemini.py")
    print("     y actualizar cuando Google publique su API de extensiones.")
    print()
    print("  3. Usar el Motor como libreria en scripts personalizados:")
    print("     from core.knowledge_base import search, add_pattern")
    print("     from core.learning_memory import register_pattern")
    print()
    return True


# ══════════════════════════════════════════════════════════════
#  GUARDAR ADAPTER CONFIGURADO
# ══════════════════════════════════════════════════════════════

def save_adapter_config(cli_name: str):
    """Guarda el CLI elegido en adapter.json."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ADAPTER_FILE.write_text(
        json.dumps({"cli": cli_name, "configured_at": __import__("datetime").datetime.now().isoformat()},
                   indent=2),
        encoding="utf-8"
    )
    print(f"  [OK] Adapter guardado: {ADAPTER_FILE}")


# ══════════════════════════════════════════════════════════════
#  VERIFICACION POST-INSTALACION
# ══════════════════════════════════════════════════════════════

def verify_installation(motor_dir: Path) -> bool:
    """Verifica que todos los archivos criticos existen."""
    required = [
        motor_dir / "config.py",
        motor_dir / "core" / "knowledge_base.py",
        motor_dir / "core" / "learning_memory.py",
        motor_dir / "core" / "episodic_index.py",
        motor_dir / "core" / "iteration_learn.py",
        motor_dir / "core" / "domain_detector.py",
        motor_dir / "core" / "file_lock.py",
        motor_dir / "hooks" / "session_start.py",
        motor_dir / "hooks" / "post_tool_use.py",
        motor_dir / "hooks" / "user_prompt_submit.py",
        motor_dir / "hooks" / "session_end.py",
    ]

    all_ok = True
    for f in required:
        if f.exists():
            print(f"  [OK] {f.name}")
        else:
            print(f"  [FALTA] {f}")
            all_ok = False

    return all_ok


# ══════════════════════════════════════════════════════════════
#  MAIN INTERACTIVO
# ══════════════════════════════════════════════════════════════

def main():
    motor_dir = _MOTOR_DIR
    print()
    print("=" * 60)
    print("  Motor_Inteligente_IA — Instalador")
    print("=" * 60)
    print(f"  Directorio del Motor: {motor_dir}")
    print(f"  Datos en: {DATA_DIR}")
    print()

    # 1. Verificar archivos
    print("Verificando archivos del Motor...")
    all_ok = verify_installation(motor_dir)
    if not all_ok:
        print()
        print("[ERROR] Faltan archivos. El Motor puede no funcionar correctamente.")
    else:
        print()
        print("[OK] Todos los archivos del Motor estan presentes.")
    print()

    # 2. Detectar CLIs
    print("Detectando CLIs instalados...")
    clis = detect_installed_clis()
    available = [(cli_id, info) for cli_id, info in clis.items() if info["version"]]
    unavailable = [(cli_id, info) for cli_id, info in clis.items() if not info["version"]]

    if available:
        print("  CLIs encontrados:")
        for cli_id, info in available:
            print(f"    [{cli_id}] {info['display']} — {info['version'][:40]}")
    else:
        print("  No se encontro ningún CLI compatible instalado.")

    if unavailable:
        print("  CLIs no encontrados (no instalados o no en PATH):")
        for cli_id, info in unavailable:
            print(f"    [{cli_id}] {info['display']}")
    print()

    # 3. Pedir al usuario que elija
    all_options = list(clis.keys()) + ["manual"]
    print("Opciones de configuracion:")
    for i, cli_id in enumerate(all_options):
        if cli_id == "manual":
            print(f"  {i+1}. Solo crear directorio de datos (sin configurar hooks)")
        else:
            info = clis[cli_id]
            status = "instalado" if info["version"] else "no detectado"
            print(f"  {i+1}. {info['display']} ({status})")
    print(f"  {len(all_options)+1}. Salir sin hacer nada")
    print()

    try:
        choice = input(f"Elige una opcion [1-{len(all_options)+1}]: ").strip()
        choice_num = int(choice)
    except (ValueError, KeyboardInterrupt):
        print("\nInstalacion cancelada.")
        sys.exit(0)

    if choice_num == len(all_options) + 1:
        print("Saliendo sin cambios.")
        sys.exit(0)

    if choice_num < 1 or choice_num > len(all_options) + 1:
        print(f"Opcion invalida: {choice_num}")
        sys.exit(1)

    selected = all_options[choice_num - 1]

    print()
    print(f"Configurando para: {selected}")
    print("-" * 40)

    # 4. Crear directorio de datos
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  [OK] Directorio de datos: {DATA_DIR}")

    # 5. Configurar segun el CLI elegido
    if selected == "claude_code":
        # Preguntar directorio del proyecto
        print()
        default_cwd = Path.cwd()
        cwd_input = input(
            f"Directorio donde configurar los hooks de Claude Code\n"
            f"  [Enter para usar el directorio actual: {default_cwd}]: "
        ).strip()
        cwd = Path(cwd_input) if cwd_input else default_cwd
        if not cwd.exists():
            print(f"[ERROR] El directorio no existe: {cwd}")
            sys.exit(1)
        configure_claude_code(motor_dir, cwd)
        save_adapter_config("claude_code")

    elif selected == "gemini":
        configure_gemini()
        save_adapter_config("gemini")

    elif selected == "manual":
        save_adapter_config("manual")
        print("  [OK] Solo directorio de datos creado.")
        print("  Para usar el Motor manualmente:")
        print(f"    python \"{motor_dir / 'core' / 'knowledge_base.py'}\" stats")
        print(f"    python \"{motor_dir / 'core' / 'learning_memory.py'}\" stats")

    # 6. Resumen final
    print()
    print("=" * 60)
    print("  Instalacion completada")
    print("=" * 60)
    print(f"  CLI configurado: {selected}")
    print(f"  Datos en:        {DATA_DIR}")
    print(f"  Adapter:         {ADAPTER_FILE}")
    print()
    print("  Proximos pasos:")
    if selected == "claude_code":
        print("  1. Inicia una nueva sesion de Claude Code en el directorio configurado.")
        print("  2. Los hooks se dispararan automaticamente.")
        print("  3. Despues de la primera sesion, verifica:")
        print(f"     python \"{motor_dir / 'core' / 'knowledge_base.py'}\" stats")
    else:
        print("  1. Usa los modulos de core/ directamente en tus scripts.")
        print("  2. Ejecuta los hooks manualmente antes/despues de cada sesion.")
    print()


if __name__ == "__main__":
    main()
