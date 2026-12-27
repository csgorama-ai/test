import time
import random
import logging
import sys
import os
import ctypes
import sqlite3
from datetime import datetime
import cv2
import numpy as np
from PIL import ImageGrab
import pygetwindow as gw
import pyautogui
import pytesseract
import pyperclip

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_posts.db")

def load_post_for_today():
    """Reads today's post content from the SQLite database by day of month."""
    day = datetime.now().day
    try:
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT content FROM posts WHERE day = ?", (day,)).fetchone()
        conn.close()
        if row:
            logger.info(f"📅 Loaded post for day {day} from database.")
            return row[0]
        else:
            logger.error(f"❌ No post found in DB for day {day}.")
            return None
    except Exception as e:
        logger.error(f"❌ Failed to read from database: {e}")
        return None

POST_URL = "https://www.linkedin.com/feed/"


def bring_browser_to_front():
    """Forces the Firefox browser to the foreground using Windows OS-level API tricks to bypass focus absorption."""
    # Priority: Firefox
    for title_part in ["Mozilla Firefox", "- Google Chrome"]:
        windows = [w for w in gw.getAllWindows() if title_part in w.title]
        if windows:
            win = windows[0]
            if win.isMinimized:
                win.restore()
            try:
                user32 = ctypes.windll.user32
                user32.keybd_event(0x12, 0, 0, 0) # Press ALT to bypass focus stealing prevention
                time.sleep(0.05)
                user32.SetForegroundWindow(win._hWnd)
                time.sleep(0.05)
                user32.keybd_event(0x12, 0, 2, 0) # Release ALT
                win.activate()
            except Exception as e:
                logger.warning(f"Activation warning: {e}")
            time.sleep(1.0)
            return True
    return False

def click_phrase_on_screen(phrase):
    """Scans the screen using Tesseract OCR for a specific word/phrase and clicks its spatial center."""
    words_in_phrase = phrase.lower().split()
    if not words_in_phrase: return False
    first_word = words_in_phrase[0]
    
    screenshot = ImageGrab.grab()
    gray = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2GRAY)
    d = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)
    
    for i in range(len(d['text'])):
        word = d['text'][i].lower()
        cleaned_word = ''.join(c for c in word if c.isalnum())
        cleaned_target = ''.join(c for c in first_word if c.isalnum())
        
        if cleaned_word == cleaned_target and cleaned_word:
            match = True
            for j in range(1, len(words_in_phrase)):
                if i + j >= len(d['text']):
                    match = False
                    break
                next_word_clean = ''.join(c for c in d['text'][i+j].lower() if c.isalnum())
                target_clean = ''.join(c for c in words_in_phrase[j].lower() if c.isalnum())
                if next_word_clean != target_clean:
                    match = False
                    break
            
            if match:
                last_idx = i + len(words_in_phrase) - 1
                x1 = d['left'][i]
                y1 = d['top'][i]
                w_total = (d['left'][last_idx] + d['width'][last_idx]) - x1
                h = max(d['height'][i:last_idx+1])
                
                # Exclude massive weird bounding boxes that are glitches
                if h > 100 or w_total > 800:
                    continue
                    
                center_x = x1 + w_total // 2
                center_y = y1 + h // 2
                
                logger.info(f"✅ Found phrase '{phrase}' at {center_x}, {center_y}")
                pyautogui.moveTo(center_x, center_y, duration=0.4)
                time.sleep(0.3)
                pyautogui.mouseDown()
                time.sleep(0.08)
                pyautogui.mouseUp()
                return True
    return False

def human_type(text):
    """Types text slowly with occasional random typos and backspaces for maximum humanization.
       Also seamlessly handles typing unicode Emojis safely onto Windows screens."""
    for char in text:
        # Punctuation/newlines are safer typed directly without typos
        if random.random() < 0.03 and char.isalpha():
            typo_offset = random.choice([-1, 1])
            if 32 <= (ord(char) + typo_offset) <= 126:
                pyautogui.write(chr(ord(char) + typo_offset))
                time.sleep(random.uniform(0.15, 0.35))
                pyautogui.press('backspace')
                time.sleep(random.uniform(0.15, 0.35))
                
        if char == '\n':
            pyautogui.press('enter')
            time.sleep(random.uniform(0.3, 0.6))
            continue
            
        if ord(char) > 127:
            # Handle unicode/emojis securely using clipboard
            pyperclip.copy(char)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(random.uniform(0.08, 0.2))
        else:
            pyautogui.write(char)
            
        delay = random.uniform(0.03, 0.12)
        if char in [" ", ".", "?", ",", "!"]:
            delay += random.uniform(0.1, 0.3)
        time.sleep(delay)

