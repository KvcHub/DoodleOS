# Tests for install/from-windows.ps1 that run anywhere PowerShell 7 does (Linux, the Mac, the build VM):
#   pwsh -NoProfile -File tests/install/from-windows.tests.ps1
# 1. The script parses, and uses nothing Windows PowerShell 5.1 (what `powershell` starts on Windows) can't read.
# 2. It runs through 14 situations with stand-ins for every Windows-only command (bcdedit, Resize-Partition,
#    Mount-DiskImage, BITS...). The stand-ins record what the script asks for and change nothing; the start-up
#    menu edits run for real on copies of the ISO's own menu files (fixtures/grub, from a built ISO).
# Exit code 0 when everything passes. What this can't show: the real Windows commands' behaviour on a real PC.
param(
  [string]$Script = (Join-Path $PSScriptRoot '../../install/from-windows.ps1'),
  [string]$GrubDir = (Join-Path $PSScriptRoot 'fixtures/grub')
)
$ErrorActionPreference = 'Stop'
$Script = (Resolve-Path $Script).Path
$failed = 0
function Check($name, [bool]$ok, $detail = '') {
  if ($ok) { Write-Host "  ok    $name" -ForegroundColor Green }
  else { Write-Host "  FAIL  $name $detail" -ForegroundColor Red; $script:failed++ }
}

