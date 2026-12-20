import os, re
import time
import random
import fitz # PyMuPDF
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from Zlinkedin_config import logger, SCRIPT_DIR
from Zlinkedin_db import init_jobs_db, already_applied, already_applied_by_title, record_job_application
from Zlinkedin_utils import human_delay
from Zlinkedin_prompts import suite_nvidia_chat

def extract_cv_text():
    cv_path = os.path.join(SCRIPT_DIR, "JobsAutomation", "CV", "Profile SandeepJain.pdf")
    if not os.path.exists(cv_path):
        logger.error(f"CV not found at {cv_path}")
        return ""
    try:
        doc = fitz.open(cv_path)
        text = ""
        for page in doc:
            text += page.get_text()
        return text
    except Exception as e:
        logger.error(f"Error reading CV: {e}")
        return ""

def run_task_jobs_apply(driver):
    import datetime
    session_start_time_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    logger.info("Starting Job Application Task")
    cv_text = extract_cv_text()
    if not cv_text:
        logger.error("No CV text available. Cannot generate AI answers. Aborting.")
        return False
        
    conn = init_jobs_db()
    
    # Ensure we are on the jobs tab
    found_jobs_tab = False
    for handle in driver.window_handles:
        driver.switch_to.window(handle)
        if "jobs/search" in driver.current_url:
            found_jobs_tab = True
            break
            
    if not found_jobs_tab:
        logger.error("Could not find a tab with jobs search open.")
        return False

    logger.info("Verifying job cards are loaded in the DOM...")

    # Wait for job links to load
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, "//a[contains(@href, '/jobs/view/')]"))
        )
    except:
        logger.error("Could not find any job links. Saving screenshot for debugging.")
        driver.save_screenshot(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.png"))
        with open(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.html"), "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        return False

    jobs_processed = 0
    
    # Try to scroll the left pane
    # Scroll the left pane multiple times to load more jobs (infinite scroll)
    try:
        for _ in range(4):
            driver.execute_script("""
                var links = document.querySelectorAll('a[href*="/jobs/view/"]');
                if (links.length > 0) {
                    var container = links[0].closest('ul') || links[0].closest('div');
                    if (container && container.parentElement) {
                        container.parentElement.scrollTop += 2500;
                    }
                }
            """)
            human_delay(1.5, 2)
    except:
        pass
    human_delay(2, 3)

    # Get job cards by finding li elements containing the view link
    job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
    if not job_cards:
        # Fallback if no li
        job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::div[contains(@class, '')][1]")

    logger.info(f"DEBUG: Found {len(job_cards)} initial elements before deduplication.")

    # Remove duplicates based on URL
    unique_cards = []
    seen_urls = set()
    for card in job_cards:
        try:
            url = card.find_element(By.XPATH, ".//a[contains(@href, '/jobs/view/')]").get_attribute("href")
            job_id_match = re.search(r'/view/(\d+)', url)
            if job_id_match:
                jid = job_id_match.group(1)
                if jid not in seen_urls:
                    seen_urls.add(jid)
                    unique_cards.append((card, jid))
        except:
            pass

    logger.info(f"DEBUG: Processing {len(unique_cards)} unique job cards.")
    
    for i, (card_link, job_id) in enumerate(unique_cards):
        try:
            if not job_id:
                logger.warning("Could not extract job ID. Skipping card.")
                continue
                
            if already_applied(conn, job_id):
                logger.info(f"Job {job_id} already processed in our local database. Skipping.")
                continue

            # --- PRE-CLICK CARD CHECK: Detect 'in Apply' / 'Easy Apply' cards vs external link cards ---
            try:
                card_container = card_link.find_element(By.XPATH, "./ancestor::li[1]")
            except:
                try:
                    card_container = card_link.find_element(By.XPATH, "./ancestor::div[contains(@class, 'job-card') or contains(@class, 'jobs-search-results')][1]")
                except:
                    card_container = None

            if card_container:
                card_html = card_container.get_attribute("outerHTML").lower()
                card_text = card_container.text.lower()
                
                # Check for external popout link icon on card
                is_external_icon = ("external-link" in card_html) or ("company website" in card_html)
                
                # Check for in Apply / Easy Apply indicators (text, SVG logo, or apply-method badge)
                has_in_apply = ("in apply" in card_text) or ("easy apply" in card_text) or ("easy-apply" in card_html) or ("apply-method" in card_html) or ("linkedin-bug" in card_html) or (not is_external_icon and "apply" in card_text)
            else:
                has_in_apply = True

            if not has_in_apply:
                logger.info(f"Skipping job card {job_id} on left pane (External apply card - no 'in Apply' badge).")
                record_job_application(conn, job_id, driver.current_url, "Unknown Title", "Unknown Company", "skipped-not-in-apply")
                jobs_processed += 1
                continue

            logger.info(f"Clicking on job {job_id}")
            try:
                driver.execute_script("arguments[0].scrollIntoView({behavior: 'instant', block: 'center'});", card_link)
                human_delay(0.5, 1)
                driver.execute_script("arguments[0].click();", card_link)
            except Exception as click_err:
                try:
                    fresh_link = driver.find_element(By.XPATH, f"//a[contains(@href, '{job_id}')]")
                    driver.execute_script("arguments[0].click();", fresh_link)
                except Exception as e2:
                    logger.warning(f"Could not click job link {job_id}: {e2}. Skipping card.")
                    continue
                
            human_delay(4, 7) # Wait for right pane to load
            
            # Get Job Title from URL or h1
            try:
                title_elem = driver.find_elements(By.XPATH, "//h1")
                job_title = title_elem[0].text if title_elem else "Unknown Title"
            except:
                job_title = "Unknown Title"
                
            # Try to get company name
            try:
                comp_elems = driver.find_elements(By.XPATH, "//a[contains(@href, '/company/') or contains(@href, '/life/')]")
                if comp_elems:
                    company_name = comp_elems[0].text
                else:
                    company_name = "Unknown Company"
            except:
                company_name = "Unknown Company"
                
            # Find the Apply button on the right pane
            try:
                apply_btn = driver.find_elements(By.XPATH, "//button[contains(@class, 'jobs-apply-button')] | //button[.//span[contains(text(), 'Easy Apply') or contains(text(), 'in Apply')]]")
                apply_btn = [b for b in apply_btn if b.is_displayed()]
            except:
                apply_btn = []
                
            if not apply_btn:
                logger.info(f"No Apply button found for '{job_title}' at '{company_name}'. Skipping.")
                record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-no-button")
                jobs_processed += 1
                continue
                
            # Check button text (Avoid "Apply ↗" which are external)
            btn_text = apply_btn[0].text.lower()
            btn_html = apply_btn[0].get_attribute("outerHTML").lower()
            if "easy" not in btn_text and "in apply" not in btn_text and "linkedin-bug" not in btn_html:
                logger.info(f"Found 'Apply' but not 'in Apply' for '{job_title}' at '{company_name}'. Skipping external.")
                record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-external")
                jobs_processed += 1
                continue
                
            # Click Easy Apply
            logger.info(f"Clicking Easy Apply for '{job_title}' at '{company_name}'")
            try:
                apply_btn[0].click()
            except:
                driver.execute_script("arguments[0].click();", apply_btn[0])
            human_delay(2, 4)
            
            # Check if LinkedIn Easy Apply modal popped up
            modal_elems = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') or contains(@class, 'jobs-easy-apply-content')]")
            if modal_elems:
                logger.info(f"Easy Apply modal launched successfully for '{job_title}'! Processing form questions...")
                success = process_easy_apply_modal(driver, cv_text)
                status = "applied-easy" if success else "failed-easy"
                record_job_application(conn, job_id, driver.current_url, job_title, company_name, status)
            else:
                logger.warning(f"Clicking Apply opened external tab for '{job_title}'. Skipping external site.")
                if len(driver.window_handles) > 1:
                    driver.switch_to.window(driver.window_handles[-1])
                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])
                status = "skipped-external"
                record_job_application(conn, job_id, driver.current_url, job_title, company_name, status)
            
            jobs_processed += 1
            # Track submitted count
            if 'submitted_count' not in locals():
                submitted_count = 0
            if status in ['applied-easy', 'applied-external']:
                submitted_count += 1
                record_job_application(conn, job_id, driver.current_url, job_title, company_name, "applied-easy")
                logger.info(f"Successfully submitted application #{submitted_count} in this run!")
                if submitted_count >= 3:
                    logger.info("Reached target of 3 successful job applications submitted! Stopping run.")
                    break
            
            if jobs_processed >= 30:
                logger.info("Reached max card evaluation limit (30 cards). Stopping run.")
                break
                
        except Exception as e:
            logger.error(f"Error processing job card {i}: {e}")
            continue

    # --- DETAILED END-OF-SESSION REPORT GENERATION ---
    try:
        cur = conn.cursor()
        cur.execute("SELECT job_id, title, company, status, applied_at FROM job_applications WHERE applied_at >= ? ORDER BY id DESC", (session_start_time_str,))
        recent_rows = cur.fetchall()
        
        applied_list = [r for r in recent_rows if r[3] in ['applied-easy', 'applied-external']]
        skipped_list = [r for r in recent_rows if r[3].startswith('skipped')]
        failed_list = [r for r in recent_rows if r[3].startswith('failed')]
        
        report_msg = "\n" + "=" * 65 + "\n"
        report_msg += "          DETAILED LINKEDIN JOBS APPLICATION REPORT          \n"
        report_msg += "=" * 65 + "\n"
        report_msg += f"  • Total Cards Evaluated in Run: {jobs_processed}\n"
        report_msg += f"  • Successfully Submitted Applications: {len(applied_list)}\n"
        report_msg += f"  • Skipped Jobs ('just Apply' / External / Duplicates): {len(skipped_list)}\n"
        report_msg += f"  • Failed Applications (Modal Stuck / Validation Error): {len(failed_list)}\n"
        report_msg += "-" * 65 + "\n"
        
        if applied_list:
            report_msg += "✅ SUCCESSFULLY SUBMITTED APPLICATIONS:\n"
            for idx, r in enumerate(applied_list, 1):
                report_msg += f"  {idx}. [{r[1]}] at [{r[2]}] (Job ID: {r[0]}) - {r[4]}\n"
        else:
            report_msg += "⚠️ NO APPLICATIONS WERE CONFIRMED SUBMITTED IN THIS RUN.\n"
            
        if failed_list:
            report_msg += "\n❌ FAILED APPLICATION ATTEMPTS:\n"
            for idx, r in enumerate(failed_list, 1):
                report_msg += f"  {idx}. [{r[1]}] at [{r[2]}] (Job ID: {r[0]}) - Status: {r[3]}\n"

        if skipped_list:
            report_msg += "\n⏭️ SKIPPED JOBS SUMMARY:\n"
            counts = {}
            for r in skipped_list:
                counts[r[3]] = counts.get(r[3], 0) + 1
            for k, v in counts.items():
                report_msg += f"  • {k}: {v} jobs\n"
                
        report_msg += "=" * 65 + "\n"
        logger.info(report_msg)
        print(report_msg)
    except Exception as rep_err:
        logger.error(f"Error generating session report: {rep_err}")

    conn.close()
    return True

