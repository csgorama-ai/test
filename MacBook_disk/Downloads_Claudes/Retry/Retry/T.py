import pyautogui
import time
import cv2
import numpy as np
from PIL import ImageGrab
from functools import partial
import pygetwindow as gw
import pytesseract
import os

pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
ImageGrab.grab = partial(ImageGrab.grab, all_screens=True)

# Create debug folder if it doesn't exist
DEBUG_FOLDER = "debug"
os.makedirs(DEBUG_FOLDER, exist_ok=True)

print("Kimi Auto-Continue started... Press Ctrl+C to stop\n")

continue_counter = 1

def find_and_interact_kimi():
    global continue_counter
    # Activate Kimi window
    windows = [w for w in gw.getAllWindows() if "kimi" in w.title.lower()]
    if windows:
        win = windows[0]
        if win.isMinimized:
            win.restore()
        win.activate()
        time.sleep(1.5)
        print("✅ Window activated")
    else:
        print("⚠️  Kimi window not found")
        return False

    # Full screenshot
    screenshot = ImageGrab.grab()
    screenshot_np = np.array(screenshot)
    screenshot_cv = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)

    # --- Save debug screenshot to debug folder ---
    debug_full_path = os.path.join(DEBUG_FOLDER, "debug_full.png")
    cv2.imwrite(debug_full_path, screenshot_cv)

    # Find "Ask me" prompt
    gray = cv2.cvtColor(screenshot_cv, cv2.COLOR_BGR2GRAY)
    data = pytesseract.image_to_data(gray, config='--oem 3 --psm 11',
                                      output_type=pytesseract.Output.DICT)

    words = [w.strip().lower() for w in data['text']]
    
    prompt_y = 0
    prompt_x = 0
    prompt_found = False
    for i, word in enumerate(words):
        if "ask" in word and int(data['conf'][i]) > 10:
            # Check if next word is 'permissions'
            if i + 1 < len(words) and "permissions" in words[i + 1]:
                prompt_x = data['left'][i]
                prompt_y = data['top'][i]
                prompt_found = True
                break

    if not prompt_found:
        print("⚠️  'Ask permissions' text not found")
        return False
        
    # Click text field above "Ask permissions"
    click_x = prompt_x + 20
    click_y = max(0, prompt_y - 40)
    print(f"✅ Clicking text field at ({click_x}, {click_y})")
    pyautogui.moveTo(click_x, click_y, duration=0.4)
    time.sleep(0.3)
    pyautogui.click()
    
    time.sleep(0.5)
    
    # Enter "Continue" with number
    text_to_type = f"Continue {continue_counter}"
    print(f"✅ Entering '{text_to_type}'")
    pyautogui.write(text_to_type, interval=0.05)
    time.sleep(0.5)

    print("⏳ Waiting for Dark Arrow to appear...")
    arrow_clicked = False
    
    # Create debug files for the ROI and mask
    debug_roi_path = os.path.join(DEBUG_FOLDER, "debug_roi.png")
    debug_mask_path = os.path.join(DEBUG_FOLDER, "debug_dark_mask.png")
    
    attempts = 0
    while not arrow_clicked and attempts < 5:
        screenshot2 = ImageGrab.grab()
        screenshot_np2 = np.array(screenshot2)
        screenshot_cv2 = cv2.cvtColor(screenshot_np2, cv2.COLOR_RGB2BGR)
        
        roi_x1 = prompt_x + 50
        roi_x2 = min(screenshot_cv2.shape[1], prompt_x + 800)
        roi_y1 = max(0, prompt_y - 30)
        roi_y2 = min(screenshot_cv2.shape[0], prompt_y + 80)
        
        roi = screenshot_cv2[roi_y1:roi_y2, roi_x1:roi_x2]
        
        hsv_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        lower_dark = np.array([0, 0, 0])
        upper_dark = np.array([180, 255, 80]) # Slightly higher value to ensure we catch it
        dark_mask = cv2.inRange(hsv_roi, lower_dark, upper_dark)
        
        # Save debug images
        cv2.imwrite(debug_roi_path, roi)
        cv2.imwrite(debug_mask_path, dark_mask)
        
        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            # Check if it is roughly circular and of expected size (widened limits slightly)
            if 15 < w < 90 and 15 < h < 90 and abs(w - h) < 20:
                click_x = roi_x1 + x + w // 2
                click_y = roi_y1 + y + h // 2
                print(f"\n✅ Clicking Dark Arrow button at ({click_x}, {click_y})")
                pyautogui.moveTo(click_x, click_y, duration=0.4)
                time.sleep(0.3)
                pyautogui.click()
                arrow_clicked = True
                break
                
        if arrow_clicked:
            break
            
        print(".", end="", flush=True)
        attempts += 1
        time.sleep(2.0)
        
    if not arrow_clicked:
        print("\n⚠️  Dark Arrow button not found, pressing Enter instead.")
        pyautogui.press('enter')

    # Increment counter for next time
    continue_counter += 1

    return True

try:
    while True:
        interacted = find_and_interact_kimi()
        if interacted:
            print("✅ Action completed, sleeping for 5 minutes...")
            time.sleep(300.0) # Sleep 5 min
        else:
            print(".", end="", flush=True)
            time.sleep(2.0)

except KeyboardInterrupt:
    print("\nStopped.")
except Exception as e:
    print(f"\nError: {e}")