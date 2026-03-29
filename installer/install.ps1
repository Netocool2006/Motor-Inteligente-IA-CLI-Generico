#Requires -Version 5.1
<#
.SYNOPSIS
    Instalador grafico offline de Motor_Inteligente_IA
.DESCRIPTION
    Instala completamente sin internet:
      - Python 3.12 portable (embeddable, no modifica el sistema)
      - Motor_Inteligente_IA (KB engine + hooks)
      - Ollama + modelo qwen3:1.7b
    El instalador es un wizard de 4 pasos con interfaz grafica.
.PARAMETER Headless
    Instala sin GUI usando valores por defecto (para testing/CI).
.PARAMETER InstallPath
    Directorio destino (headless). Default: C:\Chance1\Motor_Inteligente_IA
.PARAMETER SkipOllama
    No instalar Ollama ni modelo (headless).
.NOTES
    Lanzar via install.bat para bypass de execution policy automatico.
#>
param(
    [switch]$Headless,
    [string]$InstallPath = "C:\Chance1\Motor_Inteligente_IA",
    [switch]$SkipOllama
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$INSTALLER_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$ASSETS_DIR    = Join-Path $INSTALLER_DIR "assets"

# ── Paleta de colores ─────────────────────────────────────────────────────────
$C_BG      = [System.Drawing.Color]::FromArgb(15, 15, 25)
$C_PANEL   = [System.Drawing.Color]::FromArgb(25, 25, 40)
$C_ACCENT  = [System.Drawing.Color]::FromArgb(110, 190, 255)
$C_SUCCESS = [System.Drawing.Color]::FromArgb(72, 200, 140)
$C_ERROR   = [System.Drawing.Color]::FromArgb(255, 90, 95)
$C_TEXT    = [System.Drawing.Color]::FromArgb(225, 225, 240)
$C_MUTED   = [System.Drawing.Color]::FromArgb(130, 130, 155)
$C_LOG_BG  = [System.Drawing.Color]::FromArgb(8, 8, 16)
$C_LOG_FG  = [System.Drawing.Color]::FromArgb(160, 220, 160)

$F_TITLE  = New-Object System.Drawing.Font("Segoe UI", 17, [System.Drawing.FontStyle]::Bold)
$F_STEP   = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
$F_BODY   = New-Object System.Drawing.Font("Segoe UI", 9)
$F_MONO   = New-Object System.Drawing.Font("Consolas", 8)
$F_BTN    = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Bold)
$F_SMALL  = New-Object System.Drawing.Font("Segoe UI", 8)

# ── Estado ───────────────────────────────────────────────────────────────────
$script:State = @{
    Step         = 0
    InstallPath  = "C:\Chance1\Motor_Inteligente_IA"
    MotorUser    = "motor_IA_NT"
    MotorPass    = "244800461"
    ConfigCLI    = "claude_code"
    ConfigHooks  = $true
    InstallOllama = $true
    InstallModel  = $true
    PythonExe    = ""
    Success      = $false
}

# ── Log ───────────────────────────────────────────────────────────────────────
$script:logBox = $null   # asignado mas adelante

function Write-Log([string]$msg, [string]$level = "info") {
    $ts     = Get-Date -Format "HH:mm:ss"
    $prefix = switch ($level) {
        "ok"    { "[OK]   " }; "err"  { "[ERR]  " }
        "warn"  { "[WARN] " }; "step" { "[>>]   " }
        default { "       " }
    }
    $line = "$ts $prefix $msg"
    if ($script:logBox) {
        $script:logBox.AppendText("$line`r`n")
        $script:logBox.ScrollToCaret()
        [System.Windows.Forms.Application]::DoEvents()
    }
    return $line
}

function Invoke-Step([string]$msg, [scriptblock]$action) {
    Write-Log $msg "step"
    try {
        & $action
        Write-Log "OK" "ok"
    } catch {
        Write-Log "FALLO: $($_.Exception.Message)" "err"
        throw
    }
    [System.Windows.Forms.Application]::DoEvents()
}

# ── Funciones de instalacion ──────────────────────────────────────────────────

