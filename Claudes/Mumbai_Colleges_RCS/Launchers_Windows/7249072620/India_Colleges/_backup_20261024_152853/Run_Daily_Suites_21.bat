@echo off
setlocal EnableExtensions
set "SUITE_SELF=%~f0"
for /f "usebackq delims=" %%P in (`python "E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py" --path-only "%~f0"`) do set "SUITE_SELF=%%P"
title Daily suite sequence
echo ============================================================
echo   Daily suite sequence
echo   Each launcher window closes by itself 2 minutes after its script
echo   finishes. The next launcher starts after that window has closed.
echo   Login prompts inside a still-running script are left for you.
echo   A summary of every step is emailed to jainsandeep729@gmail.com.
echo ============================================================
echo.
echo Log: "%~dp0Run_Daily_Suites.log"
echo.

set "SUITE_LOG=%~dp0Run_Daily_Suites.log"
powershell -NoProfile -Sta -ExecutionPolicy Bypass -Command "$env:SUITE_SELF='%SUITE_SELF%'; $env:SUITE_LOG='%SUITE_LOG%'; $m='::POWER'+'SHELL::'; iex ((Get-Content -LiteralPath $env:SUITE_SELF -Raw) -split $m,2)[1]"
set "RC=%ERRORLEVEL%"
echo.
echo Sequence finished. This window closes in 2 minutes.
timeout /t 120 /nobreak
exit /b %RC%

::POWERSHELL::
$ErrorActionPreference = 'Continue'
$Host.UI.RawUI.WindowTitle = 'Daily suite sequence'

# STEPS_BEGIN
$steps = @(
    @{ Name = 'Naukri'; Bat = 'E:\Claudes\Naukri_Automation\launchers\Run_Naukri_8.bat' },
    @{ Name = 'LinkedIn Apply Jobs'; Bat = 'E:\Claudes\LinkedIn_JobsAutomation\batch\Linkedin_apply_jobs_9.bat' },
    # Second LinkedIn account. Continues Easy Apply from the shared jobs database after the Firefox account.
    @{ Name = 'LinkedIn Apply Jobs Account 2'; Bat = 'E:\Claudes\LinkedIn_JobsAutomation_Sandeep\batch\Run_Easy_Apply_19.bat' },
    @{ Name = 'Foundit'; Bat = 'E:\Claudes\Foundit Automation\launchers\Run_Foundit_10.bat' },
    @{ Name = 'Direct Messenger (1 of 2)'; Bat = 'E:\Claudes\LinkedIn_JobsAutomation\scratch\Run_Direct_Messenger_11.bat' },
    @{ Name = 'Direct Messenger (2 of 2)'; Bat = 'E:\Claudes\LinkedIn_JobsAutomation\scratch\Run_Direct_Messenger_11.bat' },
    @{ Name = 'Hiring Post Emailer'; Bat = 'E:\Claudes\LinkedIn_Hiring_Post_Emailer\bin\hiring_email_suite_12.bat' },
    @{ Name = 'Instagram College (Brave)'; Bat = 'E:\Claudes\Instagram_College_Comments\bin\college_suite_13.bat' },
    @{ Name = 'Instagram College (Edge)'; Bat = 'E:\Claudes\Instagram_College_Comments\bin\college_suite_edge_14.bat' },
    @{ Name = 'LinkedIn Funding Comments'; Bat = 'E:\Claudes\LinkedIn_Funding_Comments\bin\funding_suite_15.bat' },
    @{ Name = 'Twitter Campaign-2-NonMah'; Bat = 'E:\Claudes\Twitter_Campaigns\Batch_Runners\05_Campaign-2-NonMah_POST_2_TWEETS_16.bat' },
    # Last LinkedIn step on purpose: the step above is Twitter, not LinkedIn, so this does not extend a LinkedIn session.
    @{ Name = 'Funding Cold Email'; Bat = 'E:\Claudes\LinkedIn_Funding_ColdEmail\bin\funding_coldemail_suite_17.bat' },
    @{ Name = 'India Colleges RCS'; Bat = 'E:\Claudes\Mumbai_Colleges_RCS\Launchers\7249072620\India_Colleges\Send_India_Colleges_RCS_2.bat' }
)
# STEPS_END

