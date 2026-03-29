#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  Motor_Inteligente_IA — Instalador Linux (offline)
#  GUI: zenity (GNOME) / kdialog (KDE) / terminal (fallback)
#  Compatible: Ubuntu 20.04+, Debian 11+, Fedora 36+, Arch Linux
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ASSETS_DIR="$INSTALLER_DIR/assets"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

ok()   { echo -e "  ${GREEN}[OK]${NC}  $*"; }
err()  { echo -e "  ${RED}[ERROR]${NC} $*" >&2; }
warn() { echo -e "  ${YELLOW}[!]${NC}   $*"; }
step() { echo -e "\n  ${CYAN}${BOLD}→${NC} $*"; }
title(){ echo -e "\n${BOLD}════════════════════════════════════════════${NC}"; echo -e "  $*"; echo -e "${BOLD}════════════════════════════════════════════${NC}"; }

# ── Deteccion de GUI ──────────────────────────────────────────────────────────
GUI_MODE="terminal"
command -v zenity  &>/dev/null && GUI_MODE="zenity"
command -v kdialog &>/dev/null && [ "$GUI_MODE" = "terminal" ] && GUI_MODE="kdialog"

# ── Defaults ──────────────────────────────────────────────────────────────────
INSTALL_PATH="/opt/Motor_Inteligente_IA"
MOTOR_USER="motor_IA_NT"
MOTOR_PASS="244800461"
CONFIG_CLI="claude_code"
INSTALL_OLLAMA=true
INSTALL_MODEL=true

# ── Verificar bundle ──────────────────────────────────────────────────────────
check_bundle() {
    local fail=0
    [ ! -f "$ASSETS_DIR/python/get-pip.py" ]    && err "get-pip.py no encontrado"     && fail=1
    [ ! -d "$ASSETS_DIR/project/motor" ]         && err "Motor no encontrado en assets" && fail=1
    [ $fail -eq 1 ] && { err "Ejecuta build.py en una maquina con internet."; exit 1; }
}

# ── GUI helpers ───────────────────────────────────────────────────────────────
gui_ask_config() {
    if [ "$GUI_MODE" = "zenity" ]; then
        local res
        res=$(zenity --forms --title="Motor_Inteligente_IA — Configuracion" \
            --text="Configure la instalacion:" \
            --add-entry="Directorio de instalacion: [$INSTALL_PATH]" \
            --add-entry="Usuario del Motor: [$MOTOR_USER]" \
            --add-password="Contrasena del Motor:" \
            --separator="|" 2>/dev/null) || { echo "Cancelado."; exit 0; }
        IFS='|' read -r ip mu mp <<< "$res"
        [ -n "$ip" ] && INSTALL_PATH="$ip"
        [ -n "$mu" ] && MOTOR_USER="$mu"
        [ -n "$mp" ] && MOTOR_PASS="$mp"

        zenity --list --title="CLI Target" \
            --text="Configurar hooks para:" \
            --radiolist --column="" --column="CLI" \
            TRUE "claude_code" FALSE "manual" 2>/dev/null \
            | read CONFIG_CLI || CONFIG_CLI="claude_code"

        zenity --question --title="Componentes" \
            --text="Instalar Ollama + modelo qwen3:1.7b (~1.2 GB)?" 2>/dev/null \
            && { INSTALL_OLLAMA=true; INSTALL_MODEL=true; } \
            || { INSTALL_OLLAMA=false; INSTALL_MODEL=false; }

    elif [ "$GUI_MODE" = "kdialog" ]; then
        INSTALL_PATH=$(kdialog --inputbox "Directorio de instalacion:" "$INSTALL_PATH" 2>/dev/null) || exit 0
        MOTOR_USER=$(kdialog --inputbox "Usuario del Motor:" "$MOTOR_USER" 2>/dev/null) || exit 0
        MOTOR_PASS=$(kdialog --password "Contrasena del Motor:" 2>/dev/null) || exit 0
        kdialog --yesno "Instalar Ollama + modelo qwen3:1.7b?" 2>/dev/null \
            && { INSTALL_OLLAMA=true; INSTALL_MODEL=true; } \
            || { INSTALL_OLLAMA=false; INSTALL_MODEL=false; }
    else
        title "Configuracion"
        read -rp "  Directorio [$INSTALL_PATH]: "   input; [ -n "$input" ] && INSTALL_PATH="$input"
        read -rp "  Usuario Motor [$MOTOR_USER]: "  input; [ -n "$input" ] && MOTOR_USER="$input"
        read -rsp "  Contrasena Motor: " MOTOR_PASS; echo
        echo "  CLI a configurar: 1) Claude Code  2) Solo motor (manual)"
        read -rp "  Opcion [1]: " input
        [ "$input" = "2" ] && CONFIG_CLI="manual"
        read -rp "  Instalar Ollama + modelo qwen3:1.7b? [S/n]: " input
        [[ "$input" =~ ^[Nn] ]] && INSTALL_OLLAMA=false && INSTALL_MODEL=false
    fi
}

