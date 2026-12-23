<#
  Install DoodleOS from Windows: no USB stick needed.

  What it does: makes a small start-up partition (4.5 GB, taken from C:), copies the DoodleOS installer onto
  it, and sets the PC to start from it next. The installer runs entirely from memory, so it can replace
  Windows, or install next to it if you choose to keep Windows here. Nothing else changes until you
  confirm in the installer; if you change your mind, the PC starts Windows as usual the time after.

  Run in PowerShell or Command Prompt (it asks Windows for administrator rights by itself):
    powershell -ExecutionPolicy Bypass -File from-windows.ps1
  It downloads the newest DoodleOS image for this PC by itself (and checks it). Already downloaded it? Add
    -Image C:\Users\you\Downloads\doodleos-2.0-amd64.iso
  Windows started again instead of the installer? Run this again: it uses the partition it made last time.

  Needs: a UEFI PC (any PC from the last ten years), 6 GB of memory, about 9 GB free on C: (plus the room
  you give DoodleOS if you keep Windows). Secure Boot can stay on.
#>
param(
  [string]$Image = "",
  [switch]$KeepWindows,          # also make room to install DoodleOS next to Windows
  [int]$RoomGB = 64,             # how much room for DoodleOS when keeping Windows
  [string]$Release = "",         # empty: the newest DoodleOS
  [string]$BaseUrl = ""          # where the images are published (empty: DoodleOS's GitHub releases)
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
function Say($m) { Write-Host $m -ForegroundColor Yellow }
function Ok($m) { Write-Host "  [OK] $m" -ForegroundColor Green }
function Step($n, $total, $m) {
  Write-Host ""
  Write-Host "[$n/$total] $m" -ForegroundColor Cyan
}
function Fail($m) { Write-Host ""; Write-Host "DoodleOS: $m" -ForegroundColor Red; exit 1 }
function Format-Eta([double]$seconds) {
  if ([double]::IsNaN($seconds) -or [double]::IsInfinity($seconds) -or $seconds -le 0) { return "calculating..." }
  if ($seconds -gt 86400) { return ">24h" }
  $ts = [TimeSpan]::FromSeconds([math]::Ceiling($seconds))
  if ($ts.TotalHours -ge 1) { return ("{0}h {1:00}m" -f [int]$ts.TotalHours, $ts.Minutes) }
  if ($ts.TotalMinutes -ge 1) { return ("{0}m {1:00}s" -f $ts.Minutes, $ts.Seconds) }
  return ("{0}s" -f $ts.Seconds)
}
function Format-Size([int64]$bytes) {
  if ($bytes -ge 1GB) { return ("{0:0.00} GB" -f ($bytes / 1GB)) }
  if ($bytes -ge 1MB) { return ("{0:0.0} MB" -f ($bytes / 1MB)) }
  if ($bytes -ge 1KB) { return ("{0:0} KB" -f ($bytes / 1KB)) }
  return "$bytes B"
}
function Write-ProgressLine([string]$label, [int64]$done, [int64]$total, [double]$speedBps, [datetime]$started) {
  $width = 24
  if ($total -gt 0) {
    $pct = [math]::Min(100.0, [math]::Max(0.0, ($done * 100.0) / $total))
    $filled = [math]::Round(($pct / 100.0) * $width)
    $bar = ('#' * $filled) + ('-' * ($width - $filled))
    $eta = if ($speedBps -gt 1024 -and $done -lt $total) { Format-Eta (($total - $done) / $speedBps) } elseif ($done -ge $total) { "0s" } else { "calculating..." }
    $spd = if ($speedBps -gt 0) { "$(Format-Size ([int64]$speedBps))/s" } else { "starting..." }
    $line = "  [$bar] {0,5:0.0}%  {1} / {2}  |  {3}  |  ETA {4}" -f $pct, (Format-Size $done), (Format-Size $total), $spd, $eta
  } else {
    $elapsed = Format-Eta (([datetime]::UtcNow - $started).TotalSeconds)
    $spd = if ($speedBps -gt 0) { "$(Format-Size ([int64]$speedBps))/s" } else { "starting..." }
    $line = "  $label  {0}  |  {1}  |  elapsed {2}" -f (Format-Size $done), $spd, $elapsed
  }
  $max = 110
  try { if ($Host.UI.RawUI.WindowSize.Width -gt 20) { $max = $Host.UI.RawUI.WindowSize.Width - 1 } } catch { }
  if ($line.Length -gt $max) { $line = $line.Substring(0, $max) }
  Write-Host ("`r" + $line.PadRight($max)) -NoNewline
}
function Download-WithEta([string]$url, [string]$dest) {
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  $started = [datetime]::UtcNow
  $lastTime = 0.0
  $lastBytes = [int64]0
  $smoothBps = 0.0
  $useBits = $true
  if (Get-Command Start-BitsTransfer -ErrorAction SilentlyContinue) {
    $job = $null
    try {
      $job = Start-BitsTransfer -Source $url -Destination $dest -Asynchronous -DisplayName "DoodleOS Download" -ErrorAction Stop
      while ($job.JobState -in @('Queued', 'Connecting', 'Transferring', 'TransientError')) {
        $done = [int64]$job.BytesTransferred
        $total = [int64]$job.BytesTotal
        $now = $sw.Elapsed.TotalSeconds
        $dt = $now - $lastTime
        if ($dt -ge 0.25) {
          $inst = if ($dt -gt 0) { ($done - $lastBytes) / $dt } else { 0.0 }
          if ($inst -ge 0) { $smoothBps = if ($smoothBps -le 0) { $inst } else { ($smoothBps * 0.72) + ($inst * 0.28) } }
          $lastTime = $now
          $lastBytes = $done
          Write-ProgressLine "Downloading" $done $total $smoothBps $started
        }
        Start-Sleep -Milliseconds 200
        $job = Get-BitsTransfer -Id $job.JobId -ErrorAction Stop
      }
      if ($job.JobState -eq 'Transferred') {
        $total = [int64]$job.BytesTotal
        Write-ProgressLine "Downloading" $total $total $smoothBps $started
        Write-Host ""
        Complete-BitsTransfer -BitsJob $job -ErrorAction Stop
        $useBits = $true
        return
      }
      $err = try { $job.ErrorDescription } catch { $job.JobState }
      Remove-BitsTransfer -BitsJob $job -ErrorAction SilentlyContinue
      $job = $null
      Write-Host ""
      Say "  Switching to direct download ($err)..."
      $useBits = $false
    } catch {
      if ($job) { Remove-BitsTransfer -BitsJob $job -ErrorAction SilentlyContinue }
      Write-Host ""
      Say "  Switching to direct download..."
      $useBits = $false
    }
  } else {
    $useBits = $false
  }
  if (-not $useBits) {
    Add-Type -AssemblyName System.Net.Http -ErrorAction SilentlyContinue
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromHours(4)
    $resp = $null; $inStream = $null; $outStream = $null
    try {
      $resp = $client.GetAsync($url, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
      $resp.EnsureSuccessStatusCode() | Out-Null
      $total = if ($resp.Content.Headers.ContentLength) { [int64]$resp.Content.Headers.ContentLength } else { [int64]0 }
      $inStream = $resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
      $outStream = [System.IO.File]::Create($dest)
      $buf = New-Object byte[] (1MB)
      $done = [int64]0
      $lastTime = 0.0; $lastBytes = [int64]0; $smoothBps = 0.0
      $sw.Restart()
      while (($read = $inStream.Read($buf, 0, $buf.Length)) -gt 0) {
        $outStream.Write($buf, 0, $read)
        $done += $read
        $now = $sw.Elapsed.TotalSeconds
        $dt = $now - $lastTime
        if ($dt -ge 0.2) {
          $inst = ($done - $lastBytes) / $dt
          $smoothBps = if ($smoothBps -le 0) { $inst } else { ($smoothBps * 0.72) + ($inst * 0.28) }
          $lastTime = $now; $lastBytes = $done
          Write-ProgressLine "Downloading" $done $total $smoothBps $started
        }
      }
      Write-ProgressLine "Downloading" $done $total $smoothBps $started
      Write-Host ""
    } catch {
      Write-Host ""
      if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue }
      Fail "the download failed: $($_.Exception.Message). Check the internet connection and try again."
    } finally {
      if ($outStream) { $outStream.Dispose() }
      if ($inStream) { $inStream.Dispose() }
      if ($resp) { $resp.Dispose() }
      if ($client) { $client.Dispose() }
    }
  }
}

Write-Host ""
Write-Host "  ==============================================" -ForegroundColor Yellow
Write-Host "    DoodleOS Installer Setup (No USB Needed)" -ForegroundColor Yellow
Write-Host "  ==============================================" -ForegroundColor Yellow
Step 1 5 "Checking this PC"

# ---- can this PC do it?
$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  # not as administrator: ask Windows for it (its usual Yes/No box) and carry on in a new window
  if (-not $PSCommandPath) { Fail "run PowerShell as administrator (right-click it, Run as administrator)." }
  $a = @('-NoProfile', '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
  foreach ($k in $PSBoundParameters.Keys) {
    $v = $PSBoundParameters[$k]
    if ($v -is [System.Management.Automation.SwitchParameter]) { if ($v.IsPresent) { $a += "-$k" } }
    else { $a += "-$k"; $a += "`"$v`"" }
  }
  try { Start-Process powershell.exe -Verb RunAs -ArgumentList $a } catch { Fail "it needs administrator rights: choose Yes when Windows asks." }
  Say "DoodleOS carries on in the new window."
  exit 0
}
$uefi = $true
try { $null = Confirm-SecureBootUEFI } catch [System.PlatformNotSupportedException] { $uefi = $false } catch { }
if ($env:firmware_type -and $env:firmware_type -ne 'UEFI') { $uefi = $false }
if (-not $uefi) { Fail "this PC starts in the old BIOS way, which this helper can't set up. Use a USB stick instead." }
switch ($env:PROCESSOR_ARCHITECTURE) {
  'AMD64' { $arch = 'amd64'; $efi = 'bootx64.efi' }
  'ARM64' { $arch = 'arm64'; $efi = 'bootaa64.efi' }
  default { Fail "DoodleOS runs on x86_64 and ARM64 PCs; this one is $($env:PROCESSOR_ARCHITECTURE)." }
}
$memGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
if ($memGB -lt 6) { Fail "the installer runs from memory and needs 6 GB of it; this PC has $memGB GB. Use a USB stick instead." }

Ok "UEFI ($arch), $memGB GB RAM"

# ---- which DoodleOS: the newest release, as GitHub lists it (DoodleOS 2.0 from its launch on 24 December 2026)
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
if (-not $Release -and -not $Image) {
  try {
    $latest = Invoke-RestMethod -UseBasicParsing -Uri 'https://api.github.com/repos/KvcHub/DoodleOS/releases/latest' -Headers @{ 'User-Agent' = 'doodleos-from-windows' }
    if ([string]$latest.tag_name -match '^v(\d+\.\d+(\.\d+)?)$') { $Release = $Matches[1] }
  } catch { }
  if (-not $Release) {
    if ([DateTime]::UtcNow -ge [DateTime]::new(2026, 12, 23, 21, 0, 0, [DateTimeKind]::Utc)) { $Release = '2.0' } else { $Release = '1.05' }
  }
}
if (-not $Release -and $Image -match 'doodleos-(\d+\.\d+(\.\d+)?)-') { $Release = $Matches[1] }
if (-not $Release) { $Release = 'image' }
if (-not $BaseUrl) { $BaseUrl = "https://github.com/KvcHub/DoodleOS/releases/download/v$Release" }
if (-not $Image) { $Image = "$BaseUrl/doodleos-$Release-$arch.iso" }

# ---- run before? Its start-up partition is still there: use it again (for example when Windows started instead of the installer)
function Find-Ours {   # only on the disk Windows is on (a USB stick called DOODLEOS isn't one of ours)
  $cDisk = (Get-Partition -DriveLetter C).DiskNumber
  foreach ($v in @(Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.FileSystemLabel -eq 'DOODLEOS' -and $_.FileSystem -match '^FAT' })) {
    $part = Get-Partition -Volume $v -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $part -or $part.DiskNumber -ne $cDisk) { continue }
    if ([string]$part.DriveLetter -notmatch '^[A-Za-z]$') {
      try { $part | Add-PartitionAccessPath -AssignDriveLetter; $part = $part | Get-Partition } catch { continue }
    }
    if ([string]$part.DriveLetter -notmatch '^[A-Za-z]$') { continue }
    $root = "$($part.DriveLetter):\"
    if ((Test-Path -LiteralPath (Join-Path $root '.disk\info')) -and (Test-Path -LiteralPath (Join-Path $root 'live'))) { return $part }
  }
  return $null
}
$p = Find-Ours
$reuse = [bool]$p
if ($reuse) {
  Say "Found the DoodleOS start-up partition from last time ($($p.DriveLetter):): using it again."
} elseif ($KeepWindows) {
  if ($RoomGB -lt 30) { Fail "-RoomGB has to be 30 or more: DoodleOS needs at least 30 GB." }
} else {
  Write-Host ""
  Write-Host "Keep Windows next to DoodleOS? Then each start asks which one to use."
  $a = Read-Host "Keep Windows? [y/N]"
  if ($a -match '^(y|yes)$') {
    $KeepWindows = $true
    $g = Read-Host "How many GB for DoodleOS? [$RoomGB]"
    if ($g -match '^\d+$') { $RoomGB = [int]$g }
    if ($RoomGB -lt 30) { Fail "that's too little: DoodleOS needs at least 30 GB." }
  }
}

$partMB = 4608
$download = $Image -match '^https?://'
if ($download) { $iso = Join-Path $env:TEMP "doodleos-$Release-$arch.iso" }
if (-not $reuse) {
  # ---- enough free space on C:? (the download, the start-up partition and, when keeping Windows, DoodleOS's room)
  $needMB = $partMB + $(if ($KeepWindows) { $RoomGB * 1024 } else { 0 }) + $(if ($download -and -not (Test-Path $iso)) { 3072 } else { 0 }) + 1024
  $freeMB = [math]::Floor((Get-PSDrive C).Free / 1MB)
  if ($freeMB -lt $needMB) {
    Fail "this needs about $([math]::Ceiling($needMB / 1024)) GB free on C:, and there's $([math]::Floor($freeMB / 1024)) GB. Free some space (Disk Cleanup)$(if ($KeepWindows) { ' or ask for less with -RoomGB' }), then run this again."
  }
  # Can Windows shrink C: that far? Checked before the download too, so nobody waits for it in vain.
  $c = Get-Partition -DriveLetter C
  $takeMB = $partMB + $(if ($KeepWindows) { $RoomGB * 1024 } else { 0 })
  function Test-Room($pendingMB) {
    $range = Get-PartitionSupportedSize -DriveLetter C
    $spareMB = [math]::Floor(($c.Size - $range.SizeMin) / 1MB) - $pendingMB
    if ($spareMB -ge $takeMB) { return }
    $spareGB = [math]::Max(0, [math]::Floor($spareMB / 1024)); $roomMax = [math]::Floor(($spareMB - $partMB) / 1024)
    if ($KeepWindows -and $roomMax -ge 30) { Fail "Windows can only give up $spareGB GB of C: right now: enough for -RoomGB $roomMax at most. Run this again with that, or free some space (Disk Cleanup) first." }
    Fail "Windows can only give up $spareGB GB of C: right now, and this needs $([math]::Ceiling($takeMB / 1024)) GB. Free some space (Disk Cleanup), then run this again."
  }
  Test-Room $(if ($download -and -not (Test-Path $iso)) { 3072 } else { 0 })
} elseif ($download -and -not (Test-Path $iso)) {
  $freeMB = [math]::Floor((Get-PSDrive C).Free / 1MB)
  if ($freeMB -lt 4096) { Fail "the download needs about 4 GB free on C:, and there's $([math]::Floor($freeMB / 1024)) GB. Free some space (Disk Cleanup), then run this again." }
}

# ---- get the image
Step 2 5 "Getting DoodleOS $Release ($arch)"
if ($download) {
  $sum = Join-Path $env:TEMP "doodleos.sha256"
  try { Invoke-WebRequest -UseBasicParsing -Uri "$Image.sha256" -OutFile $sum }
  catch { Fail "couldn't reach the DoodleOS download ($Image.sha256): $($_.Exception.Message). Check the internet connection and try again." }
  $want = ((Get-Content $sum -Raw).Trim() -split '\s+')[0]
  Remove-Item $sum -ErrorAction SilentlyContinue
  if ($want -notmatch '^[0-9a-fA-F]{64}$') { Fail "the DoodleOS download's checksum file isn't right. Try again later." }
  if ((Test-Path $iso) -and (Get-FileHash -Algorithm SHA256 $iso).Hash -eq $want) {
    Ok "Using the DoodleOS image downloaded last time (checksum verified)."
  } else {
    $dlWatch = [System.Diagnostics.Stopwatch]::StartNew()
    Say "  Downloading DoodleOS $Release ($arch)..."
    Download-WithEta $Image $iso
    $dlWatch.Stop()
    Write-Host "  Verifying SHA-256 checksum..." -NoNewline
    $vWatch = [System.Diagnostics.Stopwatch]::StartNew()
    $got = (Get-FileHash -Algorithm SHA256 $iso).Hash
    $vWatch.Stop()
    if ($got -ne $want) {
      Write-Host ""
      Remove-Item $iso -ErrorAction SilentlyContinue
      Fail "the download is damaged (checksum doesn't match). Try again."
    }
    Write-Host ("`r  [OK] Downloaded in {0}, verified in {1:0.0}s          " -f (Format-Eta $dlWatch.Elapsed.TotalSeconds), $vWatch.Elapsed.TotalSeconds) -ForegroundColor Green
  }
} else {
  if (-not (Test-Path -LiteralPath $Image)) { Fail "no such file: $Image" }
  $iso = (Resolve-Path -LiteralPath $Image).Path
  Ok "Using local image: $iso"
}

# ---- room on the disk (not when the partition from last time is used again)
Step 3 5 "Preparing start-up partition"
if (-not $reuse) {
  if ($download) { Test-Room 0 }   # again: the download itself took space on C:
  $newSize = $c.Size - [int64]$takeMB * 1MB
}
# BitLocker would ask for its recovery key after the start-up change; pause it for the next two starts.
if (Get-Command Get-BitLockerVolume -ErrorAction SilentlyContinue) {
  try {
    $bl = Get-BitLockerVolume -MountPoint C: -ErrorAction Stop
    if ($bl -and $bl.ProtectionStatus -eq 'On') {
      Say "  Pausing BitLocker for the next two restarts..."
      Suspend-BitLocker -MountPoint C: -RebootCount 2 | Out-Null
    }
  } catch { }
}
if (-not $reuse) {
  $diskWatch = [System.Diagnostics.Stopwatch]::StartNew()
  Say "  Shrinking C: by $([math]::Round($takeMB / 1024, 1)) GB (this can take a minute)..."
  Resize-Partition -DriveLetter C -Size $newSize
  $p = New-Partition -DiskNumber $c.DiskNumber -Size ([int64]$partMB * 1MB) -AssignDriveLetter
  $null = Format-Volume -Partition $p -FileSystem FAT32 -NewFileSystemLabel DOODLEOS -Confirm:$false
  $p = Get-Partition -DiskNumber $p.DiskNumber -PartitionNumber $p.PartitionNumber
  if ([string]$p.DriveLetter -notmatch '^[A-Za-z]$') { $p | Add-PartitionAccessPath -AssignDriveLetter; $p = $p | Get-Partition }
  if ([string]$p.DriveLetter -notmatch '^[A-Za-z]$') { Fail "Windows didn't give the new start-up partition a drive letter." }
  $diskWatch.Stop()
  Ok "Start-up partition ready at $($p.DriveLetter): ($(Format-Eta $diskWatch.Elapsed.TotalSeconds))"
} else {
  Ok "Reusing existing start-up partition at $($p.DriveLetter):"
}
$dst = "$($p.DriveLetter):\"

# ---- copy the installer onto it
Step 4 5 "Copying DoodleOS installer to $($p.DriveLetter):"
$mnt = Mount-DiskImage -ImagePath $iso -PassThru
try {
  $src = $null   # Windows sometimes takes a moment to give the mounted image a drive letter
  for ($i = 0; $i -lt 40 -and -not $src; $i++) {
    $l = [string](Get-Volume -DiskImage $mnt).DriveLetter
    if ($l -match '^[A-Za-z]$') { $src = "${l}:\" } else { Start-Sleep -Milliseconds 500 }
  }
  if (-not $src) { Fail "Windows didn't give the DoodleOS image a drive letter." }
  $sq = Get-Item -LiteralPath (Join-Path $src 'live\filesystem.squashfs')
  if ($sq.Length -ge 4GB) { Fail "this image is too big for the start-up partition (over 4 GB)." }
  if (-not (Test-Path -LiteralPath (Join-Path $src "EFI\boot\$efi"))) { Fail "this image has no start-up file for this PC (EFI\boot\$efi): is it the $arch image?" }
  # Files on a disc image are read-only, and robocopy keeps that: /A-:R drops it, so the menu below can be changed.
  # /MIR: a partition from last time gets exactly the new image, nothing left over.
  $copyStarted = [datetime]::UtcNow
  $copyWatch = [System.Diagnostics.Stopwatch]::StartNew()
  $rcArgs = '"{0}" "{1}" /MIR /A-:R /R:2 /W:2 /NFL /NDL /NJH /NJS /NP /XD "System Volume Information" "$RECYCLE.BIN"' -f $src.TrimEnd('\'), $dst.TrimEnd('\')
  $rcProc = Start-Process -FilePath "robocopy.exe" -ArgumentList $rcArgs -PassThru -NoNewWindow
  $spin = @('|', '/', '-', '\')
  $si = 0
  while (-not $rcProc.HasExited) {
    $elapsed = Format-Eta $copyWatch.Elapsed.TotalSeconds
    $copied = try { [int64](Get-Item -LiteralPath (Join-Path $dst 'live\filesystem.squashfs') -ErrorAction Stop).Length } catch { [int64]0 }
    if ($copied -gt 0 -and $sq.Length -gt 0) {
      $spd = if ($copyWatch.Elapsed.TotalSeconds -gt 0.2) { $copied / $copyWatch.Elapsed.TotalSeconds } else { 0.0 }
      Write-ProgressLine "Copying" $copied $sq.Length $spd $copyStarted
    } else {
      Write-Host ("`r  [{0}] Copying installer files... elapsed {1}          " -f $spin[$si % 4], $elapsed) -NoNewline
      $si++
    }
    Start-Sleep -Milliseconds 250
  }
  $copyWatch.Stop()
  Write-Host ""
  if ($rcProc.ExitCode -ge 8) { Fail "copying the installer failed (robocopy code $($rcProc.ExitCode))." }
  Ok "Copied in $(Format-Eta $copyWatch.Elapsed.TotalSeconds)"
} finally { Dismount-DiskImage -ImagePath $iso | Out-Null }
if (-not (Test-Path -LiteralPath (Join-Path $dst "EFI\boot\$efi"))) { Fail "the start-up file didn't arrive on the partition ($dst EFI\boot\$efi)." }
if ($download) { Remove-Item $iso -ErrorAction SilentlyContinue }   # the copy on the new partition is all that's needed
# Run it from memory (so the disk is free for the install), and start without waiting at the menu.
Get-ChildItem -LiteralPath (Join-Path $dst 'boot\grub') -Filter *.cfg -Recurse | ForEach-Object {
  $_.Attributes = $_.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly)
  $t = [IO.File]::ReadAllText($_.FullName)
  $t = $t -replace 'boot=live(?! toram)', 'boot=live toram'
  $t = $t -replace '(?m)^set timeout=.*$', 'set timeout=2'
  [IO.File]::WriteAllText($_.FullName, $t)
}

# ---- start from it next
Step 5 5 "Setting up next start"
# Entries from an earlier run go first, so there's only ever one
$fw = (bcdedit /enum firmware) -join "`n"
foreach ($block in ($fw -split "`n\s*`n")) {   # (bcdedit's words are translated on Windows in other languages: only the name and the id are looked at)
  if ($block -match '(?m)\sDoodleOS installer\s*$' -and $block -match '\{[0-9a-fA-F-]{36}\}') {
    bcdedit /delete $Matches[0] /f | Out-Null
  }
}
$out = (bcdedit /copy '{bootmgr}' /d "DoodleOS installer") -join ' '
if ($out -notmatch '\{[0-9a-fA-F-]{36}\}') { Fail "couldn't add a start-up entry: $out" }
$id = $Matches[0]
bcdedit /set $id device "partition=$($p.DriveLetter):" | Out-Null
bcdedit /set $id path "\EFI\boot\$efi" | Out-Null
# First in the start-up order, and also "next start only": some firmware (AMI Aptio on many mini PCs) ignores
# the one-time request, or skips an entry at the end of the list, and starts Windows again. DoodleOS 2.0 and
# later move the entry back to the end once the installer has started, so Windows starts as usual afterwards
# if nothing gets installed. (1.05 doesn't do that yet: there it stays last and only the one-time request is set.)
$first = $true
try { if ([version]($Release + $(if ($Release -notmatch '\.') { '.0' } else { '' })) -lt [version]'2.0') { $first = $false } } catch { }
if ($first) { bcdedit /set '{fwbootmgr}' displayorder $id /addfirst | Out-Null }
else { bcdedit /set '{fwbootmgr}' displayorder $id /addlast | Out-Null }
bcdedit /set '{fwbootmgr}' bootsequence $id | Out-Null
if (((bcdedit /enum '{fwbootmgr}') -join "`n") -notmatch [regex]::Escape($id)) { Fail "the PC's firmware didn't keep the new start-up entry. Use a USB stick instead." }

Write-Host ""
Write-Host "  ==============================================" -ForegroundColor Green
Write-Host "    Ready to start DoodleOS $Release" -ForegroundColor Green
Write-Host "  ==============================================" -ForegroundColor Green
Write-Host "  Mode: $(if ($KeepWindows) { "Dual-boot (keep Windows, $RoomGB GB reserved)" } else { "Choose in installer (dual-boot or replace Windows)" })"
Write-Host "  Boot entry: DoodleOS installer ($($p.DriveLetter):\EFI\boot\$efi)"
Write-Host ""
Write-Host "When you restart, the DoodleOS installer starts by itself."
Write-Host "In the installer, choose 'Install alongside Windows' to keep Windows (it uses the free room made for it), or 'Erase this disk' to replace Windows. Back up anything you want to keep first."
if ($KeepWindows) { Write-Host "Afterwards the installer removes its own 4.5 GB start-up partition. To give that room back to C:, open Disk Management in Windows, right-click C: and choose Extend Volume." }
Write-Host "Nothing changes on the disk until you confirm in the installer."
Write-Host ""
Write-Host "If Windows starts again instead:"
Write-Host "  - restart and press the start-up menu key while the PC's logo shows (often F7, F8, F11, F12 or Esc), then pick 'DoodleOS installer'"
Write-Host "  - or allow 'Microsoft third-party UEFI CA' in the PC's firmware settings (or turn Secure Boot off for the install)"
Write-Host "  - running this again is safe: it uses the same start-up partition."
$a = Read-Host "Restart now? [y/N]"
if ($a -match '^(y|yes)$') { Restart-Computer }
exit 0
