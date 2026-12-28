# Tries tabmancer-setup.exe (tests.yml): where nothing of tabmancer is, it installs with no window, looks at what is there, takes
# it away and looks again. Then where uv has put one already, and where pipx has: the setup takes its place (/MOVE). It changes
# this account's PATH, shortcuts and Codex hooks, as tabmancer does: for a machine of CI's.
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Wheel)
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI: it installs for real." }
function Same($what, $is, $should) { if ("$is" -ne "$should") { throw "${what}: $is, not $should" }; "ok  $what" }
function OwnPath { (Get-Item HKCU:\Environment).GetValue("Path", "", "DoNotExpandEnvironmentNames") }

$home_ = "$env:LOCALAPPDATA\Programs\tabmancer"
$menu = "$([Environment]::GetFolderPath('Programs'))\tabmancer.lnk"
$apps = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\tabmancer"
$before = OwnPath
$words = $before.TrimEnd(";")
$ends = $before.Substring($words.Length)  # a ";" that ends it stays its end
$env:TABMANCER_SETUP_FROM = "tabmancer[desktop,terminal] @ $(([Uri](Resolve-Path $Wheel).Path).AbsoluteUri)"

$run = Start-Process (Resolve-Path $Setup) -ArgumentList "/S" -Wait -PassThru
Same "the setup's exit code" $run.ExitCode 0
Same "its Start menu entry" (Test-Path $menu) $true
Same "PATH" (OwnPath) ($words ? "$words;$home_\bin$ends" : "$home_\bin")
Same "in Settings > Apps" (Get-ItemProperty $apps).DisplayName "tabmancer"
$env:QT_QPA_PLATFORM = "offscreen"
$python = "$home_\tools\tabmancer\Scripts\python.exe"
Same "its window's code" (& $python -c "import tabmancer.desktop.main, tabmancer.app, tabmancer.winsetup as w; print(w.home())") $home_
& "$home_\bin\tabmancer.exe" team --help | Out-Null
Same "its command" $LASTEXITCODE 0

$busy = Start-Process $python -ArgumentList '-c "import time; time.sleep(60)"' -PassThru -WindowStyle Hidden
Start-Sleep 2
$run = Start-Process "$home_\uninstall.exe" -ArgumentList "/S", "_?=$home_" -Wait -PassThru
Same "taking it away while it runs" $run.ExitCode 3
Same "it is whole then" (Test-Path $python) $true
taskkill /PID $busy.Id /T /F | Out-Null
Start-Sleep 2

$run = Start-Process "$home_\uninstall.exe" -ArgumentList "/S", "_?=$home_" -Wait -PassThru
Same "taking it away" $run.ExitCode 0
Same "what is left" ((Get-ChildItem $home_ -Force).Name -join " ") "uninstall.exe"  # it cannot take itself away when told where it is
Same "PATH again" (OwnPath) $before
Same "the Start menu again" (Test-Path $menu) $false
Same "Settings > Apps again" (Test-Path $apps) $false
Remove-Item -Recurse -Force $home_

# --- the place of an old one ---

function Setup([string[]]$with) { (Start-Process (Resolve-Path $Setup) -ArgumentList (@("/S") + $with) -Wait -PassThru).ExitCode }
function NewTerminal {  # what the command starts in a terminal opened now: the PATH as Windows has it, not this script's
    $had = $env:PATH
    $env:PATH = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    try { (Get-Command tabmancer -CommandType Application -ErrorAction Ignore | Select-Object -First 1).Source } finally { $env:PATH = $had }
}
function Starts($link) { (New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath }
function HookRuns { (Get-Content $hooks -Raw | ConvertFrom-Json).hooks.PostToolUse[0].hooks[0].command.Split(" -I ")[0].Trim('"') }

$desktop = "$([Environment]::GetFolderPath('Desktop'))\tabmancer.lnk"
$login = "$([Environment]::GetFolderPath('Startup'))\tabmancer at login.lnk"
$hooks = "$env:USERPROFILE\.codex\hooks.json"
New-Item -ItemType Directory -Force (Split-Path $hooks) | Out-Null
uv tool update-shell
$env:PATH = "$(uv tool dir --bin);$env:PATH"

uv tool install --quiet -e .
Same "one from its source is left alone" (Setup "/MOVE") 1
Same "and nothing is put beside it" (Test-Path $home_) $false
uv tool uninstall --quiet tabmancer

foreach ($by in "uv", "pipx") {
    "`n--- one installed with $by"
    if ($by -eq "uv") {
        uv tool install --quiet $env:TABMANCER_SETUP_FROM
        $old = "$(uv tool dir)\tabmancer"; $bin = uv tool dir --bin
    } else {
        pipx install $env:TABMANCER_SETUP_FROM
        $old = "$(pipx environment --value PIPX_LOCAL_VENVS)\tabmancer"; $bin = pipx environment --value PIPX_BIN_DIR
        $env:PATH = "$bin;$env:PATH"
    }
    Same "the command" (NewTerminal) "$bin\tabmancer.exe"
    tabmancer shortcut | Out-Null
    tabmancer startup on | Out-Null
    tabmancer codex-hooks install | Out-Null
    Same "the desktop shortcut" (Starts $desktop) "$bin\tabmancer-desktop.exe"
    Same "Codex's hooks" (HookRuns) "$old\Scripts\python.exe"
    $before = OwnPath

    $busy = Start-Process "$old\Scripts\python.exe" -ArgumentList '-c "import time; time.sleep(60)"' -PassThru -WindowStyle Hidden
    Start-Sleep 2
    Same "while the old one runs" (Setup "/MOVE") 3
    Same "nothing is installed then" (Test-Path $home_) $false
    taskkill /PID $busy.Id /T /F | Out-Null
    Start-Sleep 2

    $code = Setup "/MOVE"
    if ($code -eq 6) { & $python -m tabmancer.winsetup moved $old }  # its words: a setup with no window shows none
    Same "the setup's exit code" $code 0
    Same "the old one" (Test-Path $old) $false
    Same "its launchers" @(Get-ChildItem $bin -Filter "tabmancer*").Count 0
    Same "the command in a new terminal" (NewTerminal) "$home_\bin\tabmancer.exe"
    & (NewTerminal) team --help | Out-Null
    Same "it runs" $LASTEXITCODE 0
    Same "the desktop shortcut now" (Starts $desktop) "$home_\bin\tabmancer-desktop.exe"
    Same "the login shortcut now" (Starts $login) "$home_\bin\tabmancer-startup.exe"
    Same "Codex's hooks now" (HookRuns) $python

    $run = Start-Process "$home_\uninstall.exe" -ArgumentList "/S", "_?=$home_" -Wait -PassThru
    Same "taking it away" $run.ExitCode 0
    Same "PATH again" (OwnPath) $before
    Same "its shortcuts and hooks" (@($menu, $desktop, $login, $hooks | Where-Object { Test-Path $_ }) -join " ") ""
    Same "the command, with none left" (NewTerminal) ""
    Remove-Item -Recurse -Force $home_
}
exit 0
