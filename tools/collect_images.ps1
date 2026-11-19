param(
    [ValidateSet('Start','Stop','Status')][string]$Action = 'Status',
    [int]$Limit = 0,
    [string]$FromDir
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$processed = Join-Path $root 'data\processed'
$stopFile = Join-Path $processed 'm1a.stop'
$progressFile = Join-Path $processed 'm1a_progress.json'
New-Item -ItemType Directory -Force -Path $processed | Out-Null
if ($Action -eq 'Stop') {
    New-Item -ItemType File -Force -Path $stopFile | Out-Null
    Write-Output 'Stop requested. The active request will finish; checkpoints will be saved. Check Status before resuming.'
    exit
}
if ($Action -eq 'Status') {
    if (Test-Path -LiteralPath $progressFile) {
        $state = Get-Content -LiteralPath $progressFile -Raw -Encoding utf8 | ConvertFrom-Json
        $running = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
        if ($state.state -eq 'running' -and -not $running) {
            # Python checks the actual writer lock before changing stale state.
            Push-Location $root
            try { & (Join-Path $root '.venv\Scripts\python.exe') -X utf8 -m data_pipeline.collection_supervisor --reconcile }
            finally { Pop-Location }
            $state = Get-Content -LiteralPath $progressFile -Raw -Encoding utf8 | ConvertFrom-Json
        }
        $state | Select-Object run_id,pid,state,processed_count,selected_count,status_counts,image_requests,updated_at,log_path
        $running = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
        Write-Output "Recorded process alive: $([bool]$running)"
        if ($state.log_path -and (Test-Path -LiteralPath $state.log_path)) {
            Get-Content -LiteralPath $state.log_path -Tail 3 -Encoding utf8
        }
    } else { Write-Output 'No collection progress yet.' }
    exit
}
# Probe the same one-byte lock used by Python before removing the stop request.
$lockPath = Join-Path $processed 'm1a.lock'
$lockStream = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'ReadWrite')
try { $lockStream.Lock(0,1); $lockStream.Unlock(0,1) }
catch { throw 'A collector is already running. Wait for it to stop before starting another.' }
finally { $lockStream.Dispose() }
if (Test-Path -LiteralPath $stopFile) { Remove-Item -LiteralPath $stopFile }
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create the project .venv first.' }
$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$stdout = Join-Path $logs "$stamp.stdout.jsonl"
$stderr = Join-Path $logs "$stamp.stderr.log"
$arguments = @('-X','utf8','-u','-m','data_pipeline.collection_supervisor')
if ($Limit -gt 0) { $arguments += @('--limit', [string]$Limit) }
if ($FromDir) {
    if ($FromDir.Contains('"')) { throw 'Invalid path quote.' }
    $arguments += @('--from-dir', ('"' + [IO.Path]::GetFullPath($FromDir) + '"'))
}
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $root `
    -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
$launch = [ordered]@{ launcher_pid=$process.Id; started_at=(Get-Date).ToString('o');
    stdout=$stdout; stderr=$stderr; limit=$Limit; note='Verify started/item events; launch alone is not completion.' }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $processed 'm1a_launch.json') -Encoding utf8
$launch | ConvertTo-Json