def find_and_click_post_button():
    """Finds the uniquely colored blue pill button representing 'Post' inside the modal window."""
    logger.info("🔍 Visually identifying the 'Post' button by shape and color...")
    screenshot = ImageGrab.grab()
    screenshot_np = np.array(screenshot)
    screenshot_cv = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)

    hsv = cv2.cvtColor(screenshot_cv, cv2.COLOR_BGR2HSV)
    # The 'Post' button becomes solid LinkedIn blue when text is entered
    lower_blue = np.array([100, 120, 120])
    upper_blue = np.array([130, 255, 255])
    blue_mask = cv2.inRange(hsv, lower_blue, upper_blue)

    contours, _ = cv2.findContours(blue_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    for cnt in contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        # Post button is a blue pill ~ 40 to 150px wide and 25 to 60px tall
        if 40 < cw < 150 and 20 < ch < 60:
            global_x = x + (cw // 2)
            global_y = y + (ch // 2)
            logger.info(f"✅ Found Blue Post Button at {global_x}, {global_y}")
            pyautogui.moveTo(global_x, global_y, duration=0.4)
            time.sleep(0.3)
            pyautogui.mouseDown()
            time.sleep(0.08)
            pyautogui.mouseUp()
            return True
            
    logger.warning("⚠️ Could not find solid blue Post Button shape!")
    return False

def main():
    logger.info("🚀 Starting LinkedIn Auto-Poster (Visual GUI Mode)")

    POST_CONTENT = load_post_for_today()
    if not POST_CONTENT:
        return

    # 1. Grab Browser Focus
    if not bring_browser_to_front():
        logger.error("❌ Could not find an open Firefox/Chrome window!")
        return
        
    active_window = gw.getActiveWindow()
    if active_window is None or not any(x in active_window.title for x in ["Mozilla Firefox", "Google Chrome"]):
        title = active_window.title if active_window else "None"
        logger.error(f"❌ Failed to focus the browser! Currently focused window is: '{title}'. Aborting.")
        return

    # 2. Open New Tab & Navigate to Feed
    logger.info("➕ Opening a new tab using Ctrl+T...")
    time.sleep(0.8)
    pyautogui.hotkey('ctrl', 't')
    time.sleep(1.5)
    
    logger.info("🔗 Forcing address bar focus using Ctrl+L...")
    pyautogui.hotkey('ctrl', 'l')
    time.sleep(0.5)
    pyautogui.press('backspace')
    time.sleep(0.2)
    
    logger.info("⌨️ Typing feed URL into address bar...")
    pyautogui.write(POST_URL, interval=0.01)
    time.sleep(0.5)
    pyautogui.press('enter')
    
    logger.info("⏳ Waiting 10 seconds for the feed to fully load...")
    time.sleep(10.0)

    # 3. Locate & Click "Start a post" via text recognition
    logger.info("🔍 Looking for 'Start a post' input box on screen...")
    if not click_phrase_on_screen("start a post") and not click_phrase_on_screen("Start a post"):
        logger.error("❌ Could not find 'Start a post' text on the screen.")
        return
        
    logger.info("⏳ Waiting 3.5 seconds for the post creation modal to appear...")
    time.sleep(3.5)
    
    # 4. Anchor text cursor within the modal
    logger.info("🔍 Anchoring cursor inside the text area...")
    if not click_phrase_on_screen("what do you want"):
        # Safe fallback: Modal is mathematically centered on the screen, so clicking slightly above center hits the text box
        logger.warning("Could not literally find 'What do you want...' placeholder text. Trying exact screen-center click.")
        sw, sh = pyautogui.size()
        pyautogui.moveTo(sw // 2, sh // 2 - 100, duration=0.4)
        pyautogui.mouseDown()
        time.sleep(0.08)
        pyautogui.mouseUp()
        time.sleep(0.5)

    # Guarantee blank Slate
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.2)
    pyautogui.press('backspace')
    time.sleep(0.5)

    # 5. Type POST content completely humanized
    logger.info("⌨️ Injecting post content with random speeds and typo-correction loops...")
    human_type(POST_CONTENT)
    
    logger.info("✓ Finished typing. Pausing for human review phase...")
    time.sleep(random.uniform(2.5, 4.0))
    
    # 6. Click "Post" exclusively visually via blue hue masking
    logger.info("🔍 Looking for the activated 'Post' button...")
    if not find_and_click_post_button():
        logger.error("❌ Aborting post click as the colored button wasn't securely verified by visual sensors.")
        return
        
    logger.info("✅ Post successfully published!")
    time.sleep(3.0)
    logger.info("🎉 DONE!")

if __name__ == "__main__":
    main()
