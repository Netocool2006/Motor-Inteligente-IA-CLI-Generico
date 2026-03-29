"""
build.py — Preparar bundle offline para Motor_Inteligente_IA
=============================================================
Ejecutar UNA VEZ en una maquina CON internet antes de distribuir.
Crea assets/ con todo lo necesario para instalar sin internet:
  - Python portable (embeddable, Windows)
  - get-pip.py (bootstrap pip)
  - Ollama installer (Windows + Linux)
  - Modelo qwen3:1.7b (copiado del cache local de Ollama)
  - Archivos del proyecto Motor_Inteligente_IA

Uso:
    python build.py                  # build completo
    python build.py --skip-model     # sin copiar modelo (ya bundleado antes)
    python build.py --skip-ollama    # solo Python + proyecto (sin Ollama)
    python build.py --verify-only    # verificar bundle existente
"""

import sys
import os
import shutil
import subprocess
import argparse
import json
from pathlib import Path
from urllib.request import urlretrieve
from urllib.error import URLError

# ── Configuracion ─────────────────────────────────────────────────────────────
INSTALLER_DIR = Path(__file__).parent
ASSETS_DIR    = INSTALLER_DIR / "assets"
MOTOR_DIR     = INSTALLER_DIR.parent   # Motor_Inteligente_IA/

PYTHON_WIN_URL = "https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip"
GET_PIP_URL    = "https://bootstrap.pypa.io/get-pip.py"
OLLAMA_WIN_URL = "https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe"
OLLAMA_LIN_URL = "https://github.com/ollama/ollama/releases/latest/download/ollama-linux-amd64.tgz"
OLLAMA_MODEL   = "qwen3:1.7b"

EXCLUDE_DIRS  = {"__pycache__", ".git", ".pytest_cache", "installer", "venv", ".venv"}
EXCLUDE_FILES = {".pyc", ".pyo", ".log", ".tmp"}

# ── Helpers ───────────────────────────────────────────────────────────────────

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def title(msg):
    print(f"\n{'='*60}\n  {msg}\n{'='*60}")

def step(msg):
    print(f"\n  >> {msg}")

def ok(msg):
    print(f"    [OK] {msg}")

def warn(msg):
    print(f"    [!]  {msg}")

def err(msg):
    print(f"    [ERROR] {msg}", file=sys.stderr)

