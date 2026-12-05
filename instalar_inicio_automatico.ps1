$ErrorActionPreference = 'Stop'

$taskName = 'Preguntitas - Agente visual'
$taskPath = '\'

$task = Get-ScheduledTask -TaskName $taskName -TaskPath $taskPath -ErrorAction SilentlyContinue
if ($task) {
    if ($task.State -eq 'Running') {
        Stop-ScheduledTask -TaskName $taskName -TaskPath $taskPath -ErrorAction SilentlyContinue
    }
    Unregister-ScheduledTask -TaskName $taskName -TaskPath $taskPath -Confirm:$false
    Write-Output 'Inicio automatico eliminado: Preguntitas solo se iniciara al ejecutar iniciar_en_segundo_plano.pyw.'
} else {
    Write-Output 'No habia ninguna tarea de inicio automatico registrada.'
}