function Install-PythonPortable {
    $zipSrc = Join-Path $ASSETS_DIR "python\python-embed-win.zip"
    $getPip = Join-Path $ASSETS_DIR "python\get-pip.py"
    $pyDir  = Join-Path $script:State.InstallPath "runtime\python"

    if (-not (Test-Path $zipSrc)) { throw "No encontrado: $zipSrc" }

    if (Test-Path $pyDir) { Remove-Item $pyDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $pyDir | Out-Null
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipSrc, $pyDir)

    # Habilitar site-packages en Python embeddable (editar ._pth)
    $pthFile = Get-ChildItem $pyDir -Filter "python3*._pth" | Select-Object -First 1
    if ($pthFile) {
        $lines = Get-Content $pthFile.FullName
        $lines = $lines -replace "^#\s*import site", "import site"
        $lines | Set-Content $pthFile.FullName -Encoding UTF8
    }

    $pyExe = Join-Path $pyDir "python.exe"
    $script:State.PythonExe = $pyExe

    # Bootstrap pip
    if (Test-Path $getPip) {
        Write-Log "Bootstrapping pip..." "step"
        & $pyExe $getPip --no-index 2>&1 | Out-Null
    }
}

function Copy-MotorFiles {
    $src = Join-Path $ASSETS_DIR "project\motor"
    $dst = $script:State.InstallPath

    if (-not (Test-Path $src)) { throw "No encontrado: $src" }

    # Copiar preservando estructura (sin sobreescribir datos de KB existentes)
    $protected = @(".motor_inteligente")  # no tocar datos del usuario
    Get-ChildItem $src -Recurse | ForEach-Object {
        $rel  = $_.FullName.Substring($src.Length + 1)
        $dest = Join-Path $dst $rel
        if ($_.PSIsContainer) {
            New-Item -ItemType Directory -Force -Path $dest | Out-Null
        } else {
            $destDir = Split-Path $dest
            New-Item -ItemType Directory -Force -Path $destDir | Out-Null
            Copy-Item $_.FullName -Destination $dest -Force
        }
    }
}

