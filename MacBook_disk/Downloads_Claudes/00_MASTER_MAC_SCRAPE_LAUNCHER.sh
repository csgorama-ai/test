#!/bin/bash
# Mac launcher for college/company scrape + email projects (CRM + Jobs + Brevo + IASGovt).
# Excludes social media, WhatsApp, Investment, TPO, VIT, ZeroClone, LinkedIn/Instagram suite.

set +e
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi

run_sh() {
  local path="$1"
  if [ ! -f "$path" ]; then
    echo "Missing: $path"
    read -r -p "Press Enter..." _
    return 1
  fi
  bash "$path"
}

main_menu() {
  while true; do
    clear
    echo "========================================================================================="
    echo "           CLAUDES MAC LAUNCHER — scrape websites + emails"
    echo "========================================================================================="
    echo
    echo "  [1] India College Faculty Emails"
    echo
    echo "  [2] India Company / College scrapers & campaigns"
    echo
    echo "  [3] Regional companies + colleges (PK, BD, ID, Gulf, …)"
    echo
    echo "  [4] Dashboards & Analytics"
    echo
    echo "  [5] Brevo usage"
    echo
    echo "  [6] India IAS & Govt Officer Outreach"
    echo
    echo "  [7] Staffing USA / Global IT Outreach"
    echo
    echo "  [8] International Govt Sponsors — websites + emails (UK / US / Europe / …)"
    echo
    echo "  [9] ★ OVERNIGHT unattended — drain all remaining (skip UK/US/India colleges)"
    echo
    echo "  [0] Exit"
    echo
    echo "========================================================================================="
    read -r -p "Select (0-9): " CHOICE
    case "$CHOICE" in
      1) run_sh "$ROOT/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/02_Scrape_Faculty_Emails_India.sh" ;;
      2) menu_india ;;
      3) menu_regional ;;
      4) menu_dashboards ;;
      5) run_sh "$ROOT/Brevo/Check_Brevo_Usage.sh" ;;
      6) menu_ias ;;
      7) menu_staffing ;;
      8) menu_govt ;;
      9) run_overnight ;;
      0) exit 0 ;;
      *) echo "Invalid"; sleep 1 ;;
    esac
  done
}

run_overnight() {
  clear
  echo "========================================================================================="
  echo "  [9] Overnight unattended scrape"
  echo "========================================================================================="
  echo
  echo "  This will run for up to 24 hours with NO Enter prompts."
  echo "  Skips UK, US H-1B, and India college faculty (marked done)."
  echo "  Processes all other Gov + college + company email queues that still have pending."
  echo
  echo "  1. Start overnight now"
  echo "  2. Dry-run (show plan only)"
  echo "  3. Start overnight INCLUDING UK + US"
  echo "  B. Back"
  echo
  read -r -p "Select: " C
  case "$C" in
    1)
      bash "$ROOT/00_OVERNIGHT_UNATTENDED_SCRAPE.sh"
      ;;
    2)
      "$PYTHON" "$ROOT/helper_scripts/overnight_unattended_scrape.py" --dry-run
      read -r -p "Press Enter..." _
      ;;
    3)
      bash "$ROOT/00_OVERNIGHT_UNATTENDED_SCRAPE.sh" --include-done
      ;;
    B|b) return ;;
    *) ;;
  esac
}

menu_dashboards() {
  while true; do
    clear
    echo "[1] Dashboards"
    echo
    echo "  1. Global Scraper Status Dashboard"
    echo
    echo "  2. Staffing USA Pipeline Analytics"
    echo
    echo "  3. Brevo Accounts Daily Usage"
    echo
    echo "  B. Back"
    echo
    read -r -p "Select: " C
    case "$C" in
      1) run_sh "$ROOT/CRM/Launchers/00_View_Global_Scraper_Status_Dashboard.sh" ;;
      2) run_sh "$ROOT/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/02_View_Staffing_USA_Pipeline_Status_and_Analytics.sh" ;;
      3) run_sh "$ROOT/Brevo/Check_Brevo_Usage.sh" ;;
      B|b) return ;;
      *) ;;
    esac
  done
}

