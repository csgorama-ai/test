import os
py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukri_scraper.py'
with open(py_path, 'r') as f:
    content = f.read()

old_block = '''    driver.get("https://www.naukri.com/mnjuser/recommendedjobs")
    
    print("\\n==========================================================")
    print("ACTION REQUIRED: Please login or set up your session in the browser.")
    print("==========================================================")
    input("Press ENTER here *AFTER* you are ready... ")
    print("Session confirmed. Starting scraping process...")'''

new_block = '''    credentials = config.get("naukri_credentials", {})
    email = credentials.get("email", "")
    password = credentials.get("password", "")
    
    if email and password and email != "YOUR_EMAIL_HERE":
        print(f"Attempting to login automatically as {email}...")
        driver.get("https://www.naukri.com/nlogin/login")
        time.sleep(5)
        try:
            # Common IDs for Naukri login
            try:
                username_field = driver.find_element(By.ID, "usernameField")
                password_field = driver.find_element(By.ID, "passwordField")
            except:
                # Fallback to general input types
                username_field = driver.find_element(By.XPATH, "//input[@type='text']")
                password_field = driver.find_element(By.XPATH, "//input[@type='password']")
                
            username_field.clear()
            username_field.send_keys(email)
            
            password_field.clear()
            password_field.send_keys(password)
            password_field.send_keys(Keys.RETURN)
            
            print("Login credentials submitted. Waiting 10 seconds for navigation...")
            time.sleep(10)
        except Exception as e:
            print("Could not automatically login. Please login manually.")
            input("Press ENTER here *AFTER* you are ready... ")
    else:
        driver.get("https://www.naukri.com/mnjuser/recommendedjobs")
        print("\\n==========================================================")
        print("ACTION REQUIRED: Please login or set up your session in the browser.")
        print("==========================================================")
        input("Press ENTER here *AFTER* you are ready... ")
    
    print("Session confirmed. Starting scraping process...")'''

content = content.replace(old_block, new_block)
with open(py_path, 'w') as f:
    f.write(content)
print('Updated', py_path)
