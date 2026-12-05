# SecondMind launcher: starts everything on this computer, always with the latest code, and opens the app.
#
# Double-click the "SecondMind" shortcut on the desktop (it runs SecondMind.vbs, which runs this
# script without a console window). What it does, in order:
#   1. if the web app (frontend/dist) is missing or older than its source, build it (needs Node.js);
#   2. if a server is already running but is OLDER than the backend code (or the course files), stop
#      it, so the changes are used. A server that is up to date is left alone;
#   3. start the server in the background if it is not running (FastAPI + Stockfish, port 8000);
#   4. open the browser: first a small "starting" page that jumps into the app when it is ready.
# Everything runs locally; the only internet use is fetching your Lichess / Chess.com games and
# the optional AI explanations. Logs go to logs/server.out.log and logs/server.err.log.
#
# -NoBrowser starts or refreshes the server without opening a browser window (used for testing).

param([switch]$NoBrowser)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$port = 8000
$url = "http://localhost:$port"
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Test-Up {
    try { return ((Invoke-WebRequest "http://127.0.0.1:$port/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) }
    catch { return $false }
}

function Show-Error($text) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($text, "SecondMind", "OK", "Error") | Out-Null
}

# The process that is listening on our port (the running server), or $null.
function Get-Server {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue }
    return $null
}

# Time of the most recent change among the given folders' files (matching the patterns).
function Get-Newest($folders, $patterns) {
    $items = foreach ($f in $folders) {
        if (Test-Path $f) { Get-ChildItem $f -Recurse -File -Include $patterns -ErrorAction SilentlyContinue }
    }
    $latest = $items | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($latest) { return $latest.LastWriteTime }
    return [datetime]::MinValue
}

function Open-Page($target) { if (-not $NoBrowser) { Start-Process $target } }

try {
    # Is the web app out of date?
    $dist = Join-Path $root "frontend\dist\index.html"
    $needBuild = -not (Test-Path $dist)
    if (-not $needBuild) {
        $srcNewest = Get-Newest @((Join-Path $root "frontend\src"), (Join-Path $root "frontend\public")) @("*")
        $pkg = Get-Item (Join-Path $root "frontend\package.json") -ErrorAction SilentlyContinue
        if ($pkg -and $pkg.LastWriteTime -gt $srcNewest) { $srcNewest = $pkg.LastWriteTime }
        $needBuild = $srcNewest -gt (Get-Item $dist).LastWriteTime
    }

    # Is a running server older than the code it should be running?
    $up = Test-Up
    $stale = $false
    if ($up) {
        $server = Get-Server
        $backendNewest = Get-Newest @((Join-Path $root "backend\app"), (Join-Path $root "backend\data")) @("*.py", "*.json", "*.tsv")
        if ($server -and $server.StartTime -lt $backendNewest) { $stale = $true }
    }

    if ($up -and -not $stale -and -not $needBuild) {   # everything is current: just open it
        Open-Page $url
        exit 0
    }

    # Show the "starting" page at once so the click feels answered.
    Open-Page (Join-Path $PSScriptRoot "loading.html")

    if ($needBuild) {
        $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
        if (-not $npm) { throw "The web app has to be built, but Node.js was not found. Install Node.js and start SecondMind again." }
        Push-Location (Join-Path $root "frontend")
        & $npm run build *> (Join-Path $logs "build.log")
        $buildOk = $?
        Pop-Location
        if (-not $buildOk) { throw "The web app could not be built. See $logs\build.log for the reason." }
    }

    if ($stale) {   # stop the old server (and the Stockfish it started) so the new code is loaded
        Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
        Get-Process -Name "stockfish*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 20 -and (Test-Up); $i++) { Start-Sleep -Milliseconds 300 }
    }

    if (-not (Test-Up)) {
        $py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
        if (-not $py) { $py = (Get-Command py.exe -ErrorAction SilentlyContinue).Source }
        if (-not $py) { throw "Python was not found. Install Python 3.12 and start SecondMind again." }
        Start-Process -FilePath $py `
            -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$port") `
            -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $logs "server.out.log") -RedirectStandardError (Join-Path $logs "server.err.log")
        # wait until it answers (the loading page opens the app by itself; this is the safety net)
        for ($i = 0; $i -lt 120 -and -not (Test-Up); $i++) { Start-Sleep -Milliseconds 500 }
        if (-not (Test-Up)) { throw "The server did not start. See $logs\server.err.log for the reason." }
    }
}
catch {
    Show-Error $_.Exception.Message
    exit 1
}
