import os

count = 0
for root, dirs, files in os.walk(r'/Users/sandeepjain/Downloads/Claudes/Jobs'):
    for file in files:
        if file.startswith('enrich_') and file.endswith('.py'):
            path = os.path.join(root, file)
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 1. Update the process_employer call
            # old: website = resolve_website_hybrid(org_name, city)
            # or:  website = resolve_website_hybrid(org_name, city, state) # some might have state!
            
            # Let's handle different signatures by just replacing the specific function call name
            if "website = resolve_website_hybrid(" in content and "website = await resolve_website_hybrid(" not in content:
                content = content.replace("website = resolve_website_hybrid(", "website = await resolve_website_hybrid(page, ")

            # 2. Update the definition
            if "def resolve_website_hybrid(" in content and "async def resolve_website_hybrid(" not in content:
                content = content.replace("def resolve_website_hybrid(org_name: str, city: str) -> str:", "async def resolve_website_hybrid(page, org_name: str, city: str) -> str:")
                content = content.replace("def resolve_website_hybrid(org_name: str, city: str, state: str) -> str:", "async def resolve_website_hybrid(page, org_name: str, city: str, state: str) -> str:")
                content = content.replace("def resolve_website_hybrid(org_name: str, state: str) -> str:", "async def resolve_website_hybrid(page, org_name: str, state: str) -> str:")
                content = content.replace("def resolve_website_hybrid(org_name: str) -> str:", "async def resolve_website_hybrid(page, org_name: str) -> str:")
                
            # 3. Replace the fallback block
            # Since the fallback block was exactly what we injected earlier:
            old_ddg = """    try:
        r = HTTP_SESSION.post("https://lite.duckduckgo.com/lite/", data={'q': f"{cleaned} {city or ''} official website"}, timeout=7.0)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, 'html.parser')
            for a in soup.find_all('a', class_='result-url'):
                text = a.get_text(strip=True).lower()
                if text and not any(skip in text for skip in SKIP_SEARCH_DOMAINS):
                    return f"https://{text}" if not text.startswith('http') else text
    except Exception:
        pass"""

            # Handle variations if some scripts don't have city
            if "data={'q': f\"{cleaned} {city or ''} official website\"}" not in content:
                # We need a robust regex to find the fallback block
                import re
                fallback_pattern = re.compile(r'    try:\n        r = HTTP_SESSION\.post\("https://lite\.duckduckgo\.com/lite/".*?except Exception:\n        pass', re.DOTALL)
                
                def replacement(match):
                    query_str = "f\"{cleaned} official website\""
                    if "{city" in match.group(0):
                        query_str = "f\"{cleaned} {city or ''} official website\""
                    if "{state" in match.group(0):
                        query_str = "f\"{cleaned} {state or ''} official website\""

                    return f"""    import urllib.parse
    query = urllib.parse.quote({query_str})
    try:
        await page.goto(f"https://search.yahoo.com/search?p={{query}}", timeout=8000)
        links = await page.eval_on_selector_all("div.compTitle a", "els => els.map(e => e.href)")
        for link in links:
            if 'RU=' in link:
                ru_part = link.split('RU=')[1].split('/RK=')[0]
                actual_url = urllib.parse.unquote(ru_part)
                text = actual_url.lower()
                if text and not any(skip in text for skip in SKIP_SEARCH_DOMAINS) and text.startswith('http'):
                    return text
    except Exception:
        pass"""

                content = re.sub(fallback_pattern, replacement, content)
            else:
                new_yahoo = """    import urllib.parse
    query = urllib.parse.quote(f"{cleaned} {city or ''} official website")
    try:
        await page.goto(f"https://search.yahoo.com/search?p={query}", timeout=8000)
        links = await page.eval_on_selector_all("div.compTitle a", "els => els.map(e => e.href)")
        for link in links:
            if 'RU=' in link:
                ru_part = link.split('RU=')[1].split('/RK=')[0]
                actual_url = urllib.parse.unquote(ru_part)
                text = actual_url.lower()
                if text and not any(skip in text for skip in SKIP_SEARCH_DOMAINS) and text.startswith('http'):
                    return text
    except Exception:
        pass"""
                content = content.replace(old_ddg, new_yahoo)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            count += 1

print(f"Updated {count} scripts with Yahoo Playwright fallback.")