gui_progress() { echo -e "  [${1}%] $2"; }

gui_done() {
    if [ "$GUI_MODE" = "zenity" ]; then
        zenity --info --title="Instalacion completada" --text="$1" 2>/dev/null
    elif [ "$GUI_MODE" = "kdialog" ]; then
        kdialog --msgbox "$1" 2>/dev/null
    else
        ok "$1"
    fi
}

# ── Funciones de instalacion ──────────────────────────────────────────────────

find_python() {
    for cmd in python3.12 python3.11 python3.10 python3; do
        command -v "$cmd" &>/dev/null && echo "$cmd" && return 0
    done
    err "Python 3.10+ no encontrado. Instala con: sudo apt install python3"
    return 1
}

copy_motor_files() {
    step "Copiando Motor_Inteligente_IA a $INSTALL_PATH..."
    if [ "/opt" = "$(dirname "$INSTALL_PATH")" ]; then
        sudo mkdir -p "$INSTALL_PATH"
        sudo cp -r "$ASSETS_DIR/project/motor/." "$INSTALL_PATH/"
        sudo chown -R "$USER:$USER" "$INSTALL_PATH"
    else
        mkdir -p "$INSTALL_PATH"
        cp -r "$ASSETS_DIR/project/motor/." "$INSTALL_PATH/"
    fi
    ok "Motor copiado"
}

write_motor_auth() {
    local hash
    hash=$(echo -n "$MOTOR_PASS" | sha256sum | awk '{print $1}')
    cat > "$INSTALL_PATH/motor_auth.json" <<EOF
{
  "user": "$MOTOR_USER",
  "password_hash": "$hash"
}
EOF
    local adapter_dir="$HOME/.motor_inteligente"
    mkdir -p "$adapter_dir"
    cat > "$adapter_dir/adapter.json" <<EOF
{"cli": "$CONFIG_CLI", "configured_at": "$(date -Iseconds)", "motor_path": "$INSTALL_PATH"}
EOF
    ok "Configuracion guardada"
}

configure_claude_hooks() {
    [ "$CONFIG_CLI" != "claude_code" ] && { warn "Hooks: omitido (no Claude Code)"; return; }

    local hooks_dir="$INSTALL_PATH/hooks"
    local settings_dir="$HOME/.claude"
    local settings_f="$settings_dir/settings.json"
    mkdir -p "$settings_dir"
    [ ! -f "$settings_f" ] && echo '{"hooks":{}}' > "$settings_f"

    local python
    python=$(find_python)
    "$python" - <<PYEOF
import json
from pathlib import Path

sf = Path("$settings_f")
hd = Path("$hooks_dir")
try:
    data = json.loads(sf.read_text())
except:
    data = {}
if "hooks" not in data:
    data["hooks"] = {}

hooks_map = {
    "SessionStart":     "session_start.py",
    "UserPromptSubmit": "user_prompt_submit.py",
    "PostToolUse":      "post_tool_use.py",
    "Stop":             "session_end.py",
}
python_cmd = "python3"

for event, script in hooks_map.items():
    entry = [{"matcher":"","hooks":[{"type":"command","command":f'{python_cmd} "{hd / script}"'}]}]
    if event not in data["hooks"]:
        data["hooks"][event] = entry
    else:
        already = any(
            any(str(hd) in h.get("command","") for h in g.get("hooks",[]))
            for g in data["hooks"][event]
        )
        if not already:
            data["hooks"][event].extend(entry)

sf.write_text(json.dumps(data, indent=2, ensure_ascii=False))
print(f"Hooks en: {sf}")
PYEOF
}

