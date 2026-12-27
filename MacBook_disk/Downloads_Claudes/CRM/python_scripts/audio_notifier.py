import winsound
import subprocess
import sys
import os

def notify_progress(script_name: str, count: int, label: str = "records processed"):
    """
    Beeps and speaks the script name and processed count using Windows SpeechSynthesizer.
    Example output spoken: "US H1B Enricher, 25 emails found"
    """
    try:
        winsound.Beep(1000, 300)
    except Exception:
        pass

    clean_name = script_name.replace(".py", "").replace("_", " ").title()
    msg = f"{clean_name}, {count} {label}"
    
    try:
        ps_cmd = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{msg}')"
        subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
    except Exception:
        pass

if __name__ == "__main__":
    notify_progress("US_H1B_Enricher.py", 25, "emails found")
