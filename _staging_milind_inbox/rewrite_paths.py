# One-off: rewrite Windows E:\Claudes paths to the Seagate Claudes root (from setup_mac_links.sh).
from pathlib import Path

root = Path("/Volumes/Seagate/Claudes")
replacements = [
    ("E:\\\\Claudes", str(root)),
    ("E:/Claudes", str(root)),
    ("E:\\Claudes", str(root)),
]
targets = []
for sub in ("_archived_hiring_emailers", "LinkedIn_Inbox_Hiring_Emailer_PublicLI_68"):
    targets += list((root / sub).rglob("*.json"))
n = 0
for path in targets:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception:
        continue
    orig = text
    for a, b in replacements:
        text = text.replace(a, b)
    if text != orig:
        # remaining backslashes in rewritten paths -> forward slashes
        import json, re
        def fix(m):
            return m.group(0).replace("\\\\", "/")
        text = re.sub(r'"/Volumes/Seagate/Claudes[^"]*"', fix, text)
        json.loads(text)  # still valid JSON
        path.write_text(text, encoding="utf-8")
        n += 1
        print(f"patched paths: {path.relative_to(root)}")
print(f"Done. Patched {n} file(s).")
