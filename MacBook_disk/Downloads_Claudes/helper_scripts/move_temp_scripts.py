import os
import shutil

root_dir = r"/Users/sandeepjain/Downloads/Claudes"
target_dir = os.path.join(root_dir, "helper_scripts")

os.makedirs(target_dir, exist_ok=True)

# List of temporary working/patch scripts to move
temp_files = [
    "import_tsv_to_faculty_db.py",
    "check_faculty_db_schema.py",
    "fix_email_limits.py",
    "update_cat3_menu.py",
    "update_email_limits.py",
    "fix_enrichers_career_indent.py",
    "update_enrichers_career.py",
    "add_careers_column.py",
    "update_cat2_nz_menu.py",
    "reset_fails.py",
    "update_yahoo_fallback.py",
    "update_menu_3.py",
    "update_menu_2.py",
    "update_menu.py",
    "update_ddg.py",
    "bing_out.txt"
]

moved_count = 0
for filename in temp_files:
    src = os.path.join(root_dir, filename)
    dst = os.path.join(target_dir, filename)
    if os.path.exists(src):
        shutil.move(src, dst)
        print(f"Moved: {filename} -> helper_scripts/{filename}")
        moved_count += 1

print(f"\nSuccessfully moved {moved_count} temporary scripts to 'helper_scripts'.")
