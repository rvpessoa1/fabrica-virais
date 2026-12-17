param(
    [string]$Time = "03:00",
    [ValidateSet("kokoro", "edge", "piper")]
    [string]$VoiceEngine = "kokoro",
    [switch]$Unregister
)

$TaskName = "FabricaDarkMaestroArquitetura"
$RootDir = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarefa agendada '$TaskName' removida." -ForegroundColor Yellow
    exit 0
}

if (-not (Test-Path $PythonExe)) {
    Write-Error "Python do .venv não encontrado em $PythonExe. Execute scripts\setup.ps1 primeiro."
    exit 1
}

$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "-u -m src.maestro --run-once --voice-engine $VoiceEngine" `
    -WorkingDirectory $RootDir

$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Executa o Agente Maestro da Fabrica Dark para produzir 1 video diario de arquitetura." `
    -Force | Out-Null

Write-Host "Tarefa '$TaskName' agendada diariamente as $Time (voz: $VoiceEngine)." -ForegroundColor Green
