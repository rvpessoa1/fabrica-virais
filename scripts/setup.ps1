$ErrorActionPreference = "Stop"

Write-Host "=== Fabrica Dark (Arquitetura) - Setup Gratuito e Local ===" -ForegroundColor Cyan

function Ensure-WingetPackage {
    param(
        [string]$CommandName,
        [string]$WingetId,
        [string]$Label
    )
    if (Get-Command $CommandName -ErrorAction SilentlyContinue) {
        Write-Host "[OK] $Label ja instalado." -ForegroundColor Green
        return
    }
    Write-Host "[INSTALANDO] $Label ($WingetId)..." -ForegroundColor Yellow
    winget install --id $WingetId --exact --accept-package-agreements --accept-source-agreements
}

Ensure-WingetPackage -CommandName "python" -WingetId "Python.Python.3.12" -Label "Python 3.12"
Ensure-WingetPackage -CommandName "node" -WingetId "OpenJS.NodeJS.LTS" -Label "Node.js LTS"
Ensure-WingetPackage -CommandName "ffmpeg" -WingetId "Gyan.FFmpeg" -Label "FFmpeg"
Ensure-WingetPackage -CommandName "ollama" -WingetId "Ollama.Ollama" -Label "Ollama"

Write-Host "`nAtualizando PATH na sessao atual..." -ForegroundColor Cyan
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

if (-not (Test-Path ".venv")) {
    Write-Host "Criando ambiente virtual Python (.venv)..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "Instalando dependencias Python..." -ForegroundColor Cyan
& "$RootDir\.venv\Scripts\python.exe" -m pip install --upgrade pip
& "$RootDir\.venv\Scripts\pip.exe" install -r requirements.txt

$KokoroDir = Join-Path $RootDir "models\kokoro"
New-Item -ItemType Directory -Force -Path $KokoroDir | Out-Null

$KokoroOnnx = Join-Path $KokoroDir "kokoro-v1.0.onnx"
$KokoroVoices = Join-Path $KokoroDir "voices-v1.0.bin"

if (-not (Test-Path $KokoroOnnx)) {
    Write-Host "Baixando Kokoro TTS neural PT-BR (kokoro-v1.0.onnx + voices-v1.0.bin)..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx" -OutFile $KokoroOnnx
    Invoke-WebRequest -Uri "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin" -OutFile $KokoroVoices
} else {
    Write-Host "[OK] Modelos Kokoro TTS ja presentes." -ForegroundColor Green
}

$PiperDir = Join-Path $RootDir "models\piper"
New-Item -ItemType Directory -Force -Path $PiperDir | Out-Null

$VoiceOnnx = Join-Path $PiperDir "pt_BR-faber-medium.onnx"
$VoiceJson = Join-Path $PiperDir "pt_BR-faber-medium.onnx.json"

if (-not (Test-Path $VoiceOnnx)) {
    Write-Host "Baixando voz PT-BR do Piper TTS (pt_BR-faber-medium)..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx?download=true" -OutFile $VoiceOnnx
    Invoke-WebRequest -Uri "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json?download=true" -OutFile $VoiceJson
} else {
    Write-Host "[OK] Voz Piper PT-BR ja presente." -ForegroundColor Green
}

Write-Host "Instalando dependencias Node/Remotion..." -ForegroundColor Cyan
Set-Location (Join-Path $RootDir "video-engine")
npm.cmd install
Set-Location $RootDir

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "Baixando modelo Ollama (qwen2.5:7b, ideal para 32 GB RAM)..." -ForegroundColor Cyan
    ollama pull qwen2.5:7b
}

Write-Host "`nSetup concluido! Ative o ambiente com: .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
