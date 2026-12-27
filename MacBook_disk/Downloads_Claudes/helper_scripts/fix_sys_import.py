import os
import glob

enrich_files = glob.glob(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/enrich_*.py")
print(f"Found {len(enrich_files)} enricher files to fix.")

fixed_count = 0
for fpath in enrich_files:
    with open(fpath, 'r', encoding='utf-8') as f:
        content = f.read()

    original = content

    # Fix: ensure import sys comes before sys.path.append
    if content.startswith("sys.path.append"):
        content = "import sys\n" + content

    # Also clean up duplicate 'import sys' if sys is imported again on a later line
    # (Optional cleanup, but clean)

    if content != original:
        with open(fpath, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Fixed: {os.path.basename(fpath)}")
        fixed_count += 1

print(f"\nDone! Fixed {fixed_count} files.")
