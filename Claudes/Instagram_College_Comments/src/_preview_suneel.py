"""Preview ONE Suneel Agarwal comment for a sample caption (DeepSeek; posts nothing). user 2026-12-26"""
import os
os.environ["COLLEGE_BROWSER"] = "brave"
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_suneel.json"
import college_prompts as P

caption = "Our final-year students presented their capstone projects to industry experts at the annual tech fest."
out = P.get_next_comment([], caption=caption)
text = out[0] if isinstance(out, tuple) else out
print(text)
print(f"\n--- {len(text)} characters")
