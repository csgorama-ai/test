@echo off
setlocal EnableExtensions
rem Log from line 1 (before register_runners / PowerShell) so every click leaves a trail.
set "SUITE_LOG_DIR=%~dp0logs"
if not exist "%SUITE_LOG_DIR%" mkdir "%SUITE_LOG_DIR%"
set "SUITE_LOG=%SUITE_LOG_DIR%\%~n0.log"
rem Do not use a ( ... ) block here: echo lines with ) break cmd parsing.
> "%SUITE_LOG%" echo ============================================================
>> "%SUITE_LOG%" echo   Daily suite - Gomathy and Amatullah Naukri on Chrome
>> "%SUITE_LOG%" echo   LinkedIn Easy Apply disabled 2026-11-29.
>> "%SUITE_LOG%" echo   End of suite: Brave fallback retries only for failed or hung Chrome steps.
>> "%SUITE_LOG%" echo   Results email also merges Jain35 Naukri + Milind Firefox from suite 70.
>> "%SUITE_LOG%" echo   Started: %DATE% %TIME%
>> "%SUITE_LOG%" echo   Script:  %~f0
>> "%SUITE_LOG%" echo   Log:     %SUITE_LOG%
>> "%SUITE_LOG%" echo ============================================================

title Daily suite - Gomathy + Amatullah Naukri - Chrome
echo ============================================================
echo   Daily suite - Gomathy and Amatullah Naukri on Chrome
echo   LinkedIn Easy Apply (Sandeep) is disabled.
echo   Each launcher window closes by itself 2 minutes after its script
echo   finishes. The next launcher starts after that window has closed.
echo   Login prompts inside a still-running script are left for you.
echo   A results table (S.No / Project / Result) is emailed to jainsandeep729@gmail.com.
echo   That email also merges Jain35 Naukri + Milind Firefox (from the other daily suite).
echo ============================================================
echo.
echo Log: "%SUITE_LOG%"
echo.

set "SUITE_SELF=%~f0"
echo [%DATE% %TIME%] register_runners starting...>> "%SUITE_LOG%"
for /f "usebackq delims=" %%P in (`python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0"`) do set "SUITE_SELF=%%P"
echo [%DATE% %TIME%] SUITE_SELF=%SUITE_SELF%>> "%SUITE_LOG%"
if not exist "%SUITE_SELF%" (
  echo [%DATE% %TIME%] ERROR: SUITE_SELF not found after register_runners.>> "%SUITE_LOG%"
  echo ERROR: suite script path missing after register_runners.
  echo See log: "%SUITE_LOG%"
  ping -n 121 127.0.0.1 >nul
  exit /b 1
)

echo [%DATE% %TIME%] Starting PowerShell sequence...>> "%SUITE_LOG%"
powershell -NoProfile -Sta -ExecutionPolicy Bypass -Command "$env:SUITE_SELF='%SUITE_SELF%'; $env:SUITE_LOG='%SUITE_LOG%'; $m='::POWER'+'SHELL::'; try { iex ((Get-Content -LiteralPath $env:SUITE_SELF -Raw) -split $m,2)[1] } catch { Add-Content -LiteralPath $env:SUITE_LOG -Value ('FATAL PowerShell: ' + $_.Exception.Message); throw }"
set "RC=%ERRORLEVEL%"
echo [%DATE% %TIME%] PowerShell finished RC=%RC%>> "%SUITE_LOG%"
echo.
echo Sequence finished RC=%RC%. This window closes in 2 minutes.
echo [%DATE% %TIME%] Bat exit RC=%RC% - window will close in 2 minutes.>> "%SUITE_LOG%"
ping -n 121 127.0.0.1 >nul
exit /b %RC%

::POWERSHELL::
$ErrorActionPreference = 'Continue'
$Host.UI.RawUI.WindowTitle = 'Daily suite - Gomathy + Amatullah Naukri (Chrome)'

# STEPS_BEGIN
# OncePerDay on every active step: after MaxRunsPerDay finishes the same calendar day,
# further master runs skip that step. Raised for Naukri Chrome testing (was 5).
$script:MaxRunsPerDay = 20
$steps = @(
    # Chrome-only Naukri for Gomathy and Amatullah (companion to Run_Daily_Suites_7_Minus_Gomathy_Amatullah.bat).
    @{ Name = 'Gomathy Naukri Chrome'; Bat = 'E:\Claudes\Chrome Gomathy_72\launchers\Naukri_AutoApplyJobs_Chrome_Gomathy_72.bat'; OncePerDay = $true },
    @{ Name = 'Amatullah Naukri Chrome'; Bat = 'E:\Claudes\Chrome Amatullah_73\launchers\Naukri_AutoApplyJobs_Chrome_Amatullah_73.bat'; OncePerDay = $true }
    # Disabled 2026-11-29: LinkedIn Easy Apply (Sandeep / Chrome Profile 2).
    # @{ Name = 'LinkedIn Apply Jobs Account 2'; Bat = 'E:\Claudes\LinkedIn_JobsAutomation_Sandeep\batch\LinkedIn_EasyApply_Jobs_SandeepSecondaryAccount_39.bat'; OncePerDay = $true }
)
# STEPS_END

# Brave fallback map (end-of-suite). A Brave retry starts ONLY after Get-ChromeOutcome classifies the
# Chrome step as FAILED or HUNG and every Chrome launcher/work/browser process for that step is confirmed gone.
# Brave retries are never OncePerDay: a failed Chrome run must not block them.
$fallbacks = @(
    @{
        Primary = 'Gomathy Naukri Chrome'; Name = 'Gomathy Naukri Brave fallback'
        Bat = 'E:\Claudes\Brave Gomathy_76\launchers\Naukri_AutoApplyJobs_Brave_Gomathy_76_76.bat'
        ChromeImage = 'chrome.exe'; ChromeCmdLike = '*Chrome Gomathy_72*chrome_profile*'; Port = 9257
        LogDir = 'E:\Claudes\Chrome Gomathy_72\logs_and_reports'; LogFilter = 'launcher_*.log'; LogKind = 'naukri'
    },
    @{
        Primary = 'Amatullah Naukri Chrome'; Name = 'Amatullah Naukri Brave fallback'
        Bat = 'E:\Claudes\Brave Amatullah_77\launchers\Naukri_AutoApplyJobs_Brave_Amatullah_77_77.bat'
        ChromeImage = 'chrome.exe'; ChromeCmdLike = '*Chrome Amatullah_73*chrome_profile*'; Port = 9255
        LogDir = 'E:\Claudes\Chrome Amatullah_73\logs_and_reports'; LogFilter = 'launcher_*.log'; LogKind = 'naukri'
    }
    # Disabled 2026-11-29 with LinkedIn Apply Jobs Account 2.
    # @{
    #     Primary = 'LinkedIn Apply Jobs Account 2'; Name = 'LinkedIn Apply Jobs Account 2 Brave fallback'
    #     Bat = 'E:\Claudes\Brave LinkedIn_JobsAutomation_Sandeep_78\batch\LinkedIn_EasyApply_Jobs_SandeepBrave_78_78.bat'
    #     ChromeImage = 'chrome.exe'; ChromeCmdLike = '*--remote-debugging-port=9333*'; Port = 9333
    #     LogDir = 'E:\Claudes\LinkedIn_JobsAutomation_Sandeep\logs_and_reports'; LogFilter = 'easy_apply_*.log'; LogKind = 'linkedin'
    # }
)