menu_govt() {
  # Each option runs the parallel website+email enricher for that country.
  # (Ignore the messy Jobs/Launchers folder listing — these are the real scripts.)
  local J="$ROOT/Jobs"
  while true; do
    clear
    echo "========================================================================================="
    echo "  [8] International Govt Sponsors — scrape websites + contact emails"
    echo "      (parallel workers — same idea as India college faculty scrape)"
    echo "========================================================================================="
    echo
    echo "  Big databases (start here)"
    echo "    1. UK Licensed Sponsors"
    echo "    2. US H-1B Sponsors"
    echo "    3. Netherlands IND"
    echo
    echo "  Europe"
    echo "    4. Germany     5. France      6. Ireland"
    echo "    7. Italy       8. Spain       9. Sweden"
    echo "   10. Switzerland 11. Belgium   12. Austria"
    echo "   13. Finland    14. Norway     15. Poland"
    echo "   16. Portugal   17. Czechia    18. Romania"
    echo
    echo "  Other"
    echo "   19. Canada LMIA   20. Australia   21. Singapore   22. New Zealand"
    echo
    echo "   99. Dashboard (see progress / emails / pending %)"
    echo "    B. Back"
    echo
    echo "========================================================================================="
    read -r -p "Select country: " C
    case "$C" in
      1) run_sh "$J/GovData_UK_Sponsors/02_Enrich_UK_Websites_and_Emails.sh" ;;
      2) run_sh "$J/GovData_US_H1B/02_Enrich_US_Websites_and_Emails.sh" ;;
      3) run_sh "$J/GovData_Netherlands_IND/02_Enrich_Netherlands_Websites_and_Emails.sh" ;;
      4) run_sh "$J/GovData_Germany_Sponsors/02_Enrich_Germany_Websites_and_Emails.sh" ;;
      5) run_sh "$J/GovData_France_Sponsors/02_Enrich_France_Websites_and_Emails.sh" ;;
      6) run_sh "$J/GovData_Ireland_DETE/02_Enrich_Ireland_Websites_and_Emails.sh" ;;
      7) run_sh "$J/GovData_Italy_Sponsors/02_Enrich_Italy_Websites_and_Emails.sh" ;;
      8) run_sh "$J/GovData_Spain_Sponsors/02_Enrich_Spain_Websites_and_Emails.sh" ;;
      9) run_sh "$J/GovData_Sweden_Sponsors/02_Enrich_Sweden_Websites_and_Emails.sh" ;;
      10) run_sh "$J/GovData_Switzerland_Sponsors/02_Enrich_Switzerland_Websites_and_Emails.sh" ;;
      11) run_sh "$J/GovData_Belgium_Sponsors/02_Enrich_Belgium_Websites_and_Emails.sh" ;;
      12) run_sh "$J/GovData_Austria_Sponsors/02_Enrich_Austria_Websites_and_Emails.sh" ;;
      13) run_sh "$J/GovData_Finland_Sponsors/02_Enrich_Finland_Websites_and_Emails.sh" ;;
      14) run_sh "$J/GovData_Norway_Sponsors/02_Enrich_Norway_Websites_and_Emails.sh" ;;
      15) run_sh "$J/GovData_Poland_WorkPermits/02_Enrich_Poland_Websites_and_Emails.sh" ;;
      16) run_sh "$J/GovData_Portugal_Sponsors/02_Enrich_Portugal_Websites_and_Emails.sh" ;;
      17) run_sh "$J/GovData_Czechia_Sponsors/02_Enrich_Czechia_Websites_and_Emails.sh" ;;
      18) run_sh "$J/GovData_Romania_Sponsors/02_Enrich_Romania_Websites_and_Emails.sh" ;;
      19) run_sh "$J/GovData_Canada_LMIA/02_Enrich_Canada_Websites_and_Emails.sh" ;;
      20) run_sh "$J/GovData_Australia_Sponsors/02_Enrich_Australia_Websites_and_Emails.sh" ;;
      21) run_sh "$J/GovData_Singapore_MOM/02_Enrich_Singapore_Websites_and_Emails.sh" ;;
      22) run_sh "$J/GovData_NewZealand_Sponsors/02_Enrich_NewZealand_Websites_and_Emails.sh" ;;
      99) run_sh "$ROOT/CRM/Launchers/00_View_Global_Scraper_Status_Dashboard.sh" ;;
      B|b) return ;;
      *) echo "Invalid"; sleep 1 ;;
    esac
  done
}

