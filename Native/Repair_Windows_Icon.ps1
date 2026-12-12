# Repair only Core Bot's current user shortcut artwork; preserve the installed launch route.
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$NativeExe,
    [switch]$Desktop
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows only.' }
$exe = $null
if ($NativeExe) {
    $exe = Get-Item -LiteralPath $NativeExe
    if ($exe.PSIsContainer -or $exe.Name -notin @('Core Bot.exe','CoreBot.exe','Core_Bot.exe') -or
        ($exe.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Select the existing native Core Bot executable, not a browser or generic Electron executable.'
    }
}
$iconSource = Join-Path $PSScriptRoot 'Branding\Core_Bot.ico'
$expectedBlob = 'deafd8aca63a5901986690a254e5cf9185aa4d76'
function Get-GitBlobId([string]$Path) {
    [byte[]]$data = [IO.File]::ReadAllBytes($Path)
    [byte[]]$header = [Text.Encoding]::ASCII.GetBytes("blob $($data.Length)" + [char]0)
    $sha = [Security.Cryptography.SHA1]::Create()
    try {
        [byte[]]$combined = $header + $data
        return [BitConverter]::ToString($sha.ComputeHash($combined)).Replace('-','').ToLowerInvariant()
    } finally { $sha.Dispose() }
}
if ((Get-GitBlobId $iconSource) -ne $expectedBlob) { throw 'Core Bot icon integrity check failed.' }

$iconDir = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Core Bot\Branding'
$iconPath = Join-Path $iconDir 'Core_Bot.ico'
if ($iconPath.Contains(',')) { throw 'The icon path contains a comma, which is ambiguous in a Windows shortcut.' }
$programs = [Environment]::GetFolderPath('Programs')
if (-not $programs -or -not (Test-Path -LiteralPath $programs -PathType Container)) { throw 'Current user Start menu unavailable.' }
$links = @(Get-ChildItem -LiteralPath $programs -Filter 'Core Bot.lnk' -File -Recurse | Where-Object { $_.Name -eq 'Core Bot.lnk' } | ForEach-Object FullName)
if ($links.Count -eq 0 -and $exe) { $links = @(Join-Path $programs 'Core Bot.lnk') }
if ($Desktop) {
    $desktopFolder = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktopFolder -or -not (Test-Path -LiteralPath $desktopFolder -PathType Container)) { throw 'Current user desktop unavailable.' }
    $desktopLink = Join-Path $desktopFolder 'Core Bot.lnk'
    if ((Test-Path -LiteralPath $desktopLink -PathType Leaf) -or $exe) { $links += $desktopLink }
}
if ($links.Count -eq 0) { throw 'No current user Core Bot shortcut found. Use -NativeExe only with a verified installed Core Bot executable.' }
if (-not $PSCmdlet.ShouldProcess('Current user Core Bot shortcuts', 'Set Core Bot icon')) { return }

New-Item -ItemType Directory -Path $iconDir -Force | Out-Null
if (-not (Test-Path -LiteralPath $iconPath -PathType Leaf) -or (Get-GitBlobId $iconPath) -ne $expectedBlob) {
    Copy-Item -LiteralPath $iconSource -Destination $iconPath -Force
}
if ((Get-GitBlobId $iconPath) -ne $expectedBlob) { throw 'Installed icon verification failed.' }

$shell = New-Object -ComObject WScript.Shell
try {
    foreach ($link in $links) {
        $shortcut = $shell.CreateShortcut($link)
        if ($exe) {
            $shortcut.TargetPath = $exe.FullName
            $shortcut.Arguments = ''
            $shortcut.WorkingDirectory = $exe.DirectoryName
            $shortcut.Description = 'Core Bot'
        } elseif (-not $shortcut.TargetPath) {
            throw "No existing launch target: $link"
        }
        # Default: keep the same browser profile, arguments and launcher. No sign in changes.
        $target = $shortcut.TargetPath
        $arguments = $shortcut.Arguments
        $workingDirectory = $shortcut.WorkingDirectory
        $shortcut.IconLocation = "$iconPath,0"
        $shortcut.Save()
        $actual = $shell.CreateShortcut($link)
        if ($actual.TargetPath -ne $target -or $actual.Arguments -cne $arguments -or
            $actual.WorkingDirectory -ne $workingDirectory -or
            ($actual.IconLocation -replace ',\s*0$','') -ne $iconPath) {
            throw 'Core Bot shortcut verification failed.'
        }
        Write-Output "Verified shortcut: $link"
    }
} finally { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shell) }
Write-Output 'If an obsolete taskbar pin remains, unpin only that Core Bot entry and pin Core Bot from Start. Browser hosted windows may still group under Brave; shortcut artwork does not change the running process identity.'
