import os

py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukrigulf_scraper.py'
with open(py_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the scraping logic from line 142 to 177
old_logic = """        # Try multiple common class names for companies on Naukri
        company_elements = driver.find_elements(By.XPATH, "//a[contains(@class, 'comp-name') or contains(@class, 'companyInfo') or contains(@class, 'name')]")

        # Filter elements that actually look like company names (usually they have title attribute)
        valid_companies = []
        for elem in company_elements:
            try:
                text = elem.text.strip()
                title = elem.get_attribute("title")
                # Naukri company names usually match the title attribute
                if text and len(text) > 2 and (title and text in title):
                    valid_companies.append(text)
            except:
                pass

        # If the direct URL doesn't work well or didn't yield valid companies, we use the search bar
        if not valid_companies:
            print("Direct URL didn't yield results, trying the search bar...")
            driver.get("https://www.naukrigulf.com/")
            time.sleep(3)
            try:
                # Find search box (Naukri often changes this, trying a few common classes)
                try:
                    search_box = driver.find_element(By.XPATH, "//input[contains(@placeholder, 'Skills') or contains(@class, 'suggestor-input')]")
                except:
                    # Fallback to any visible text input on the homepage
                    search_box = driver.find_element(By.XPATH, "//input[@type='text']")

                search_box.clear()
                search_box.send_keys(query)
                search_box.send_keys(Keys.RETURN)
                time.sleep(5)

                company_elements = driver.find_elements(By.XPATH, "//a[contains(@class, 'comp-name') or contains(@class, 'companyInfo') or contains(@class, 'name')]")
                for elem in company_elements:
                    try:
                        text = elem.text.strip()
                        title = elem.get_attribute("title")
                        if text and len(text) > 2 and (title and text in title):
                            valid_companies.append(text)
                    except:
                        pass
            except Exception as e:
                print(f"Error using search bar: {e}")"""

new_logic = """        # Try broader class names for Naukrigulf companies
        company_elements = driver.find_elements(By.XPATH, "//*[contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'comp') or contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'org') or contains(translate(@class, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'name')]")

        # Filter elements that actually look like company names
        valid_companies = []
        for elem in company_elements:
            try:
                text = elem.text.strip()
                # On Naukrigulf, companies might just be plain text. Avoid buttons and huge blocks of text.
                if text and 2 < len(text) < 60 and '\\n' not in text and 'job' not in text.lower() and 'search' not in text.lower() and 'apply' not in text.lower() and 'login' not in text.lower() and 'register' not in text.lower():
                    # We also skip standard UI text
                    if text not in ["Save", "Share", "Report", "Sort By", "Refine Search", "Send Me Jobs Like These"]:
                        valid_companies.append(text)
            except:
                pass"""

if old_logic in content:
    content = content.replace(old_logic, new_logic)
    with open(py_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Patched scraping logic successfully!")
else:
    print("Old logic not found! Did the file change?")
