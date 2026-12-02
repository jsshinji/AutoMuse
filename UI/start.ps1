<#
.SYNOPSIS
  Start the TAN UI for daily use or an exhibition (UI/docs/04-demo-mode.md).

.DESCRIPTION
  Starts the UI server (BFF) and keeps it running: if it exits, it is started
  again after a few seconds, and the screens reconnect by themselves. Then opens
  the cockpit and explainer screens as kiosk windows (Edge, or Chrome).

  Modes:
    Exhibit  Live first; the attract loop starts after 60 s without activity and
             ends when someone sits down. Script A, falling back to script B.
    Replay   The attract loop from the start, no sensors or network needed.
             Script B.
    Daily    Live only; no attract loop.

  Recording is not allowed in Exhibit and Replay unless -AllowRecording is given
  (04-demo-mode section 4: visitors are not recorded without consent).

  Stop with Ctrl+C in this window; that also stops the server.

.EXAMPLE
  .\start.ps1
.EXAMPLE
  .\start.ps1 -Mode Replay -ExplainerPosition 1920,0
.EXAMPLE
  .\start.ps1 -Mode Daily -NoExplainer
#>
[CmdletBinding()]
param(
    [ValidateSet("Exhibit", "Replay", "Daily")]
    [string]$Mode = "Exhibit",
    [int]$Port = 17870,
    [switch]$AllowRecording,
    [switch]$NoBrowser,
    [switch]$NoExplainer,
    # Top-left corner of each kiosk window, in screen pixels. Put the explainer on
    # the second display, e.g. 1920,0 when the first one is 1920 px wide.
    [int[]]$CockpitPosition = @(0, 0),
    [int[]]$ExplainerPosition = @(1920, 0),
    # Path to msedge.exe or chrome.exe; found automatically when empty.
    [string]$Browser = ""
)

$ErrorActionPreference = "Stop"
$UiRoot = $PSScriptRoot
$ServerDir = Join-Path $UiRoot "server"
$WebDir = Join-Path $UiRoot "web"
$LogDir = Join-Path $UiRoot "logs"
$BaseUrl = "http://127.0.0.1:$Port"

function Write-Step([string]$Text) { Write-Host "[UI] $Text" }

function Find-Browser {
    if ($Browser) { return $Browser }
    $candidates = @(
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    )
    foreach ($path in $candidates) {
        if ($path -and (Test-Path $path)) { return $path }
    }
    return $null
}

function Open-Kiosk([string]$Exe, [string]$Name, [string]$Url, [int[]]$Position) {
    # A profile per window keeps them separate processes, each on its own display.
    $profileDir = Join-Path $UiRoot ".kiosk\$Name"
    $arguments = @(
        "--kiosk", $Url,
        "--user-data-dir=`"$profileDir`"",
        "--window-position=$($Position[0]),$($Position[1])",
        "--no-first-run",
        # The cockpit starts music when the BFF says so, with nobody at the screen.
        "--autoplay-policy=no-user-gesture-required"
    )
    if ($Exe -like "*msedge.exe") { $arguments += "--edge-kiosk-type=fullscreen" }
    Start-Process -FilePath $Exe -ArgumentList $arguments | Out-Null
    Write-Step "opened $Name ($Url)"
}

function Test-Server {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/healthz" -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Start-Server([string]$Stamp) {
    $out = Join-Path $LogDir "bff-$Stamp.log"
    $err = Join-Path $LogDir "bff-$Stamp.err.log"
    # --offline --frozen: never reach for the network; the environment is synced beforehand.
    return Start-Process -FilePath "uv" -ArgumentList @("run", "--offline", "--frozen", "python", "-m", "tan_ui") `
        -WorkingDirectory $ServerDir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
}

# --- checks -----------------------------------------------------------------------

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not on PATH. Install it, then run 'uv sync' in UI\server once (with network)."
}
if (-not (Test-Path (Join-Path $WebDir "dist\index.html"))) {
    if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
        throw "The web app is not built. Run 'npm ci' and 'npm run build' in UI\web once (with network)."
    }
    Write-Step "building the web app"
    Push-Location $WebDir
    try { npm run build | Out-Host } finally { Pop-Location }
}
if (Test-Server) {
    throw "Something already answers on $BaseUrl. Stop it first, or pass -Port."
}
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# --- settings for the server (inherited by the process) --------------------------

$env:UI_PORT = "$Port"
switch ($Mode) {
    "Exhibit" { $env:UI_INITIAL_MODE = "live"; $env:UI_ATTRACT_ENABLED = "true" }
    "Replay" { $env:UI_INITIAL_MODE = "attract"; $env:UI_ATTRACT_ENABLED = "true" }
    "Daily" { $env:UI_INITIAL_MODE = "live"; $env:UI_ATTRACT_ENABLED = "false" }
}
$recordingAllowed = ($Mode -eq "Daily") -or $AllowRecording.IsPresent
$env:UI_RECORDING_ALLOWED = if ($recordingAllowed) { "true" } else { "false" }
Write-Step "mode $Mode, recording $(if ($recordingAllowed) { 'allowed' } else { 'disabled' }), logs in $LogDir"

# --- run ------------------------------------------------------------------------------

$server = $null
$browserOpened = $false
try {
    while ($true) {
        $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
        $server = Start-Server $stamp
        # Touch the handle now, or ExitCode stays empty after the process ends.
        $null = $server.Handle
        Write-Step "server started (pid $($server.Id))"

        $deadline = (Get-Date).AddSeconds(60)
        while (-not (Test-Server) -and -not $server.HasExited -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 500
        }
        if (Test-Server) {
            Write-Step "ready: $BaseUrl/operator"
            if (-not $browserOpened -and -not $NoBrowser) {
                $exe = Find-Browser
                if ($exe) {
                    Open-Kiosk $exe "cockpit" "$BaseUrl/cockpit" $CockpitPosition
                    if (-not $NoExplainer) { Open-Kiosk $exe "explainer" "$BaseUrl/explainer" $ExplainerPosition }
                } else {
                    Write-Step "no Edge or Chrome found; open $BaseUrl/cockpit by hand"
                }
                $browserOpened = $true
            }
        } else {
            Write-Step "server did not answer within 60 s; see logs\bff-$stamp.err.log"
        }

        $server.WaitForExit()
        Write-Step "server exited (code $($server.ExitCode)) at $(Get-Date -Format 'HH:mm:ss'); restarting in 3 s"
        Start-Sleep -Seconds 3
    }
} finally {
    if ($server -and -not $server.HasExited) {
        Write-Step "stopping the server"
        # uv starts python as a child; take the whole tree down.
        & taskkill.exe /PID $server.Id /T /F | Out-Null
    }
}
