"""Build a zip for macOS.`n`n  python make_mac_zip.py          -> dist/PumbleDigest_mac.zip       (code + config + docs; no keys, no chat data)`n  python make_mac_zip.py --full   -> dist/PumbleDigest_mac_full.zip  (everything: .env, raw/, output/, .git)`n`nUse --full only for moving between your own machines; it contains live API keys and private chats.`n"""
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = "PumbleDigest"
FILES = [
    "run_digest.py", "run.sh", "run_team.sh", "channels.json", "team.json",
    ".env.example", ".gitignore", "README.md", "README_MAC.md",
]
DIRS = ["pumble_digest", "samples"]
EXEC = {"run.sh", "run_team.sh"}


def add(z: zipfile.ZipFile, path: Path) -> None:
    rel = path.relative_to(HERE).as_posix()
    data = path.read_bytes()
    if path.suffix in {".sh", ".py", ".json", ".md", ".example"} or path.name in {".gitignore", ".env.example"}:
        data = data.replace(b"\r\n", b"\n")  # LF line endings for macOS
    info = zipfile.ZipInfo(f"{ROOT}/{rel}", date_time=(2026, 12, 22, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3  # Unix, so permission bits are honoured
    info.external_attr = ((0o755 if rel in EXEC else 0o644) | 0o100000) << 16
    z.writestr(info, data)


def main() -> None:
    full = "--full" in sys.argv
    out = HERE / "dist" / ("PumbleDigest_mac_full.zip" if full else "PumbleDigest_mac.zip")
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        if full:
            for p in sorted(HERE.rglob("*")):
                if p.is_file() and "dist" not in p.relative_to(HERE).parts[:1] and "__pycache__" not in p.parts and p.suffix != ".pyc":
                    add(z, p)
            print(out)
            return
        for f in FILES:
            add(z, HERE / f)
        for d in DIRS:
            for p in sorted((HERE / d).rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                    add(z, p)
    print(out)


if __name__ == "__main__":
    main()

