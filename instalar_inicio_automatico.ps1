$ErrorActionPreference = 'Stop'

$taskName = 'Preguntitas - Agente visual'
$taskPath = '\'
$projectRoot = $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$pythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
$launcher = Join-Path $projectRoot 'iniciar_en_segundo_plano.pyw'

foreach ($requiredFile in @($python, $pythonw, $launcher, (Join-Path $projectRoot '.env'))) {
    if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
        throw "Falta $requiredFile. Configura el entorno virtual y el archivo .env antes de instalar el inicio automatico."
    }
}

$currentUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$launcherArgument = '"' + $launcher + '"'
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $launcherArgument -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $currentUser
$principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

function Get-PreguntitasProcess {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
        Where-Object { $_.ExecutablePath -eq $python -and $_.CommandLine -match '\bagent_client\.py\b' }
}

$previousTask = Get-ScheduledTask -TaskName $taskName -TaskPath $taskPath -ErrorAction SilentlyContinue
if ($previousTask.State -eq 'Running' -and (
    $previousTask.Actions[0].Execute -ne $pythonw -or
    $previousTask.Actions[0].Arguments -ne $launcherArgument
)) {
    $previousAgents = @(Get-PreguntitasProcess)
    Stop-ScheduledTask -TaskName $taskName -TaskPath $taskPath
    foreach ($agent in (Get-PreguntitasProcess | Where-Object { $_.ProcessId -in $previousAgents.ProcessId })) {
        taskkill.exe /PID $agent.ProcessId /T /F | Out-Null
    }
}
Register-ScheduledTask -TaskName $taskName -TaskPath $taskPath -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Inicia Preguntitas al entrar en Windows. Atajo Ctrl + Shift + Espacio.' -Force | Out-Null

$task = Get-ScheduledTask -TaskName $taskName -TaskPath $taskPath
if ($task.State -ne 'Running') {
    if (-not (Get-PreguntitasProcess)) {
        Start-ScheduledTask -TaskName $taskName -TaskPath $taskPath
    }
}

Write-Output 'Inicio automatico de Preguntitas configurado. Usa Ctrl + Shift + Espacio.'