# ---- 1. syntax, and what Windows PowerShell 5.1 can read
Write-Host "from-windows.ps1: syntax"
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Script, [ref]$tokens, [ref]$errors)
Check 'parses without errors' ($errors.Count -eq 0) (($errors | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ')
$ps7ops = $tokens | Where-Object { 'QuestionQuestion', 'QuestionQuestionEquals', 'QuestionDot', 'QuestionLBracket', 'AndAnd', 'OrOr', 'QuestionMark' -contains $_.Kind.ToString() }
Check 'no PowerShell 7-only operators (?? ?. ?: && ||)' (-not $ps7ops) (($ps7ops | ForEach-Object { "$($_.Text)@$($_.Extent.StartLineNumber)" }) -join ' ')
$ps7params = $ast.FindAll({ $args[0] -is [System.Management.Automation.Language.CommandAst] }, $true) | Where-Object {
  $n = $_.GetCommandName(); $ps = @($_.CommandElements | Where-Object { $_ -is [System.Management.Automation.Language.CommandParameterAst] } | ForEach-Object ParameterName)
  ($n -eq 'ForEach-Object' -and $ps -contains 'Parallel') -or ($n -eq 'Get-Content' -and $ps -contains 'AsByteStream') -or
  ($n -eq 'Join-Path' -and $ps -contains 'AdditionalChildPath') -or
  ($n -match '^Invoke-(WebRequest|RestMethod)$' -and ($ps | Where-Object { 'SkipCertificateCheck', 'Resume', 'MaximumRetryCount', 'SkipHttpErrorCheck' -contains $_ }))
}
Check 'no PowerShell 7-only parameters' (-not $ps7params) (($ps7params | ForEach-Object { $_.Extent.Text }) -join ' | ')
$nonAscii = @([IO.File]::ReadAllBytes($Script) | Where-Object { $_ -gt 127 }).Count
Check 'plain ASCII (5.1 reads a file without a BOM as the ANSI code page)' ($nonAscii -eq 0) "$nonAscii bytes"
if ($failed) { exit 1 }

# ---- 2. the script's own steps, with stand-ins
$src = Get-Content -Raw $Script
$adminLine = '$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()'
if (-not $src.Contains($adminLine)) { throw "the administrator check changed; update this test" }
$T = Join-Path ([IO.Path]::GetTempPath()) ("from-windows-tests-" + [guid]::NewGuid())
New-Item -ItemType Directory $T | Out-Null
$test = Join-Path $T 'under-test.ps1'
Set-Content -NoNewline -Path $test -Value $src.Replace($adminLine, '$me = Get-TestPrincipal')
$GB = [int64]1GB; $MB = [int64]1MB

function Get-TestPrincipal { $o = [pscustomobject]@{}; $o | Add-Member ScriptMethod IsInRole { param($r) $global:S.Admin }; $o }
function Confirm-SecureBootUEFI { if ($S.Bios) { throw [System.PlatformNotSupportedException]::new("Cmdlet not supported on this platform") }; $true }
function Get-CimInstance { [pscustomobject]@{ TotalPhysicalMemory = [int64]$S.MemGB * $GB } }
function Read-Host($p) { $a = if ($Ans.Count) { $Ans.Dequeue() } else { '' }; Write-Host "[asked] $p -> '$a'"; $a }
function Get-PSDrive($Name) { [pscustomobject]@{ Name = $Name; Free = [int64]$S.FreeGB * $GB } }
function Start-BitsTransfer($Source, $Destination) { Rec "BITS $Source"; if ($S.NoBits) { throw "The BITS service is disabled" }; Copy-Item "$TT/fake.iso" $Destination }
function Invoke-WebRequest([switch]$UseBasicParsing, $Uri, $OutFile) {
  Rec "IWR $Uri"
  if ($Uri -like '*.sha256') {
    $h = if ($S.BadSum) { '0' * 64 } else { (Microsoft.PowerShell.Utility\Get-FileHash "$TT/fake.iso").Hash.ToLower() }
    Set-Content $OutFile "$h  doodleos.iso"
  } else { Copy-Item "$TT/fake.iso" $OutFile }
}
function Get-Partition([Parameter(ValueFromPipeline)]$InputObject, $DriveLetter, $DiskNumber, $PartitionNumber) {
  if ($DriveLetter -eq 'C') { return [pscustomobject]@{ Size = [int64]$S.CSizeGB * $GB; DiskNumber = 0; PartitionNumber = 3 } }
  $global:NewPart
}
function Get-PartitionSupportedSize($DriveLetter) { [pscustomobject]@{ SizeMin = [int64]$S.MinGB * $GB; SizeMax = [int64]$S.CSizeGB * $GB } }
function Get-BitLockerVolume($MountPoint) { if ($S.BitLocker) { [pscustomobject]@{ ProtectionStatus = 'On' } } }
function Suspend-BitLocker($MountPoint, $RebootCount) { Rec "Suspend-BitLocker $MountPoint x$RebootCount" }
function Resize-Partition($DriveLetter, $Size) { Rec ("Resize-Partition {0}: gives up {1} MB" -f $DriveLetter, (([int64]$S.CSizeGB * $GB - $Size) / $MB)) }
function New-Partition($DiskNumber, $Size, [switch]$AssignDriveLetter) {
  Rec ("New-Partition disk {0} {1} MB letter={2}" -f $DiskNumber, ($Size / $MB), $AssignDriveLetter.IsPresent)
  $global:NewPart = [pscustomobject]@{ DiskNumber = $DiskNumber; PartitionNumber = 5; DriveLetter = $(if ($S.NoPartLetter) { [char]0 } else { [char]'E' }) }
  $global:NewPart
}
function Format-Volume($Partition, $FileSystem, $NewFileSystemLabel, [switch]$Confirm) { Rec "Format-Volume $FileSystem $NewFileSystemLabel"; [pscustomobject]@{} }
function Add-PartitionAccessPath([Parameter(ValueFromPipeline)]$InputObject, [switch]$AssignDriveLetter) { process { Rec "Add-PartitionAccessPath"; $global:NewPart.DriveLetter = [char]'G' } }
function Mount-DiskImage($ImagePath, [switch]$PassThru) { Rec "Mount-DiskImage $(Split-Path -Leaf $ImagePath)"; [pscustomobject]@{ ImagePath = $ImagePath } }
function Dismount-DiskImage($ImagePath) { Rec "Dismount-DiskImage" }
function Get-Volume($DiskImage) { $global:VolTries++; [pscustomobject]@{ DriveLetter = $(if ($VolTries -gt $S.LateLetter) { [char]'F' } else { [char]0 }) } }
function Start-Sleep($Milliseconds) { }
function Get-Item($Path) { if ($Path -like '*live*filesystem.squashfs') { return [pscustomobject]@{ Length = [int64]1.5GB } }; Microsoft.PowerShell.Management\Get-Item $Path }
function robocopy { Rec "robocopy $($args[0]) -> $($args[1])"; Copy-Item -Recurse "$TT/iso/*" "$TT/dst/"; $global:LASTEXITCODE = 1 }
function Get-ChildItem($Path, $Filter, [switch]$Recurse) { Microsoft.PowerShell.Management\Get-ChildItem "$TT/dst/boot/grub" -Filter $Filter -Recurse }
function bcdedit {
  Rec ("bcdedit " + ($args -join ' '))
  if ($args[0] -eq '/copy') { 'The entry was successfully copied to {6a1f3c2e-1b2d-4c5e-9f00-0123456789ab}.' } else { 'The operation completed successfully.' }
}
function Restart-Computer { Rec "Restart-Computer" }
function Join-Path($Path, $ChildPath) { if ($Path -match '^[A-Za-z]:\\$') { "$Path$ChildPath" } else { Microsoft.PowerShell.Management\Join-Path $Path $ChildPath } }
function Rec($m) { $global:Calls.Add($m) }

function Run($name, [hashtable]$o, [hashtable]$params, [int]$exit, [string[]]$want = @(), [string[]]$never = @()) {
  $s = @{ Admin = $true; Bios = $false; MemGB = 16; Arch = 'AMD64'; Answers = @('n', 'n'); FreeGB = 100; CSizeGB = 476; MinGB = 120
          NoBits = $false; BadSum = $false; LateLetter = 0; NoPartLetter = $false; BitLocker = $false; PreISO = $false; PreBad = $false }
  foreach ($k in $o.Keys) { $s[$k] = $o[$k] }
  $global:S = $s; $global:Calls = [Collections.Generic.List[string]]::new(); $global:Ans = [Collections.Queue]::new(); $global:VolTries = 0
  foreach ($a in $s.Answers) { $global:Ans.Enqueue($a) }
  $global:TT = Join-Path $T ([guid]::NewGuid())
  New-Item -ItemType Directory "$TT/temp", "$TT/iso/boot/grub", "$TT/dst" | Out-Null
  Copy-Item "$GrubDir/*.cfg" "$TT/iso/boot/grub/"
  [IO.File]::WriteAllBytes("$TT/fake.iso", [byte[]](1..200))
  $env:TEMP = "$TT/temp"; $env:PROCESSOR_ARCHITECTURE = $s.Arch
  $isoName = "doodleos-1.05-$(if ($s.Arch -eq 'ARM64') { 'arm64' } else { 'amd64' }).iso"
  if ($s.PreISO) { Copy-Item "$TT/fake.iso" "$TT/temp/$isoName" }
  if ($s.PreBad) { [IO.File]::WriteAllBytes("$TT/temp/$isoName", [byte[]](9..99)) }
  $p = @{}; foreach ($k in $params.Keys) { $p[$k] = if ($params[$k] -is [string] -and $params[$k] -eq '<fake iso>') { "$TT/fake.iso" } else { $params[$k] } }

  Write-Host "`n$name"
  $global:LASTEXITCODE = 0
  $out = try { & $test @p *>&1 | ForEach-Object { "$_" } } catch { "THREW: $_"; $global:LASTEXITCODE = 99 }
  $code = $LASTEXITCODE
  $text = ($out + $Calls) -join "`n"
  Check "exit code $exit" ($code -eq $exit) "(got $code)`n$text"
  foreach ($w in $want) { Check "says/does: $w" ($text.Contains($w)) }
  foreach ($n in $never) { Check "never: $n" (-not $text.Contains($n)) }
  if ($exit -ne 0) {
    $touched = $Calls | Where-Object { $_ -match '^(Resize-Partition|New-Partition|Format-Volume|bcdedit|Suspend-BitLocker|Restart-Computer)' }
    Check 'changes nothing on the PC' (-not $touched) ($touched -join '; ')
  } else {
    $g = Get-Content -Raw "$TT/dst/boot/grub/grub.cfg"; $c = Get-Content -Raw "$TT/dst/boot/grub/config.cfg"
    $lines = ([regex]::Matches($g, 'boot=live')).Count
    Check "all $lines kernel lines run from memory (toram), once" ($lines -gt 0 -and ([regex]::Matches($g, 'boot=live toram')).Count -eq $lines -and $g -notmatch 'toram toram')
    Check 'menu waits 2 seconds' ($c -match '(?m)^set timeout=2$' -and $c -notmatch '(?m)^set timeout=3')
    Check 'start-up entry: copy, device, path, firmware order, once' (
      ($Calls -match '^bcdedit /copy \{bootmgr\}').Count -eq 1 -and ($Calls -match '^bcdedit /set \{6a1f.*\} device partition=[A-Z]:$').Count -eq 1 -and
      ($Calls -match '^bcdedit /set \{fwbootmgr\} displayorder').Count -eq 1 -and ($Calls -match '^bcdedit /set \{fwbootmgr\} bootsequence').Count -eq 1)
  }
  $left = @(Microsoft.PowerShell.Management\Get-ChildItem "$TT/temp" -Name)
  if ($code -eq 0) { Check 'nothing left in TEMP' ($left.Count -eq 0) ($left -join ', ') }
}

Run 'Replace Windows (downloads the image)' @{} @{} 0 @('Downloading DoodleOS 1.05 (amd64)', 'BITS https://github.com/KvcHub/DoodleOS/releases/download/v1.05/doodleos-1.05-amd64.iso', 'Resize-Partition C: gives up 4608 MB', 'New-Partition disk 0 4608 MB letter=True', 'Format-Volume FAT32 DOODLEOS', 'robocopy F:\ -> E:\', 'path \EFI\boot\bootx64.efi', "choose 'Erase this disk'") @('Restart-Computer', 'Suspend-BitLocker')
Run 'Keep Windows (asked), 40 GB, BitLocker on, restart' @{ Answers = @('y', '40', 'y'); BitLocker = $true } @{} 0 @('Suspend-BitLocker C: x2', 'Resize-Partition C: gives up 45568 MB', "choose 'Install alongside Windows' to use the 40 GB", 'Restart-Computer')
Run '-KeepWindows -RoomGB 20' @{} @{ KeepWindows = $true; RoomGB = 20 } 1 @('-RoomGB has to be 30 or more') @('BITS', 'IWR')
Run 'ARM64 PC, BITS off, late image letter, partition without a letter' @{ Arch = 'ARM64'; NoBits = $true; LateLetter = 3; NoPartLetter = $true } @{} 0 @('Downloading another way', 'IWR https://github.com/KvcHub/DoodleOS/releases/download/v1.05/doodleos-1.05-arm64.iso', 'Add-PartitionAccessPath', 'robocopy F:\ -> G:\', 'path \EFI\boot\bootaa64.efi')
Run 'Damaged download' @{ BadSum = $true } @{} 1 @("the download is damaged (checksum doesn't match)")
Run 'Run again: reuses a good earlier download' @{ PreISO = $true } @{} 0 @('Using the DoodleOS image downloaded last time') @('BITS')
Run 'Run again: earlier download is damaged, downloads again' @{ PreISO = $true; PreBad = $true } @{} 0 @('BITS https://') @('Using the DoodleOS image downloaded last time')
Run 'Image already on disk (-Image)' @{} @{ Image = '<fake iso>' } 0 @('Mount-DiskImage fake.iso') @('BITS', 'IWR')
Run 'Not enough free space: stops before downloading' @{ FreeGB = 6 } @{} 1 @('this needs about 9 GB free on C:') @('BITS', 'IWR')
Run "C: can't shrink enough (keep Windows, 64 GB): suggests a size" @{ Answers = @('y', '64', 'n'); MinGB = 430 } @{} 1 @('enough for -RoomGB 38 at most') @('BITS')
Run "C: can't shrink at all" @{ MinGB = 474 } @{} 1 @("Windows can only give up 0 GB of C: right now") @('BITS')
Run '4 GB of memory' @{ MemGB = 4 } @{} 1 @('needs 6 GB of it; this PC has 4 GB')
Run 'Old BIOS PC' @{ Bios = $true } @{} 1 @('starts in the old BIOS way')
Run 'Not administrator' @{ Admin = $false } @{} 1 @('run PowerShell as administrator')

Remove-Item -Recurse -Force $T
Write-Host ""
if ($failed) { Write-Host "$failed check(s) failed." -ForegroundColor Red; exit 1 }
Write-Host "All checks passed." -ForegroundColor Green; exit 0
