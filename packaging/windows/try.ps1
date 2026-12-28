# Tries tabmancer-setup.exe where nothing of tabmancer is (tests.yml): installs with no window, looks at what is there, takes it
# away and looks again. It changes this account's PATH and Start menu, as the setup does: for a machine of CI's.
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
exit 0