def progress_hook(blk, blk_sz, total):
    if total > 0:
        pct = min(100, blk * blk_sz * 100 // total)
        print(f"\r    {pct}% de {total/1048576:.1f} MB", end="", flush=True)
    if total > 0 and blk * blk_sz >= total:
        print()


def download(url, dest, label):
    if dest.exists():
        ok(f"{label} — ya existe, saltando")
        return
    step(f"Descargando {label}...")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        urlretrieve(url, dest, progress_hook)
        ok(f"{dest.name}  ({dest.stat().st_size // 1024} KB)")
    except URLError as e:
        err(f"No se pudo descargar: {e}")
        raise


def copy_project(src, dst, label):
    step(f"Copiando {label}...")
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for item in src.rglob("*"):
        if any(ex in item.parts for ex in EXCLUDE_DIRS):
            continue
        if item.is_file() and item.suffix in EXCLUDE_FILES:
            continue
        rel    = item.relative_to(src)
        target = dst / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            n += 1
    ok(f"{label}: {n} archivos copiados")


def bundle_ollama_model():
    step(f"Copiando modelo Ollama: {OLLAMA_MODEL} del cache local...")
    model_dst = ASSETS_DIR / "model"

    ollama_cache = Path.home() / ".ollama" / "models"
    if not ollama_cache.exists():
        warn(f"Cache Ollama no encontrado en: {ollama_cache}")
        warn("Ejecutando: ollama pull qwen3:1.7b (requiere internet una vez)...")
        try:
            subprocess.run(["ollama", "pull", OLLAMA_MODEL], check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as e:
            err(f"No se pudo descargar el modelo: {e}")
            err("Asegurate de que Ollama este instalado y corriendo.")
            return False

    total_mb = sum(f.stat().st_size for f in ollama_cache.rglob("*") if f.is_file()) / 1048576
    ok(f"Cache encontrado ({total_mb:.0f} MB). Copiando...")

    if model_dst.exists():
        shutil.rmtree(model_dst)
    shutil.copytree(ollama_cache, model_dst)
    ok(f"Modelo guardado en assets/model/")
    return True


def create_manifest():
    import datetime
    manifest = {
        "created_at": datetime.datetime.now().isoformat(),
        "python_url":  PYTHON_WIN_URL,
        "ollama_model": OLLAMA_MODEL,
        "projects":    ["Motor_Inteligente_IA"],
        "version":     "1.0.0",
    }
    (ASSETS_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), "utf-8"
    )
    ok("manifest.json creado")


def verify_bundle():
    title("Verificacion del Bundle")
    checks = [
        (ASSETS_DIR / "python" / "python-embed-win.zip", "Python 3.12 embeddable (Windows)"),
        (ASSETS_DIR / "python" / "get-pip.py",           "get-pip.py"),
        (ASSETS_DIR / "ollama" / "OllamaSetup.exe",      "Ollama installer (Windows)"),
        (ASSETS_DIR / "ollama" / "ollama-linux.tgz",     "Ollama installer (Linux)"),
        (ASSETS_DIR / "model",                            "Modelo qwen3:1.7b"),
        (ASSETS_DIR / "project" / "motor",                "Motor_Inteligente_IA"),
        (ASSETS_DIR / "manifest.json",                    "manifest.json"),
    ]
    all_ok = True
    for path, label in checks:
        if path.exists():
            if path.is_file():
                print(f"  [OK] {label:<46}  {path.stat().st_size//1024:>7} KB")
            else:
                print(f"  [OK] {label:<46}  (directorio)")
        else:
            print(f"  [--] {label:<46}  FALTA")
            all_ok = False

    total = sum(f.stat().st_size for f in ASSETS_DIR.rglob("*") if f.is_file()) / 1048576
    print(f"\n  Tamaño total del bundle: {total:.0f} MB")
    if all_ok:
        print("  [OK] Bundle completo — listo para distribuir.")
    else:
        print("  [!]  Bundle incompleto.")
    return all_ok


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Build bundle offline Motor_Inteligente_IA")
    parser.add_argument("--skip-model",  action="store_true")
    parser.add_argument("--skip-ollama", action="store_true")
    parser.add_argument("--skip-python", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    title("Motor_Inteligente_IA — Build Installer Offline")
    print(f"  Output: {ASSETS_DIR}")

    if args.verify_only:
        verify_bundle(); return

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    if not args.skip_python:
        py_dir = ASSETS_DIR / "python"
        py_dir.mkdir(exist_ok=True)
        download(PYTHON_WIN_URL, py_dir / "python-embed-win.zip", "Python 3.12 (Windows)")
        download(GET_PIP_URL,    py_dir / "get-pip.py",           "get-pip.py")

    if not args.skip_ollama:
        ol_dir = ASSETS_DIR / "ollama"
        ol_dir.mkdir(exist_ok=True)
        try:
            download(OLLAMA_WIN_URL, ol_dir / "OllamaSetup.exe",  "Ollama (Windows)")
        except Exception:
            warn("No se pudo descargar Ollama Windows, continuando...")
        try:
            download(OLLAMA_LIN_URL, ol_dir / "ollama-linux.tgz", "Ollama (Linux)")
        except Exception:
            warn("No se pudo descargar Ollama Linux, continuando...")

    if not args.skip_model:
        bundle_ollama_model()

    copy_project(MOTOR_DIR, ASSETS_DIR / "project" / "motor", "Motor_Inteligente_IA")
    create_manifest()
    verify_bundle()

    title("Build completado")
    print(f"""
  Distribuye la carpeta completa: {INSTALLER_DIR.name}/
  En la PC destino (sin internet):
    Windows : install.bat
    Linux   : chmod +x install.sh && ./install.sh
""")


if __name__ == "__main__":
    main()