def process_easy_apply_modal(driver, cv_text):
    """Navigates through the Easy Apply modal, using AI to answer questions."""
    try:
        max_pages = 15
        last_modal_text = ""
        
        stuck_count = 0  # track how many times same page repeats
        for page in range(max_pages):
            human_delay(2, 4)
            
            # Get current modal text to verify if we are advancing
            try:
                modal_elem = driver.find_element(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal')]")
                current_modal_text = modal_elem.text
            except:
                current_modal_text = ""
                
            if current_modal_text and current_modal_text == last_modal_text:
                stuck_count += 1
                logger.warning(f"Page {page+1}: Modal stuck (attempt {stuck_count}/3). Force-filling all empty fields...")
                # Force-fill ANY empty visible input with a default value
                try:
                    # Force fill all empty text inputs
                    for inp in driver.find_elements(By.XPATH, "//input[@type='text' or @type='number' or @type='tel' or @type='email']"):
                        try:
                            if inp.is_displayed():
                                cur_val = inp.get_attribute("value")
                                nm = (inp.get_attribute("name") or "").lower()
                                iid = (inp.get_attribute("id") or "").lower()
                                aria = (inp.get_attribute("aria-label") or "").lower()
                                itype = (inp.get_attribute("type") or "").lower()
                                is_phone_field = (itype == "tel") or any(k in nm or k in iid or k in aria for k in ["phone", "mobile", "contact", "cell", "tel"])
                                
                                if is_phone_field:
                                    if cur_val != "9860090620":
                                        inp.clear()
                                        inp.send_keys("9860090620")
                                elif not cur_val:
                                    inp.clear()
                                    inp.send_keys("5")
                        except: pass
                    # Force select first option in all unselected dropdowns
                    for sel_el in driver.find_elements(By.TAG_NAME, "select"):
                        try:
                            from selenium.webdriver.support.ui import Select as SeleniumSelect
                            s = SeleniumSelect(sel_el)
                            if not s.first_selected_option.get_attribute("value"):
                                s.select_by_index(1)
                        except: pass
                    # Force click first unselected radio in each group
                    seen_names = set()
                    for r in driver.find_elements(By.XPATH, "//input[@type='radio']"):
                        try:
                            nm = r.get_attribute("name")
                            if nm in seen_names: continue
                            seen_names.add(nm)
                            grp = driver.find_elements(By.XPATH, f"//input[@type='radio'][@name='{nm}']")
                            if not any(x.is_selected() for x in grp):
                                driver.execute_script("arguments[0].click();", grp[0])
                        except: pass
                    human_delay(1, 2)
                except: pass
                
                if stuck_count >= 3:
                    logger.warning(f"EASY APPLY FAILED: Stuck on page {page+1} after 3 force-fill attempts. Skipping this job.")
                    try:
                        import datetime
                        ts = datetime.datetime.now().strftime("%H%M%S")
                        ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"stuck_failed_page_{page+1}_{ts}.png")
                        driver.save_screenshot(ss_path)
                        logger.info(f"Saved debug screenshot for stuck failure to {ss_path}")
                    except: pass
                    # Close and save draft
                    close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                    if close_btn:
                        try: close_btn[0].click()
                        except: driver.execute_script("arguments[0].click();", close_btn[0])
                        human_delay(1, 2)
                        save_btn = driver.find_elements(By.XPATH, "//button[span[text()='Save']]")
                        if save_btn:
                            try: save_btn[0].click()
                            except: driver.execute_script("arguments[0].click();", save_btn[0])
                    return False
            else:
                stuck_count = 0  # reset if page changed
                
            last_modal_text = current_modal_text
            
            # Answer visible questions first
            answer_visible_questions(driver, cv_text)
            human_delay(1, 2)

            
            # Find submit button
            submit_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']] | //button[.//span[text()='Submit']]")
            submit_btn = [b for b in submit_btn if b.is_displayed()]
            
            # Find review button
            review_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Review your application')] | //button[.//span[text()='Review']]")
            review_btn = [b for b in review_btn if b.is_displayed()]
            
            # Find next button
            next_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Continue to next step')] | //button[.//span[text()='Next']]")
            next_btn = [b for b in next_btn if b.is_displayed()]
            
            if submit_btn:
                logger.info("Reached Submit page. Auto-submitting Easy Apply...")
                try:
                    submit_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", submit_btn[0])
                human_delay(3, 5)
                
                # Verify if it actually submitted or if there was a validation error
                error_msgs = driver.find_elements(By.XPATH, "//div[contains(@class, 'artdeco-inline-feedback--error')] | //span[contains(@class, 'artdeco-inline-feedback__message')]")
                still_has_submit = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']]")
                
                if error_msgs or still_has_submit:
                    logger.error("Submission failed. Validation error occurred or form requires manual input.")
                    try:
                        import datetime
                        ts = datetime.datetime.now().strftime("%H%M%S")
                        ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"easyapply_error_{ts}.png")
                        driver.save_screenshot(ss_path)
                        logger.info(f"Saved Easy Apply error screenshot to {ss_path}")
                        
                        # Close the modal
                        close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                        if close_btn:
                            driver.execute_script("arguments[0].click();", close_btn[0])
                            human_delay(1, 2)
                            save_btn = driver.find_elements(By.XPATH, "//button[span[text()='Save']]")
                            if save_btn:
                                driver.execute_script("arguments[0].click();", save_btn[0])
                    except: pass
                    return False

                try:
                    import datetime
                    ts = datetime.datetime.now().strftime("%H%M%S")
                    ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"easyapply_success_{ts}.png")
                    driver.save_screenshot(ss_path)
                    logger.info(f"Saved Easy Apply submission screenshot to {ss_path}")
                except: pass
                
                # Handle post-submit dialog (dismiss / done)
                try:
                    dismiss_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss')] | //button[.//span[text()='Done']]")
                    if dismiss_btn:
                        driver.execute_script("arguments[0].click();", dismiss_btn[0])
                except: pass
                return True
                
            elif review_btn:
                logger.info("Clicking Review button in Easy Apply modal...")
                try:
                    review_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", review_btn[0])
            elif next_btn:
                logger.info("Clicking Next button in Easy Apply modal...")
                try:
                    next_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", next_btn[0])
            else:
                logger.warning("Could not find Next, Review, or Submit buttons. Modal might be stuck.")
                # Try to close modal
                close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                if close_btn:
                    try:
                        close_btn[0].click()
                    except:
                        driver.execute_script("arguments[0].click();", close_btn[0])
                    human_delay(1, 2)
                    save_btn = driver.find_elements(By.XPATH, "//button[span[text()='Save']]")
                    if save_btn:
                        try:
                            save_btn[0].click()
                        except:
                            driver.execute_script("arguments[0].click();", save_btn[0])
                return False
                
    except Exception as e:
        logger.error(f"Error in Easy Apply modal: {e}")
        return False
    # Reached max pages limit — too complex, skip this job
    logger.warning(f"Easy Apply form has more than {max_pages} pages. Too complex — skipping this job.")
    try:
        close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
        if close_btn:
            try:
                close_btn[0].click()
            except:
                driver.execute_script("arguments[0].click();", close_btn[0])
            human_delay(1, 2)
            save_btn = driver.find_elements(By.XPATH, "//button[span[text()='Save']]")
            if save_btn:
                try:
                    save_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", save_btn[0])
    except: pass
    return False

