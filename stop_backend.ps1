# Stop uvicorn/python backends on a TCP port (default 8000)
$ErrorActionPreference = "SilentlyContinue"
$port = 8000
if ($args.Count -ge 1 -and $args[0] -match '^\d+$') {
    $port = [int]$args[0]
}

Write-Host "Stopping backends on port $port ..."
taskkill /F /IM uvicorn.exe 2>$null | Out-Null

$pids = @{}
try {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.OwningProcess -gt 0 } |
        ForEach-Object { $pids[[int]$_.OwningProcess] = $true }
} catch { }

netstat -ano | Select-String (":${port}\s+.*LISTENING") | ForEach-Object {
    if ($_.Line -match '\s(\d+)\s*$') {
        $pids[[int]$matches[1]] = $true
    }
}

Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'main:app|uvicorn' } |
    ForEach-Object { $pids[[int]$_.ProcessId] = $true }

# uvicorn --reload on Windows: parent may exit but spawn workers still hold the port
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'multiprocessing\.spawn.*spawn_main' } |
    ForEach-Object {
        $pids[[int]$_.ProcessId] = $true
        if ($_.CommandLine -match 'parent_pid=(\d+)') {
            $pids[[int]$matches[1]] = $true
        }
    }

foreach ($procId in $pids.Keys) {
    $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($p) {
        Write-Host "  kill PID $procId $($p.ProcessName)"
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        cmd /c "taskkill /F /PID $procId" 2>$null | Out-Null
    }
}

Start-Sleep -Seconds 3
$still = netstat -ano | Select-String (":${port}\s+.*LISTENING")
if ($still) {
    Write-Host "WARNING: port $port still LISTENING. End those PIDs in Task Manager."
    $still | ForEach-Object { Write-Host "  $($_.Line.Trim())" }
} else {
    Write-Host "Port $port is free."
}
