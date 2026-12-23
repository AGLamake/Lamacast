# Turn the built folder into a Velopack release: Setup.exe, the portable zip and the update packages.
# Put the previous releases into $Output first (vpk download github) to get delta updates.
param(
  [Parameter(Mandatory)][string]$Version,
  [string]$Folder = "build\dist\Lamacast",
  [string]$Output = "build\releases"
)
$ErrorActionPreference = "Stop"

# The install folder is %LocalAppData%\LamacastApp: Velopack removes it whole on uninstall, so it
# must not be %LocalAppData%\Lamacast, where the app keeps recordings and connections.
vpk pack --packId LamacastApp --packVersion $Version --packDir $Folder --mainExe Lamacast.exe `
  --packTitle Lamacast --packAuthors Lamacast --icon packaging\lamacast.ico --framework webview2 --outputDir $Output --skip-updates
if ($LASTEXITCODE -ne 0) { throw "vpk pack failed" }
