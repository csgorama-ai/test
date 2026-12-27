import subprocess
import time
import sys
from pathlib import Path

def main():
    duration = 3600  # 1 hour in seconds
    start_time = time.monotonic()
    
    print(f"Starting scraper loop for {duration} seconds (1 hour)...", flush=True)
    
    python_exe = sys.executable
    script_path = Path(__file__).resolve().parent.parent / "scrape_india_govt_contacts.py"
    check_script = Path(__file__).resolve().parent / "check_scrape_remaining.py"
    
    run_count = 0
    while time.monotonic() - start_time < duration:
        elapsed = time.monotonic() - start_time
        remaining = duration - elapsed
        print(f"\n--- Run #{run_count + 1} | Elapsed: {int(elapsed)}s | Remaining: {int(remaining)}s ---", flush=True)
        
        # Check if there are remaining organizations before launching
        chk_res = subprocess.run([python_exe, str(check_script), "--category", "sg"])
        if chk_res.returncode != 0:
            print("No more state organizations to scrape. Exiting loop.", flush=True)
            break
            
        # Launch scraper (which will use delay_seconds from config/scrape_config.json)
        res = subprocess.run([python_exe, str(script_path), "--category", "sg"])
        if res.returncode != 0:
            print(f"Scraper exited with non-zero code {res.returncode}. Retrying in 10 seconds...", flush=True)
            time.sleep(10)
            continue
            
        run_count += 1
        
    print(f"\nCompleted scraper loop. Ran {run_count} times.", flush=True)

if __name__ == "__main__":
    main()
