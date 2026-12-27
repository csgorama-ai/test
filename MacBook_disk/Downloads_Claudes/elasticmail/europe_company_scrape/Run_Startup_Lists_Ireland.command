#!/bin/bash
# Startup LIST scrape — Ireland only ("list of startups in Ireland / Dublin / Cork ...",
# Hot 100s, accelerator portfolios, award finalists) -> company websites -> emails.
# Results go into Ireland/data/companies_ireland.db (Ireland GCC sender picks them up).
# Safe to stop and restart. Plug into AC power; lid can stay closed (caffeinate).
cd "$(dirname "$0")" || exit 1
exec ./Run_Startup_Lists_All_Countries.command --countries Ireland "$@"