function Write-Log([string]$Message, [switch]$FileOnly) {
    $line = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Message
    # FileOnly: keep noisy process dumps in the suite log, not on the console.
    if (-not $FileOnly) {
        Write-Host $line
    }
    if ($env:SUITE_LOG) {
        Add-Content -LiteralPath $env:SUITE_LOG -Value $line -Encoding UTF8
    }
}

# Shared across Run_Daily_Suites_7 and Run_Daily_Suites_No_LinkedIn so
# once-per-day steps honour MaxRunsPerDay no matter which master bat starts them.
$script:OncePerDayStatePath = 'E:\Claudes\json\Run_Daily_Suites_once_per_day.json'
if (-not $script:MaxRunsPerDay -or [int]$script:MaxRunsPerDay -lt 1) { $script:MaxRunsPerDay = 5 }

function Get-OncePerDayState {
    if (-not (Test-Path -LiteralPath $script:OncePerDayStatePath)) {
        return [ordered]@{}
    }
    try {
        $raw = Get-Content -LiteralPath $script:OncePerDayStatePath -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($raw)) { return [ordered]@{} }
        $obj = $raw | ConvertFrom-Json
        $map = [ordered]@{}
        foreach ($prop in $obj.PSObject.Properties) {
            $map[$prop.Name] = $prop.Value
        }
        return $map
    } catch {
        Write-Log ('Once-per-day state unreadable ({0}); treating as empty.' -f $_.Exception.Message)
        return [ordered]@{}
    }
}

