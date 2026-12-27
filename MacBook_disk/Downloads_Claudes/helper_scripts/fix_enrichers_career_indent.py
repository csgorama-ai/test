import glob
import re

target_files = glob.glob(r'/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_*/enrich_*.py')

block_lines = [
    "# Extract careers URL",
    "try:",
    "    links = await page.eval_on_selector_all(\"a\", \"els => els.map(e => ({text: (e.innerText || '').toLowerCase(), href: e.href || ''}))\")",
    "    career_keywords = ['career', 'job', 'vacanc', 'apply', 'work with us', 'join our', 'karriere', 'stellen', 'emplois', 'trabajo', 'opportunit']",
    "    for link in links:",
    "        href = link.get('href', '')",
    "        text = link.get('text', '')",
    "        if href.startswith('http'):",
    "            if any(kw in text for kw in career_keywords) or any(kw in href.lower() for kw in career_keywords):",
    "                careers_url = href",
    "                break",
    "except Exception:",
    "    pass",
    "",
    "if careers_url:",
    '    logger.info(f"  [+] FOUND CAREERS: {careers_url}")',
]

count = 0
for filepath in target_files:
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.read().split('\n')

    start = None
    end = None
    for i, line in enumerate(lines):
        if line.strip() == '# Extract careers URL':
            start = i
        elif start is not None and 'FOUND CAREERS' in line:
            end = i
            break

    if start is None or end is None:
        continue

    indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
    fixed = [(indent + bl if bl.strip() else '') for bl in block_lines]
    lines[start:end + 1] = fixed

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    count += 1
    print(f"Fixed: {filepath}")

print(f"Total files fixed: {count}")
