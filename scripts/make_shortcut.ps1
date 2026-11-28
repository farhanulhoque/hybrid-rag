# Create a "hybridrag" shortcut on the desktop (and in the Start menu) that runs start.ps1.
#
#   powershell -ExecutionPolicy Bypass -File scripts\make_shortcut.ps1
#
# Run it again after moving the project folder.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$start = Join-Path $root "start.ps1"
$icon = Join-Path $root "assets\hybridrag.ico"
$shell = New-Object -ComObject WScript.Shell

$targets = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "hybridrag.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "hybridrag.lnk")
)
foreach ($path in $targets) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$start`""
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = "Start hybridrag and open it in the browser"
    $lnk.WindowStyle = 7  # minimized: the window only shows the server log
    $lnk.Save()
    Write-Host "created $path"
}
