# Start the built app the way a clean Windows would (no Python on PATH, empty data folder),
# check that it serves the UI and the maps, then close its window and expect a clean exit.
param([string]$App = "build\dist\Lamacast\Lamacast.exe")
$ErrorActionPreference = "Stop"

$data = Join-Path ([IO.Path]::GetTempPath()) ("lamacast-smoke-" + [guid]::NewGuid())
New-Item -ItemType Directory $data | Out-Null
$start = New-Object Diagnostics.ProcessStartInfo (Resolve-Path $App)
$start.UseShellExecute = $false
$start.WorkingDirectory = $data
$start.EnvironmentVariables["PATH"] = "$env:SystemRoot\System32;$env:SystemRoot"
$start.EnvironmentVariables["LOCALAPPDATA"] = $data
foreach ($name in "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV") { $start.EnvironmentVariables.Remove($name) }
$proc = [Diagnostics.Process]::Start($start)

$log = Join-Path $data "Lamacast\app.log"
$page = $null
for ($i = 0; $i -lt 120 -and -not $page; $i++) {
  Start-Sleep -Milliseconds 500
  if ($proc.HasExited) { break }
  if (Test-Path $log) {
    $line = Select-String -Path $log -Pattern "serving (http://\S+)" | Select-Object -First 1
    if ($line) { $page = $line.Matches[0].Groups[1].Value }
  }
}
try {
  if (-not $page) { throw "the app did not start: $(if (Test-Path $log) { Get-Content $log -Raw })" }
  $index = Invoke-WebRequest "$page" -UseBasicParsing
  if ($index.Content -notmatch "<div id=`"root`">") { throw "the page is not the UI" }
  $map = Invoke-WebRequest "${page}maps/foy.webp" -UseBasicParsing
  if ($map.Headers["Content-Type"] -ne "image/webp") { throw "the maps are missing" }
  for ($i = 0; $i -lt 60 -and $proc.MainWindowHandle -eq 0; $i++) { Start-Sleep -Milliseconds 500; $proc.Refresh() }
  if ($proc.MainWindowHandle -eq 0) { throw "no window" }
  "window: $($proc.MainWindowTitle)"
  $proc.CloseMainWindow() | Out-Null
  if (-not $proc.WaitForExit(30000)) { throw "the app did not exit after its window closed" }
  if ($proc.ExitCode -ne 0) { throw "exit code $($proc.ExitCode)" }
  "ok: $page"
} finally {
  if (-not $proc.HasExited) { $proc.Kill() }
  Get-Content $log -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $data -ErrorAction SilentlyContinue
}
