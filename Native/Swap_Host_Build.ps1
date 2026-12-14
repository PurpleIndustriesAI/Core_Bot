<#
.SYNOPSIS
  Install a built Core Bot server bundle and web UI into a Windows host, or roll one back.

.DESCRIPTION
  Install: moves the host's resources\server and resources\ui into a time stamped folder under -ArchiveRoot, copies the
  new ones in, and writes build-stamp.json beside the server bundle so the app can report its source commit.
  -Native also installs resources\duckdb, the native module tree scripts/prepare-duckdb.mjs stages
  (dist-native\duckdb\win32-x64): DuckDB, resvg, the 1Password SDK, the Cursor SDK and the Claude Agent SDK. The
  packaged app ships it there; without it the Claude engine fails with "Cannot find module
  '@anthropic-ai/claude-agent-sdk'" and the Data engine cannot load DuckDB.
  Rollback: puts an archived set back, archiving the current set first. A set archived before resources\duckdb was
  installed has no duckdb folder, so rolling back to it moves the current one into the archive.
  Refuses to run while a Core Bot process from that host folder is running: chunks load lazily, so files must never
  change under a live server. Close Core Bot first, then start it again from the Start menu afterwards.

.EXAMPLE
  .\Swap_Host_Build.ps1 -HostDir '<BUILD_ROOT>\Core_Bot_Windows_Host_Branded_20261212' -Server '<STAGE_ROOT>\dist-server' -Ui '<STAGE_ROOT>\dist' -Commit 0123abc
.EXAMPLE
  .\Swap_Host_Build.ps1 -HostDir '<BUILD_ROOT>\Core_Bot_Windows_Host_Branded_20261212' -Server '<STAGE_ROOT>\dist-server' -Ui '<STAGE_ROOT>\dist' -Native '<STAGE_ROOT>\dist-native\duckdb\win32-x64' -Commit 0123abc
.EXAMPLE
  .\Swap_Host_Build.ps1 -HostDir '<BUILD_ROOT>\Core_Bot_Windows_Host_Branded_20261212' -Rollback '<BUILD_ROOT>\archive\host-swap-20261212-071500'
