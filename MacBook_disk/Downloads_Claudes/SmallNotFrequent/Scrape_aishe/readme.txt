AISHE College Directory Scraper
================================

What it does
------------
scrape_aishe_colleges.py loads the AISHE Higher Education Institution Directory in a
headless browser, captures the same JSON the site uses for the college list
(getCollegeList from pdf.aishe.nic.in), and stores institutions in SQLite.

Every normal run resumes where the last run stopped. Progress (next list index) is
stored inside the database. Re-runs do not re-open the browser unless the cache is
missing or you pass --refresh.

Entry page (default):
https://dashboard.aishe.gov.in/hedirectory/#/hedirectory/collegeDetails/C/1

Why Playwright
--------------
The API uses client-side encrypted query parameters. Using the real browser avoids
reimplementing that encryption.

Setup (one time per machine)
-----------------------------
  pip install -r requirements.txt
  python -m playwright install chromium

Run
---
  python scrape_aishe_colleges.py

  First run: opens the browser once and saves aishe_college_list.cache.json.
  Later runs: read the cache only (fast); insert the next batch into the database.

Resume behaviour
----------------
  Yes — each run continues from the saved list index in scrape_meta (table
  scrape_meta, key next_index). No extra flags are required.

  Duplicate AISHE codes are ignored (PRIMARY KEY on aishe_code).

Options
-------
  --batch N       Colleges to process this run (default 100)
  --max-rows N    Stop after N list positions processed (default 100; 0 = no limit)
  --refresh       Re-download the list via browser and update the cache
  --reset         Delete the database and start from index 0
  --db PATH       SQLite file path (default aishe_colleges.db)

Files
-----
  aishe_colleges.db               SQLite output
  aishe_college_list.cache.json   full API list (avoids repeated browser runs)

Database
--------
  Table: colleges
    aishe_code (primary key)
    name, state, district, web_url, year_of_establishment, location
    college_type, management
    affiliated_institution_type   (institution type, e.g. Affiliated College)
    university_name
    affiliated_university_id      (parent university AISHE id, e.g. U-0509)
    university_type
    scraped_at

  Example query:
    sqlite3 aishe_colleges.db "SELECT aishe_code, name, state FROM colleges LIMIT 10;"

  Export to CSV (optional):
    sqlite3 -header -csv aishe_colleges.db "SELECT * FROM colleges;" > export.csv

  Table: college_generic_emails
    Generic addresses per college from web_url domain:
      placement@domain, tpo@domain, registrar@domain, vc@domain,
      director@domain, principal@domain, admin@domain, info@domain

    Columns:
      email               full address
      validation_result   set by your validate tool (e.g. valid, invalid)
      validated_at        when validated
      is_sent             0 or 1
      sent_at             when email was sent
      delivery_result     success or bounce (after send)

    Populate emails:
      python populate_generic_emails.py

    Example — record validation result:
      UPDATE college_generic_emails
      SET validation_result = 'valid',
          validated_at = datetime('now'),
          updated_at = datetime('now')
      WHERE email = 'registrar@example.ac.in';

    Example — record send + delivery:
      UPDATE college_generic_emails
      SET is_sent = 1,
          sent_at = datetime('now'),
          delivery_result = 'success',
          updated_at = datetime('now')
      WHERE email = 'registrar@example.ac.in';

Changing row count or URL
-------------------------
  python scrape_aishe_colleges.py --max-rows 500 --batch 50
  python scrape_aishe_colleges.py --max-rows 0          # entire cached list

Or edit defaults in scrape_aishe_colleges.py (MAX_ROWS, BATCH_SIZE, START_URL).

Legacy
------
  If you used the older CSV workflow, the script migrates next_index from
  aishe_scrape.state.json or row count from aishe_colleges.csv on first DB run.