function Save-OncePerDayState($State) {
    $dir = Split-Path -Parent $script:OncePerDayStatePath
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    ($State | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $script:OncePerDayStatePath -Encoding UTF8
}

function Get-OncePerDayDayMap($DayObj) {
    $dayMap = @{}
    if ($null -eq $DayObj) { return $dayMap }
    if ($DayObj -is [System.Collections.IDictionary]) {
        foreach ($key in $DayObj.Keys) { $dayMap["$key"] = $DayObj[$key] }
        return $dayMap
    }
    foreach ($prop in $DayObj.PSObject.Properties) {
        $dayMap[$prop.Name] = $prop.Value
    }
    return $dayMap
}

function Get-OncePerDayRunCount($Entry) {
    if ($null -eq $Entry) { return 0 }
    if ($Entry -is [System.Collections.IDictionary]) {
        if ($Entry.Contains('run_count')) { return [int]$Entry['run_count'] }
        return 1
    }
    $prop = $Entry.PSObject.Properties['run_count']
    if ($prop) { return [int]$prop.Value }
    # Legacy single-run marker (no run_count) counts as 1
    return 1
}

function Test-OncePerDayAlreadyRan([string]$StepName) {
    $today = Get-Date -Format 'yyyy-MM-dd'
    $state = Get-OncePerDayState
    $dayMap = Get-OncePerDayDayMap $state[$today]
    if (-not $dayMap.ContainsKey($StepName)) { return $false }
    return (Get-OncePerDayRunCount $dayMap[$StepName]) -ge [int]$script:MaxRunsPerDay
}

function Set-OncePerDayRan([string]$StepName, [string]$Status, [string]$FinishedAt = $null) {
    $today = Get-Date -Format 'yyyy-MM-dd'
    $state = Get-OncePerDayState
    $dayMap = Get-OncePerDayDayMap $state[$today]
    if (-not $FinishedAt) { $FinishedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss' }
    $prevCount = 0
    if ($dayMap.ContainsKey($StepName)) { $prevCount = Get-OncePerDayRunCount $dayMap[$StepName] }
    $dayMap[$StepName] = [ordered]@{
        finished_at = $FinishedAt
        status      = $Status
        run_count   = ($prevCount + 1)
    }
    $state[$today] = [pscustomobject]$dayMap
    # Drop dates older than 14 days so the file stays small
    $cutoff = (Get-Date).Date.AddDays(-14)
    $keep = [ordered]@{}
    $culture = [System.Globalization.CultureInfo]::InvariantCulture
    foreach ($key in @($state.Keys)) {
        $dt = [datetime]::MinValue
        if ([datetime]::TryParseExact([string]$key, 'yyyy-MM-dd', $culture, [System.Globalization.DateTimeStyles]::None, [ref]$dt)) {
            if ($dt -ge $cutoff) { $keep[$key] = $state[$key] }
        } else {
            $keep[$key] = $state[$key]
        }
    }
    Save-OncePerDayState $keep
}

function Import-OncePerDayFromLog {
    # If once-per-day steps already finished earlier today (before this state file existed), seed from the suite log.
    if (-not $env:SUITE_LOG -or -not (Test-Path -LiteralPath $env:SUITE_LOG)) { return }
    $today = Get-Date -Format 'yyyy-MM-dd'
    $names = @(
        foreach ($step in $steps) {
            if ($step.OncePerDay -and $step.Name) { $step.Name }
        }
    )
    $state = Get-OncePerDayState
    $dayMap = Get-OncePerDayDayMap $state[$today]
    foreach ($name in $names) {
        # Only seed when there is no state row yet — do not inflate run_count on re-runs.
        if ($dayMap.ContainsKey($name)) { continue }
        # Log lines look like: 2026-11-07 15:25:09  Finished Inbox Hiring Emailer in 1003s (OK).
        $pattern = '^{0} \d{{2}}:\d{{2}}:\d{{2}}  Finished {1} in \d+s \((.+?)\)\.' -f [regex]::Escape($today), [regex]::Escape($name)
        $hits = @(Select-String -LiteralPath $env:SUITE_LOG -Pattern $pattern)
        if (-not $hits) { continue }
        # Prefer an OK finish today over a later aborted/closed status.
        $okHit = $hits | Where-Object { $_.Line -match '\(OK\)\.\s*$' } | Select-Object -Last 1
        $hit = if ($okHit) { $okHit } else { $hits[-1] }
        $status = 'OK'
        if ($hit.Line -match '\((.+?)\)\.\s*$') { $status = $Matches[1] }
        $finishedAt = $null
        if ($hit.Line -match '^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})') { $finishedAt = $Matches[1] }
        try {
            Set-OncePerDayRan -StepName $name -Status $status -FinishedAt $finishedAt
            Write-Log ('Seeded once-per-day from log: {0} ({1}).' -f $name, $status)
            $dayMap[$name] = $true
        } catch {
            Write-Log ('WARNING: once-per-day seed failed for {0}: {1}' -f $name, $_.Exception.Message)
        }
    }
}

function Get-TreeProcesses([int]$RootId) {
    $found = New-Object System.Collections.Generic.List[object]
    $queue = New-Object System.Collections.Generic.Queue[int]
    $seen = @{}
    $queue.Enqueue($RootId)
    $seen["$RootId"] = $true
    while ($queue.Count -gt 0) {
        $parent = $queue.Dequeue()
        $kids = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$parent" -ErrorAction SilentlyContinue)
        foreach ($kid in $kids) {
            $id = [int]$kid.ProcessId
            if ($seen.ContainsKey("$id")) { continue }
            $seen["$id"] = $true
            $found.Add($kid)
            $queue.Enqueue($id)
        }
    }
    return $found
}

function Test-IsSpeechHelper($Proc) {
    $cmd = [string]$Proc.CommandLine
    return ($cmd -match 'System\.Speech|SpeechSynthesizer|\.Speak\(')
}

function Test-WorkRunning($Procs) {
    foreach ($proc in $Procs) {
        if ($proc.Name -match '^(python|pythonw|py)(\.exe)?$') {
            return $true
        }
        if ($proc.Name -match '^(powershell|pwsh|cmd)(\.exe)?$') {
            # TTS one-shots are not real suite work; counting them as work floods the console.
            if (Test-IsSpeechHelper $proc) { continue }
            return $true
        }
    }
    return $false
}

function Get-WorkSummary($Procs) {
    $bits = @()
    foreach ($proc in $Procs) {
        if ($proc.Name -notmatch '^(python|pythonw|py|powershell|pwsh)(\.exe)?$') { continue }
        if (Test-IsSpeechHelper $proc) { continue }
        $cmd = [string]$proc.CommandLine
        if ($cmd.Length -gt 160) { $cmd = $cmd.Substring(0, 160) + '...' }
        $bits += ('{0} {1}' -f $proc.Name, $cmd).Trim()
    }
    return ($bits -join ' | ')
}

function Get-WorkSummaryShort($Procs) {
    # Terminal-friendly: real Python work only (no PowerShell TTS noise).
    $bits = @()
    foreach ($proc in $Procs) {
        if ($proc.Name -notmatch '^(python|pythonw|py)(\.exe)?$') { continue }
        $cmd = [string]$proc.CommandLine
        if ($cmd -match 'naukri_apply_jobs\.py') {
            $bits += 'python naukri_apply_jobs.py'
        } elseif ($cmd -match 'run_easy_apply') {
            $bits += 'python run_easy_apply'
        } elseif ($cmd -match '([A-Za-z0-9_\-]+\.py)') {
            $bits += ('python {0}' -f $Matches[1])
        } else {
            $bits += 'python'
        }
    }
    if ($bits.Count -eq 0) { return 'work process' }
    return (($bits | Select-Object -Unique) -join ', ')
}

$script:HelperPath = Join-Path $env:TEMP 'Run_Daily_Suites_console.ps1'
@'
param([int]$TargetPid, [int]$DoDismiss, [string]$ResultPath)
$ErrorActionPreference = 'Stop'
function Write-Result([string]$Line) {
    [System.IO.File]::WriteAllText($ResultPath, $Line)
}
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class SuiteCons {
  [DllImport("kernel32.dll", SetLastError=true)] public static extern bool FreeConsole();
  [DllImport("kernel32.dll", SetLastError=true)] public static extern bool AttachConsole(uint dwProcessId);
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
  public static extern IntPtr CreateFile(string name, uint access, uint share, IntPtr sec, uint disp, uint flags, IntPtr template);
  [DllImport("kernel32.dll", SetLastError=true)] public static extern bool GetConsoleScreenBufferInfo(IntPtr h, out CSBI info);
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
  public static extern bool ReadConsoleOutputCharacter(IntPtr h, char[] buf, uint len, COORD coord, out uint read);
  [DllImport("kernel32.dll", SetLastError=true)]
  public static extern bool WriteConsoleInput(IntPtr h, INPUT_RECORD[] buffer, uint nLength, out uint written);
  [StructLayout(LayoutKind.Sequential)] public struct COORD { public short X; public short Y; }
  [StructLayout(LayoutKind.Sequential)] public struct SMALL_RECT { public short L; public short T; public short R; public short B; }
  [StructLayout(LayoutKind.Sequential)] public struct CSBI {
    public COORD dwSize; public COORD dwCursorPosition; public short wAttributes;
    public SMALL_RECT srWindow; public COORD dwMaximumWindowSize;
  }
  [StructLayout(LayoutKind.Explicit, CharSet=CharSet.Unicode)]
  public struct INPUT_RECORD {
    [FieldOffset(0)] public short EventType;
    [FieldOffset(4)] public KEY_EVENT_RECORD KeyEvent;
  }
  [StructLayout(LayoutKind.Explicit, CharSet=CharSet.Unicode)]
  public struct KEY_EVENT_RECORD {
    [FieldOffset(0)] public int bKeyDown;
    [FieldOffset(4)] public ushort wRepeatCount;
    [FieldOffset(6)] public ushort wVirtualKeyCode;
    [FieldOffset(8)] public ushort wVirtualScanCode;
    [FieldOffset(10)] public char UnicodeChar;
    [FieldOffset(12)] public uint dwControlKeyState;
  }
  static bool Bad(IntPtr h) { return h == IntPtr.Zero || h == new IntPtr(-1); }
  public static IntPtr OpenConOut() {
    return CreateFile("CONOUT$", 0x80000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
  }
  public static IntPtr OpenConIn() {
    return CreateFile("CONIN$", 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
  }
  public static string ReadWindow() {
    IntPtr h = OpenConOut();
    if (Bad(h)) return "";
    CSBI info;
    if (!GetConsoleScreenBufferInfo(h, out info)) return "";
    int left = info.srWindow.L;
    int top = info.srWindow.T;
    int right = info.srWindow.R;
    int bottom = info.srWindow.B;
    int width = right - left + 1;
    if (width < 1 || width > 500 || bottom < top || (bottom - top) > 200) return "";
    var sb = new StringBuilder();
    var buf = new char[width];
    for (int y = top; y <= bottom; y++) {
      uint read;
      var coord = new COORD { X = (short)left, Y = (short)y };
      if (!ReadConsoleOutputCharacter(h, buf, (uint)width, coord, out read)) continue;
      sb.Append(new string(buf, 0, (int)read).TrimEnd());
      sb.Append('\n');
    }
    return sb.ToString();
  }
  public static bool SendEnter() {
    IntPtr h = OpenConIn();
    if (Bad(h)) return false;
    var down = new INPUT_RECORD();
    down.EventType = 1;
    down.KeyEvent.bKeyDown = 1;
    down.KeyEvent.wRepeatCount = 1;
    down.KeyEvent.wVirtualKeyCode = 0x0D;
    down.KeyEvent.UnicodeChar = '\r';
    var up = down;
    up.KeyEvent.bKeyDown = 0;
    uint written;
    bool ok1 = WriteConsoleInput(h, new INPUT_RECORD[] { down }, 1, out written);
    bool ok2 = WriteConsoleInput(h, new INPUT_RECORD[] { up }, 1, out written);
    return ok1 && ok2;
  }
}
"@
try {
    [SuiteCons]::FreeConsole() | Out-Null
    if (-not [SuiteCons]::AttachConsole([uint32]$TargetPid)) {
        Write-Result ('KIND=ATTACH_FAIL DISMISSED=False ERR={0}' -f [Runtime.InteropServices.Marshal]::GetLastWin32Error())
        exit 0
    }
    $text = [SuiteCons]::ReadWindow()
    $kind = 'OTHER'
    $tail = ''
    foreach ($line in ($text -split "`n")) {
        $t = $line.Trim()
        if (-not $t) { continue }
        $tail = $t
        if ($t -match 'Press any key to continue') { $kind = 'PAUSE' }
        elseif ($t -match 'press a key to continue') { $kind = 'TIMEOUT_KEY' }
        elseif ($t -match 'CTRL\+C') { $kind = 'NOBREAK' }
    }
    $dismissed = $false
    if ($DoDismiss -eq 1 -and ($kind -eq 'PAUSE' -or $kind -eq 'TIMEOUT_KEY')) {
        $dismissed = [SuiteCons]::SendEnter()
    }
    [SuiteCons]::FreeConsole() | Out-Null
    if ($tail.Length -gt 120) { $tail = $tail.Substring(0, 120) }
    $tail = $tail -replace '[\r\n|]', ' '
    Write-Result ('KIND={0} DISMISSED={1} TAIL={2}' -f $kind, $dismissed, $tail)
} catch {
    Write-Result ('KIND=ERROR DISMISSED=False TAIL={0}' -f ($_.Exception.Message -replace '[\r\n|]', ' '))
}
'@ | Set-Content -LiteralPath $script:HelperPath -Encoding UTF8

function Invoke-ConsoleProbe([int]$ProcessId, [bool]$Dismiss) {
    $dismissFlag = $(if ($Dismiss) { 1 } else { 0 })
    $resultPath = Join-Path $env:TEMP 'Run_Daily_Suites_console_result.txt'
    if (Test-Path -LiteralPath $resultPath) { Remove-Item -LiteralPath $resultPath -Force -ErrorAction SilentlyContinue }
    & powershell.exe -NoProfile -Sta -ExecutionPolicy Bypass -File $script:HelperPath -TargetPid $ProcessId -DoDismiss $dismissFlag -ResultPath $resultPath | Out-Null
    if (-not (Test-Path -LiteralPath $resultPath)) { return @{ Kind = 'OTHER'; Dismissed = $false; Tail = '' } }
    $line = [System.IO.File]::ReadAllText($resultPath).Trim()
    $kind = 'OTHER'
    $dismissed = $false
    $tail = ''
    if ($line -match 'KIND=([A-Z_]+)') { $kind = $Matches[1] }
    if ($line -match 'DISMISSED=True') { $dismissed = $true }
    if ($line -match 'TAIL=(.*)$') { $tail = $Matches[1].Trim() }
    return @{ Kind = $kind; Dismissed = $dismissed; Tail = $tail }
}

function Start-StepProcess([string]$Title, [string]$BatPath) {
    $safeTitle = ($Title -replace '[&|<>^"]', ' ')
    # /s makes cmd strip only the outer quotes, so the launcher path may contain spaces.
    $args = '/s /d /c "title ' + $safeTitle + ' & call "' + $BatPath + '""'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $env:ComSpec
    $psi.Arguments = $args
    $psi.UseShellExecute = $true
    return [System.Diagnostics.Process]::Start($psi)
}

function Send-SequenceSummary([string]$Body, [string]$Subject) {
    $bodyPath = Join-Path $env:TEMP 'Run_Daily_Suites_summary_body.txt'
    $pyPath = Join-Path $env:TEMP 'Run_Daily_Suites_sendmail.py'
    [System.IO.File]::WriteAllText($bodyPath, $Body)
    @'
import json, smtplib, sys
from email.mime.text import MIMEText
from pathlib import Path

config_path = r"E:\Claudes\json\email1001.json"
body = Path(sys.argv[1]).read_text(encoding="utf-8")
subject = sys.argv[2]
profiles = json.loads(Path(config_path).read_text(encoding="utf-8-sig")).get("profiles") or {}
if not profiles:
    raise SystemExit("Gmail app password file has no profiles")
sender_email, app_password = next(iter(profiles.items()))
app_password = app_password.replace(" ", "")
recipient = "jainsandeep729@gmail.com"
message = MIMEText(body, "plain", "utf-8")
message["From"] = sender_email
message["To"] = recipient
message["Subject"] = subject
server = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
server.starttls()
server.login(sender_email, app_password)
server.sendmail(sender_email, [recipient], message.as_string())
server.quit()
print("summary email sent")
'@ | Set-Content -LiteralPath $pyPath -Encoding UTF8
    if (-not $Subject) {
        $Subject = 'Daily suite sequence summary - {0:yyyy-MM-dd HH:mm}' -f (Get-Date)
    }
    $out = & python -X utf8 $pyPath $bodyPath $Subject 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) {
        Write-Log ('Summary email could not be sent. {0}' -f $out.Trim())
    } else {
        Write-Log 'Summary email sent to jainsandeep729@gmail.com'
    }
}

function New-StepRow([string]$Name, [string]$Status, [int]$Seconds, [string]$Bat, [string]$Label, [int]$LauncherPid = 0, [string]$LastState = '', [string]$ForceKilled = '', [bool]$WorkSeen = $false, $StartedAt = $null) {
    return [pscustomobject]@{
        Name        = $Name
        Status      = $Status
        Seconds     = $Seconds
        Bat         = $Bat
        Label       = $Label
        LauncherPid = $LauncherPid
        LastState   = $LastState
        ForceKilled = $ForceKilled
        WorkSeen    = $WorkSeen
        StartedAt   = $StartedAt
    }
}

# Runs one launcher exactly like the original per-step loop body (start, wait, probe console, settle bookkeeping).
# Used for the primary steps and for the Brave fallback retries (OncePerDay = $false for those).
function Invoke-SuiteStep($step, [string]$label) {
    Write-Log ('---------- {0} ----------' -f $label)
    Write-Log ('Launcher: {0}' -f $step.Bat)
    if ($step.OncePerDay -and (Test-OncePerDayAlreadyRan $step.Name)) {
        Write-Log ('SKIPPED (already ran {0}x today, max {0}): {1}' -f $script:MaxRunsPerDay, $step.Name)
        return (New-StepRow $step.Name 'SKIPPED_SAME_DAY' 0 $step.Bat $label)
    }
    if (-not (Test-Path -LiteralPath $step.Bat)) {
        Write-Log ('NOT FOUND: {0}' -f $step.Bat)
        return (New-StepRow $step.Name 'MISSING' 0 $step.Bat $label)
    }

    $started = Get-Date
    try {
        $proc = Start-StepProcess -Title $label -BatPath $step.Bat
    } catch {
        Write-Log ('FAILED to start {0}: {1}' -f $step.Bat, $_.Exception.Message)
        return (New-StepRow $step.Name 'START_FAILED' 0 $step.Bat $label 0 '' '' $false $started)
    }
    Write-Log ('Window pid {0}. Waiting until this launcher exits.' -f $proc.Id)

    $state = ''
    $lastBeat = Get-Date
    $lastDismiss = [datetime]::MinValue
    $countdownStarted = $null
    $workSeen = $false
    $forceKilled = ''
    $script:StuckZeroSince = $null
    while ($true) {
        try { $proc.Refresh() } catch { break }
        if ($proc.HasExited) { break }

        $tree = @(Get-TreeProcesses -RootId $proc.Id)
        $working = Test-WorkRunning $tree
        if ($working) {
            $workSeen = $true
            $countdownStarted = $null
            $summary = Get-WorkSummary $tree
            $short = Get-WorkSummaryShort $tree
            if ($state -ne 'WORK') {
                Write-Log ('Work process is running. Next launcher will not start. {0}' -f $short)
                Write-Log -FileOnly ('Work process detail: {0}' -f $summary)
                $state = 'WORK'
                $lastBeat = Get-Date
            } elseif (((Get-Date) - $lastBeat).TotalSeconds -ge 60) {
                Write-Log ('Still running. {0}' -f $short)
                Write-Log -FileOnly ('Still running detail: {0}' -f $summary)
                $lastBeat = Get-Date
            }
        } else {
            # Avoid AttachConsole every few seconds during countdown — that can freeze Windows timeout at 0.
            if ($state -eq 'COUNTDOWN' -and $null -ne $countdownStarted) {
                $countAge = ((Get-Date) - $countdownStarted).TotalSeconds
                if ($countAge -ge 150) {
                    Write-Log 'End-delay stuck over 2.5 minutes — force-closing launcher window.'
                    $forceKilled = 'end-delay stuck over 2.5 minutes'
                    try { & taskkill.exe /PID $proc.Id /T /F | Out-Null } catch {
                        try { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue } catch {}
                    }
                    Start-Sleep -Seconds 2
                    break
                }
                Start-Sleep -Seconds 4
                continue
            }

            $probe = Invoke-ConsoleProbe -ProcessId $proc.Id -Dismiss $false
            $kind = $probe.Kind
            $tail = [string]$probe.Tail
            # AttachConsole can freeze an active "timeout" at "Waiting for 0 seconds".
            # Only force-close after it has stayed stuck for 90s (not mid Chrome startup).
            if ($tail -match 'Waiting for 0 seconds') {
                if ($null -eq $script:StuckZeroSince) { $script:StuckZeroSince = Get-Date }
                $zeroAge = ((Get-Date) - $script:StuckZeroSince).TotalSeconds
                if ($zeroAge -ge 90) {
                    Write-Log ('Launcher stuck at Waiting for 0 seconds for {0:N0}s — force-closing window.' -f $zeroAge)
                    $forceKilled = 'stuck at Waiting for 0 seconds'
                    try { & taskkill.exe /PID $proc.Id /T /F | Out-Null } catch {
                        try { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue } catch {}
                    }
                    Start-Sleep -Seconds 2
                    break
                }
            } else {
                $script:StuckZeroSince = $null
            }
            if ($kind -eq 'NOBREAK' -or $kind -eq 'TIMEOUT_KEY') {
                if ($state -ne 'COUNTDOWN') {
                    Write-Log 'Countdown is running. The window closes on its own, then the next launcher starts.'
                    $state = 'COUNTDOWN'
                    $countdownStarted = Get-Date
                }
            } elseif ($kind -eq 'PAUSE') {
                if ($state -ne 'END') {
                    Write-Log 'Work process has finished. The launcher window is still waiting for a key; clearing it.'
                    $state = 'END'
                }
                if (((Get-Date) - $lastDismiss).TotalSeconds -ge 8) {
                    $sent = Invoke-ConsoleProbe -ProcessId $proc.Id -Dismiss $true
                    $lastDismiss = Get-Date
                    if ($sent.Dismissed) {
                        Write-Log 'Sent Enter to that window.'
                    } else {
                        Write-Log 'Could not send Enter. Will retry while the window stays open.'
                    }
                }
            } else {
                if ($state -ne 'IDLE') {
                    Write-Log ('Launcher window is open with no work process yet ({0}). {1}' -f $kind, $probe.Tail)
                    $state = 'IDLE'
                    $lastBeat = Get-Date
                } elseif (((Get-Date) - $lastBeat).TotalSeconds -ge 60) {
                    Write-Log 'Still waiting for the launcher window to finish or show its end prompt.'
                    $lastBeat = Get-Date
                }
            }
        }
        Start-Sleep -Seconds 4
    }

    try { $proc.Refresh() } catch {}
    $code = $null
    try { $code = $proc.ExitCode } catch { $code = $null }
    $seconds = [int]((Get-Date) - $started).TotalSeconds
    if ($null -eq $code) {
        $status = 'CLOSED'
    } elseif ($code -eq 0 -or $code -eq -1073741510) {
        # -1073741510 = STATUS_CONTROL_C_EXIT: launcher window closed after work; not a real failure.
        $status = 'OK'
        if ($code -eq -1073741510) {
            Write-Log ('{0}: exit -1073741510 (Ctrl+C/window close) counted as success, not failure.' -f $step.Name)
        }
    } else {
        $status = "EXIT $code"
    }
    Write-Log ('Finished {0} in {1}s ({2}).' -f $step.Name, $seconds, $status)
    if ($step.OncePerDay) {
        try {
            Set-OncePerDayRan -StepName $step.Name -Status $status
            Write-Log ('Recorded once-per-day run for {0} ({1}).' -f $step.Name, $status)
        } catch {
            Write-Log ('WARNING: once-per-day record failed for {0}: {1}' -f $step.Name, $_.Exception.Message)
        }
    }
    return (New-StepRow $step.Name $status $seconds $step.Bat $label $proc.Id $state $forceKilled $workSeen $started)
}

# ---- Chrome outcome detection (conservative; used ONLY to decide whether Brave may start) ----

function Test-LocalPortOpen([int]$Port) {
    if ($Port -le 0) { return $false }
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(1500) -and $client.Connected) { return $true }
        return $false
    } catch {
        return $false
    } finally {
        try { $client.Close() } catch {}
    }
}

# Everything that still belongs to the finished Chrome step: its launcher window, any process that descends from
# it (orphaned python/apply script, powershell, ...), the Chrome browser for that step's profile/port, a titled
# launcher window, and the remote-debugging port. Returns objects with Kind/ProcId/Desc (ProcId 0 = port only).
function Get-StepResiduals($row, $fb) {
    $items = New-Object System.Collections.Generic.List[object]
    $seen = @{}
    $startedAt = [datetime]::MinValue
    if ($row.StartedAt) { $startedAt = [datetime]$row.StartedAt }
    $minCreate = $startedAt.AddSeconds(-5)

    if ($row.LauncherPid -gt 0) {
        $lp = Get-Process -Id $row.LauncherPid -ErrorAction SilentlyContinue
        if ($lp) {
            $isOurs = $true
            try { $isOurs = ($lp.StartTime -ge $minCreate -and $lp.StartTime -le $startedAt.AddSeconds(30)) } catch {}
            if ($isOurs) {
                $seen["$($lp.Id)"] = $true
                $items.Add([pscustomobject]@{ Kind = 'launcher window'; ProcId = [int]$lp.Id; Desc = ('{0} pid {1}' -f $lp.ProcessName, $lp.Id) })
            }
        }
        foreach ($kid in @(Get-TreeProcesses -RootId $row.LauncherPid)) {
            if ($kid.Name -match '^conhost(\.exe)?$') { continue }
            $created = $null
            try { $created = [datetime]$kid.CreationDate } catch {}
            if ($created -and $created -lt $minCreate) { continue }
            $id = [int]$kid.ProcessId
            if ($seen.ContainsKey("$id")) { continue }
            $seen["$id"] = $true
            $kind = 'child process'
            if ($kid.Name -match '^(python|pythonw|py)(\.exe)?$') { $kind = 'work python' }
            $items.Add([pscustomobject]@{ Kind = $kind; ProcId = $id; Desc = ('{0} pid {1}' -f $kid.Name, $id) })
        }
    }

    if ($fb.ChromeImage -and $fb.ChromeCmdLike) {
        $browsers = @(Get-CimInstance Win32_Process -Filter ("Name='{0}'" -f $fb.ChromeImage) -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and ($_.CommandLine -like $fb.ChromeCmdLike) })
        foreach ($b in $browsers) {
            $id = [int]$b.ProcessId
            if ($seen.ContainsKey("$id")) { continue }
            $seen["$id"] = $true
            $items.Add([pscustomobject]@{ Kind = 'Chrome browser'; ProcId = $id; Desc = ('{0} pid {1}' -f $b.Name, $id) })
        }
    }

    if ($row.Label) {
        $titled = @(Get-Process -Name cmd -ErrorAction SilentlyContinue |
            Where-Object { $_.MainWindowTitle -and ($_.MainWindowTitle -like ('*' + $row.Label + '*')) })
        foreach ($t in $titled) {
            $id = [int]$t.Id
            if ($seen.ContainsKey("$id")) { continue }
            $seen["$id"] = $true
            $items.Add([pscustomobject]@{ Kind = 'titled window'; ProcId = $id; Desc = ('cmd pid {0} "{1}"' -f $id, $t.MainWindowTitle) })
        }
    }

    if ($fb.Port -and (Test-LocalPortOpen ([int]$fb.Port))) {
        $items.Add([pscustomobject]@{ Kind = 'debug port'; ProcId = 0; Desc = ('port {0} still open' -f $fb.Port) })
    }
    return $items.ToArray()
}

