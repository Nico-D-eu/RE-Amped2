<#
.SYNOPSIS
    Pack the launcher zip: RE-Amped2-v<version>-Windows-x64.zip, holding
    RE-Amped2-Prepare.exe and recomplauncher.json.

.DESCRIPTION
    RecompLauncher installs a release's portable Windows .zip, picked by the
    system and processor in its name, and reads recomplauncher.json beside
    the program. It doesn't run installers, so the zip has no setup program:
    RE-Amped2-Prepare.exe is the installer binary under the name of what it
    does there. The launcher runs it as the windowless "prepare" step
    (--prepare), which builds the game from the player's disc into the
    unpacked folder, then starts RE-Amped2.exe. Every new release builds
    again (the launcher runs the step after each update; the build marker in
    recompdata\ makes a reinstall of the same release say "Already built").

    build.ps1 runs this on the unsigned installer; the release workflow runs
    it again on the signed one.

.EXAMPLE
    .\installer\pack-launcher-zip.ps1 -Exe .\installer\dist\RE-Amped2-Setup.exe
#>
param(
    [Parameter(Mandatory = $true)] [string]$Exe,
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
$Installer = $PSScriptRoot
if (-not $Out) { $Out = Split-Path -Parent (Resolve-Path $Exe) }

[xml]$proj = Get-Content (Join-Path $Installer 'Amped2Installer.csproj')
$version = ($proj.Project.PropertyGroup | Where-Object { $_.Version } | Select-Object -First 1).Version
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "No version in Amped2Installer.csproj (found '$version')" }

$json = Get-Content (Join-Path $Installer 'recomplauncher.json') -Raw -Encoding UTF8
if ($json -notmatch 'RE-Amped2-Prepare\.exe') { throw 'recomplauncher.json must name RE-Amped2-Prepare.exe as the prepare program' }

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipPath = Join-Path $Out "RE-Amped2-v$version-Windows-x64.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath }
$zip = [System.IO.Compression.ZipFile]::Open($zipPath, 'Create')
try {
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
        $zip, (Resolve-Path $Exe), 'RE-Amped2-Prepare.exe', [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
    $entry = $zip.CreateEntry('recomplauncher.json')
    $w = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding $false))
    $w.Write($json)
    $w.Dispose()
} finally {
    $zip.Dispose()
}
Write-Host ("Launcher zip: {0} ({1:N1} MB)" -f $zipPath, ((Get-Item $zipPath).Length / 1MB))
