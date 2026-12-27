import argparse
import random
import time
import subprocess
import logging
import asyncio

def setup_logger(name: str, log_file: str = "scraper.log") -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
    
    # File handler
    fh = logging.FileHandler(log_file, encoding='utf-8')
    fh.setFormatter(formatter)
    logger.addHandler(fh)
    
    # Console handler
    ch = logging.StreamHandler()
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    
    return logger

def get_base_args():
    parser = argparse.ArgumentParser(description="College Directory Scraper")
    parser.add_argument("--limit", type=int, default=0, help="Number of colleges to scrape (0 = all pending)")
    parser.add_argument("--announce-every", type=int, default=10, help="Announce progress every N colleges")
    parser.add_argument("--delay-min", type=float, default=2.0, help="Minimum wait time between requests")
    parser.add_argument("--delay-max", type=float, default=5.0, help="Maximum wait time between requests")
    return parser

def announce(text: str, logger: logging.Logger = None) -> None:
    if logger:
        logger.info(f"ANNOUNCEMENT: {text}")
    try:
        # PowerShell speech synthesis
        safe = text.replace("'", "")
        cmd = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}');"
        subprocess.run(["powershell", "-Command", cmd], creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception as e:
        if logger:
            logger.error(f"Speech synthesis failed: {e}")

async def human_sleep(delay_min: float, delay_max: float, reason: str = "", logger: logging.Logger = None):
    sleep_time = random.uniform(delay_min, delay_max)
    if logger:
        logger.info(f"Sleeping for {sleep_time:.2f}s ({reason})")
    await asyncio.sleep(sleep_time)

def is_captcha_blocked(html_content: str) -> bool:
    """
    Detect real captcha / bot-block pages.

    IMPORTANT — false-positive pitfalls:
    - EduVision (and many Cloudflare-proxied sites) include
      /cdn-cgi/challenge-platform/scripts/jsd/main.js on EVERY normal page.
      This is a passive analytics beacon, NOT a block page.
    - The real Cloudflare interactive challenge pages use paths like
      /cdn-cgi/challenge-platform/h/  or  /cdn-cgi/challenge-platform/b/
    - "ray id" appears in normal CF-proxied page footers.
    """
    html_lower = html_content.lower()

    # Phrases that ONLY appear on real block / captcha pages
    strong_markers = [
        "verify you are human",
        "one more step before you proceed",
        "cf-browser-verification",
        "unusual activity from your device",
        "automated (bot) activity",
        "access is temporarily restricted",
        "enable javascript and cookies to continue",
    ]
    for marker in strong_markers:
        if marker in html_lower:
            return True

    # Cloudflare interactive challenge: /h/ or /b/ paths (NOT /scripts/jsd/ which is passive)
    if "cdn-cgi/challenge-platform/h/" in html_lower:
        return True
    if "cdn-cgi/challenge-platform/b/" in html_lower:
        return True

    return False
