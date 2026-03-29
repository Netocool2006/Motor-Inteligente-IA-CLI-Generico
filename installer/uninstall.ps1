#Requires -Version 5.1
<#
.SYNOPSIS
    Desinstalador de Motor_Inteligente_IA
.PARAMETER InstallPath
    Directorio donde esta instalado el motor. Default: C:\Chance1\Motor_Inteligente_IA
.PARAMETER KeepData
    Conserva los datos de KB (~/.motor_inteligente/).
.PARAMETER Silent
    No pide confirmacion.
#>
param(
    [string]$InstallPath = "C:\Chance1\Motor_Inteligente_IA",
    [switch]$KeepData,
    [switch]$Silent
)

# ── Helpers ───────────────────────────────────────────────────────────────────
function Log-Ok([string]$msg)   { Write-Host "  [OK]  $msg" -ForegroundColor Green }
function Log-Warn([string]$msg) { Write-Host "  [!]   $msg" -ForegroundColor Yellow }
function Log-Err([string]$msg)  { Write-Host "  [ERR] $msg" -ForegroundColor Red }
function Log-Step([string]$msg) { Write-Host "`n  >>  $msg" -ForegroundColor Cyan }

Write-Host "`n============================================" -ForegroundColor DarkRed
Write-Host "  Motor_Inteligente_IA -- Desinstalador" -ForegroundColor Red
Write-Host "============================================" -ForegroundColor DarkRed
Write-Host "  Directorio: $InstallPath"
if (-not $KeepData) {
    Write-Host "  Datos KB:   $env:USERPROFILE\.motor_inteligente\ (se eliminara)"
} else {
    Write-Host "  Datos KB:   conservados (-KeepData)" -ForegroundColor Yellow
}
Write-Host ""

# Confirmacion interactiva si no es Silent
if (-not $Silent) {
    $confirm = Read-Host "  Continuar con la desinstalacion? [s/N]"
    if ($confirm -notmatch "^[sS]") {
        Write-Host "  Desinstalacion cancelada." -ForegroundColor Yellow
        exit 0
    }
}

$errors = 0

# ── 1. Eliminar hooks de ~/.claude/settings.json ──────────────────────────────
Log-Step "Limpiando hooks de Claude Code..."
$settingsF = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".claude\settings.json"
if (Test-Path $settingsF) {
    try {
        $hooksDir = Join-Path $InstallPath "hooks"
        $json = Get-Content $settingsF -Raw | ConvertFrom-Json
        $changed = $false
        $events = @("SessionStart","UserPromptSubmit","PostToolUse","Stop","PreToolUse")
        foreach ($evt in $events) {
            if ($json.hooks.$evt) {
                $before = @($json.hooks.$evt)
                $after  = @($before | ForEach-Object {
                    $entry = $_
                    $filteredHooks = @($entry.hooks | Where-Object { $_.command -notlike "*$hooksDir*" })
                    if ($filteredHooks.Count -gt 0) {
                        $entry.hooks = $filteredHooks
                        $entry
                    }
                })
                if ($after.Count -ne $before.Count) { $changed = $true }
                if ($after.Count -eq 0) {
                    $json.hooks.PSObject.Properties.Remove($evt)
                } else {
                    $json.hooks.$evt = $after
                }
            }
        }
        if ($changed) {
            $json | ConvertTo-Json -Depth 10 | Set-Content $settingsF -Encoding UTF8
            Log-Ok "Hooks limpiados de settings.json"
        } else {
            Log-Warn "No se encontraron hooks de este motor"
        }
    } catch {
        Log-Warn "No se pudo limpiar settings.json: $_"
    }
} else {
    Log-Warn "settings.json no encontrado"
}

# Datos KB en directorio home real del usuario
$realHome = [Environment]::GetFolderPath("UserProfile")

# ── 2. Eliminar archivos del motor ─────────────────────────────────────────────
Log-Step "Eliminando directorio del motor: $InstallPath"
if (Test-Path $InstallPath) {
    try {
        Remove-Item $InstallPath -Recurse -Force
        Log-Ok "Directorio eliminado"
    } catch {
        Log-Err "No se pudo eliminar $InstallPath : $_"
        $errors++
    }
} else {
    Log-Warn "Directorio no encontrado: $InstallPath"
}

# ── 3. Eliminar datos de KB (opcional) ────────────────────────────────────────
$dataDir = Join-Path $realHome ".motor_inteligente"
if (-not $KeepData) {
    Log-Step "Eliminando datos de KB: $dataDir"
    if (Test-Path $dataDir) {
        try {
            Remove-Item $dataDir -Recurse -Force -ErrorAction Stop
            Log-Ok "Datos de KB eliminados"
        } catch {
            Log-Warn "Algunos archivos estan bloqueados: $($_.Exception.Message)"
            Get-ChildItem $dataDir -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
                try { Remove-Item $_.FullName -Force -ErrorAction Stop } catch {}
            }
            try {
                Remove-Item $dataDir -Recurse -Force -ErrorAction Stop
                Log-Ok "Datos de KB eliminados (segundo intento)"
            } catch {
                Log-Warn "KB parcialmente eliminada. Archivos bloqueados en: $dataDir"
                Log-Warn "Cierra procesos que usen la KB y elimina manualmente: $dataDir"
                $errors++
            }
        }
    } else {
        Log-Warn "Directorio de datos no encontrado"
    }
} else {
    Log-Ok "Datos de KB conservados en: $dataDir"
}

# ── Resumen ────────────────────────────────────────────────────────────────────
Write-Host ""
if ($errors -eq 0) {
    Write-Host "  [OK] Motor_Inteligente_IA desinstalado correctamente." -ForegroundColor Green
    exit 0
} else {
    Write-Host "  [!] Desinstalacion completada con $errors error(es)." -ForegroundColor Yellow
    exit 1
}
