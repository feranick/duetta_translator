# duettat-shell.ps1 - a PowerShell window with the duettat commands (Start menu: "duettat PowerShell"; installed by duettat-setup)
$bin = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:Path = "$bin;" + $env:Path
Set-Location $HOME
$host.UI.RawUI.WindowTitle = "duettat"
Write-Host "duettat (duetta-translator)" -ForegroundColor Cyan
& "$bin\duettat.cmd" --version
Write-Host ""
Write-Host "  duettat session                the session window: the bridge, the request, the go-ahead, STOP"
Write-Host "  duettat bridge start | stop    the session window opened in this account's desktop (also over SSH) | the task removed"
Write-Host "  duettat bridge at-logon        the session window at each log-in of this account"
Write-Host "  duettat bridge status | ping   is it running, which version | one round trip through it"
Write-Host "  duettat instrument             the Duetta now (read only)"
Write-Host "  duettat connect                the Claude app's entry for another computer (duettat-mcp over SSH)"
Write-Host "  duettat format                 the study format"
Write-Host "  duettat run FILE / study-status ID / cancel ID"
Write-Host "  duettat --help                 every command"
Write-Host ""
Write-Host "Guides: $bin\..\docs   Examples: $bin\..\examples   Connect from another computer: $bin\..\connect.txt"
Write-Host "Your profile: $HOME\duettat   Results: $HOME\duettat_runs"
Write-Host ""