#>
[CmdletBinding(DefaultParameterSetName = 'Install')]
param(
  [Parameter(Mandatory)] [string] $HostDir,
  [Parameter(ParameterSetName = 'Install', Mandatory)] [string] $Server,
  [Parameter(ParameterSetName = 'Install', Mandatory)] [string] $Ui,
  [Parameter(ParameterSetName = 'Install', Mandatory)] [ValidatePattern('^[0-9a-fA-F]{7,40}$')] [string] $Commit,
  [Parameter(ParameterSetName = 'Install')] [string] $Note = '',
  [Parameter(ParameterSetName = 'Install')] [string] $Native = '',
  [Parameter(ParameterSetName = 'Rollback', Mandatory)] [string] $Rollback,
  [string] $ArchiveRoot = ''
)
$ErrorActionPreference = 'Stop'
if (-not $ArchiveRoot) { $ArchiveRoot = Join-Path (Split-Path -Parent $HostDir.TrimEnd('\', '/')) 'archive' }
$resources = Join-Path $HostDir 'resources'
foreach ($path in @($resources, (Join-Path $resources 'server'), (Join-Path $resources 'ui'))) {
  if (-not (Test-Path -LiteralPath $path -PathType Container)) { throw "Not a Core Bot host: $path is missing." }
}
$hostFull = (Resolve-Path -LiteralPath $HostDir).Path.TrimEnd('\')

# Check every input before anything moves.
if ($PSCmdlet.ParameterSetName -eq 'Rollback') {
  foreach ($name in 'server', 'ui') {
    if (-not (Test-Path -LiteralPath (Join-Path $Rollback $name) -PathType Container)) { throw "Rollback folder $Rollback has no $name." }
  }
} else {
  if (-not (Test-Path -LiteralPath (Join-Path $Server 'index.js'))) { throw "$Server has no index.js." }
  if (-not (Test-Path -LiteralPath (Join-Path $Ui 'index.html'))) { throw "$Ui has no index.html." }
  if ($Native) {
    foreach ($file in 'node_modules\@anthropic-ai\claude-agent-sdk\sdk.mjs', 'node_modules\@duckdb\node-api\package.json', 'node_modules\@resvg\resvg-js\package.json') {
      if (-not (Test-Path -LiteralPath (Join-Path $Native $file) -PathType Leaf)) { throw "$Native has no $file; stage it with node scripts/prepare-duckdb.mjs." }
    }
  }
}

# server and ui always; duckdb when it is being installed, or when a rollback has to restore or remove one.
$names = @('server', 'ui')
if ($PSCmdlet.ParameterSetName -eq 'Rollback') {
  if ((Test-Path -LiteralPath (Join-Path $Rollback 'duckdb')) -or (Test-Path -LiteralPath (Join-Path $resources 'duckdb'))) { $names += 'duckdb' }
} elseif ($Native) {
  $names += 'duckdb'
}

# Core Bot.exe from this host, or any process (a headless node server) whose command line names the host folder.
$running = Get-CimInstance Win32_Process | Where-Object {
  ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($hostFull + '\', [StringComparison]::OrdinalIgnoreCase)) -or
  ($_.CommandLine -and $_.CommandLine.IndexOf($hostFull, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.ProcessId -ne $PID)
}
if ($running) { throw "Core Bot from $hostFull is running (process $(@($running.ProcessId) -join ', ')). Close it first." }

function Copy-Tree([string] $From, [string] $To) {
  $p = Start-Process -FilePath robocopy.exe -ArgumentList @("`"$From`"", "`"$To`"", '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1') -WindowStyle Hidden -Wait -PassThru
  if ($p.ExitCode -ge 8) { throw "robocopy $From to $To failed with exit code $($p.ExitCode)." }
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$archive = Join-Path $ArchiveRoot "host-swap-$stamp"
New-Item -ItemType Directory -Force -Path $archive | Out-Null
$moved = @()

try {
  foreach ($name in $names) {
    if (-not (Test-Path -LiteralPath (Join-Path $resources $name))) { continue }
    Move-Item -LiteralPath (Join-Path $resources $name) -Destination (Join-Path $archive $name)
    $moved += $name
  }
  if ($PSCmdlet.ParameterSetName -eq 'Rollback') {
    foreach ($name in $names) {
      if (Test-Path -LiteralPath (Join-Path $Rollback $name)) { Copy-Tree (Join-Path $Rollback $name) (Join-Path $resources $name) }
    }
  } else {
    Copy-Tree $Server (Join-Path $resources 'server')
    Copy-Tree $Ui (Join-Path $resources 'ui')
    if ($Native) { Copy-Tree $Native (Join-Path $resources 'duckdb') }
    $hash = (Get-FileHash -LiteralPath (Join-Path $resources 'server\index.js') -Algorithm SHA256).Hash.ToLowerInvariant()
    $json = [ordered]@{ commit = $Commit.ToLowerInvariant(); serverSha256 = $hash; installedAt = (Get-Date).ToString('o'); note = $Note } | ConvertTo-Json
    # No byte order mark: Node's JSON.parse refuses one.
    [IO.File]::WriteAllText((Join-Path $resources 'server\build-stamp.json'), $json, [Text.UTF8Encoding]::new($false))
  }
} catch {
  # Put back what was moved, so the host is never left without its server or UI. A folder that was not there
  # before (a first resources\duckdb) is removed again.
  foreach ($name in $names) {
    if ($moved -contains $name) { continue }
    $target = Join-Path $resources $name
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
  }
  foreach ($name in $moved) {
    $target = Join-Path $resources $name
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
    Move-Item -LiteralPath (Join-Path $archive $name) -Destination $target
  }
  throw
}
[pscustomobject]@{ Host = $hostFull; Archived = $archive; Mode = $PSCmdlet.ParameterSetName }
