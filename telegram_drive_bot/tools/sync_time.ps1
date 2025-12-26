try {
    Write-Host "[sync_time] Установка NTP-пиров и обновление конфига..."
    w32tm /config /manualpeerlist:"time.windows.com,0x9 pool.ntp.org,0x9 time.google.com,0x9" /syncfromflags:manual /update

    Write-Host "[sync_time] Устанавливаю автозапуск службы w32time и перезапускаю..."
    sc config w32time start= auto | Out-Null
    Stop-Service w32time -ErrorAction SilentlyContinue
    Start-Service w32time

    Write-Host "[sync_time] Принудительная синхронизация (w32tm /resync)..."
    $res = w32tm /resync 2>&1
    Write-Host $res

    Write-Host "[sync_time] Статус службы времени (w32tm /query /status):"
    $status = w32tm /query /status 2>&1
    Write-Host $status

    Write-Host "[sync_time] Текущее локальное время:"; Get-Date

    # Сохраним вывод в файл для удобства
    $outFile = Join-Path -Path (Split-Path -Parent $MyInvocation.MyCommand.Definition) -ChildPath "..\sync_time_result.txt"
    "$((Get-Date).ToString())`n`nRESYNC OUTPUT:`n$res`n`nSTATUS:`n$status`n" | Out-File -FilePath $outFile -Encoding UTF8
    Write-Host "[sync_time] Результат сохранён в: $outFile"
    exit 0
} catch {
    Write-Host "[sync_time] Ошибка: $_"
    exit 2
}
