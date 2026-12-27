import os

with open(r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukri_email_scraper.py', 'r') as f:
    content = f.read()

# For the website resolver
resolver_code = content.split('# NOW SCRAPE EMAILS')[0]
resolver_code += '    print("Website resolution complete!")\n    conn.close()\n\nif __name__ == "__main__":\n    try:\n        run_naukri_website_resolver()\n    except Exception:\n        import traceback\n        traceback.print_exc()\n        input("Press ENTER to exit...")\n'
resolver_code = resolver_code.replace('run_naukri_email_scraper', 'run_naukri_website_resolver')

with open(r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukri_website_resolver.py', 'w') as f:
    f.write(resolver_code)

# For the email scraper (remove the DDG part)
email_code = content[:content.find('    # RESOLVE WEBSITES FIRST')]
email_code += content[content.find('    # NOW SCRAPE EMAILS'):]

with open(r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukri_email_scraper.py', 'w') as f:
    f.write(email_code)

print('Scripts split!')