function Format-Residuals($Items) {
    return (@($Items | ForEach-Object { '{0}: {1}' -f $_.Kind, $_.Desc }) -join '; ')
}

# Polls until no residuals remain (or timeout). Returns the residuals still present ($() when cleared).
function Wait-StepCleared($row, $fb, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ($true) {
        $left = @(Get-StepResiduals $row $fb)
        if ($left.Count -eq 0) { return @() }
        if ((Get-Date) -ge $deadline) { return $left }
        Start-Sleep -Seconds 2
    }
}

function Stop-StepResiduals($Items) {
    foreach ($item in @($Items)) {
        if ($item.ProcId -le 0) { continue }
        try { & taskkill.exe /PID $item.ProcId /T /F 2>&1 | Out-Null } catch {
            try { Stop-Process -Id $item.ProcId -Force -ErrorAction SilentlyContinue } catch {}
        }
    }
}

# When the exit code was lost (window closed / force-killed) the launcher's own log is the only trustworthy
# record of how the apply script ended. Verdict: OK | FAIL | NONE (no conclusive line).
function Get-LauncherLogVerdict($row, $fb) {
    $none = [pscustomobject]@{ Verdict = 'NONE'; Evidence = 'no conclusive launcher/run log line since this step started' }
    if (-not $fb.LogDir -or -not (Test-Path -LiteralPath $fb.LogDir)) { return $none }
    $since = [datetime]::MinValue
    if ($row.StartedAt) { $since = ([datetime]$row.StartedAt).AddMinutes(-1) }
    $log = Get-ChildItem -LiteralPath $fb.LogDir -Filter $fb.LogFilter -File -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -ge $since } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $log) { return $none }
    $text = ''
    try { $text = Get-Content -LiteralPath $log.FullName -Raw -Encoding UTF8 } catch { return $none }
    if (-not $text) { return $none }
    if ($fb.LogKind -eq 'naukri') {
        $m = [regex]::Matches($text, 'Python exit code:\s*(-?\d+)')
        if ($m.Count -gt 0) {
            $code = $m[$m.Count - 1].Groups[1].Value
            if ($code -eq '0') { return [pscustomobject]@{ Verdict = 'OK'; Evidence = ('{0} ends with "Python exit code: 0"' -f $log.Name) } }
            return [pscustomobject]@{ Verdict = 'FAIL'; Evidence = ('{0} ends with "Python exit code: {1}"' -f $log.Name, $code) }
        }
    } elseif ($fb.LogKind -eq 'linkedin') {
        if ($text -match 'Cycle NOT successful') { return [pscustomobject]@{ Verdict = 'FAIL'; Evidence = ('{0} reports "Cycle NOT successful"' -f $log.Name) } }
        if ($text -match '\[HardStop\]') { return [pscustomobject]@{ Verdict = 'FAIL'; Evidence = ('{0} reports the 20-minute HardStop' -f $log.Name) } }
        if (($text -match 'Applications submitted this cycle:\s*\d+') -and ($text -match 'Run log saved:')) {
            return [pscustomobject]@{ Verdict = 'OK'; Evidence = ('{0} shows a completed cycle with no failure line' -f $log.Name) }
        }
    }
    return $none
}