function Write-MotorAuth {
    # Hash SHA-256 de la contrasena
    $bytes  = [System.Text.Encoding]::UTF8.GetBytes($script:State.MotorPass)
    $sha256 = [System.Security.Cryptography.SHA256]::Create()
    $hash   = ($sha256.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") }) -join ""

    $auth = @{
        user          = $script:State.MotorUser
        password_hash = $hash
    } | ConvertTo-Json -Compress

    $authPath = Join-Path $script:State.InstallPath "motor_auth.json"
    Set-Content $authPath $auth -Encoding UTF8
}

function Write-AdapterConfig {
    $adapterDir = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".motor_inteligente"
    New-Item -ItemType Directory -Force -Path $adapterDir | Out-Null

    $adapter = @{
        cli            = $script:State.ConfigCLI
        configured_at  = (Get-Date -Format "o")
        motor_path     = $script:State.InstallPath
    } | ConvertTo-Json -Compress

    Set-Content (Join-Path $adapterDir "adapter.json") $adapter -Encoding UTF8
}

function ConvertTo-Hashtable($obj) {
    if ($obj -is [System.Management.Automation.PSCustomObject]) {
        $ht = @{}
        $obj.PSObject.Properties | ForEach-Object { $ht[$_.Name] = ConvertTo-Hashtable $_.Value }
        return $ht
    } elseif ($obj -is [Array]) {
        return @($obj | ForEach-Object { ConvertTo-Hashtable $_ })
    } else { return $obj }
}

function Configure-ClaudeHooks {
    if (-not $script:State.ConfigHooks) { return }
    if ($script:State.ConfigCLI -ne "claude_code") { return }

    $hooksDir  = Join-Path $script:State.InstallPath "hooks"
    $claudeDir = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".claude"
    $settingsF = Join-Path $claudeDir "settings.json"

    New-Item -ItemType Directory -Force -Path $claudeDir | Out-Null

    $settings = @{}
    if (Test-Path $settingsF) {
        try { $settings = ConvertTo-Hashtable (Get-Content $settingsF -Raw | ConvertFrom-Json) }
        catch { $settings = @{} }
    }

    $hookDef = @{
        hooks = @{
            SessionStart     = @(@{ matcher = ""; hooks = @(@{ type = "command"; command = "python `"$hooksDir\session_start.py`"" }) })
            UserPromptSubmit = @(@{ matcher = ""; hooks = @(@{ type = "command"; command = "python `"$hooksDir\user_prompt_submit.py`"" }) })
            PostToolUse      = @(@{ matcher = ""; hooks = @(@{ type = "command"; command = "python `"$hooksDir\post_tool_use.py`"" }) })
            Stop             = @(@{ matcher = ""; hooks = @(@{ type = "command"; command = "python `"$hooksDir\session_end.py`"" }) })
        }
    }

    # Merge -- no sobreescribir hooks de otros motores
    if (-not $settings.ContainsKey("hooks")) { $settings.hooks = @{} }
    foreach ($event in $hookDef.hooks.Keys) {
        if (-not $settings.hooks.ContainsKey($event)) {
            $settings.hooks[$event] = $hookDef.hooks[$event]
        } else {
            # Solo agregar si este motor no esta ya configurado
            $alreadyIn = $settings.hooks[$event] | Where-Object {
                ($_.hooks | Where-Object { $_.command -like "*$hooksDir*" }).Count -gt 0
            }
            if (-not $alreadyIn) {
                $settings.hooks[$event] = @($settings.hooks[$event]) + @($hookDef.hooks[$event])
            }
        }
    }

    $settings | ConvertTo-Json -Depth 10 | Set-Content $settingsF -Encoding UTF8
    Write-Log "Hooks configurados en: $settingsF" "ok"
}

function Install-Ollama {
    $setupExe = Join-Path $ASSETS_DIR "ollama\OllamaSetup.exe"
    $ollamaSrc = Join-Path $ASSETS_DIR "ollama"

    if (Test-Path $setupExe) {
        # Modo clasico: ejecutar instalador
        Write-Log "Ejecutando OllamaSetup.exe (requiere admin)..." "step"
        $proc = Start-Process $setupExe -ArgumentList "/SILENT" -Wait -PassThru
        if ($proc.ExitCode -notin @(0, 1)) { throw "OllamaSetup termino con codigo: $($proc.ExitCode)" }
    } elseif (Test-Path (Join-Path $ollamaSrc "ollama.exe")) {
        # Modo portable: copiar binarios directamente
        Write-Log "Instalando Ollama portable..." "step"
        $ollamaDst = Join-Path $script:State.InstallPath "runtime\ollama"
        New-Item -ItemType Directory -Force -Path $ollamaDst | Out-Null
        Copy-Item "$ollamaSrc\*" -Destination $ollamaDst -Recurse -Force

        # Agregar al PATH de usuario
        $userPath = [Environment]::GetEnvironmentVariable("PATH","User")
        if ($userPath -notlike "*$ollamaDst*") {
            [Environment]::SetEnvironmentVariable("PATH", "$ollamaDst;$userPath", "User")
            Write-Log "Ollama agregado al PATH" "ok"
        }
    } else {
        throw "No encontrado: ni OllamaSetup.exe ni ollama.exe en $ollamaSrc"
    }
}

function Install-OllamaModel {
    $modelSrc = Join-Path $ASSETS_DIR "model"
    if (-not (Test-Path $modelSrc)) { throw "No encontrado: $modelSrc" }
    $ollamaModels = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".ollama\models"
    New-Item -ItemType Directory -Force -Path $ollamaModels | Out-Null
    Copy-Item "$modelSrc\*" -Destination $ollamaModels -Recurse -Force
}

function Create-StartScript {
    $pyExe   = $script:State.PythonExe
    $motorPy = Join-Path $script:State.InstallPath "ollama_chat.py"

    $bat = @"
@echo off
title Motor Inteligente IA
"$pyExe" "$motorPy" %*
"@
    Set-Content (Join-Path $script:State.InstallPath "iniciar_motor.bat") $bat -Encoding UTF8
}

# ── Modo headless (DESPUES de funciones definidas) ───────────────────────────
if ($Headless) {
    $script:State.InstallPath   = $InstallPath
    $script:State.InstallOllama = (-not $SkipOllama)
    $script:State.InstallModel  = (-not $SkipOllama)

    function HL-Step([string]$msg, [scriptblock]$fn) {
        Write-Host "$(Get-Date -Format 'HH:mm:ss') [>>]  $msg" -ForegroundColor Cyan
        try { & $fn; Write-Host "$(Get-Date -Format 'HH:mm:ss') [OK]  OK" -ForegroundColor Green }
        catch { Write-Host "$(Get-Date -Format 'HH:mm:ss') [ERR] FALLO: $($_.Exception.Message)" -ForegroundColor Red; throw }
    }

    Write-Host "`n==== Motor_Inteligente_IA -- Headless Install ====" -ForegroundColor Cyan
    Write-Host "  Destino: $InstallPath`n" -ForegroundColor Gray

    try {
        HL-Step "Creando directorio" { New-Item -ItemType Directory -Force -Path $script:State.InstallPath | Out-Null }
        HL-Step "Python portable"   { Install-PythonPortable }
        HL-Step "Motor files"       { Copy-MotorFiles }
        HL-Step "motor_auth.json"   { Write-MotorAuth }
        HL-Step "adapter.json"      { Write-AdapterConfig }
        HL-Step "Claude hooks"      { Configure-ClaudeHooks }
        HL-Step "Start script"      { Create-StartScript }
        if (-not $SkipOllama) {
            HL-Step "Ollama"        { Install-Ollama }
            HL-Step "Modelo"        { Install-OllamaModel }
        }
        Write-Host "`n[OK] Instalacion completada: $InstallPath" -ForegroundColor Green
        exit 0
    } catch {
        Write-Host "`n[ERROR] Instalacion fallida: $_" -ForegroundColor Red
        exit 1
    }
}

# ── Construccion de la ventana ────────────────────────────────────────────────

$form = New-Object System.Windows.Forms.Form
$form.Text            = "Motor Inteligente IA -- Instalador"
$form.Size            = New-Object System.Drawing.Size(680, 560)
$form.StartPosition   = "CenterScreen"
$form.FormBorderStyle = "FixedSingle"
$form.MaximizeBox     = $false
$form.BackColor       = $C_BG

# ─ Header ────────────────────────────────────────────────────────────────────
$pHeader = New-Object System.Windows.Forms.Panel
$pHeader.Dock = "Top"; $pHeader.Height = 72; $pHeader.BackColor = $C_PANEL
$form.Controls.Add($pHeader)

$lblTitle = New-Object System.Windows.Forms.Label
$lblTitle.Text = "Motor Inteligente IA"; $lblTitle.Font = $F_TITLE
$lblTitle.ForeColor = $C_ACCENT; $lblTitle.Location = New-Object System.Drawing.Point(20,10)
$lblTitle.AutoSize = $true
$pHeader.Controls.Add($lblTitle)

$lblSub = New-Object System.Windows.Forms.Label
$lblSub.Text = "Instalador offline -- Base de conocimiento + Hooks para Claude Code"
$lblSub.Font = $F_SMALL; $lblSub.ForeColor = $C_MUTED
$lblSub.Location = New-Object System.Drawing.Point(22, 46); $lblSub.AutoSize = $true
$pHeader.Controls.Add($lblSub)

# Indicadores de paso
$stepNames = @("Bienvenida","Configuracion","Instalando","Listo")
for ($i = 0; $i -lt 4; $i++) {
    $sl = New-Object System.Windows.Forms.Label
    $sl.Name = "si_$i"; $sl.Text = "$($i+1). $($stepNames[$i])"
    $sl.Font = $F_SMALL; $sl.ForeColor = $C_MUTED
    $sl.Location = New-Object System.Drawing.Point((445 + $i*0), (10 + $i*15))
    $sl.AutoSize = $true
    $pHeader.Controls.Add($sl)
}

# ─ Content ───────────────────────────────────────────────────────────────────
$pContent = New-Object System.Windows.Forms.Panel
$pContent.Location = New-Object System.Drawing.Point(0, 72)
$pContent.Size = New-Object System.Drawing.Size(680, 420); $pContent.BackColor = $C_BG
$form.Controls.Add($pContent)

# ─ Footer ────────────────────────────────────────────────────────────────────
$pFooter = New-Object System.Windows.Forms.Panel
$pFooter.Dock = "Bottom"; $pFooter.Height = 58; $pFooter.BackColor = $C_PANEL
$form.Controls.Add($pFooter)

function New-FlatButton([string]$text, [int]$x, [int]$y, [int]$w=120, [int]$h=34,
                         $bg=$C_ACCENT, $fg=$C_BG) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $text; $b.Font = $F_BTN; $b.Size = New-Object System.Drawing.Size($w,$h)
    $b.Location = New-Object System.Drawing.Point($x,$y)
    $b.BackColor = $bg; $b.ForeColor = $fg; $b.FlatStyle = "Flat"
    $b.FlatAppearance.BorderSize = 0
    return $b
}

$btnBack = New-FlatButton "< Atras"  430 12 100 34 $C_MUTED $C_BG
$btnNext = New-FlatButton "Siguiente >" 545 12 120 34 $C_ACCENT $C_BG
$btnBack.Visible = $false
$pFooter.Controls.AddRange(@($btnBack, $btnNext))

# ══ PANEL 0 -- BIENVENIDA ══════════════════════════════════════════════════════
$p0 = New-Object System.Windows.Forms.Panel
$p0.Dock = "Fill"; $p0.BackColor = $C_BG; $pContent.Controls.Add($p0)

$l0t = New-Object System.Windows.Forms.Label
$l0t.Text = "Bienvenido"; $l0t.Font = $F_STEP; $l0t.ForeColor = $C_TEXT
$l0t.Location = New-Object System.Drawing.Point(30,25); $l0t.AutoSize = $true
$p0.Controls.Add($l0t)

$welcome_text = @"
Este instalador configurara el Motor_Inteligente_IA completamente offline.

Que se instalara:

  Motor_Inteligente_IA    Base de conocimiento persistente (KB)
                          Sistema de aprendizaje por iteracion
                          Hooks automaticos para Claude Code CLI
                          Adaptadores para otros CLIs (Gemini, etc.)

  Python 3.12 portable    Entorno Python independiente
                          No modifica Python del sistema (si existe)

  Ollama                  Motor LLM local (requiere permisos de admin)

  Modelo qwen3:1.7b       LLM local 100% offline (~1.2 GB)

Requisitos:
  Windows 10 / 11 (64-bit)     ~2 GB espacio libre en disco
  Permisos de administrador    (solo para instalar Ollama)

Haga clic en "Siguiente" para configurar la instalacion.
"@

$tb0 = New-Object System.Windows.Forms.RichTextBox
$tb0.Text = $welcome_text; $tb0.Font = $F_BODY; $tb0.BackColor = $C_BG
$tb0.ForeColor = $C_TEXT; $tb0.ReadOnly = $true; $tb0.BorderStyle = "None"
$tb0.Location = New-Object System.Drawing.Point(30,60); $tb0.Size = New-Object System.Drawing.Size(610,340)
$p0.Controls.Add($tb0)

# ══ PANEL 1 -- CONFIGURACION ══════════════════════════════════════════════════
$p1 = New-Object System.Windows.Forms.Panel
$p1.Dock = "Fill"; $p1.BackColor = $C_BG; $p1.Visible = $false; $pContent.Controls.Add($p1)

$l1t = New-Object System.Windows.Forms.Label
$l1t.Text = "Configuracion"; $l1t.Font = $F_STEP; $l1t.ForeColor = $C_TEXT
$l1t.Location = New-Object System.Drawing.Point(30,15); $l1t.AutoSize = $true
$p1.Controls.Add($l1t)

function Add-Field([System.Windows.Forms.Panel]$parent, [int]$y, [string]$lbl,
                   [string]$val, [bool]$pwd=$false) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $lbl; $l.Font = $F_SMALL; $l.ForeColor = $C_MUTED
    $l.Location = New-Object System.Drawing.Point(30,$y); $l.AutoSize = $true
    $parent.Controls.Add($l)
    $t = New-Object System.Windows.Forms.TextBox
    $t.Text = $val; $t.Font = $F_BODY; $t.BackColor = $C_PANEL; $t.ForeColor = $C_TEXT
    $t.BorderStyle = "FixedSingle"; $t.Location = New-Object System.Drawing.Point(30,($y+18))
    $t.Size = New-Object System.Drawing.Size(610,24)
    if ($pwd) { $t.PasswordChar = '*' }
    $parent.Controls.Add($t)
    return $t
}

$tf_path = Add-Field $p1 50  "Directorio de instalacion:"        $script:State.InstallPath
$tf_user = Add-Field $p1 105 "Usuario del Motor (credencial):"   $script:State.MotorUser
$tf_pass = Add-Field $p1 155 "Contrasena del Motor:"             $script:State.MotorPass $true

# CLI target
$l_cli = New-Object System.Windows.Forms.Label
$l_cli.Text = "Configurar hooks para:"; $l_cli.Font = $F_SMALL; $l_cli.ForeColor = $C_MUTED
$l_cli.Location = New-Object System.Drawing.Point(30, 215); $l_cli.AutoSize = $true
$p1.Controls.Add($l_cli)

$rb_claude = New-Object System.Windows.Forms.RadioButton
$rb_claude.Text = "Claude Code CLI"; $rb_claude.Font = $F_BODY; $rb_claude.ForeColor = $C_TEXT
$rb_claude.Checked = $true; $rb_claude.Location = New-Object System.Drawing.Point(30,235); $rb_claude.AutoSize = $true
$p1.Controls.Add($rb_claude)

$rb_manual = New-Object System.Windows.Forms.RadioButton
$rb_manual.Text = "Solo Motor (sin hooks -- configurar manualmente despues)"
$rb_manual.Font = $F_BODY; $rb_manual.ForeColor = $C_MUTED
$rb_manual.Location = New-Object System.Drawing.Point(200,235); $rb_manual.AutoSize = $true
$p1.Controls.Add($rb_manual)

# Componentes opcionales
$ck_ollama = New-Object System.Windows.Forms.CheckBox
$ck_ollama.Text = "Instalar Ollama (motor LLM local)"
$ck_ollama.Font = $F_BODY; $ck_ollama.ForeColor = $C_TEXT; $ck_ollama.Checked = $true
$ck_ollama.Location = New-Object System.Drawing.Point(30,280); $ck_ollama.AutoSize = $true
$p1.Controls.Add($ck_ollama)

$ck_model = New-Object System.Windows.Forms.CheckBox
$ck_model.Text = "Instalar modelo qwen3:1.7b (~1.2 GB)"
$ck_model.Font = $F_BODY; $ck_model.ForeColor = $C_TEXT; $ck_model.Checked = $true
$ck_model.Location = New-Object System.Drawing.Point(30,308); $ck_model.AutoSize = $true
$p1.Controls.Add($ck_model)

$ck_ollama.Add_CheckedChanged({ $ck_model.Enabled = $ck_ollama.Checked })

# ══ PANEL 2 -- INSTALANDO ═════════════════════════════════════════════════════
$p2 = New-Object System.Windows.Forms.Panel
$p2.Dock = "Fill"; $p2.BackColor = $C_BG; $p2.Visible = $false; $pContent.Controls.Add($p2)

$l2t = New-Object System.Windows.Forms.Label
$l2t.Name = "l2t"; $l2t.Text = "Instalando..."; $l2t.Font = $F_STEP; $l2t.ForeColor = $C_TEXT
$l2t.Location = New-Object System.Drawing.Point(30,15); $l2t.AutoSize = $true
$p2.Controls.Add($l2t)

$pb = New-Object System.Windows.Forms.ProgressBar
$pb.Minimum = 0; $pb.Maximum = 100; $pb.Value = 0
$pb.Location = New-Object System.Drawing.Point(30,50); $pb.Size = New-Object System.Drawing.Size(610,20)
$pb.Style = "Continuous"
$p2.Controls.Add($pb)

$l2s = New-Object System.Windows.Forms.Label
$l2s.Text = "Preparando..."; $l2s.Font = $F_BODY; $l2s.ForeColor = $C_ACCENT
$l2s.Location = New-Object System.Drawing.Point(30,76); $l2s.Size = New-Object System.Drawing.Size(610,18)
$p2.Controls.Add($l2s)

$script:logBox = New-Object System.Windows.Forms.RichTextBox
$logBox.Font = $F_MONO; $logBox.BackColor = $C_LOG_BG; $logBox.ForeColor = $C_LOG_FG
$logBox.ReadOnly = $true; $logBox.ScrollBars = "Vertical"
$logBox.Location = New-Object System.Drawing.Point(30,100); $logBox.Size = New-Object System.Drawing.Size(610,298)
$p2.Controls.Add($logBox)

# ══ PANEL 3 -- LISTO ══════════════════════════════════════════════════════════
$p3 = New-Object System.Windows.Forms.Panel
$p3.Dock = "Fill"; $p3.BackColor = $C_BG; $p3.Visible = $false; $pContent.Controls.Add($p3)

$l3icon = New-Object System.Windows.Forms.Label
$l3icon.Name = "l3icon"; $l3icon.Text = "OK"
$l3icon.Font = New-Object System.Drawing.Font("Segoe UI",34,[System.Drawing.FontStyle]::Bold)
$l3icon.ForeColor = $C_SUCCESS; $l3icon.Location = New-Object System.Drawing.Point(295,30)
$l3icon.AutoSize = $true
$p3.Controls.Add($l3icon)

$l3t = New-Object System.Windows.Forms.Label
$l3t.Name = "l3t"; $l3t.Text = "Instalacion completada"
$l3t.Font = $F_STEP; $l3t.ForeColor = $C_TEXT
$l3t.Location = New-Object System.Drawing.Point(30,110); $l3t.AutoSize = $true
$p3.Controls.Add($l3t)

$tb3 = New-Object System.Windows.Forms.RichTextBox
$tb3.Name = "tb3"; $tb3.Font = $F_BODY; $tb3.BackColor = $C_BG; $tb3.ForeColor = $C_TEXT
$tb3.ReadOnly = $true; $tb3.BorderStyle = "None"
$tb3.Location = New-Object System.Drawing.Point(30,145); $tb3.Size = New-Object System.Drawing.Size(610,225)
$p3.Controls.Add($tb3)

# ── Logica de navegacion ──────────────────────────────────────────────────────
$allPanels = @($p0,$p1,$p2,$p3)

function Update-Indicators {
    for ($i = 0; $i -lt 4; $i++) {
        $sl = $pHeader.Controls["si_$i"]
        if (-not $sl) { continue }
        if ($i -eq $script:State.Step) { $sl.ForeColor = $C_ACCENT;   $sl.Font = $F_BTN }
        elseif ($i -lt $script:State.Step) { $sl.ForeColor = $C_SUCCESS; $sl.Font = $F_SMALL }
        else { $sl.ForeColor = $C_MUTED; $sl.Font = $F_SMALL }
    }
}

function Show-Step([int]$n) {
    $script:State.Step = $n
    for ($i = 0; $i -lt $allPanels.Count; $i++) { $allPanels[$i].Visible = ($i -eq $n) }
    Update-Indicators
    switch ($n) {
        0 { $btnBack.Visible = $false; $btnNext.Text = "Siguiente >"; $btnNext.Visible = $true; $btnNext.BackColor = $C_ACCENT }
        1 { $btnBack.Visible = $true;  $btnNext.Text = "Instalar";    $btnNext.BackColor = $C_ACCENT }
        2 { $btnBack.Visible = $false; $btnNext.Visible = $false }
        3 { $btnBack.Visible = $false; $btnNext.Text = "Cerrar"; $btnNext.Visible = $true
            $btnNext.BackColor = if ($script:State.Success) { $C_SUCCESS } else { $C_ERROR } }
    }
}

function Start-Installation {
    Show-Step 2

    # Leer config
    $script:State.InstallPath   = $tf_path.Text.Trim()
    $script:State.MotorUser     = $tf_user.Text.Trim()
    $script:State.MotorPass     = $tf_pass.Text.Trim()
    $script:State.ConfigCLI     = if ($rb_claude.Checked) { "claude_code" } else { "manual" }
    $script:State.ConfigHooks   = $rb_claude.Checked
    $script:State.InstallOllama = $ck_ollama.Checked
    $script:State.InstallModel  = $ck_model.Checked

    $steps = @(
        @{ pct=8;  msg="Creando directorio de instalacion";  fn={ New-Item -ItemType Directory -Force -Path $script:State.InstallPath | Out-Null } }
        @{ pct=22; msg="Extrayendo Python 3.12 portable";    fn={ Install-PythonPortable } }
        @{ pct=45; msg="Copiando Motor_Inteligente_IA";      fn={ Copy-MotorFiles } }
        @{ pct=58; msg="Configurando credenciales (motor_auth.json)"; fn={ Write-MotorAuth } }
        @{ pct=65; msg="Guardando configuracion del adapter"; fn={ Write-AdapterConfig } }
        @{ pct=72; msg="Configurando hooks de Claude Code";  fn={ Configure-ClaudeHooks } }
        @{ pct=80; msg="Creando script de inicio";           fn={ Create-StartScript } }
        @{ pct=88; msg="Instalando Ollama";                  fn={ if ($script:State.InstallOllama) { Install-Ollama } else { Write-Log "Ollama: omitido" "warn" } } }
        @{ pct=96; msg="Copiando modelo qwen3:1.7b";         fn={ if ($script:State.InstallOllama -and $script:State.InstallModel) { Install-OllamaModel } else { Write-Log "Modelo: omitido" "warn" } } }
        @{ pct=100; msg="Finalizando";                       fn={ Write-Log "Motor_Inteligente_IA instalado correctamente." "ok" } }
    )

    $script:State.Success = $true
    foreach ($s in $steps) {
        $l2s.Text = $s.msg
        $pb.Value = $s.pct
        [System.Windows.Forms.Application]::DoEvents()
        try {
            Invoke-Step $s.msg $s.fn
        } catch {
            $script:State.Success = $false
            $p2.Controls["l2t"].ForeColor = $C_ERROR
            $p2.Controls["l2t"].Text = "Error en la instalacion"
            $btnNext.Text = "Cerrar"; $btnNext.Visible = $true; $btnNext.BackColor = $C_ERROR
            return
        }
    }

    $l2s.Text = "Completado"
    $p2.Controls["l2t"].Text = "Instalacion exitosa"
    $p2.Controls["l2t"].ForeColor = $C_SUCCESS

    $cliNote = if ($script:State.ConfigHooks) {
        "Hooks configurados en: $env:USERPROFILE\.claude\settings.json`nReinicia Claude Code para activarlos."
    } else {
        "Hooks NO configurados. Ejecuta installer\setup.py para configurar manualmente."
    }

    $p3.Controls["tb3"].Text = @"
Instalacion completada correctamente.

Rutas:
  Motor:    $($script:State.InstallPath)
  Python:   $($script:State.InstallPath)\runtime\python\python.exe
  KB datos: $env:USERPROFILE\.motor_inteligente\

Claude Code:
  $cliNote

Credencial del Motor:
  Usuario: $($script:State.MotorUser)
  Hash SHA-256 guardado en: $($script:State.InstallPath)\motor_auth.json

Para verificar la instalacion:
  "$($script:State.PythonExe)" "$($script:State.InstallPath)\core\knowledge_base.py" stats
"@

    Show-Step 3
}

# ── Events ────────────────────────────────────────────────────────────────────
$btnNext.Add_Click({
    switch ($script:State.Step) {
        0 { Show-Step 1 }
        1 { Start-Installation }
        3 { $form.Close() }
    }
})
$btnBack.Add_Click({
    if ($script:State.Step -eq 1) { Show-Step 0 }
})

# ── Arrancar ──────────────────────────────────────────────────────────────────
Show-Step 0
[System.Windows.Forms.Application]::Run($form)
