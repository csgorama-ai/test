import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import os

TEST_JOB_URL = "https://www.naukri.com/job-listings-director-customer-success-managing-clients-in-north-america-is-a-mus-replicon-bengaluru-12-to-20-years-270826030098"

opts = Options()
opts.add_argument("--no-first-run")
opts.add_argument("--disable-session-crashed-bubble")
opts.add_argument("--start-maximized")
user_data = os.path.join(os.environ['LOCALAPPDATA'], 'Google', 'Chrome', 'User Data Naukri')
opts.add_argument(f"--user-data-dir={user_data}")

driver = webdriver.Chrome(options=opts)
driver.implicitly_wait(5)

try:
    logger.info(f"Navigating to job: {TEST_JOB_URL}")
    driver.get(TEST_JOB_URL)
    time.sleep(6)

    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    if apply_btns:
        driver.execute_script("arguments[0].click();", apply_btns[0])
        time.sleep(5)
        
        # Chatbot Loop
        for step in range(15):
            save_clicked = driver.execute_script("""
                var btns = document.querySelectorAll('button, div.sendMsg, span.sendMsg');
                for(var i=0; i<btns.length; i++) {
                    var btn = btns[i];
                    var t = (btn.innerText || btn.textContent || '').toLowerCase().trim();
                    if(t === 'save' || t === 'submit' || t === 'next' || t === 'proceed' || t === 'send') {
                        if(btn.offsetWidth > 0 && !btn.closest('nav') && !btn.closest('header')) {
                            if(btn.className.indexOf('save-job-button') === -1) return btn;
                        }
                    }
                }
                return null;
            """)
            
            if not save_clicked:
                logger.info(f"Step {step}: No chatbot Save/Send button found. Chatbot finished.")
                break
                
            logger.info(f"--- Chatbot Step {step+1} ---")
            
            q = driver.execute_script("var b = document.querySelectorAll('.botMsg'); return b.length > 0 ? b[b.length-1].innerText : 'None';")
            logger.info(f"Q: {q.strip()[:100]}")
            
            answered = driver.execute_script("""
                var ans = 0;
                var labels = document.querySelectorAll('label');
                for(var i=0; i<labels.length; i++) {
                    var lbl = labels[i];
                    if(lbl.offsetWidth <= 0 || lbl.offsetHeight <= 0) continue;
                    if(lbl.closest('nav') || lbl.closest('header')) continue;
                    var inp = null;
                    if(lbl.htmlFor) inp = document.getElementById(lbl.htmlFor);
                    if(!inp) inp = lbl.querySelector('input[type="radio"], input[type="checkbox"]');
                    if(inp && (inp.type === 'radio' || inp.type === 'checkbox') && !inp.checked) {
                        if(inp.classList.contains('ssrc__radio') && !inp.closest('[class*="chatbot"], [class*="bot"], [class*="chat"], [class*="msg"]')) continue;
                        lbl.click();
                        ans++;
                        break;
                    }
                }
                return ans;
            """)
            
            if answered == 0:
                answered = driver.execute_script("""
                    var ans = 0;
                    var inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]):not([type="submit"]):not([type="button"]), textarea, [contenteditable="true"]');
                    for(var i=0; i<inputs.length; i++) {
                        var inp = inputs[i];
                        if(inp.offsetWidth <= 0 || inp.offsetHeight <= 0) continue;
                        if(inp.closest('nav') || inp.closest('header')) continue;
                        
                        var currentVal = inp.isContentEditable ? inp.textContent : inp.value;
                        if(currentVal && currentVal.trim()) continue;
                        
                        if (inp.isContentEditable) {
                            inp.focus();
                            document.execCommand('selectAll', false, null);
                            document.execCommand('insertText', false, '5');
                        } else {
                            var nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                            if (nativeInputValueSetter) nativeInputValueSetter.call(inp, '5');
                            else inp.value = '5';
                        }
                        inp.dispatchEvent(new Event('input', {bubbles: true}));
                        inp.dispatchEvent(new Event('change', {bubbles: true}));
                        try { let tracker = inp._valueTracker; if (tracker) tracker.setValue(''); } catch(e) {}
                        ans++;
                    }
                    return ans;
                """)
            
            logger.info(f"Filled answers: {answered}")
            time.sleep(2)
            
            driver.execute_script("""
                var btns = document.querySelectorAll('button, div.sendMsg, span.sendMsg');
                for(var i=0; i<btns.length; i++) {
                    var btn = btns[i];
                    var t = (btn.innerText || btn.textContent || '').toLowerCase().trim();
                    if(t === 'save' || t === 'submit' || t === 'next' || t === 'proceed' || t === 'send') {
                        if(btn.offsetWidth > 0 && !btn.closest('nav') && !btn.closest('header') && btn.className.indexOf('save-job-button') === -1) {
                            btn.click();
                            return;
                        }
                    }
                }
            """)
            logger.info("Clicked Save/Send.")
            time.sleep(5)
        
        logger.info("Checking final submission status...")
        time.sleep(5)
        success_msgs = driver.find_elements(By.XPATH, "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'successfully applied') or text()='Applied' or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'already applied')]")
        logger.info(f">>> SUBMISSION CONFIRMED: {len(success_msgs) > 0} <<<")

finally:
    driver.quit()
