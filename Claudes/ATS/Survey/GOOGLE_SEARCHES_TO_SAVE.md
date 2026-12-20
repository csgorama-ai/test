# Google searches to save (job sources for Breezy HR, Teamtailor, Zoho Recruit)

These ATS have no central job search and search engines block automated searching, so jobs come from Google
pages you save. For each line: run it on Google, then **Cmd+S** (Webpage, Complete or HTML) into
`/Volumes/Seagate/Claudes/ATS/Survey/saved_searches/` (Cmd+Shift+G in the save dialog, paste the path).
Page 2 is worth saving too. File names do not matter. Then run:

    cd /Volumes/Seagate/Claudes/ATS && zsh Survey/apply_from_saved_pages.sh

That reads the pages, applies to every job whose title matches your keywords (config/search_terms.json), skips
captcha forms, and sends an ntfy summary.

## Breezy HR (0% captcha in the survey)
    site:breezy.hr "Program Manager" India
    site:breezy.hr "Delivery Manager"
    site:breezy.hr "Project Manager" remote
    site:breezy.hr ("Head of Delivery" OR "Delivery Director" OR "Director of Delivery")
    site:breezy.hr ("Technical Program Manager" OR "Engineering Manager")

## Teamtailor (0% captcha in the survey)
    site:teamtailor.com/jobs "Program Manager"
    site:teamtailor.com/jobs "Delivery Manager"
    site:teamtailor.com/jobs "Project Manager" India
    site:teamtailor.com/jobs ("Head of Delivery" OR "Delivery Director" OR "Operations Manager")

## Zoho Recruit (about 1 in 3 employers without captcha; captcha forms are skipped)
    site:zohorecruit.com "Program Manager"
    site:zohorecruit.in "Program Manager"
    site:zohorecruit.com "Delivery Manager"
    site:zohorecruit.com "Project Manager" India
    site:zohorecruit.in ("Delivery Manager" OR "Project Manager" OR "Operations Manager")
