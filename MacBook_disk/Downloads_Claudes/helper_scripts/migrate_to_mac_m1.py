#!/usr/bin/env python3
"""Migrate Claudes scrape/email projects from Windows (/Users/sandeepjain/Downloads/Claudes) to Mac M1 paths.

Scope: CRM, Jobs, Brevo, IASGovt, helper_scripts, and root master launchers
related to those projects. Excludes social media and user-listed folders.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

OLD_ROOTS = [
    r"/Users/sandeepjain/Downloads/Claudes",
    r"/Users/sandeepjain/Downloads/Claudes",
    r"/Users/sandeepjain/Downloads/Claudes",
    r"/Users/sandeepjain/Downloads/Claudes",
    r"/Users/sandeepjain/Downloads/Claudes",
    r"/Users/sandeepjain/Downloads/Claudes",
]
NEW_ROOT = "/Users/sandeepjain/Downloads/Claudes"
ROOT = Path(NEW_ROOT)

INCLUDE_DIRS = ["CRM", "Jobs", "Brevo", "IASGovt", "helper_scripts"]
INCLUDE_ROOT_FILES = [
    "00_MASTER_AUTOMATED_POPULATE_ALL_22_COUNTRIES.bat",
    "00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat",
    "00_MASTER_LAUNCHER.bat",
    "00_MASTER_POPULATE_ALL_COUNTRIES.bat",
    "install_dependencies.bat",
    "install_dependencies.ps1",
    "install_deps.cmd",
]

# Legacy CRM\Colleges layout -> current CRM layout
COLLEGEFACULTY_MAP = {
    "CRM\Colleges/CRM\Colleges": "CRM/Colleges/India/FacultyScraper",
    "CRM\Colleges/Pakistan/Companies": "CRM/Companies/Pakistan",
    "CRM\Colleges/Bangladesh/Companies": "CRM/Companies/Bangladesh",
    "CRM\Colleges/India/Companies": "CRM/Companies/India",
    "CRM\Colleges/Nepal": "CRM/Colleges/Nepal",
    "CRM\Colleges/Sri_Lanka": "CRM/Colleges/Sri_Lanka",
    "CRM\Colleges/Indonesia": "CRM/Colleges/Indonesia",
    "CRM\Colleges/Pakistan": "CRM/Colleges/Pakistan",
    "CRM\Colleges/Bangladesh": "CRM/Colleges/Bangladesh",
    "CRM\Colleges/India": "CRM/Colleges/India",
    "CRM\Colleges": "CRM/Colleges",
}

TEXT_SUFFIXES = {
    ".py", ".bat", ".cmd", ".ps1", ".sh", ".json", ".txt", ".md",
    ".tsv", ".csv", ".ini", ".cfg", ".yml", ".yaml", ".toml",
}
SKIP_DIR_NAMES = {
    "venv", ".venv", "node_modules", "__pycache__", ".git",
    "logs", "archive", "ScriptBackups", "old_scripts",
}


def should_skip_dir(name: str) -> bool:
    return name in SKIP_DIR_NAMES or name.startswith(".")


def win_path_to_posix(path: str) -> str:
    return path.replace("\\", "/")


def replace_roots(text: str) -> str:
    """Replace Windows Claudes roots with Mac path; normalize separators in those paths."""
    out = text
    for old in OLD_ROOTS:
        # Match old root and the rest of a Windows-style path token
        pattern = re.compile(
            re.escape(old) + r"(?:[\\/][^\s\"'`)>\]]*)?",
            re.IGNORECASE,
        )

        def _sub(m: re.Match) -> str:
            full = m.group(0)
            # Strip old root (case-insensitive)
            rest = full[len(old):]
            rest = win_path_to_posix(rest)
            # Apply CRM\Colleges remaps on the relative part
            rel = rest.lstrip("/")
            for legacy, modern in COLLEGEFACULTY_MAP.items():
                if rel == legacy or rel.startswith(legacy + "/"):
                    rel = modern + rel[len(legacy):]
                    break
            if rel:
                return f"{NEW_ROOT}/{rel}"
            return NEW_ROOT

        out = pattern.sub(_sub, out)
    return out


def convert_bat_to_sh(bat_text: str, bat_path: Path) -> str:
    """Best-effort Windows .bat -> macOS .sh conversion for Claudes launchers."""
    text = replace_roots(bat_text)
    lines = text.splitlines()
    out: list[str] = [
        "#!/bin/bash",
        "# Auto-generated Mac launcher from " + bat_path.name,
        "set -euo pipefail",
        'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"',
        'ROOT="/Users/sandeepjain/Downloads/Claudes"',
        'PYTHON="${PYTHON:-python3}"',
        "",
    ]

    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip("\r\n")
        stripped = line.strip()
        low = stripped.lower()

        # Drop Windows-only noise
        if not stripped or stripped.startswith("@echo off"):
            i += 1
            continue
        if stripped.startswith("python -c \"import ctypes"):
            i += 1
            continue
        if low.startswith("color ") or low.startswith("title "):
            i += 1
            continue
        if "ShowWindow" in stripped or "user32.dll" in stripped:
            i += 1
            continue
        if low.startswith("rem ") or stripped.startswith("::"):
            out.append("# " + stripped[4:] if low.startswith("rem ") else "# " + stripped[2:].lstrip())
            i += 1
            continue

        # cd /d "path" or cd /d path
        m = re.match(r'(?i)^cd\s+/d\s+"([^"]+)"\s*$', stripped) or re.match(
            r'(?i)^cd\s+/d\s+(\S+)\s*$', stripped
        )
        if m:
            target = m.group(1)
            # Prefer script-dir relative when target matches this bat's folder
            try:
                if Path(target).resolve() == bat_path.parent.resolve():
                    out.append('cd "$SCRIPT_DIR"')
                else:
                    out.append(f'cd "{target}"')
            except Exception:
                out.append(f'cd "{target}"')
            i += 1
            continue

        # cd "%~dp0.." / cd /d "%~dp0.."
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

        # call "something.bat" %*
        m = re.match(r'(?i)^call\s+"([^"]+\.bat)"\s*(%\*)?\s*$', stripped)
        if m:
            target = m.group(1)
            sh_target = re.sub(r'\.bat$', '.sh', target, flags=re.IGNORECASE)
            out.append(f'bash "{sh_target}" "$@"')
            i += 1
            continue
        m = re.match(r'(?i)^call\s+(\S+\.bat)\s*(%\*)?\s*$', stripped)
        if m:
            target = m.group(1)
            sh_target = re.sub(r'\.bat$', '.sh', target, flags=re.IGNORECASE)
            out.append(f'bash "{sh_target}" "$@"')
            i += 1
            continue

        # set "VAR=value" / set VAR=value
        m = re.match(r'(?i)^set\s+"([^=]+)=(.*)"\s*$', stripped) or re.match(
            r'(?i)^set\s+([^=]+)=(.*)$', stripped
        )
        if m:
            var, val = m.group(1), m.group(2)
            val = val.replace("%TEMP%", "${TMPDIR:-/tmp}").replace("%~n0", "${SCRIPT_NAME}")
            val = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", r"${\1}", val)
            out.append('SCRIPT_NAME="$(basename "$0" .sh)"')
            out.append(f'{var}="{val}"')
            i += 1
            continue

        # if not exist "x" mkdir "x"
        m = re.match(r'(?i)^if\s+not\s+exist\s+"([^"]+)"\s+mkdir\s+"([^"]+)"\s*$', stripped)
        if m:
            out.append(f'mkdir -p "{m.group(2)}"')
            i += 1
            continue
        m = re.match(r'(?i)^if\s+not\s+exist\s+(\S+)\s+mkdir\s+(\S+)\s*$', stripped)
        if m:
            out.append(f'mkdir -p "{m.group(2)}"')
            i += 1
            continue

        # if exist "lock" del
        m = re.match(r'(?i)^if\s+exist\s+"([^"]+)"\s+del\s+"([^"]+)"\s*$', stripped)
        if m:
            out.append(f'rm -f "{m.group(1)}"')
            i += 1
            continue

        # if not exist "file" goto label
        m = re.match(r'(?i)^if\s+not\s+exist\s+"([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f'if [ ! -e "{m.group(1)}" ]; then')
            out.append(f'  : # goto {m.group(2)} approximated below')
            out.append("fi")
            # Soft approximation: keep going; labels handled loosely
            i += 1
            continue

        # copy /Y a b
        m = re.match(r'(?i)^copy\s+/Y\s+(\S+)\s+(\S+).*', stripped)
        if m:
            out.append(f'cp -f "{m.group(1)}" "{m.group(2)}"')
            i += 1
            continue

        # pause
        if low == "pause" or low.startswith("pause "):
            out.append('read -r -p "Press Enter to continue..." _')
            i += 1
            continue

        # exit /b N
        m = re.match(r'(?i)^exit\s+/b\s+(\d+)\s*$', stripped)
        if m:
            out.append(f"exit {m.group(1)}")
            i += 1
            continue
        if low in ("exit", "exit /b"):
            out.append("exit 0")
            i += 1
            continue

        # cls
        if low == "cls":
            out.append("clear")
            i += 1
            continue

        # echo.
        if low == "echo.":
            out.append('echo')
            i += 1
            continue

        # echo text (escape carets used in bat)
        if low.startswith("echo "):
            msg = stripped[5:]
            msg = msg.replace("^&", "&").replace("^|", "|").replace("^<", "<").replace("^>", ">")
            msg = msg.replace("^=", "=")
            # Strip trailing bat redirect to nul
            msg = re.sub(r"\s*>\s*nul\s*$", "", msg, flags=re.IGNORECASE)
            out.append(f'echo "{msg}"')
            i += 1
            continue
        if low == "echo":
            out.append("echo")
            i += 1
            continue

        # set /p VAR=prompt
        m = re.match(r'(?i)^set\s+/p\s+"?([^=]+)=([^"]*)"?\s*$', stripped)
        if m:
            var, prompt = m.group(1).strip(), m.group(2)
            out.append(f'read -r -p "{prompt}" {var}')
            i += 1
            continue

        # if "%VAR%"=="x" ( ... )  — simplify common one-liners
        m = re.match(r'(?i)^if\s+/I\s+"%([^%]+)%"=="([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f'if [[ "${{{m.group(1)}}}" == "{m.group(2)}" ]]; then')
            out.append(f"  # goto {m.group(3)}")
            out.append("fi")
            i += 1
            continue
        m = re.match(r'(?i)^if\s+"%([^%]+)%"=="([^"]+)"\s+goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f'if [[ "${{{m.group(1)}}}" == "{m.group(2)}" ]]; then')
            out.append(f"  # goto {m.group(3)}")
            out.append("fi")
            i += 1
            continue

        # Labels :NAME
        if re.match(r'^:\w+', stripped):
            out.append(f"# label {stripped}")
            i += 1
            continue

        # goto
        m = re.match(r'(?i)^goto\s+(\w+)\s*$', stripped)
        if m:
            out.append(f"# goto {m.group(1)} (batch label; review if menu script)")
            i += 1
            continue

        # python / py commands
        if re.match(r'(?i)^(python|py)\b', stripped):
            cmd = re.sub(r'(?i)^(python|py)\b', '"$PYTHON"', stripped, count=1)
            cmd = cmd.replace("%*", '"$@"')
            cmd = cmd.replace("\\", "/")
            out.append(cmd)
            i += 1
            continue

        # Generic: expand %VAR% and %*
        generic = stripped
        generic = generic.replace("%*", '"$@"')
        generic = generic.replace("%~dp0", "$SCRIPT_DIR/")
        generic = generic.replace("%TEMP%", "${TMPDIR:-/tmp}")
        generic = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%", r"${\1}", generic)
        # Convert remaining backslashes in obvious path contexts
        if "Claudes" in generic or generic.startswith("cd "):
            generic = generic.replace("\\", "/")
        out.append(generic)
        i += 1

    out.append("")
    return "\n".join(out)


def iter_scoped_files():
    for dirname in INCLUDE_DIRS:
        base = ROOT / dirname
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if any(should_skip_dir(p) for p in path.parts):
                continue
            # Skip huge binaries / dbs
            if path.suffix.lower() in {".db", ".zip", ".png", ".jpg", ".jpeg", ".pdf", ".pyc"}:
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {
                "Makefile", "Dockerfile"
            }:
                # Still process extensionless? skip
                if path.suffix:
                    continue
            yield path

    for name in INCLUDE_ROOT_FILES:
        p = ROOT / name
        if p.is_file():
            yield p


def update_file_paths(path: Path) -> bool:
    try:
        original = path.read_text(encoding="utf-8", errors="surrogateescape")
    except Exception as exc:
        print(f"SKIP read {path}: {exc}")
        return False
    updated = replace_roots(original)
    # Also fix remaining CRM\Colleges after root already rewritten
    if "CRM\Colleges" in updated and path.suffix.lower() in {".py", ".bat", ".sh", ".json", ".ps1", ".cmd", ".md", ".txt"}:
        for legacy, modern in COLLEGEFACULTY_MAP.items():
            updated = updated.replace(f"{NEW_ROOT}/{legacy}", f"{NEW_ROOT}/{modern}")
            updated = updated.replace(legacy.replace("/", "\\"), modern.replace("/", "\\"))
    if updated == original:
        return False
    path.write_text(updated, encoding="utf-8", errors="surrogateescape")
    return True


def generate_sh_for_bat(bat_path: Path) -> Path | None:
    # Skip venv activate scripts
    if "venv" in bat_path.parts or "site-packages" in bat_path.parts:
        return None
    try:
        bat_text = bat_path.read_text(encoding="utf-8", errors="surrogateescape")
    except Exception as exc:
        print(f"SKIP bat {bat_path}: {exc}")
        return None
    sh_text = convert_bat_to_sh(bat_text, bat_path)
    sh_path = bat_path.with_suffix(".sh")
    sh_path.write_text(sh_text, encoding="utf-8")
    sh_path.chmod(sh_path.stat().st_mode | 0o111)
    return sh_path


def main() -> int:
    updated = 0
    bats = []
    for path in iter_scoped_files():
        if update_file_paths(path):
            updated += 1
            print(f"updated: {path.relative_to(ROOT)}")
        if path.suffix.lower() == ".bat":
            bats.append(path)

    sh_count = 0
    for bat in bats:
        sh = generate_sh_for_bat(bat)
        if sh:
            sh_count += 1
            print(f"sh: {sh.relative_to(ROOT)}")

    print(f"\nDone. Files with path updates: {updated}. Shell scripts created: {sh_count}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
