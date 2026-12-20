# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A collection of Python automation scripts for:
- Social media posting/complaint automation on X (Twitter) via Selenium
- NSE/financial market email briefings
- Google Maps route/traffic monitoring
- Civic engagement tweet bots

## Running Scripts

All scripts are standalone and run directly:

```bash
python nse_briefing_emailer.py    # Fetch NSE/market data and email HTML briefing
python viral_tech_tweet.py        # Find viral tech tweet, paraphrase via OpenAI, post to X
python citizen_participation.py   # Post civic engagement tweet
python pmc.py                     # Post PMC road complaint tweet
python rly1.py                    # Post railway station complaint tweet
python Jio.py                     # Post Jio signal complaint tweet
python map1.py                    # Start perpetual route monitoring (every 30 min)
python pp.py                      # Generate procedural avatar images
```

Windows `.bat` files exist for some scripts (e.g., `nse.bat`, `cp.bat`, `pmc1.bat`, `jio1.bat`).

## Configuration

- **`config.json`** — Contains `openai_api_key` for GPT-4o-mini usage in `viral_tech_tweet.py`
- Gmail credentials and SMTP settings are hardcoded in `nse_briefing_emailer.py`
- Firefox profile auto-discovered from the Windows profile path at runtime

## Key Dependencies

```
selenium
webdriver_manager
openai
pillow
```

No `requirements.txt` exists. Install manually via pip.

## Architecture

### Selenium Automation Pattern
All X.com posting scripts follow this pattern:
1. Auto-discover Firefox profile on Windows (`%APPDATA%\Mozilla\Firefox\Profiles\`)
2. Launch Firefox with existing profile (maintains X.com login session)
3. Navigate to X.com, compose tweet using `send_keys` + `Shift+Enter` for line breaks
4. Handle mention dropdowns by keyboard spam/backspace before submitting
5. Take error screenshots on failure (saved as `.png` in working dir)

### NSE Briefing Emailer (`nse_briefing_emailer.py`)
- Fetches 13 symbols from Yahoo Finance JSON API (no auth needed)
- Generates candlestick charts using Pillow (2× retina scaling)
- Builds inline-CSS HTML email with embedded PNG images via MIME Content-ID
- Sends via Gmail SMTP with app password

### Viral Tech Tweet (`viral_tech_tweet.py`)
- Searches X.com for tech tweets via Selenium
- Filters out threads, picks highest-view tweet (parses "1.2M" → 1,200,000)
- Calls OpenAI ChatCompletions to paraphrase within 270 chars
- Posts paraphrased tweet to user's X account

### Route Monitoring (`map1.py`, `map2.py`, `traffic2.py`, etc.)
- Opens Google Maps directions in headless Firefox
- Screenshots every 30 minutes, saves timestamped PNGs
- Multiple variants explore different routes/configurations

### Complaint Bots (`pmc.py`, `rly1.py`, `Jio.py`, `citizen_participation.py`)
- Template-based tweet text targeting government agency handles
- Same Selenium posting pattern as above