install_ollama_linux() {
    local tgz="$ASSETS_DIR/ollama/ollama-linux.tgz"
    [ ! -f "$tgz" ] && { warn "Ollama Linux no encontrado en assets. Saltando."; return; }

    step "Instalando Ollama..."
    local tmp
    tmp=$(mktemp -d)
    tar -xzf "$tgz" -C "$tmp"
    local ollama_bin
    ollama_bin=$(find "$tmp" -name "ollama" -type f | head -1)
    [ -z "$ollama_bin" ] && { warn "Binario ollama no encontrado en el tgz"; return; }
    sudo install -m755 "$ollama_bin" /usr/local/bin/ollama
    rm -rf "$tmp"
    ok "Ollama instalado en /usr/local/bin/ollama"

    # Servicio systemd
    sudo tee /etc/systemd/system/ollama.service >/dev/null <<'EOF'
[Unit]
Description=Ollama
After=network-online.target

[Service]
ExecStart=/usr/local/bin/ollama serve
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable --now ollama 2>/dev/null || true
    ok "Servicio ollama habilitado"
}

install_model_linux() {
    local model_src="$ASSETS_DIR/model"
    [ ! -d "$model_src" ] && { warn "Directorio modelo no encontrado. Saltando."; return; }
    local dst="$HOME/.ollama/models"
    mkdir -p "$dst"
    cp -r "$model_src/." "$dst/"
    ok "Modelo copiado a $dst"
}

create_start_script() {
    local python
    python=$(find_python)
    cat > "$INSTALL_PATH/iniciar_motor.sh" <<EOF
#!/bin/bash
cd "$INSTALL_PATH"
$python ollama_chat.py "\$@"
EOF
    chmod +x "$INSTALL_PATH/iniciar_motor.sh"
    ok "Script de inicio: $INSTALL_PATH/iniciar_motor.sh"
}

# ── Flujo principal ───────────────────────────────────────────────────────────

main() {
    title "Motor_Inteligente_IA — Instalador Linux"
    check_bundle

    # Bienvenida
    if [ "$GUI_MODE" = "zenity" ]; then
        zenity --question --title="Motor Inteligente IA" \
            --text="Instalacion offline del Motor_Inteligente_IA.\n\nInclye:\n  • Motor KB + hooks\n  • Ollama + qwen3:1.7b\n\nContinuar?" \
            --ok-label="Instalar" --cancel-label="Cancelar" 2>/dev/null \
            || { echo "Cancelado."; exit 0; }
    else
        title "Bienvenida — Motor Inteligente IA"
        echo "  Instalacion offline: KB engine + Ollama + hooks"
        read -rp "  Continuar? [S/n]: " yn
        [[ "$yn" =~ ^[Nn] ]] && exit 0
    fi

    gui_ask_config

    gui_progress 10 "Copiando Motor_Inteligente_IA..."
    copy_motor_files

    gui_progress 30 "Configurando auth y adapter..."
    write_motor_auth

    gui_progress 45 "Configurando hooks Claude Code..."
    configure_claude_hooks

    gui_progress 55 "Creando script de inicio..."
    create_start_script

    if [ "$INSTALL_OLLAMA" = "true" ]; then
        gui_progress 65 "Instalando Ollama..."
        install_ollama_linux
    else
        warn "Ollama: omitido"
    fi

    if [ "$INSTALL_OLLAMA" = "true" ] && [ "$INSTALL_MODEL" = "true" ]; then
        gui_progress 82 "Copiando modelo qwen3:1.7b..."
        install_model_linux
    else
        warn "Modelo: omitido"
    fi

    gui_progress 100 "Completado"

    local summary="Instalacion completada.

Ruta:    $INSTALL_PATH
KB:      $HOME/.motor_inteligente/
Hooks:   $HOME/.claude/settings.json

Uso:
  $INSTALL_PATH/iniciar_motor.sh"

    gui_done "$summary"
    title "Instalacion exitosa"
    echo "$summary"
    ok "Listo."
}

main "$@"