function Write-Log([string]$Message) {
    $line = '{0:yyyy-MM-dd HH:mm:ss}  {1}' -f (Get-Date), $Message
    Write-Host $line
    if ($env:SUITE_LOG) {
        Add-Content -LiteralPath $env:SUITE_LOG -Value $line -Encoding UTF8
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

function Test-WorkRunning($Procs) {
    foreach ($proc in $Procs) {
        if ($proc.Name -match '^(python|pythonw|py|powershell|pwsh|cmd)(\.exe)?$') {
            return $true
        }
    }
    return $false
}

function Get-WorkSummary($Procs) {
    $bits = @()
    foreach ($proc in $Procs) {
        if ($proc.Name -notmatch '^(python|pythonw|py|powershell|pwsh)(\.exe)?$') { continue }
        $cmd = [string]$proc.CommandLine
        if ($cmd.Length -gt 160) { $cmd = $cmd.Substring(0, 160) + '...' }
        $bits += ('{0} {1}' -f $proc.Name, $cmd).Trim()
    }
    return ($bits -join ' | ')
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

config_path = r"E:\Claudes\email1001.json"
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

$mutex = New-Object System.Threading.Mutex($false, 'Local\RunDailySuites')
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

$results = @()
try {
    Write-Log ('Sequence started. {0} step(s).' -f $steps.Count)
    $index = 0
    foreach ($step in $steps) {
        $index++
        $label = '{0}/{1} {2}' -f $index, $steps.Count, $step.Name
        Write-Log ('---------- {0} ----------' -f $label)
        Write-Log ('Launcher: {0}' -f $step.Bat)
        if (-not (Test-Path -LiteralPath $step.Bat)) {
            Write-Log ('NOT FOUND: {0}' -f $step.Bat)
            $results += [pscustomobject]@{ Name = $step.Name; Status = 'MISSING'; Seconds = 0; Bat = $step.Bat }
            continue
        }

        $thisIsLinkedIn = ($step.Name -match 'LinkedIn') -or ($step.Bat -match '\\LinkedIn')
        if ($index -gt 1 -and $step.Name -eq 'Funding Cold Email') {
            $prev = $steps[$index - 2]
            $prevIsLinkedIn = ($prev.Name -match 'LinkedIn') -or ($prev.Bat -match '\\LinkedIn')
            if ($thisIsLinkedIn -and $prevIsLinkedIn) {
                Write-Log 'Previous launcher is a LinkedIn script. Pausing 10 minutes before Funding Cold Email. No script is running during this pause.'
                Start-Sleep -Seconds 600
            } else {
                Write-Log ('Previous launcher is ' + $prev.Name + '. It is not a LinkedIn script, so Funding Cold Email starts with no extra pause.')
            }
        }

        $started = Get-Date
        try {
            $proc = Start-StepProcess -Title $label -BatPath $step.Bat
        } catch {
            Write-Log ('FAILED to start {0}: {1}' -f $step.Bat, $_.Exception.Message)
            $results += [pscustomobject]@{ Name = $step.Name; Status = 'START_FAILED'; Seconds = 0; Bat = $step.Bat }
            continue
        }
        Write-Log ('Window pid {0}. Waiting until this launcher exits.' -f $proc.Id)

        $state = ''
        $lastBeat = Get-Date
        $lastDismiss = [datetime]::MinValue
        while ($true) {
            try { $proc.Refresh() } catch { break }
            if ($proc.HasExited) { break }

            $tree = @(Get-TreeProcesses -RootId $proc.Id)
            $working = Test-WorkRunning $tree
            if ($working) {
                $summary = Get-WorkSummary $tree
                if ($state -ne 'WORK') {
                    Write-Log ('Work process is running. Next launcher will not start. {0}' -f $summary)
                    $state = 'WORK'
                    $lastBeat = Get-Date
                } elseif (((Get-Date) - $lastBeat).TotalSeconds -ge 60) {
                    Write-Log ('Still running. {0}' -f $summary)
                    $lastBeat = Get-Date
                }
            } else {
                $probe = Invoke-ConsoleProbe -ProcessId $proc.Id -Dismiss $false
                $kind = $probe.Kind
                if ($kind -eq 'NOBREAK' -or $kind -eq 'TIMEOUT_KEY') {
                    if ($state -ne 'COUNTDOWN') {
                        Write-Log 'Countdown is running. The window closes on its own, then the next launcher starts.'
                        $state = 'COUNTDOWN'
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
        } elseif ($code -eq 0) {
            $status = 'OK'
        } else {
            $status = "EXIT $code"
        }
        Write-Log ('Finished {0} in {1}s ({2}).' -f $step.Name, $seconds, $status)
        $results += [pscustomobject]@{ Name = $step.Name; Status = $status; Seconds = $seconds; Bat = $step.Bat }
        if ($index -lt $steps.Count) {
            Write-Log 'Settling 5 seconds before the next launcher.'
            Start-Sleep -Seconds 5
        }
    }

    Write-Log '========== Summary =========='
    $mailLines = New-Object System.Collections.Generic.List[string]
    $mailLines.Add('Daily suite sequence summary')
    $mailLines.Add('')
    $missing = @($results | Where-Object { $_.Status -eq 'MISSING' })
    $failedRows = @($results | Where-Object { $_.Status -notin @('OK', 'CLOSED', 'MISSING') })
    $failed = $missing.Count + $failedRows.Count
    if ($missing.Count -gt 0) {
        $mailLines.Add('NOT FOUND')
        foreach ($row in $missing) {
            $note = 'NOT FOUND: {0} - {1}' -f $row.Name, $row.Bat
            Write-Log $note
            $mailLines.Add(('- {0}' -f $row.Name))
            $mailLines.Add(('  {0}' -f $row.Bat))
        }
        $mailLines.Add('')
    }
    if ($failedRows.Count -gt 0) {
        $mailLines.Add('FAILED')
        foreach ($row in $failedRows) {
            $note = 'FAILED: {0} ({1}) - {2}' -f $row.Name, $row.Status, $row.Bat
            Write-Log $note
            $mailLines.Add(('- {0} ({1})' -f $row.Name, $row.Status))
            $mailLines.Add(('  {0}' -f $row.Bat))
        }
        $mailLines.Add('')
    }
    foreach ($row in $results) {
        $line = '{0,-32} {1,-14} {2}s' -f $row.Name, $row.Status, $row.Seconds
        Write-Log ('  ' + $line)
        $mailLines.Add($line)
    }
    $mailLines.Add('')
    if ($failed -eq 0) {
        $mailLines.Add('All steps completed.')
        Write-Log 'Sequence finished.'
        $subject = 'Daily suite: all steps completed - {0:yyyy-MM-dd HH:mm}' -f (Get-Date)
    } else {
        $parts = @()
        if ($missing.Count -gt 0) { $parts += ('{0} not found' -f $missing.Count) }
        if ($failedRows.Count -gt 0) { $parts += ('{0} failed' -f $failedRows.Count) }
        $doneMsg = 'Sequence finished with {0}.' -f ($parts -join ', ')
        $mailLines.Add($doneMsg)
        Write-Log $doneMsg
        $subject = 'Daily suite: {0} - {1:yyyy-MM-dd HH:mm}' -f ($parts -join ', '), (Get-Date)
    }
    if ($env:SUITE_LOG) { $mailLines.Add('Log: ' + $env:SUITE_LOG) }
    try {
        Send-SequenceSummary (($mailLines -join "`r`n")) $subject
    } catch {
        Write-Log ('Summary email failed: {0}' -f $_.Exception.Message)
    }
    if ($failed -eq 0) { exit 0 }
    exit 1
} finally {
    if ($owned) {
        try { $mutex.ReleaseMutex() | Out-Null } catch {}
    }
    try { $mutex.Dispose() } catch {}
}