# Classifies the finished Chrome step as RAN | FAILED | HUNG | UNCLEAR and, for FAILED/HUNG, makes sure every
# process of that step is gone. Queue=$true only when Brave is allowed to start. Never guesses toward Brave.
function Get-ChromeOutcome($row, $fb) {
    $status = [string]$row.Status
    $ls = $(if ($row.LastState) { $row.LastState } else { 'n/a' })
    $fk = $(if ($row.ForceKilled) { 'yes (' + $row.ForceKilled + ')' } else { 'no' })
    $ctx = ('status={0}, launcher pid {1}, last state {2}, work process seen {3}, suite force-kill {4}' -f $status, $row.LauncherPid, $ls, $row.WorkSeen, $fk)
    $outcome = 'UNCLEAR'
    $evidence = $ctx
    $checkResiduals = $false

    if ($status -eq 'OK') {
        $outcome = 'RAN'; $evidence = 'launcher exit code 0; ' + $ctx
    } elseif ($status -eq 'SKIPPED_SAME_DAY') {
        $outcome = 'RAN'; $evidence = 'Chrome step skipped this pass because it already ran today (no failure recorded here); ' + $ctx
    } elseif ($status -eq 'MISSING') {
        $outcome = 'UNCLEAR'; $evidence = 'Chrome launcher bat not found, so it never ran; not a Chrome failure Brave can safely retry; ' + $ctx
    } elseif ($status -eq 'START_FAILED') {
        $outcome = 'FAILED'; $evidence = 'Chrome launcher window could not be started; ' + $ctx
        $checkResiduals = $true
    } elseif ($status -match '^EXIT\s+(-?\d+)$') {
        $code = [int]$Matches[1]
        if ($code -eq -1073741510) {
            $outcome = 'RAN'; $evidence = 'launcher exit -1073741510 (Ctrl+C/window close) treated as success; ' + $ctx
        } elseif ($code -ne 0) {
            $outcome = 'FAILED'; $evidence = ('launcher exit code {0}; ' -f $code) + $ctx
            $checkResiduals = $true
        } else {
            $outcome = 'RAN'; $evidence = 'launcher exit code 0; ' + $ctx
        }
    } elseif ($status -eq 'CLOSED') {
        $verdict = Get-LauncherLogVerdict $row $fb
        if ($verdict.Verdict -eq 'OK') {
            $outcome = 'RAN'; $evidence = ('exit code unavailable (window closed), but ' + $verdict.Evidence + '; ' + $ctx)
        } elseif ($verdict.Verdict -eq 'FAIL') {
            $outcome = 'FAILED'; $evidence = ('exit code unavailable (window closed), but ' + $verdict.Evidence + '; ' + $ctx)
            $checkResiduals = $true
        } else {
            $outcome = 'UNCLEAR'; $evidence = ('exit code unavailable (window closed) and ' + $verdict.Evidence + '; ' + $ctx)
            $checkResiduals = $true
        }
    } else {
        $outcome = 'UNCLEAR'; $evidence = ('unrecognised status; ' + $ctx)
        $checkResiduals = $true
    }

    $queue = $false
    $blocked = $false
    if ($checkResiduals) {
        # Short settle first: a clean failure leaves nothing behind within a few seconds.
        $left = @(Wait-StepCleared $row $fb 8)
        # A Chrome window / debug port left open on its own is normal after a run (LinkedIn leaves Chrome open).
        # Only launcher/work/child/titled-window leftovers prove the step is still running.
        $blockingLeft = @($left | Where-Object { $_.Kind -notin @('Chrome browser', 'debug port') })
        if ($blockingLeft.Count -eq 0 -and $left.Count -gt 0) {
            $browserOnly = Format-Residuals $left
            if ($outcome -eq 'FAILED') {
                $queue = $true
                $evidence = $evidence + '; launcher and work processes confirmed gone; Chrome browser left open (' + $browserOnly + ') and not touched - Brave uses its own profile and port'
            } else {
                $evidence = $evidence + '; only browser/port remain (' + $browserOnly + ') and success vs failure cannot be proven - Brave skipped'
            }
        } elseif ($blockingLeft.Count -gt 0) {
            $found = Format-Residuals $left
            if ($outcome -eq 'UNCLEAR') {
                $evidence = ('still-running evidence: ' + $found + '; ' + $evidence)
            } else {
                $evidence = ('exit/log says failed but processes remain: ' + $found + '; ' + $evidence)
            }
            $outcome = 'HUNG'
            Write-Log ('{0}: HUNG - stopping leftover Chrome step processes before any Brave start: {1}' -f $row.Name, $found)
            Stop-StepResiduals $left
            $left2 = @(Wait-StepCleared $row $fb 20)
            if ($left2.Count -gt 0) {
                $blocked = $true
                $evidence = $evidence + '; BLOCKED - could not confirm Chrome step is cleared, still present: ' + (Format-Residuals $left2)
            } else {
                $queue = $true
                $evidence = $evidence + '; killed and confirmed gone (launcher, work python, Chrome browser, debug port)'
            }
        } elseif ($outcome -eq 'FAILED') {
            $queue = $true
            $evidence = $evidence + '; confirmed no launcher/work/browser process or debug port remains'
        } else {
            # UNCLEAR and nothing running: cannot tell failure from success -> never guess toward Brave.
            $evidence = $evidence + '; nothing still running, but success vs failure cannot be proven - Brave skipped'
        }
    }
    return [pscustomobject]@{ Step = $row.Name; Outcome = $outcome; Evidence = $evidence; Queue = $queue; Blocked = $blocked; Fallback = $fb }
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\RunDailySuitesGomathyAmatullahChrome')
$owned = $false
try {
    $owned = $mutex.WaitOne(0)
} catch [System.Threading.AbandonedMutexException] {
    $owned = $true
}
if (-not $owned) {
    Write-Log 'Another daily suite sequence is already running. This one will exit.'
    exit 2
}

# Secondary process: closes Claudes launcher consoles that finished (or stuck at
# "Waiting for 0 seconds") so a hung end-delay cannot block the sequence.
$script:FinishedWindowWatcher = $null
try {
    $watcherScript = 'E:\Claudes\Close_Finished_Launcher_Windows.ps1'
    if (Test-Path -LiteralPath $watcherScript) {
        $watcherArgs = @(
            '-NoProfile', '-Sta', '-ExecutionPolicy', 'Bypass',
            '-File', $watcherScript,
            '-IntervalSeconds', '15',
            '-GraceSeconds', '45'
        )
        $script:FinishedWindowWatcher = Start-Process -FilePath 'powershell.exe' `
            -ArgumentList $watcherArgs -WindowStyle Hidden -PassThru
        Write-Log ('Started finished-window watcher pid {0}.' -f $script:FinishedWindowWatcher.Id)
    } else {
        Write-Log ('WARNING: finished-window watcher missing: {0}' -f $watcherScript)
    }
} catch {
    Write-Log ('WARNING: could not start finished-window watcher: {0}' -f $_.Exception.Message)
}

$results = @()
try {
    Import-OncePerDayFromLog
    Write-Log ('Sequence started. {0} step(s).' -f $steps.Count)
    $index = 0
    foreach ($step in $steps) {
        $index++
        $label = '{0}/{1} {2}' -f $index, $steps.Count, $step.Name
        $row = @(Invoke-SuiteStep $step $label) | Where-Object { $_ -and $_.PSObject.Properties['LauncherPid'] } | Select-Object -Last 1
        $results += $row
        if ($index -lt $steps.Count -and $row.Status -notin @('SKIPPED_SAME_DAY', 'MISSING', 'START_FAILED')) {
            Write-Log 'Settling 5 seconds before the next launcher.'
            Start-Sleep -Seconds 5
        }
    }

    # ---------- Brave fallback gate (after the primary steps, BEFORE summary / results-table / cycle / failure emails) ----------
    # 1) classify each Chrome step (RAN / FAILED / HUNG / UNCLEAR), clearing hung processes first;
    # 2) log the detection report; 3) only then run the Brave queue sequentially.
    $detections = @()
    foreach ($fb in $fallbacks) {
        $chromeRow = @($results | Where-Object { $_.Name -eq $fb.Primary }) | Select-Object -Last 1
        if (-not $chromeRow) { continue }
        try {
            $detections += Get-ChromeOutcome $chromeRow $fb
        } catch {
            $detections += [pscustomobject]@{ Step = $fb.Primary; Outcome = 'UNCLEAR'; Evidence = ('detection error: {0} - Brave skipped' -f $_.Exception.Message); Queue = $false; Blocked = $false; Fallback = $fb }
        }
    }
    Write-Log 'Chrome outcome detection:'
    foreach ($d in $detections) {
        Write-Log ('  {0}: {1} {2} {3}' -f $d.Step, $d.Outcome, [char]0x2014, $d.Evidence)
        if ($d.Blocked) { Write-Log ('  {0}: BLOCKED - Brave fallback NOT started (Chrome step could not be confirmed cleared).' -f $d.Step) }
    }
    $braveQueue = @($detections | Where-Object { $_.Queue })
    if ($braveQueue.Count -gt 0) {
        Write-Log ('Brave queue: {0}' -f ((@($braveQueue | ForEach-Object { $_.Fallback.Name })) -join ', '))
    } else {
        Write-Log 'Brave queue: none'
    }
    $braveIndex = 0
    foreach ($q in $braveQueue) {
        $braveIndex++
        $fbStep = @{ Name = $q.Fallback.Name; Bat = $q.Fallback.Bat; OncePerDay = $false }
        Write-Log ('Brave fallback retry for {0}' -f $q.Step)
        $fbLabel = 'Brave {0}/{1} {2}' -f $braveIndex, $braveQueue.Count, $fbStep.Name
        $fbRow = @(Invoke-SuiteStep $fbStep $fbLabel) | Where-Object { $_ -and $_.PSObject.Properties['LauncherPid'] } | Select-Object -Last 1
        $results += $fbRow
        if ($braveIndex -lt $braveQueue.Count -and $fbRow.Status -notin @('MISSING', 'START_FAILED')) {
            Write-Log 'Settling 5 seconds before the next Brave fallback.'
            Start-Sleep -Seconds 5
        }
    }

    Write-Log '========== Summary =========='
    $missing = @($results | Where-Object { $_.Status -eq 'MISSING' })
    $okStatuses = @('OK', 'CLOSED', 'MISSING', 'SKIPPED_SAME_DAY', 'EXIT -1073741510')
    $failedRows = @($results | Where-Object { $_.Status -notin $okStatuses })
    $failed = $missing.Count + $failedRows.Count
    foreach ($row in $missing) {
        Write-Log ('NOT FOUND: {0} - {1}' -f $row.Name, $row.Bat)
    }
    foreach ($row in $failedRows) {
        Write-Log ('FAILED: {0} ({1}) - {2}' -f $row.Name, $row.Status, $row.Bat)
    }
    foreach ($row in $results) {
        Write-Log ('  {0,-32} {1,-14} {2}s' -f $row.Name, $row.Status, $row.Seconds)
    }
    if ($failed -eq 0) {
        Write-Log 'Sequence finished.'
    } else {
        $parts = @()
        if ($missing.Count -gt 0) { $parts += ('{0} not found' -f $missing.Count) }
        if ($failedRows.Count -gt 0) { $parts += ('{0} failed' -f $failedRows.Count) }
        Write-Log ('Sequence finished with {0}.' -f ($parts -join ', '))
    }

    # End-of-suite email: ONLY the S.No / Project / Result table (nothing else in the body).
    try {
        $resultsPayload = @(
            foreach ($row in $results) {
                [ordered]@{
                    name   = [string]$row.Name
                    bat    = [string]$row.Bat
                    status = [string]$row.Status
                    seconds = [int]$row.Seconds
                }
            }
        )
        $resultsJsonPath = Join-Path $env:TEMP 'Run_Daily_Suites_results_table.json'
        $resultsPayload | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $resultsJsonPath -Encoding UTF8
        $tableScript = 'E:\Claudes\Daily_Suite_Results_Email\src\email_daily_suite_results_table.py'
        $tableConfig = 'E:\Claudes\Daily_Suite_Results_Email\config\daily_suite_results_email_chrome.json'
        if (Test-Path -LiteralPath $tableScript) {
            # Separate Chrome email only — do not merge Firefox (suite 70) rows.
            $tableOut = & python -u -X utf8 $tableScript --results $resultsJsonPath --config $tableConfig 2>&1 | Out-String
            if ($LASTEXITCODE -ne 0) {
                Write-Log ('Results-table email failed. {0}' -f $tableOut.Trim())
            } else {
                Write-Log 'Chrome summary email sent to jainsandeep729@gmail.com (one Chrome mail only; no Firefox merge).'
                if ($tableOut.Trim()) { Write-Log ($tableOut.Trim()) }
            }
        } else {
            Write-Log ('WARNING: results-table script missing: {0}' -f $tableScript)
        }
    } catch {
        Write-Log ('Results-table email failed: {0}' -f $_.Exception.Message)
    }

    # No separate Naukri cycle email — Chrome lane sends exactly one summary mail above.

    # Send a separate failure-detail email when any step failed or was missing
    if ($failed -gt 0) {
        $failLines = [System.Collections.Generic.List[string]]::new()
        $failLines.Add('DAILY SUITE — FAILURE REPORT')
        $failLines.Add('{0:yyyy-MM-dd HH:mm:ss}' -f (Get-Date))
        $failLines.Add('')
        $failLines.Add(('{0} step(s) did not complete successfully.' -f $failed))
        $failLines.Add('')

        foreach ($row in $missing) {
            $failLines.Add('=' * 60)
            $failLines.Add('STEP   : {0}' -f $row.Name)
            $failLines.Add('STATUS : NOT FOUND')
            $failLines.Add('BAT    : {0}' -f $row.Bat)
            $failLines.Add('')
            $failLines.Add('The batch file was not found on disk. Likely causes:')
            $failLines.Add('  - The file was renamed or moved.')
            $failLines.Add('  - A previous rename operation was not reflected in Run_Daily_Suites_Gomathy_Amatullah_Chrome.bat.')
            $failLines.Add('Action: Verify the path in the $steps list of Run_Daily_Suites_Gomathy_Amatullah_Chrome.bat and correct it.')
            $failLines.Add('')
        }

        foreach ($row in $failedRows) {
            $failLines.Add('=' * 60)
            $failLines.Add('STEP     : {0}' -f $row.Name)
            $failLines.Add('STATUS   : {0}' -f $row.Status)
            $failLines.Add('DURATION : {0}s' -f $row.Seconds)
            $failLines.Add('BAT      : {0}' -f $row.Bat)
            $failLines.Add('')
            # Decode the exit code into a plain-English note
            $exitCode = ''
            if ($row.Status -match 'EXIT\s+(-?\d+)') { $exitCode = $Matches[1] }
            switch ($exitCode) {
                '1'            { $failLines.Add('Exit code 1 — the script reported an error or was hard-stopped by its timeout.') }
                '2'            { $failLines.Add('Exit code 2 — the script detected a duplicate/concurrent run and exited early.') }
                '-1073741510'  { $failLines.Add('Exit -1073741510 (STATUS_CONTROL_C_EXIT) — treated as success (window close / Ctrl+C is not a failure).') }
                default {
                    if ($row.Status -eq 'CLOSED') {
                        $failLines.Add('The launcher window was closed before the script finished (user closed it or the window crashed).')
                    } elseif ($row.Status -eq 'START_FAILED') {
                        $failLines.Add('The launcher window could not be started at all (check the bat path and permissions).')
                    } else {
                        $failLines.Add('The step finished with a non-zero exit status. Check the individual script log for details.')
                    }
                }
            }
            # Point to the log folder
            $logFolder = Split-Path $row.Bat -Parent | Split-Path -Parent
            $logGuess  = Join-Path $logFolder 'logs_and_reports'
            if (Test-Path $logGuess) {
                $latestLog = Get-ChildItem $logGuess -Filter '*.log' -ErrorAction SilentlyContinue |
                             Sort-Object LastWriteTime -Descending | Select-Object -First 1
                if ($latestLog) {
                    $failLines.Add('Latest log : {0}' -f $latestLog.FullName)
                } else {
                    $failLines.Add('Log folder : {0} (no .log files found)' -f $logGuess)
                }
            } else {
                $failLines.Add('Log folder : not found (expected {0})' -f $logGuess)
            }
            $failLines.Add('')
        }

        $failLines.Add('=' * 60)
        $failLines.Add('Full run log: {0}' -f $env:SUITE_LOG)
        $failSubject = '⚠️ Daily suite FAILURES ({0} step(s)) - {1:yyyy-MM-dd HH:mm}' -f $failed, (Get-Date)
        try {
            Send-SequenceSummary (($failLines -join "`r`n")) $failSubject
            Write-Log ('Failure-detail email sent: {0}' -f $failSubject)
        } catch {
            Write-Log ('Failure-detail email failed: {0}' -f $_.Exception.Message)
        }
    }
    if ($failed -eq 0) { exit 0 }
    exit 1
} finally {
    if ($script:FinishedWindowWatcher -and -not $script:FinishedWindowWatcher.HasExited) {
        Write-Log ('Stopping finished-window watcher pid {0}.' -f $script:FinishedWindowWatcher.Id)
        try { Stop-Process -Id $script:FinishedWindowWatcher.Id -Force -ErrorAction SilentlyContinue } catch {}
    }
    if ($owned) {
        try { $mutex.ReleaseMutex() | Out-Null } catch {}
    }
    try { $mutex.Dispose() } catch {}
}
