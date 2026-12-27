#!/usr/bin/env python3
"""Regenerate Mac .sh launchers from .bat files with a more reliable converter."""

from __future__ import annotations

import re
import sys
from pathlib import Path

NEW_ROOT = "/Users/sandeepjain/Downloads/Claudes"
ROOT = Path(NEW_ROOT)
INCLUDE_DIRS = ["CRM", "Jobs", "Brevo", "IASGovt"]
INCLUDE_ROOT_BATS = [
    "00_MASTER_AUTOMATED_POPULATE_ALL_22_COUNTRIES.bat",
    "00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat",
    "00_MASTER_LAUNCHER.bat",
    "00_MASTER_POPULATE_ALL_COUNTRIES.bat",
]
SKIP_DIR_NAMES = {
    "venv", ".venv", "node_modules", "__pycache__", ".git",
    "logs", "archive", "ScriptBackups", "old_scripts", "site-packages",
}


def expand_bat_vars(s: str) -> str:
    s = s.replace("%~dp0", "$SCRIPT_DIR/")
    s = s.replace("%~n0", "$SCRIPT_NAME")
    s = s.replace("%TEMP%", "${TMPDIR:-/tmp}")
    s = s.replace("%CD%", "$PWD")
    s = s.replace("%*", '"$@"')
    s = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", r"${\1}", s)
    return s


def unescape_echo(msg: str) -> str:
    msg = msg.replace("^&", "&").replace("^|", "|").replace("^<", "<").replace("^>", ">")
    msg = msg.replace("^=", "=").replace("^^", "^")
    msg = re.sub(r"\s*>\s*nul\s*$", "", msg, flags=re.IGNORECASE)
    return msg