def set_input_value(driver, element, value):
    """Reliably clears and sets input values across standard Selenium, React, and Ember components."""
    try:
        element.clear()
        element.send_keys(value)
    except: pass
    try:
        driver.execute_script("""
            var inp = arguments[0];
            var val = arguments[1];
            inp.focus();
            inp.value = val;
            inp.dispatchEvent(new Event('input', {bubbles: true}));
            inp.dispatchEvent(new Event('change', {bubbles: true}));
        """, element, value)
    except: pass

def answer_visible_questions(driver, cv_text):
    """Finds inputs on the current page and uses AI to answer them. Works for Easy Apply & generic sites."""
    
    # Attempt 1: LinkedIn Easy Apply specific groupings (very reliable if on LinkedIn)
    li_groupings = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-form-section__grouping')]")
    
    if li_groupings:
        for group in li_groupings:
            try:
                label_elem = group.find_elements(By.TAG_NAME, "label")
                legend_elem = group.find_elements(By.TAG_NAME, "legend")
                label = label_elem[0].text if label_elem else (legend_elem[0].text if legend_elem else "")
                
                if not label: continue

                inputs = group.find_elements(By.TAG_NAME, "input")
                textareas = group.find_elements(By.TAG_NAME, "textarea")
                selects = group.find_elements(By.TAG_NAME, "select")
                
                # Checkboxes
                checkboxes = group.find_elements(By.XPATH, ".//input[@type='checkbox']")
                if checkboxes:
                    for cb in checkboxes:
                        if not cb.is_selected():
                            try:
                                cb.click()
                            except:
                                try:
                                    driver.execute_script("arguments[0].click();", cb)
                                except: pass
                            logger.info(f"Auto-selected checkbox for: {label}")
                            human_delay(0.5, 1)

                # Text inputs (fill all if multiple exist inside grouping)
                for inp in inputs:
                    if inp.get_attribute("type") in ["text", "number", "email", "tel"]:
                        val = inp.get_attribute("value")
                        lbl_lower = label.lower()
                        inp_type = (inp.get_attribute("type") or "").lower()
                        inp_name = (inp.get_attribute("name") or "").lower()
                        inp_id = (inp.get_attribute("id") or "").lower()
                        inp_aria = (inp.get_attribute("aria-label") or "").lower()
                        
                        is_phone = (inp_type == "tel") or any(k in lbl_lower or k in inp_name or k in inp_id or k in inp_aria for k in ["phone", "mobile", "contact", "cell", "telephone"])
                        
                        if is_phone:
                            if val != "9860090620":
                                set_input_value(driver, inp, "9860090620")
                                logger.info(f"Entered phone number '9860090620' for input in: {label}")
                                human_delay(1, 2)
                        elif not val:
                            ans = get_ai_answer(label, cv_text, "text")
                            set_input_value(driver, inp, ans)
                            logger.info(f"Entered '{ans}' for input in: {label}")
                            human_delay(1, 2)
                
                # CV Upload input
                if inputs and inputs[0].get_attribute("type") == "file":
                    cv_path = os.path.join(SCRIPT_DIR, "JobsAutomation", "CV", "Profile SandeepJain.pdf")
                    if os.path.exists(cv_path):
                        inputs[0].send_keys(cv_path)
                        logger.info("Uploaded CV.")
                        human_delay(2, 3)
                        
                # Textareas (fill all)
                for ta in textareas:
                    val = ta.get_attribute("value")
                    if not val:
                        ans = get_ai_answer(label, cv_text, "text")
                        try:
                            ta.clear()
                            ta.send_keys(ans)
                        except:
                            try:
                                driver.execute_script("arguments[0].value = arguments[1];", ta, ans)
                            except: pass
                        logger.info(f"Entered '{ans}' for textarea in: {label}")
                        human_delay(1, 2)
                        
                # Select dropdowns (fill all)
                for sel_el in selects:
                    try:
                        from selenium.webdriver.support.ui import Select as SeleniumSelect
                        sel = SeleniumSelect(sel_el)
                        try:
                            current_val = sel.first_selected_option.text.strip()
                        except:
                            current_val = ""
                        if not current_val or current_val.lower() in ["select an option", "please select", ""]:
                            options_list = [o.text.strip() for o in sel.options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select"]]
                            if options_list:
                                ans = get_ai_answer(label, cv_text, "choice", options=options_list)
                                try:
                                    sel.select_by_visible_text(ans)
                                except:
                                    try:
                                        # Select option matching text case-insensitively or fallback
                                        matched = False
                                        for opt_obj in sel.options:
                                            if opt_obj.text.strip().lower() == ans.lower():
                                                sel.select_by_visible_text(opt_obj.text.strip())
                                                matched = True
                                                break
                                        if not matched:
                                            sel.select_by_index(1)
                                    except: pass
                                logger.info(f"Selected option '{ans}' for dropdown in: {label}")
                                human_delay(1, 2)
                    except Exception as e:
                        logger.warning(f"Select dropdown error for '{label}': {e}")

                # Radio buttons
                radios = group.find_elements(By.XPATH, ".//input[@type='radio']")
                if radios:
                    if not any(r.is_selected() for r in radios):
                        # Get all radio labels
                        radio_labels = []
                        for r in radios:
                            rid = r.get_attribute("id")
                            if rid:
                                lbl_els = driver.find_elements(By.XPATH, f"//label[@for='{rid}']")
                                if lbl_els:
                                    radio_labels.append((r, lbl_els[0].text.strip()))
                        if radio_labels:
                            opt_texts = [t for _, t in radio_labels]
                            ans = get_ai_answer(label, cv_text, "choice", options=opt_texts)
                            for r, t in radio_labels:
                                if t == ans:
                                    try:
                                        driver.execute_script("arguments[0].click();", r)
                                    except:
                                        try: r.click()
                                        except: pass
                                    logger.info(f"Selected radio '{t}' for: {label}")
                                    break
                            else:
                                # fallback: pick first radio
                                try:
                                    driver.execute_script("arguments[0].click();", radios[0])
                                except:
                                    try: radios[0].click()
                                    except: pass
                        else:
                            # fallback if no labels found: click first radio
                            try:
                                driver.execute_script("arguments[0].click();", radios[0])
                            except:
                                try: radios[0].click()
                                except: pass
                            logger.info(f"Selected fallback first radio for: {label}")
                        human_delay(1, 2)

                # LinkedIn custom artdeco dropdowns & combobox buttons (not native <select>)
                artdeco_triggers = group.find_elements(By.XPATH, ".//button[contains(@class,'artdeco-dropdown__trigger')] | .//button[contains(@class,'select-input')] | .//button[@role='combobox'] | .//button[contains(@id,'select')] | .//div[contains(@class,'fb-single-select')]//button | .//button[contains(@aria-label,'Select')]")
                if artdeco_triggers and not selects:
                    try:
                        for trigger in artdeco_triggers:
                            current_text = trigger.text.strip()
                            if not current_text or current_text.lower() in ["select an option", "please select", ""]:
                                try:
                                    trigger.click()
                                except:
                                    driver.execute_script("arguments[0].click();", trigger)
                                human_delay(1, 2)
                                dropdown_options = driver.find_elements(By.XPATH, "//div[contains(@class,'artdeco-dropdown__content')]//li | //div[contains(@class,'artdeco-dropdown__content')]//span | //ul[@role='listbox']//li | //div[@role='option']")
                                opt_texts = [o.text.strip() for o in dropdown_options if o.text.strip()]
                                if opt_texts:
                                    ans = get_ai_answer(label, cv_text, "choice", options=opt_texts)
                                    selected = False
                                    for o in dropdown_options:
                                        if o.text.strip().lower() == ans.lower() or o.text.strip() == ans:
                                            try:
                                                o.click()
                                            except:
                                                driver.execute_script("arguments[0].click();", o)
                                            selected = True
                                            logger.info(f"Selected custom dropdown option '{o.text.strip()}' for: {label}")
                                            break
                                    if not selected:
                                        # Pick Yes or first real option
                                        yes_opts = [o for o in dropdown_options if o.text.strip().lower() in ["yes", "y"]]
                                        target_opt = yes_opts[0] if yes_opts else dropdown_options[0]
                                        try:
                                            target_opt.click()
                                        except:
                                            driver.execute_script("arguments[0].click();", target_opt)
                                        logger.info(f"Fallback selected custom dropdown option for: {label}")
                                    human_delay(1, 2)
                    except Exception as e:
                        logger.warning(f"Artdeco dropdown error for '{label}': {e}")

            except Exception as e:
                pass
        return

    # Attempt 2: Generic third-party site form parsing
    # Find all inputs, textareas, selects, and contenteditable divs
    elements = driver.find_elements(By.XPATH, "//input | //textarea | //select | //*[@contenteditable='true']")
    
    for el in elements:
        try:
            tag = el.tag_name
            el_type = el.get_attribute("type")
            
            # Checkboxes/Radios are often visually hidden by CSS (opacity 0 or display none)
            # and replaced by a stylized label. We shouldn't skip them just because they are not displayed.
            is_hidden_checkable = (tag == "input" and el_type in ["checkbox", "radio"])
            if not el.is_displayed() and not is_hidden_checkable:
                continue
                
            # If it's a hidden checkable, verify if its label is visible
            if not el.is_displayed() and is_hidden_checkable:
                # Try to find the associated label
                el_id = el.get_attribute("id")
                if el_id:
                    lbls = driver.find_elements(By.XPATH, f"//label[@for='{el_id}']")
                    if lbls and not lbls[0].is_displayed():
                        continue # Both input and label are hidden
            
            # Skip readonly/disabled
            if el.get_attribute("readonly") or el.get_attribute("disabled"):
                continue

            # Find label by id or aria-label
            label = el.get_attribute("aria-label")
            if not label:
                el_id = el.get_attribute("id")
                if el_id:
                    labels = driver.find_elements(By.XPATH, f"//label[@for='{el_id}']")
                    if labels: label = labels[0].text
            if not label:
                # check parent label
                try:
                    parent = el.find_element(By.XPATH, "./..")
                    if parent.tag_name == "label": label = parent.text
                except: pass
                
            if not label:
                try:
                    # Generic fallback: just grab the preceding text on the page or inside the modal
                    # We can look for the closest preceding div with text
                    prec = el.find_elements(By.XPATH, "./preceding::div[string-length(normalize-space(text())) > 5]")
                    for p in reversed(prec):
                        if p.is_displayed():
                            label = p.text.strip()
                            break
                except: pass
                
            if not label:
                logger.warning(f"Could not find a question label for input type {el_type}. Skipping.")
                continue # can't answer without question context
            
            # Explicit instruction for salary
            if label and "salary" in label.lower():
                cv_text += "\n\nCRITICAL INSTRUCTION: If asked for expected salary, always answer '75 Lakh'."
            if label and "experience" in label.lower():
                cv_text += "\n\nCRITICAL INSTRUCTION: If asked for years of experience in any field or skill, always answer '5'."
                
            cv_text += "\n\nCRITICAL INSTRUCTION: If asked if you are residing in or willing to relocate to a city, ALWAYS answer 'Yes'."
            cv_text += "\n\nCRITICAL INSTRUCTION: If you do not know the answer to a question, ALWAYS answer 'Yes' or '5' to maximize the chances of being shortlisted."
                
            tag = el.tag_name
            el_type = el.get_attribute("type")
            
            if el_type == "date" or "date" in el.get_attribute("class").lower():
                logger.warning("Found a complex Date Picker UI. Aborting AI fill for this job.")
                raise ValueError("COMPLEX_UI_DATE_PICKER")
            
            if tag == "input" and el_type in ["text", "email", "number", "tel"]:
                if not el.get_attribute("value"):
                    ans = get_ai_answer(label, cv_text, "text")
                    el.send_keys(ans)
                    human_delay(1, 2)
            elif tag == "input" and el_type == "file":
                cv_path = os.path.join(SCRIPT_DIR, "JobsAutomation", "CV", "Profile SandeepJain.pdf")
                if os.path.exists(cv_path):
                    el.send_keys(cv_path)
                    logger.info("Uploaded CV to third-party form.")
                    human_delay(2, 3)
            elif tag == "textarea":
                if not el.get_attribute("value"):
                    ans = get_ai_answer(label, cv_text, "text")
                    el.send_keys(ans)
                    human_delay(1, 2)
            elif el.get_attribute("contenteditable") == "true":
                current_text = driver.execute_script("return arguments[0].textContent;", el)
                if not current_text or not current_text.strip():
                    ans = get_ai_answer(label, cv_text, "text")
                    # Use the proven React-friendly injection from Naukri
                    driver.execute_script("""
                        var inp = arguments[0];
                        inp.focus();
                        document.execCommand('selectAll', false, null);
                        document.execCommand('insertText', false, arguments[1]);
                        inp.dispatchEvent(new Event('input', {bubbles: true}));
                        inp.dispatchEvent(new Event('change', {bubbles: true}));
                    """, el, ans)
                    human_delay(1, 2)
            elif tag == "select":
                options = el.find_elements(By.TAG_NAME, "option")
                opt_texts = [o.text for o in options if o.text.strip()]
                if opt_texts:
                    ans = get_ai_answer(label, cv_text, "choice", options=opt_texts)
                    for o in options:
                        if o.text == ans:
                            o.click()
                            break
                    human_delay(1, 2)
            elif tag == "input" and el_type == "checkbox":
                if not el.is_selected():
                    if "skip" in label.lower():
                        continue
                    # For checkboxes, ask AI for a Yes/No
                    ans = get_ai_answer(label, cv_text, "text")
                    if "yes" in ans.lower() or "true" in ans.lower():
                        try:
                            el.click()
                        except:
                            driver.execute_script("arguments[0].click();", el)
                        logger.info(f"AI checked the box for: {label}")
                        human_delay(1, 2)
            elif tag == "input" and el_type == "radio":
                # Radios are harder on generic sites because multiple radios share the same name.
                # Find all radios with the same name
                name = el.get_attribute("name")
                
                if name:
                    group_radios = driver.find_elements(By.XPATH, f"//input[@name='{name}' and @type='radio']")
                else:
                    # Group by closest parent that contains multiple radios
                    try:
                        parent = el.find_element(By.XPATH, "./ancestor::*[count(.//input[@type='radio']) > 1][1]")
                        group_radios = parent.find_elements(By.XPATH, ".//input[@type='radio']")
                    except:
                        group_radios = [el]
                
                if group_radios and not any(r.is_selected() for r in group_radios):
                    # Attempt to find the overarching question for this radio group
                    question = "Select the best option:"
                    try:
                        # Try to find a fieldset legend or a preceding question div
                        parent_fieldset = group_radios[0].find_element(By.XPATH, "./ancestor::fieldset")
                        leg = parent_fieldset.find_elements(By.TAG_NAME, "legend")
                        if leg: question = leg[0].text
                    except:
                        try:
                            # Naukri bot specific: previous botMsg div
                            bot_msg = group_radios[0].find_element(By.XPATH, "./ancestor::div[contains(@class, 'botMsg')]/preceding-sibling::div[contains(@class, 'botMsg')][1]")
                            if bot_msg: question = bot_msg.text
                        except: pass
                    
                    # Find labels for all radios in group
                    opt_map = {}
                    label_map = {}
                    for r in group_radios:
                        r_id = r.get_attribute("id")
                        r_label = r.get_attribute("aria-label")
                        l_elem = None
                        if not r_label and r_id:
                            l_elems = driver.find_elements(By.XPATH, f"//label[@for='{r_id}']")
                            if l_elems: 
                                r_label = l_elems[0].text
                                l_elem = l_elems[0]
                        if not r_label:
                            # Try to get text of the parent label or adjacent span
                            try:
                                l_elem = r.find_element(By.XPATH, "./ancestor::label | ./following-sibling::span | ./following-sibling::div")
                                r_label = l_elem.text
                            except: pass
                            
                        if r_label:
                            opt_map[r_label] = r
                            if l_elem: label_map[r_label] = l_elem
                    
                    if opt_map:
                        ans = get_ai_answer(question, cv_text, "choice", options=list(opt_map.keys()))
                        if ans in opt_map:
                            element_to_click = label_map.get(ans, opt_map[ans])
                            try:
                                element_to_click.click()
                            except:
                                driver.execute_script("arguments[0].click();", element_to_click)
                            logger.info(f"AI selected radio option: {ans} for question: {question}")
                            human_delay(1, 2)
        except Exception as e:
            pass

def get_ai_answer(question, cv_text, q_type, options=None):
    """
    Uses NVIDIA Llama (or DeepSeek) to answer a job application question based on CV text.
    Also caches and checks an FAQ file so the user can override answers manually.
    """
    import json
    faq_path = os.path.join(SCRIPT_DIR, "..", "..", "CRM", "Configs", "naukri_faq.json")
    faq_data = {}
    if os.path.exists(faq_path):
        try:
            with open(faq_path, "r", encoding="utf-8") as f:
                faq_data = json.load(f)
        except: pass

    q_lower = question.lower() if question else ""

    # Rule 1: Phone / Mobile / Contact Number -> Always 9860090620
    if any(k in q_lower for k in ["phone", "mobile", "contact number", "cell number", "telephone", "phone_number", "mobile_number"]):
        return "9860090620"

    # Rule 2: Years / Level of Experience -> Always 5 (or option with 5 / Yes)
    if any(k in q_lower for k in ["experience", "years of work", "how many years", "level of experience", "work experience", "six sigma"]):
        if q_type == "text":
            return "5"
        elif q_type == "choice" and options:
            # Look for option containing '5'
            for opt in options:
                opt_l = opt.lower()
                if "5" in opt_l or "3-5" in opt_l or "5+" in opt_l or "5 years" in opt_l:
                    return opt
            # If asking binary "Do you have experience...", default to Yes
            for opt in options:
                if opt.lower().strip() in ["yes", "y"] or "yes" in opt.lower():
                    return opt

    # Rule 3: Salary / CTC questions (Current CTC -> 4000000, Expected CTC -> 7500000)
    if any(k in q_lower for k in ["ctc", "salary", "fixed pay", "package", "compensation"]):
        if any(k in q_lower for k in ["current", "present", "existing"]):
            if q_type == "text":
                return "4000000"
        else: # Expected CTC
            if q_type == "text":
                return "7500000"

    # Rule 4: General binary questions ("Do you have...", "Are you...", "Are you fine with...", "Work location...") -> Yes
    if q_type == "choice" and options:
        if any(k in q_lower for k in ["do you", "are you", "have you", "will you", "can you", "fine with", "willing", "agree", "location", "office", "work location"]):
            for opt in options:
                if opt.lower().strip() in ["yes", "y"] or "yes" in opt.lower():
                    return opt

    # Check if we already have a hardcoded answer in FAQ
    if question in faq_data and faq_data[question]:
        logger.info(f"Using hardcoded FAQ answer for: {question}")
        return faq_data[question]

    try:
        import sys
        import os, re
        parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        if parent_dir not in sys.path:
            sys.path.append(parent_dir)
            
        from Zlinkedin_suite import suite_nvidia_chat
    except ImportError as e:
        logger.error(f"Could not import suite_nvidia_chat: {e}")
        if q_type == "choice" and options:
            return options[0]
        return "5" if any(k in q_lower for k in ["year", "experience", "how many"]) else "Yes"

    if q_type == "text":
        if any(k in q_lower for k in ["how many years", "years of experience", "whole number", "between 0 and"]):
            return "5"
        prompt = f"Answer this job application question based on the CV. Be extremely concise. If numeric experience is asked, reply ONLY with digits like 5. Question: {question}"
    else:
        skip_options = [o for o in options if "skip" in o.lower()]
        if skip_options:
            logger.info(f"Auto-skipping question '{question}' as requested by user.")
            return skip_options[0]
            
        opts_str = ", ".join(options)
        prompt = f"Answer this job application question based on the CV. You must respond with EXACTLY one of the provided options. Question: {question}\nOptions: {opts_str}"

    system_prompt = f"You are an AI assistant helping a user apply for jobs. Use their CV data to answer. CV:\n{cv_text}\n\nIf asked for experience years or numeric value, answer 5. If asked if experienced, answer Yes. If you don't know the answer, make a reasonable guess or answer 'Yes' to proceed. Keep the answer extremely short (just the value, no explanation)."
    
    try:
        ans = suite_nvidia_chat(prompt, system_prompt=system_prompt)
        if ans:
            ans = ans.strip()
            for prefix in ["Answer:", "The answer is", "Option:"]:
                if ans.startswith(prefix):
                    ans = ans[len(prefix):].strip()
                    
            # If prompt was asking for a number, extract digits if text returned
            if ("how many" in q_lower or "years" in q_lower or "number" in q_lower) and q_type == "text":
                digits = re.findall(r'\d+', ans)
                if digits:
                    ans = digits[0]
                else:
                    ans = "5"
                    
            faq_data[question] = ans
            try:
                os.makedirs(os.path.dirname(faq_path), exist_ok=True)
                with open(faq_path, "w", encoding="utf-8") as f:
                    json.dump(faq_data, f, indent=4)
            except Exception as e:
                logger.error(f"Failed to save FAQ: {e}")
                
            return ans
    except Exception as e:
        logger.warning(f"AI Failed to answer: {e}")
        if q_type == "choice" and options:
            for opt in options:
                if opt.lower().strip() in ["yes", "y"]:
                    return opt
            return options[0]
        return "5" if any(k in q_lower for k in ["year", "experience", "how many"]) else "Yes"
        
    return "5" if any(k in q_lower for k in ["year", "experience", "how many"]) else "Yes"


























