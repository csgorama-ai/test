import os
import re

count = 0
for root, dirs, files in os.walk(r'/Users/sandeepjain/Downloads/Claudes/Jobs'):
    for file in files:
        if file.startswith('enrich_') and file.endswith('.py'):
            path = os.path.join(root, file)
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            old_ddg = """    try:
        ddg_url = f"https://html.duckduckgo.com/html/?q={query}"
        r = HTTP_SESSION.get(ddg_url, timeout=3.5)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, 'html.parser')
            for a in soup.find_all('a', class_='result__url'):
                text = a.get_text(strip=True).lower()
                if text and not any(skip in text for skip in SKIP_SEARCH_DOMAINS):
                    return f"https://{text}" if not text.startswith('http') else text
    except Exception:
        pass"""

            new_ddg = """    try:
        r = HTTP_SESSION.post("https://lite.duckduckgo.com/lite/", data={'q': f"{cleaned} {city or ''} official website"}, timeout=7.0)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, 'html.parser')
            for a in soup.find_all('a', class_='result-url'):
                text = a.get_text(strip=True).lower()
                if text and not any(skip in text for skip in SKIP_SEARCH_DOMAINS):
                    return f"https://{text}" if not text.startswith('http') else text
    except Exception:
        pass"""
            
            if old_ddg in content:
                content = content.replace(old_ddg, new_ddg)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                count += 1

print(f"Updated {count} files.")