def convert_bat(bat_text: str, bat_path: Path) -> str:
    lines = bat_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = [
        "#!/bin/bash",
        f"# Auto-generated Mac launcher from {bat_path.name}",
        "set +e",
        'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        'SCRIPT_NAME="$(basename "$0" .sh)"',
        f        f'ROOT="{NEW_ROOT}"',
        'if [ -z "${PYTHON:-}" ]; then',
        '  if [ -x "$ROOT/.venv/bin/python" ]; then',
        '    PYTHON="$ROOT/.venv/bin/python"',
        '  else',
        '    PYTHON="python3"',
        '  fi',
        'fi',
        'TMPDIR="${TMPDIR:-/tmp}"',
        "",
    ]

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        low = stripped.lower()

        if not stripped:
            out.append("")
            i += 1
            continue

        # Skip Windows-only preamble / chrome
        if low.startswith("@echo off") or low == "echo off":
            i += 1
            continue
        if stripped.startswith("python -c \"import ctypes") or "windll.kernel32" in stripped:
            i += 1
            continue
        if "ShowWindow" in stripped or "user32.dll" in stripped:
            i += 1
            continue
        if low.startswith("color ") or low.startswith("title "):
            i += 1
            continue
        if low.startswith("setlocal") or low.startswith("endlocal"):
            i += 1
            continue

        # Comments
        if low.startswith("rem ") or stripped.startswith("::"):
            comment = stripped[4:] if low.startswith("rem ") else stripped[2:].lstrip()
            out.append(f"# {comment}")
            i += 1
            continue

        # Labels
        if re.match(r"^:\w+", stripped):
            label = stripped[1:].split()[0]
            # Emit a bash function-style marker; menus use recursive calls instead of goto
            out.append(f"# --- label:{label} ---")
            i += 1
            continue

        # cd /d "%~dp0.." / "%~dp0"
        if re.match(r'(?i)^cd\s+/d\s+"%~dp0\.\."\s*$', stripped) or re.match(
            r'(?i)^cd\s+"%~dp0\.\."\s*$', stripped
        ):
            out.append('cd "$SCRIPT_DIR/.."')
            i += 1
            continue
        if re.match(r'(?i)^cd\s+/d\s+"%~dp0"\s*$', stripped) or re.match(
            r'(?i)^cd\s+"%~dp0"\s*$', stripped
        ):
            out.append('cd "$SCRIPT_DIR"')
            i += 1
            continue

        # cd /d "path"
        m = re.match(r'(?i)^cd\s+/d\s+"([^"]+)"\s*$', stripped) or re.match(
            r'(?i)^cd\s+/d\s+(\S+)\s*$', stripped
        )
        if m:
            target = m.group(1).replace("\\", "/")
            try:
                if Path(target).resolve() == bat_path.parent.resolve():
                    out.append('cd "$SCRIPT_DIR"')
                else:
                    out.append(f'cd "{target}"')
            except Exception:
                out.append(f'cd "{target}"')
            i += 1
            continue

        # call "x.bat" %*
        m = re.match(r'(?i)^call\s+"([^"]+\.bat)"\s*(%[*])?\s*$', stripped)
        if m:
            sh_target = re.sub(r"\.bat$", ".sh", m.group(1), flags=re.IGNORECASE).replace("\\", "/")
            out.append(f'bash "{sh_target}" "$@"')
            i += 1
            continue
        m = re.match(r'(?i)^call\s+(\S+\.bat)\s*(%[*])?\s*$', stripped)
        if m:
            sh_target = re.sub(r"\.bat$", ".sh", m.group(1), flags=re.IGNORECASE).replace("\\", "/")
            out.append(f'bash "{sh_target}" "$@"')
            i += 1
            continue

        # set "VAR=value"
        m = re.match(r'(?i)^set\s+"([^=]+)=(.*)"\s*$', stripped) or re.match(
            r'(?i)^set\s+([^=]+)=(.*)$', stripped
        )
        if m and not low.startswith("set /p"):
            var, val = m.group(1).strip(), m.group(2)
            val = expand_bat_vars(val).replace("\\", "/")
            out.append(f'{var}="{val}"')
            i += 1
            continue

        # set /p VAR=prompt
        m = re.match(r'(?i)^set\s+/p\s+"([^=]+)=(.*)"\s*$', stripped) or re.match(
            r'(?i)^set\s+/p\s+([^=]+)=(.*)$', stripped
        )
        if m:
            var, prompt = m.group(1).strip(), unescape_echo(m.group(2))
            out.append(f'read -r -p "{prompt}" {var}')
            i += 1
            continue

        # if not exist "x" mkdir "x"
        m = re.match(r'(?i)^if\s+not\s+exist\s+"([^"]+)"\s+mkdir\s+"([^"]+)"\s*$', stripped)
        if m:
            out.append(f'mkdir -p "{m.group(2).replace(chr(92), "/")}"')
            i += 1
            continue
        m = re.match(r'(?i)^if\s+not\s+exist\s+(\S+)\s+mkdir\s+(\S+)\s*$', stripped)
        if m:
            out.append(f'mkdir -p "{m.group(2).replace(chr(92), "/")}"')
            i += 1
            continue

        # if not exist "LOCKFILE" goto lock_acquired  (common lock pattern)
        m = re.match(r'(?i)^if\s+not\s+exist\s+"([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            path = expand_bat_vars(m.group(1)).replace("\\", "/")
            label = m.group(2)
            out.append(f'if [ ! -e "{path}" ]; then')
            out.append(f"  true  # would goto {label}")
            out.append("fi")
            i += 1
            continue

        # if exist "x" del "x"
        m = re.match(r'(?i)^if\s+exist\s+"([^"]+)"\s+del(?:\s+/[qf])?\s+"([^"]+)"\s*$', stripped)
        if m:
            out.append(f'rm -f "{expand_bat_vars(m.group(1)).replace(chr(92), "/")}"')
            i += 1
            continue
        m = re.match(r'(?i)^if\s+exist\s+"([^"]+)"\s+del(?:\s+/[qf])?\s+(\S+)\s*$', stripped)
        if m:
            out.append(f'rm -f "{expand_bat_vars(m.group(1)).replace(chr(92), "/")}"')
            i += 1
            continue

        # if exist "file" ( block ) — handle multiline copy-config pattern
        m = re.match(r'(?i)^if\s+not\s+exist\s+"([^"]+)"\s*\(\s*$', stripped)
        if m:
            path = m.group(1).replace("\\", "/")
            block: list[str] = []
            i += 1
            while i < len(lines) and lines[i].strip() != ")":
                block.append(lines[i])
                i += 1
            i += 1  # skip )
            out.append(f'if [ ! -e "{path}" ]; then')
            for bl in block:
                b = bl.strip()
                if not b:
                    continue
                cm = re.match(r'(?i)^if\s+exist\s+"([^"]+)"\s*\(\s*$', b)
                if cm:
                    # nested if exist — flatten simply
                    out.append(f'  if [ -e "{cm.group(1).replace(chr(92), "/")}" ]; then')
                    continue
                if b == ")":
                    out.append("  fi")
                    continue
                cm = re.match(r'(?i)^copy\s+/Y\s+(\S+)\s+(\S+)', b)
                if cm:
                    out.append(f'  cp -f "{cm.group(1).replace(chr(92), "/")}" "{cm.group(2).replace(chr(92), "/")}"')
                    continue
                if b.lower().startswith("echo "):
                    out.append(f'  echo "{unescape_echo(b[5:])}"')
                    continue
                out.append(f"  # {b}")
            out.append("fi")
            continue

        # if /I "%VAR%"=="Y" goto ...
        m = re.match(
            r'(?i)^if\s+/I\s+"%([^%]+)%"=="([^"]+)"\s+goto\s+(\w+)\s*$', stripped
        ) or re.match(r'(?i)^if\s+"%([^%]+)%"=="([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f'if [[ "${{{m.group(1)}}}" == "{m.group(2)}" ]]; then')
            out.append(f"  true  # goto {m.group(3)}")
            out.append("fi")
            i += 1
            continue

        # if "%VAR%"=="n" ( call ... / goto ... )  multiline blocks used in master menu
        m = re.match(r'(?i)^if\s+/I\s+"%([^%]+)%"=="([^"]+)"\s*\(\s*$', stripped) or re.match(
            r'(?i)^if\s+"%([^%]+)%"=="([^"]+)"\s*\(\s*$', stripped
        )
        if m:
            var, val = m.group(1), m.group(2)
            block = []
            i += 1
            depth = 1
            while i < len(lines) and depth > 0:
                t = lines[i].rstrip()
                if t.strip() == "(":
                    depth += 1
                elif t.strip() == ")":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                block.append(lines[i])
                i += 1
            out.append(f'if [[ "${{{var}}}" == "{val}" ]]; then')
            for bl in block:
                b = bl.strip()
                if not b:
                    continue
                cm = re.match(r'(?i)^call\s+"([^"]+\.bat)"', b)
                if cm:
                    sh_target = re.sub(r"\.bat$", ".sh", cm.group(1), flags=re.IGNORECASE).replace("\\", "/")
                    out.append(f'  bash "{sh_target}"')
                    continue
                cm = re.match(r'(?i)^goto\s+(\w+)\s*$', b)
                if cm:
                    out.append(f"  # goto {cm.group(1)}")
                    continue
                if b.lower().startswith("echo "):
                    out.append(f'  echo "{unescape_echo(b[5:])}"')
                    continue
                out.append(f"  # {b}")
            out.append("fi")
            continue

        # one-line if "%X%"=="1" goto CAT
        m = re.match(r'(?i)^if\s+"%([^%]+)%"=="([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f'if [[ "${{{m.group(1)}}}" == "{m.group(2)}" ]]; then')
            out.append(f"  true  # goto {m.group(3)}")
            out.append("fi")
            i += 1
            continue

        # copy /Y
        m = re.match(r'(?i)^copy\s+/Y\s+(\S+)\s+(\S+)', stripped)
        if m:
            out.append(
                f'cp -f "{m.group(1).replace(chr(92), "/")}" "{m.group(2).replace(chr(92), "/")}"'
            )
            i += 1
            continue

        # echo Lock > "%LOCKFILE%"
        m = re.match(r'(?i)^echo\s+(.+?)\s*>\s*"([^"]+)"\s*$', stripped) or re.match(
            r'(?i)^echo\s+(.+?)\s*>\s*(\S+)\s*$', stripped
        )
        if m and ">" in stripped:
            content = unescape_echo(m.group(1).strip().strip('"'))
            dest = expand_bat_vars(m.group(2)).replace("\\", "/")
            out.append(f'echo "{content}" > "{dest}"')
            i += 1
            continue

        if low == "pause" or low.startswith("pause "):
            out.append('read -r -p "Press Enter to continue..." _')
            i += 1
            continue

        m = re.match(r'(?i)^exit\s+/b\s+(\d+)\s*$', stripped)
        if m:
            out.append(f"exit {m.group(1)}")
            i += 1
            continue
        if low in ("exit", "exit /b", "exit /b 0"):
            out.append("exit 0")
            i += 1
            continue

        if low == "cls":
            out.append("clear")
            i += 1
            continue

        if low == "echo.":
            out.append("echo")
            i += 1
            continue

        if low.startswith("echo "):
            msg = unescape_echo(stripped[5:])
            # quote safely
            msg_q = msg.replace('"', '\\"')
            out.append(f'echo "{msg_q}"')
            i += 1
            continue
        if low == "echo":
            out.append("echo")
            i += 1
            continue

        m = re.match(r'(?i)^goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f"# goto {m.group(1)}")
            i += 1
            continue

        # python commands
        if re.match(r"(?i)^(python|py)\b", stripped):
            cmd = re.sub(r"(?i)^(python|py)\b", '"$PYTHON"', stripped, count=1)
            cmd = expand_bat_vars(cmd)
            cmd = cmd.replace("\\", "/")
            out.append(cmd)
            i += 1
            continue

        # powershell one-liners — skip or note
        if low.startswith("powershell "):
            out.append(f"# skipped Windows powershell: {stripped[:80]}")
            i += 1
            continue

        # Generic fallback
        generic = expand_bat_vars(stripped)
        if "Claudes" in generic or generic.lower().startswith("cd "):
            generic = generic.replace("\\", "/")
        out.append(f"# BAT: {generic}")
        i += 1

    out.append("")
    return "\n".join(out)


def simplify_common_launcher(bat_text: str, bat_path: Path) -> str | None:
    """If bat is the common lock+cd+python+pause pattern, emit a clean sh."""
    text = bat_text
    # Find cd /d "path"
    cd_m = re.search(r'(?i)cd\s+/d\s+"([^"]+)"', text)
    # Find python command lines (non-ctypes)
    py_cmds = []
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"(?i)^(python|py)\b", s) and "ctypes" not in s and "windll" not in s:
            py_cmds.append(re.sub(r"(?i)^(python|py)\b", '"$PYTHON"', s, count=1).replace("\\", "/"))
    # Find call to another bat only
    call_m = re.search(r'(?i)^call\s+"([^"]+\.bat)"\s*(%\*)?\s*$', text, re.M)

    if call_m and not py_cmds and not cd_m:
        sh_target = re.sub(r"\.bat$", ".sh", call_m.group(1), flags=re.IGNORECASE).replace("\\", "/")
        return "\n".join([
            "#!/bin/bash",
            f"# Auto-generated Mac launcher from {bat_path.name}",
            f'bash "{sh_target}" "$@"',
            "",
        ])

    if not py_cmds:
        return None

    cd_line = 'cd "$SCRIPT_DIR"'
    if cd_m:
        target = cd_m.group(1).replace("\\", "/")
        try:
            if Path(target).resolve() != bat_path.parent.resolve():
                cd_line = f'cd "{target}"'
        except Exception:
            cd_line = f'cd "{target}"'

    parts = [
        "#!/bin/bash",
        f"# Auto-generated Mac launcher from {bat_path.name}",
        "set +e",
        'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        'SCRIPT_NAME="$(basename "$0" .sh)"',
        f'ROOT="{NEW_ROOT}"',
        'if [ -z "${PYTHON:-}" ]; then',
        '  if [ -x "$ROOT/.venv/bin/python" ]; then',
        '    PYTHON="$ROOT/.venv/bin/python"',
        '  else',
        '    PYTHON="python3"',
        '  fi',
        'fi',
        'LOCKFILE="${TMPDIR:-/tmp}/${SCRIPT_NAME}.lock"',
        "",
        'if [ -e "$LOCKFILE" ]; then',
        '  echo "WARNING: This launcher [$SCRIPT_NAME] might already be running."',
        '  read -r -p "Do you want to proceed anyway? (Y/N): " OVERRIDE',
        '  if [[ ! "$OVERRIDE" =~ ^[Yy]$ ]]; then',
        '    echo "Exiting..."',
        "    exit 1",
        "  fi",
        "fi",
        'echo "Lock" > "$LOCKFILE"',
        "trap 'rm -f \"$LOCKFILE\"' EXIT",
        "",
        cd_line,
        "",
    ]
    # Preserve echo banners (optional, simple)
    for line in text.splitlines():
        s = line.strip()
        if s.lower().startswith("echo ") and "====" in s:
            msg = unescape_echo(s[5:]).replace('"', '\\"')
            parts.append(f'echo "{msg}"')
        elif s.lower() == "echo.":
            parts.append("echo")
    parts.append("")
    parts.extend(py_cmds)
    parts.extend(["", 'rm -f "$LOCKFILE"', 'read -r -p "Press Enter to continue..." _', ""])
    return "\n".join(parts)


def iter_bats():
    for dirname in INCLUDE_DIRS:
        base = ROOT / dirname
        if not base.exists():
            continue
        for path in base.rglob("*.bat"):
            if any(p in SKIP_DIR_NAMES for p in path.parts):
                continue
            yield path
    for name in INCLUDE_ROOT_BATS:
        p = ROOT / name
        if p.is_file():
            yield p


def main() -> int:
    count = 0
    for bat in iter_bats():
        text = bat.read_text(encoding="utf-8", errors="surrogateescape")
        simple = simplify_common_launcher(text, bat)
        if simple is not None:
            sh_text = simple
        else:
            sh_text = convert_bat(text, bat)
        sh_path = bat.with_suffix(".sh")
        sh_path.write_text(sh_text, encoding="utf-8")
        sh_path.chmod(sh_path.stat().st_mode | 0o111)
        count += 1
        print(f"sh: {sh_path.relative_to(ROOT)}")
    print(f"\nRegenerated {count} shell scripts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
