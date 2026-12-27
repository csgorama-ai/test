import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select
from database import init_db, save_companies

def main():
    print("Initializing Database...")
    init_db()

    print("Launching Chrome...")
    options = Options()
    # options.add_argument('--headless') # User requested not to close/keep visible
    options.add_argument('--start-maximized')
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    driver = webdriver.Chrome(options=options)
    
    try:
        url = 'https://www.nasscom.in/members-listing'
        print(f"Navigating to {url}...")
        driver.get(url)
        time.sleep(5) # Let the page load

        # Change sort dropdown
        print("Changing sort to A -> Z...")
        try:
            # We look for a select element or dropdown. 
            # In modern sites, it might be a custom dropdown, but let's try standard select first, 
            # or finding the element by its visible text.
            # From screenshot, it says "sort LATEST", click it, then click "A -> Z"
            dropdowns = driver.find_elements(By.TAG_NAME, 'select')
            if dropdowns:
                for select_elem in dropdowns:
                    if 'A -> Z' in select_elem.text or 'LATEST' in select_elem.text:
                        select = Select(select_elem)
                        select.select_by_visible_text('A -> Z')
                        break
            else:
                # Custom dropdown
                # Find element containing LATEST and click
                latest_elems = driver.find_elements(By.XPATH, "//*[contains(text(), 'LATEST')]")
                for e in latest_elems:
                    if e.is_displayed():
                        e.click()
                        time.sleep(1)
                        az_elems = driver.find_elements(By.XPATH, "//*[contains(text(), 'A -> Z')]")
                        for az in az_elems:
                            if az.is_displayed():
                                az.click()
                                break
                        break
            time.sleep(4) # Wait for A->Z sort to load
        except Exception as e:
            print(f"Warning: Could not change sort automatically: {e}")
            print("Please change it manually in the browser window within 10 seconds.")
            time.sleep(10)

        total_companies_saved = 0
        v_paused = False
        
        while True:
            # Scrape cards on screen
            companies = []
            
            # Find all perspective cards
            cards = driver.find_elements(By.CSS_SELECTOR, '.perspectives_card')
            for card in cards:
                try:
                    title_elem = card.find_element(By.CSS_SELECTOR, '.job_title')
                    name = title_elem.text.strip()
                    
                    try:
                        link_elem = card.find_element(By.CSS_SELECTOR, '.fee a')
                        link = link_elem.get_attribute('href')
                    except Exception:
                        link = '' # No link available
                        
                    if name:
                        companies.append({
                            'name': name,
                            'link': link
                        })
                except Exception:
                    continue

            # We might have duplicates in `companies`, `save_companies` will handle it via UNIQUE constraint
            inserted = save_companies(companies)
            if inserted > 0:
                total_companies_saved += inserted
                print(f"Saved {inserted} new companies. Total: {total_companies_saved}")
                
                # Check if we should pause for 'V'
                if not v_paused:
                    for comp in companies:
                        if comp['name'].upper().startswith('V'):
                            print("\n" + "="*50)
                            print("Reached companies starting with 'V'!")
                            input("Paused as requested. Press Enter to continue scraping...")
                            v_paused = True
                            break

            # Find 'Load More' button
            try:
                # The Load More button is likely an 'a' or 'button'.
                # We can also check by id or class if we knew it.
                # Let's try to find it by text or partial text.
                load_more_buttons = driver.find_elements(By.XPATH, "//a[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'load more')] | //button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'load more')] | //li[contains(@class, 'pager__item')]//a")
                
                clicked = False
                for btn in load_more_buttons:
                    if btn.is_displayed():
                        text = btn.text.strip().lower()
                        if 'load more' in text or 'next' in text:
                            # Scroll to button
                            driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", btn)
                            time.sleep(1)
                            
                            try:
                                btn.click()
                            except Exception:
                                # Use JS click if normal click is intercepted
                                driver.execute_script("arguments[0].click();", btn)
                                
                            clicked = True
                            print("Clicked 'Load More'. Waiting 3 seconds...")
                            break
                        
                if not clicked:
                    print("No visible 'Load More' button found. Scraping complete.")
                    break
                    
            except Exception as e:
                print(f"Error finding/clicking 'Load More': {e}")
                break
                
            time.sleep(3) # Respectful delay

        print(f"\nFinished! Total unique companies saved: {total_companies_saved}")

    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        print("\n" + "="*50)
        input("Scraping complete. Press Enter to close the browser and exit...")
        driver.quit()

if __name__ == "__main__":
    main()