menu_india() {
  while true; do
    clear
    echo "[2] India Company / College tools"
    echo
    echo "  1. ★ Scrape faculty emails India  (same as main menu [1])"
    echo
    echo "  2. Scrape India company websites (Google)"
    echo
    echo "  3. Scrape India company contact emails"
    echo
    echo "  4. Scrape college emails India"
    echo
    echo "  5. Nasscom / company launchers folder"
    echo
    echo "  B. Back"
    echo
    read -r -p "Select: " C
    case "$C" in
      1) run_sh "$ROOT/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/02_Scrape_Faculty_Emails_India.sh" ;;
      2) run_sh "$ROOT/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/01_Scrape_India_Company_Websites_via_Google_Search.sh" ;;
      3) run_sh "$ROOT/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/03_Scrape_India_Company_Contact_Emails.sh" ;;
      4) run_sh "$ROOT/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/01_Scrape_College_Emails_India.sh" ;;
      5)
        ls "$ROOT/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers" 2>/dev/null
        ls "$ROOT/CRM/Launchers/02_India_College_Faculty_Database_Scrapers" 2>/dev/null
        read -r -p "Press Enter..." _
        ;;
      B|b) return ;;
      *) ;;
    esac
  done
}

menu_regional() {
  while true; do
    clear
    echo "[3] Regional companies + colleges"
    echo
    echo "  1. Pakistan companies emails"
    echo
    echo "  2. Pakistan colleges emails  (15 workers)"
    echo
    echo "  3. Bangladesh companies emails"
    echo
    echo "  4. Bangladesh colleges emails  (15 workers)"
    echo
    echo "  5. Indonesia companies emails"
    echo
    echo "  6. Indonesia colleges emails  (15 workers)"
    echo
    echo "  7. Gulf / NaukriGulf emails"
    echo
    echo "  8. List CRM/Launchers"
    echo
    echo "  B. Back"
    echo
    read -r -p "Select: " C
    case "$C" in
      1) run_sh "$ROOT/CRM/Launchers/04_Pakistan_Company_Database_Scrapers/03_Scrape_Emails_Pakistan.sh" ;;
      2) run_sh "$ROOT/CRM/Launchers/05_Pakistan_College_Database_Scrapers/01_Scrape_College_Emails_Pakistan.sh" ;;
      3) run_sh "$ROOT/CRM/Launchers/06_Bangladesh_Company_Database_Scrapers/03_Scrape_Emails_Bangladesh.sh" ;;
      4) run_sh "$ROOT/CRM/Launchers/07_Bangladesh_College_Database_Scrapers/01_Scrape_College_Emails_Bangladesh.sh" ;;
      5) run_sh "$ROOT/CRM/Launchers/08_Indonesia_Company_Database_Scrapers/03_Scrape_Emails_Indonesia.sh" ;;
      6) run_sh "$ROOT/CRM/Launchers/09_Indonesia_College_Database_Scrapers/01_Scrape_College_Emails_Indonesia.sh" ;;
      7) run_sh "$ROOT/CRM/Launchers/03_Gulf_Company_and_NaukriGulf_Scrapers/03_NaukriGulf_Scrape_Emails.sh" ;;
      8) ls "$ROOT/CRM/Launchers"; read -r -p "Press Enter..." _ ;;
      B|b) return ;;
      *) ;;
    esac
  done
}

menu_ias() {
  while true; do
    clear
    echo "[6] IAS / Govt"
    echo
    echo "  1. Project menu"
    echo
    echo "  2. Scrape ministry contacts"
    echo
    echo "  3. Scrape state contacts"
    echo
    echo "  B. Back"
    echo
    read -r -p "Select: " C
    case "$C" in
      1) run_sh "$ROOT/IASGovt/batch/00_launch_india_govt_project_menu.sh" ;;
      2) run_sh "$ROOT/IASGovt/batch/scrape_india_govt_ministry_officer_contacts.sh" ;;
      3) run_sh "$ROOT/IASGovt/batch/scrape_india_govt_state_officer_contacts.sh" ;;
      B|b) return ;;
      *) ;;
    esac
  done
}

menu_staffing() {
  while true; do
    clear
    echo "[7] Staffing USA"
    echo
    echo "  1. Send outreach"
    echo
    echo "  2. Pipeline analytics"
    echo
    echo "  B. Back"
    echo
    read -r -p "Select: " C
    case "$C" in
      1) run_sh "$ROOT/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/01_Send_Staffing_USA_and_Global_CV_Outreach.sh" ;;
      2) run_sh "$ROOT/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/02_View_Staffing_USA_Pipeline_Status_and_Analytics.sh" ;;
      B|b) return ;;
      *) ;;
    esac
  done
}

main_menu
