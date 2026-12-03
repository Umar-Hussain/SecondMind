# SecondMind launcher: starts everything on this computer and opens the app.
#
# Double-click the "SecondMind" shortcut on the desktop (it runs SecondMind.vbs, which runs this
# script without a console window). What it does:
#   1. if the web app (frontend/dist) is missing or older than its source, build it (needs Node.js);
#   2. if the server is not running yet, start it in the background (FastAPI + Stockfish, port 8000);
#   3. open the browser: first a small "starting" page that jumps into the app when it is ready.
# Everything runs locally; the only internet use is fetching your Lichess / Chess.com games and
# the optional AI explanations. Logs go to logs/server.out.log and logs/server.err.log.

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

try {
    if (Test-Up) {            # already running: just open it
        Start-Process $url
        exit 0
    }

    # Show the "starting" page at once so the click feels answered.
    Start-Process (Join-Path $PSScriptRoot "loading.html")

    # 1. the web app
    $dist = Join-Path $root "frontend\dist\index.html"
    $src = Join-Path $root "frontend\src"
    $needBuild = -not (Test-Path $dist)
    if (-not $needBuild) {
        $newest = Get-ChildItem $src -Recurse -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        $needBuild = $newest.LastWriteTime -gt (Get-Item $dist).LastWriteTime
    }
    if ($needBuild) {
        $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
        if (-not $npm) { throw "The web app has to be built once, but Node.js was not found. Install Node.js and start SecondMind again." }
        Push-Location (Join-Path $root "frontend")
        & $npm run build *> (Join-Path $logs "build.log")
        Pop-Location
    }

    # 2. the server
    $py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
    if (-not $py) { $py = (Get-Command py.exe -ErrorAction SilentlyContinue).Source }
    if (-not $py) { throw "Python was not found. Install Python 3.12 and start SecondMind again." }
    Start-Process -FilePath $py `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$port") `
        -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "server.out.log") -RedirectStandardError (Join-Path $logs "server.err.log")

    # 3. wait until it answers (the loading page opens the app by itself; this is the safety net)
    for ($i = 0; $i -lt 120 -and -not (Test-Up); $i++) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-Up)) { throw "The server did not start. See $logs\server.err.log for the reason." }
}
catch {
    Show-Error $_.Exception.Message
    exit 1
}
