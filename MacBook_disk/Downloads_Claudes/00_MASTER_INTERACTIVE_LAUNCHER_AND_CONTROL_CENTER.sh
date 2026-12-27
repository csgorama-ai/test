#!/bin/bash
# Auto-generated Mac launcher from 00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat
set +e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_NAME="$(basename "$0" .sh)"
ROOT="/Users/sandeepjain/Downloads/Claudes"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PYTHON="$ROOT/.venv/bin/python"
  else
    PYTHON="python3"
  fi
fi
TMPDIR="${TMPDIR:-/tmp}"


# --- label:MAIN_MENU ---
clear
echo "========================================================================================="
echo "                   MASTER AUTOMATION LAUNCHER - MAIN MENU"
echo "========================================================================================="
echo
echo "  [1] Dashboards & Analytics"
echo "  [2] International Govt Job Sponsors (Populators & Website Scrapers)"
echo "  [3] India Company, College & Faculty Scrapers & Campaigns"
echo "  [4] Regional Company Scrapers (Gulf, PK, LK, BD, NP, ID)"
echo "  [5] WhatsApp, RCS, SMS & Brevo Campaigns"
echo "  [6] India IAS & Govt Officer Outreach"
echo "  [7] LinkedIn & Social Media Automation"
echo "  [8] CA, Partnership & Internship Management"
echo
echo "  [0] Exit"
echo
echo "========================================================================================="
MAIN_CHOICE=""
read -r -p "Select a Category (1-8, 0 to exit): " MAIN_CHOICE

if [[ "${MAIN_CHOICE}" == "1" ]]; then
  true  # goto CAT_1
fi
if [[ "${MAIN_CHOICE}" == "2" ]]; then
  true  # goto CAT_2
fi
if [[ "${MAIN_CHOICE}" == "3" ]]; then
  true  # goto CAT_3
fi
if [[ "${MAIN_CHOICE}" == "4" ]]; then
  true  # goto CAT_4
fi
if [[ "${MAIN_CHOICE}" == "5" ]]; then
  true  # goto CAT_5
fi
if [[ "${MAIN_CHOICE}" == "6" ]]; then
  true  # goto CAT_6
fi
if [[ "${MAIN_CHOICE}" == "7" ]]; then
  true  # goto CAT_7
fi
if [[ "${MAIN_CHOICE}" == "8" ]]; then
  true  # goto CAT_8
fi
# BAT: if "${MAIN_CHOICE}"=="0" exit /b 0

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto MAIN_MENU


# =========================================================================================
# CATEGORY 1: DASHBOARDS & ANALYTICS
# =========================================================================================
# --- label:CAT_1 ---
clear
echo "========================================================================================="
echo "                   [1] DASHBOARDS & ANALYTICS MENU"
echo "========================================================================================="
echo
echo "  1. View Global Scraper Status Dashboard"
echo "  2. View Staffing USA Pipeline Analytics"
echo "  3. Generate WhatsApp Excel Delivery Report"
echo "  4. Check Brevo Accounts Daily Usage Status"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C1_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C1_CHOICE

if [[ "${C1_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C1_CHOICE}"=="0" exit /b 0
if [[ "${C1_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/00_View_Global_Scraper_Status_Dashboard.sh"
  # goto CAT_1
fi
if [[ "${C1_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/02_View_Staffing_USA_Pipeline_Status_and_Analytics.sh"
  # goto CAT_1
fi
if [[ "${C1_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Generate_Excel_Delivery_Report.sh"
  # goto CAT_1
fi
if [[ "${C1_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Brevo/Check_Brevo_Usage.sh"
  # goto CAT_1
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_1


# =========================================================================================
# =========================================================================================
# =========================================================================================
# =========================================================================================
# CATEGORY 2: INTERNATIONAL GOVT JOB SPONSORS (POPULATORS & SCRAPERS)
# =========================================================================================
# --- label:CAT_2 ---
clear
echo "========================================================================================="
echo "      [2] INTERNATIONAL GOVT JOB SPONSORS (POPULATORS & WEBSITE SCRAPERS)"
echo "========================================================================================="
echo
echo "  [M] RUN MASTER POPULATOR FOR ALL 22 COUNTRIES (AUTOMATED POPULATION)"
echo "  [C] RUN MASTER CAREERS ENRICHER (SCANS EXISTING SITES FOR ATS/JOB LINKS)"
echo
echo "  1. Database Populators (Employer Lists)"
echo "  2. Website & Email Scrapers (Playwright Enrichment)"
echo "  3. Campaigns & Outreach"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2_CHOICE=""
read -r -p "Select an option (1-3, M for Master, C for Careers, B to go back, 0 to exit): " C2_CHOICE

if [[ "${C2_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C2_CHOICE}"=="0" exit /b 0
if [[ "${C2_CHOICE}" == "M" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/00_MASTER_POPULATE_ALL_COUNTRIES.sh"
  # goto CAT_2
fi
if [[ "${C2_CHOICE}" == "C" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/00_MASTER_ENRICH_CAREERS_ALL_COUNTRIES.sh"
  # goto CAT_2
fi
if [[ "${C2_CHOICE}" == "1" ]]; then
  true  # goto CAT_2_POP_MENU
fi
if [[ "${C2_CHOICE}" == "2" ]]; then
  true  # goto CAT_2_SCRAPE_MENU
fi
if [[ "${C2_CHOICE}" == "3" ]]; then
  true  # goto CAT_2_CAMP_MENU
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2


# =========================================================================================
# CATEGORY 2 SUBMENU: DATABASE POPULATORS
# =========================================================================================
# --- label:CAT_2_POP_MENU ---
clear
echo "========================================================================================="
echo "      [2.A] DATABASE POPULATORS (EMPLOYER LISTS)"
echo "========================================================================================="
echo
echo "  1. Populate Databases: Countries A - H  (AU, AT, BE, CA, CZ, FI, FR, DE)"
echo "  2. Populate Databases: Countries I - M  (IE, IT, NL)"
echo "  3. Populate Databases: Countries N - R  (NZ, NO, PL, PT, RO)"
echo "  4. Populate Databases: Countries S - Z  (SG, ES, SE, CH, UK, US)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2POP_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C2POP_CHOICE

if [[ "${C2POP_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2POP_CHOICE}"=="0" exit /b 0
if [[ "${C2POP_CHOICE}" == "1" ]]; then
  true  # goto CAT_2_AH
fi
if [[ "${C2POP_CHOICE}" == "2" ]]; then
  true  # goto CAT_2_IM
fi
if [[ "${C2POP_CHOICE}" == "3" ]]; then
  true  # goto CAT_2_NR
fi
if [[ "${C2POP_CHOICE}" == "4" ]]; then
  true  # goto CAT_2_SZ
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2_POP_MENU


# =========================================================================================
# CATEGORY 2 SUBMENU: WEBSITE ^& EMAIL SCRAPERS
# =========================================================================================
# --- label:CAT_2_SCRAPE_MENU ---
clear
echo "========================================================================================="
echo "      [2.B] WEBSITE & EMAIL SCRAPERS (PLAYWRIGHT ENRICHMENT)"
echo "========================================================================================="
echo
echo "  1. Scrape Websites & Emails: Countries A - H"
echo "  2. Scrape Websites & Emails: Countries I - M"
echo "  3. Scrape Websites & Emails: Countries N - R"
echo "  4. Scrape Websites & Emails: Countries S - Z"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SCRAPE_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C2SCRAPE_CHOICE

if [[ "${C2SCRAPE_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SCRAPE_CHOICE}"=="0" exit /b 0
if [[ "${C2SCRAPE_CHOICE}" == "1" ]]; then
  true  # goto CAT_2_SCRAPE_AH
fi
if [[ "${C2SCRAPE_CHOICE}" == "2" ]]; then
  true  # goto CAT_2_SCRAPE_IM
fi
if [[ "${C2SCRAPE_CHOICE}" == "3" ]]; then
  true  # goto CAT_2_SCRAPE_NR
fi
if [[ "${C2SCRAPE_CHOICE}" == "4" ]]; then
  true  # goto CAT_2_SCRAPE_SZ
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2_SCRAPE_MENU


# =========================================================================================
# CATEGORY 2 SUBMENU: CAMPAIGNS ^& OUTREACH
# =========================================================================================
# --- label:CAT_2_CAMP_MENU ---
clear
echo "========================================================================================="
echo "      [2.C] CAMPAIGNS & OUTREACH"
echo "========================================================================================="
echo
echo "  1. Staffing USA & Global CV Outreach"
echo "  2. International Job Email Sender Campaigns (US, UK, Netherlands)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2CAMP_CHOICE=""
read -r -p "Select an option (1-2, B to go back, 0 to exit): " C2CAMP_CHOICE

if [[ "${C2CAMP_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2CAMP_CHOICE}"=="0" exit /b 0
if [[ "${C2CAMP_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/01_Send_Staffing_USA_and_Global_CV_Outreach.sh"
  # goto CAT_2_CAMP_MENU
fi
if [[ "${C2CAMP_CHOICE}" == "2" ]]; then
  true  # goto CAT_2_SENDER
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2_CAMP_MENU


# =========================================================================================
# CATEGORY 2.1: POPULATE COUNTRIES A - H
# =========================================================================================
# --- label:CAT_2_AH ---
clear
echo "========================================================================================="
echo "      [2.1] POPULATE DATABASES: COUNTRIES A - H"
echo "========================================================================================="
echo
echo "  1. Australia Visa Sponsors (GovData_Australia_Sponsors)"
echo "  2. Austria Rot-Weiss-Rot Sponsors (GovData_Austria_Sponsors)"
echo "  3. Belgium Work Permit Sponsors (GovData_Belgium_Sponsors)"
echo "  4. Canada LMIA Employers (GovData_Canada_LMIA)"
echo "  5. Czechia Employee Card Sponsors (GovData_Czechia_Sponsors)"
echo "  6. Finland Migri Sponsors (GovData_Finland_Sponsors)"
echo "  7. France Passeport Talent Sponsors (GovData_France_Sponsors)"
echo "  8. Germany Skilled Worker Sponsors (GovData_Germany_Sponsors)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2AH_CHOICE=""
read -r -p "Select an option (1-8, B to go back, 0 to exit): " C2AH_CHOICE

if [[ "${C2AH_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2AH_CHOICE}"=="0" exit /b 0
# BAT: if "${C2AH_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/01_Populate_Australia_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/01_Populate_Austria_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/01_Populate_Belgium_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/01_Populate_Canada_LMIA.bat"
# BAT: if "${C2AH_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/01_Populate_Czechia_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/01_Populate_Finland_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/01_Populate_France_Sponsors.bat"
# BAT: if "${C2AH_CHOICE}"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/01_Populate_Germany_Sponsors.bat"

# goto CAT_2_AH


# =========================================================================================
# CATEGORY 2.2: POPULATE COUNTRIES I - M
# =========================================================================================
# --- label:CAT_2_IM ---
clear
echo "========================================================================================="
echo "      [2.2] POPULATE DATABASES: COUNTRIES I - M"
echo "========================================================================================="
echo
echo "  1. Ireland DETE Permit Sponsors (GovData_Ireland_DETE)"
echo "  2. Italy Decreto Flussi Sponsors (GovData_Italy_Sponsors)"
echo "  3. Netherlands IND Recognised Sponsors (GovData_Netherlands_IND)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2IM_CHOICE=""
read -r -p "Select an option (1-3, B to go back, 0 to exit): " C2IM_CHOICE

if [[ "${C2IM_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2IM_CHOICE}"=="0" exit /b 0
# BAT: if "${C2IM_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/01_Populate_Ireland_DETE.bat"
# BAT: if "${C2IM_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/01_Populate_Italy_Sponsors.bat"
# BAT: if "${C2IM_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/01_Populate_Netherlands_IND.bat"

# goto CAT_2_IM


# =========================================================================================
# CATEGORY 2.3: POPULATE COUNTRIES N - R
# =========================================================================================
# --- label:CAT_2_NR ---
clear
echo "========================================================================================="
echo "      [2.3] POPULATE DATABASES: COUNTRIES N - R"
echo "========================================================================================="
echo
echo "  1. New Zealand Accredited Sponsors (GovData_NewZealand_Sponsors)"
echo "  2. Norway Govt Registered Sponsors (GovData_Norway_Sponsors)"
echo "  3. Poland Work Permit Employers (GovData_Poland_WorkPermits)"
echo "  4. Portugal Tech Visa Sponsors (GovData_Portugal_Sponsors)"
echo "  5. Romania IGI Work Permit Sponsors (GovData_Romania_Sponsors)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2NR_CHOICE=""
read -r -p "Select an option (1-5, B to go back, 0 to exit): " C2NR_CHOICE

if [[ "${C2NR_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2NR_CHOICE}"=="0" exit /b 0
# BAT: if "${C2NR_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/01_Populate_NewZealand_Sponsors.bat"
# BAT: if "${C2NR_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/01_Populate_Norway_Sponsors.bat"
# BAT: if "${C2NR_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/01_Populate_Poland_Work_Permits.bat"
# BAT: if "${C2NR_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/01_Populate_Portugal_Sponsors.bat"
# BAT: if "${C2NR_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/01_Populate_Romania_Sponsors.bat"

# goto CAT_2_NR


# =========================================================================================
# CATEGORY 2.4: POPULATE COUNTRIES S - Z
# =========================================================================================
# --- label:CAT_2_SZ ---
clear
echo "========================================================================================="
echo "      [2.4] POPULATE DATABASES: COUNTRIES S - Z"
echo "========================================================================================="
echo
echo "  1. Singapore MOM Visa Sponsors (GovData_Singapore_MOM)"
echo "  2. Spain UGE FastTrack Sponsors (GovData_Spain_Sponsors)"
echo "  3. Sweden JobTech Sponsors (GovData_Sweden_Sponsors)"
echo "  4. Switzerland SEM Work Permit Sponsors (GovData_Switzerland_Sponsors)"
echo "  5. UK Licensed Sponsors (GovData_UK_Sponsors)"
echo "  6. US H1B Visa Sponsors (GovData_US_H1B)"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SZ_CHOICE=""
read -r -p "Select an option (1-6, B to go back, 0 to exit): " C2SZ_CHOICE

if [[ "${C2SZ_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SZ_CHOICE}"=="0" exit /b 0
# BAT: if "${C2SZ_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/01_Populate_Singapore_MOM.bat"
# BAT: if "${C2SZ_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/01_Populate_Spain_Sponsors.bat"
# BAT: if "${C2SZ_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/01_Populate_Sweden_Sponsors.bat"
# BAT: if "${C2SZ_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/01_Populate_Switzerland_Sponsors.bat"
# BAT: if "${C2SZ_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/01_Populate_UK_Sponsors.bat"
# BAT: if "${C2SZ_CHOICE}"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/01_Populate_US_H1B.bat"

# goto CAT_2_SZ


# =========================================================================================
# CATEGORY 2.4: SCRAPE WEBSITES & EMAILS - COUNTRIES A - H
# =========================================================================================
# --- label:CAT_2_SCRAPE_AH ---
clear
echo "========================================================================================="
echo "      [2.4] SCRAPE WEBSITES & EMAILS: COUNTRIES A - H"
echo "========================================================================================="
echo
echo "  1. Scrape Australia Websites & Emails"
echo "  2. Scrape Austria Websites & Emails"
echo "  3. Scrape Belgium Websites & Emails"
echo "  4. Scrape Canada Websites & Emails"
echo "  5. Scrape Czechia Websites & Emails"
echo "  6. Scrape Finland Websites & Emails"
echo "  7. Scrape France Websites & Emails"
echo "  8. Scrape Germany Websites & Emails"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SAH_CHOICE=""
read -r -p "Select an option (1-8, B to go back, 0 to exit): " C2SAH_CHOICE

if [[ "${C2SAH_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SAH_CHOICE}"=="0" exit /b 0
# BAT: if "${C2SAH_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/02_Enrich_Australia_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/02_Enrich_Austria_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/02_Enrich_Belgium_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/02_Enrich_Canada_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/02_Enrich_Czechia_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/02_Enrich_Finland_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/02_Enrich_France_Websites_and_Emails.bat"
# BAT: if "${C2SAH_CHOICE}"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/02_Enrich_Germany_Websites_and_Emails.bat"

# goto CAT_2_SCRAPE_AH


# =========================================================================================
# CATEGORY 2.5: SCRAPE WEBSITES & EMAILS - COUNTRIES I - M
# =========================================================================================
# --- label:CAT_2_SCRAPE_IM ---
clear
echo "========================================================================================="
echo "      [2.5] SCRAPE WEBSITES & EMAILS: COUNTRIES I - M"
echo "========================================================================================="
echo
echo "  1. Scrape Ireland Websites & Emails"
echo "  2. Scrape Italy Websites & Emails"
echo "  3. Scrape Netherlands Websites & Emails"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SIM_CHOICE=""
read -r -p "Select an option (1-3, B to go back, 0 to exit): " C2SIM_CHOICE

if [[ "${C2SIM_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SIM_CHOICE}"=="0" exit /b 0
# BAT: if "${C2SIM_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/02_Enrich_Ireland_Websites_and_Emails.bat"
# BAT: if "${C2SIM_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/02_Enrich_Italy_Websites_and_Emails.bat"
# BAT: if "${C2SIM_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/02_Enrich_Netherlands_Websites_and_Emails.bat"

# goto CAT_2_SCRAPE_IM


# =========================================================================================
# CATEGORY 2.6: SCRAPE WEBSITES & EMAILS - COUNTRIES N - R
# =========================================================================================
# --- label:CAT_2_SCRAPE_NR ---
clear
echo "========================================================================================="
echo "      [2.6] SCRAPE WEBSITES & EMAILS: COUNTRIES N - R"
echo "========================================================================================="
echo
echo "  1. Scrape New Zealand Websites & Emails"
echo "  2. Scrape Norway Websites & Emails"
echo "  3. Scrape Poland Websites & Emails"
echo "  4. Scrape Portugal Websites & Emails"
echo "  5. Scrape Romania Websites & Emails"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SNR_CHOICE=""
read -r -p "Select an option (1-5, B to go back, 0 to exit): " C2SNR_CHOICE

if [[ "${C2SNR_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SNR_CHOICE}"=="0" exit /b 0
# BAT: if "${C2SNR_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/02_Enrich_NewZealand_Websites_and_Emails.bat"
# BAT: if "${C2SNR_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/02_Enrich_Norway_Websites_and_Emails.bat"
# BAT: if "${C2SNR_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/02_Enrich_Poland_Websites_and_Emails.bat"
# BAT: if "${C2SNR_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/02_Enrich_Portugal_Websites_and_Emails.bat"
# BAT: if "${C2SNR_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/02_Enrich_Romania_Websites_and_Emails.bat"

# goto CAT_2_SCRAPE_NR


# =========================================================================================
# CATEGORY 2.7: SCRAPE WEBSITES & EMAILS - COUNTRIES S - Z
# =========================================================================================
# --- label:CAT_2_SCRAPE_SZ ---
clear
echo "========================================================================================="
echo "      [2.7] SCRAPE WEBSITES & EMAILS: COUNTRIES S - Z"
echo "========================================================================================="
echo
echo "  1. Singapore MOM Visa Sponsors Email Enricher"
echo "  2. Scrape Spain Websites & Emails"
echo "  3. Scrape Sweden Websites & Emails"
echo "  4. Scrape Switzerland Websites & Emails"
echo "  5. Scrape UK Websites & Emails"
echo "  6. Scrape US H1B Websites & Emails"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2SSZ_CHOICE=""
read -r -p "Select an option (1-6, B to go back, 0 to exit): " C2SSZ_CHOICE

if [[ "${C2SSZ_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2SSZ_CHOICE}"=="0" exit /b 0
# BAT: if "${C2SSZ_CHOICE}"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/02_Enrich_Singapore_Websites_and_Emails.bat"
# BAT: if "${C2SSZ_CHOICE}"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/02_Enrich_Spain_Websites_and_Emails.bat"
# BAT: if "${C2SSZ_CHOICE}"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/02_Enrich_Sweden_Websites_and_Emails.bat"
# BAT: if "${C2SSZ_CHOICE}"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/02_Enrich_Switzerland_Websites_and_Emails.bat"
# BAT: if "${C2SSZ_CHOICE}"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/02_Enrich_UK_Websites_and_Emails.bat"
# BAT: if "${C2SSZ_CHOICE}"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/02_Enrich_US_Websites_and_Emails.bat"

# goto CAT_2_SCRAPE_SZ

# CATEGORY 2.8: INTERNATIONAL JOBS BREVO EMAIL CAMPAIGNS (3RD LEVEL SUB-MENU)
# =========================================================================================
# --- label:CAT_2_SENDER ---
clear
echo "========================================================================================="
echo "      [2.8] INTERNATIONAL GOVT JOB SPONSOR BREVO EMAIL CAMPAIGNS"
echo "========================================================================================="
echo
echo "  1. Send US H1B Visa Sponsors Outreach Emails via Brevo"
echo "  2. Send UK Licensed Sponsors Outreach Emails via Brevo"
echo "  3. Send Netherlands IND Sponsors Outreach Emails via Brevo"
echo
echo "  [B] Back to Sponsors Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C2S_CHOICE=""
read -r -p "Select an option (1-3, B to go back, 0 to exit): " C2S_CHOICE

if [[ "${C2S_CHOICE}" == "B" ]]; then
  true  # goto CAT_2
fi
# BAT: if "${C2S_CHOICE}"=="0" exit /b 0
if [[ "${C2S_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/03_US_H1B_Visa_Sponsors_Government/03_Send_US_H1B_Sponsors_Outreach_Emails_Brevo.sh"
  # goto CAT_2_SENDER
fi
if [[ "${C2S_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/02_UK_Licensed_Sponsors_Government/03_Send_UK_Sponsors_Outreach_Emails_Brevo.sh"
  # goto CAT_2_SENDER
fi
if [[ "${C2S_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/06_Netherlands_IND_Recognised_Sponsors_Government/03_Send_Netherlands_IND_Sponsors_Outreach_Emails_Brevo.sh"
  # goto CAT_2_SENDER
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2_SENDER

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_2


# =========================================================================================
# CATEGORY 3: INDIA COMPANY, COLLEGE & FACULTY
# =========================================================================================
# --- label:CAT_3 ---
clear
echo "========================================================================================="
echo "                   [3] INDIA COMPANY, COLLEGE & FACULTY SCRAPERS & CAMPAIGNS"
echo "========================================================================================="
echo
echo "  1. Company Scrapers & Campaigns (India)"
echo "  2. College & Faculty Scrapers & Campaigns (India)"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C3_CHOICE=""
read -r -p "Select an option (1-2, B to go back, 0 to exit): " C3_CHOICE

if [[ "${C3_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C3_CHOICE}"=="0" exit /b 0
if [[ "${C3_CHOICE}" == "1" ]]; then
  true  # goto CAT_3_COMPANY
fi
if [[ "${C3_CHOICE}" == "2" ]]; then
  true  # goto CAT_3_COLLEGE
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_3


# =========================================================================================
# CATEGORY 3 SUBMENU: COMPANY SCRAPERS & CAMPAIGNS
# =========================================================================================
# --- label:CAT_3_COMPANY ---
clear
echo "========================================================================================="
echo "                   [3.A] INDIA COMPANY SCRAPERS & CAMPAIGNS"
echo "========================================================================================="
echo
echo "  1. Scrape India Company Websites (Google Search)"
echo "  2. Scrape India Company Contact Emails"
echo "  3. Scrape Naukri India Company Contact Emails"
echo "  4. Run Nasscom IT Companies Scraper & Campaign"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C3COMP_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C3COMP_CHOICE

if [[ "${C3COMP_CHOICE}" == "B" ]]; then
  true  # goto CAT_3
fi
# BAT: if "${C3COMP_CHOICE}"=="0" exit /b 0
if [[ "${C3COMP_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/01_Scrape_India_Company_Websites_via_Google_Search.sh"
  # goto CAT_3_COMPANY
fi
if [[ "${C3COMP_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/03_Scrape_India_Company_Contact_Emails.sh"
  # goto CAT_3_COMPANY
fi
if [[ "${C3COMP_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/07_Scrape_Naukri_Company_Contact_Emails.sh"
  # goto CAT_3_COMPANY
fi
if [[ "${C3COMP_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/NasscomScraper/batch/run_scraper.sh"
  # goto CAT_3_COMPANY
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_3_COMPANY


# =========================================================================================
# CATEGORY 3 SUBMENU: COLLEGE & FACULTY SCRAPERS & CAMPAIGNS
# =========================================================================================
# --- label:CAT_3_COLLEGE ---
clear
echo "========================================================================================="
echo "                   [3.B] INDIA COLLEGE & FACULTY SCRAPERS & CAMPAIGNS"
echo "========================================================================================="
echo
echo "  1. Scrape College Emails (India)"
echo "  2. Scrape Faculty Emails (India)"
echo "  3. Send College & Faculty Campaign Emails via Brevo (580 Daily)"
echo "  4. Dry-Run College & Faculty Campaign Emails"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C3COLL_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C3COLL_CHOICE

if [[ "${C3COLL_CHOICE}" == "B" ]]; then
  true  # goto CAT_3
fi
# BAT: if "${C3COLL_CHOICE}"=="0" exit /b 0
if [[ "${C3COLL_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/01_Scrape_College_Emails_India.sh"
  # goto CAT_3_COLLEGE
fi
if [[ "${C3COLL_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/02_Scrape_Faculty_Emails_India.sh"
  # goto CAT_3_COLLEGE
fi
if [[ "${C3COLL_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/03_Send_College_Faculty_Campaign_Emails_Brevo.sh"
  # goto CAT_3_COLLEGE
fi
if [[ "${C3COLL_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/04_Dry_Run_College_Faculty_Campaign_Emails.sh"
  # goto CAT_3_COLLEGE
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_3_COLLEGE


# =========================================================================================
# CATEGORY 4: REGIONAL COMPANY SCRAPERS
# =========================================================================================
# --- label:CAT_4 ---
clear
echo "========================================================================================="
echo "                   [4] REGIONAL COMPANY & COLLEGE SCRAPERS (GULF, PK, LK, BD, NP, ID)"
echo "========================================================================================="
echo
echo "  1. NaukriGulf Company & Email Scraper"
echo "  2. Pakistan Company Email Scraper"
echo "  3. Pakistan College Email Scraper (15 workers)"
echo "  4. Sri Lanka Company Email Scraper"
echo "  5. Bangladesh Company Email Scraper"
echo "  6. Bangladesh College Email Scraper (15 workers)"
echo "  7. Nepal Company Email Scraper"
echo "  8. Indonesia Company Email Scraper"
echo "  9. Indonesia College Email Scraper (15 workers)"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C4_CHOICE=""
read -r -p "Select an option (1-9, B to go back, 0 to exit): " C4_CHOICE

if [[ "${C4_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C4_CHOICE}"=="0" exit /b 0
if [[ "${C4_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/03_Gulf_Company_and_NaukriGulf_Scrapers/03_NaukriGulf_Scrape_Emails.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/04_Pakistan_Company_Database_Scrapers/03_Scrape_Emails_Pakistan.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/05_Pakistan_College_Database_Scrapers/01_Scrape_College_Emails_Pakistan.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/05_SriLanka_Company_Database_Scrapers/03_Scrape_Emails_SriLanka.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "5" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/06_Bangladesh_Company_Database_Scrapers/03_Scrape_Emails_Bangladesh.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "6" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/07_Bangladesh_College_Database_Scrapers/01_Scrape_College_Emails_Bangladesh.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "7" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/07_Nepal_Company_Database_Scrapers/03_Scrape_Emails_Nepal.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "8" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/08_Indonesia_Company_Database_Scrapers/03_Scrape_Emails_Indonesia.sh"
  # goto CAT_4
fi
if [[ "${C4_CHOICE}" == "9" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/09_Indonesia_College_Database_Scrapers/01_Scrape_College_Emails_Indonesia.sh"
  # goto CAT_4
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_4


# =========================================================================================
# CATEGORY 5: WHATSAPP, RCS, SMS & BREVO CAMPAIGNS
# =========================================================================================
# --- label:CAT_5 ---
clear
echo "========================================================================================="
echo "                   [5] WHATSAPP, RCS, SMS & BREVO CAMPAIGNS"
echo "========================================================================================="
echo
echo "  1. Send Messages via WhatsApp"
echo "  2. Send Campaign Emails via Brevo (PlacementHub)"
echo "  3. WhatsApp Campaign Dry Run Sender"
echo "  4. Send SMS via Google Messages (8275472153)"
echo "  5. Send IIC RCS Messages (7249072620)"
echo "  6. Open Google Messages Browser Profile"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C5_CHOICE=""
read -r -p "Select an option (1-6, B to go back, 0 to exit): " C5_CHOICE

if [[ "${C5_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C5_CHOICE}"=="0" exit /b 0
if [[ "${C5_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Send_Messages_Via_WhatsApp.sh"
  # goto CAT_5
fi
if [[ "${C5_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Send_Campaign_Emails_Via_Brevo.sh"
  # goto CAT_5
fi
if [[ "${C5_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Dry_Run_Sender.sh"
  # goto CAT_5
fi
if [[ "${C5_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/8275472153/Send_Messages_Via_SMS_Google_Messages.sh"
  # goto CAT_5
fi
if [[ "${C5_CHOICE}" == "5" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/7249072620/Send_IIC_RCS_Messages.sh"
  # goto CAT_5
fi
if [[ "${C5_CHOICE}" == "6" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/8275472153/Open_Google_Messages_Browser_Profile_8275472153.sh"
  # goto CAT_5
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_5


# =========================================================================================
# CATEGORY 6: INDIA IAS & GOVT OFFICER OUTREACH
# =========================================================================================
# --- label:CAT_6 ---
clear
echo "========================================================================================="
echo "                   [6] INDIA IAS & GOVT OFFICER OUTREACH"
echo "========================================================================================="
echo
echo "  1. Launch India Govt Project Main Menu"
echo "  2. Scrape Ministry Officer Contacts"
echo "  3. Scrape State Officer Contacts"
echo "  4. Send Govt Officer Outreach Emails via Brevo"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C6_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C6_CHOICE

if [[ "${C6_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C6_CHOICE}"=="0" exit /b 0
if [[ "${C6_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/00_launch_india_govt_project_menu.sh"
  # goto CAT_6
fi
if [[ "${C6_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/scrape_india_govt_ministry_officer_contacts.sh"
  # goto CAT_6
fi
if [[ "${C6_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/scrape_india_govt_state_officer_contacts.sh"
  # goto CAT_6
fi
if [[ "${C6_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/send_govt_officer_outreach_emails_brevo.sh"
  # goto CAT_6
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_6


# =========================================================================================
# CATEGORY 7: LINKEDIN & SOCIAL MEDIA AUTOMATION
# =========================================================================================
# --- label:CAT_7 ---
clear
echo "========================================================================================="
echo "                   [7] LINKEDIN & SOCIAL MEDIA AUTOMATION"
echo "========================================================================================="
echo
echo "  1. LinkedIn International Interactive Menu"
echo "  2. LinkedIn International Full Automation Pipeline"
echo "  3. Run LinkedIn Suite Automation"
echo "  4. Run Instagram Colleges Scraper"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C7_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C7_CHOICE

if [[ "${C7_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C7_CHOICE}"=="0" exit /b 0
if [[ "${C7_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/05_LinkedIn_International_Candidates_Scraper/01_Run_LinkedIn_International_Interactive_Menu.sh"
  # goto CAT_7
fi
if [[ "${C7_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/05_LinkedIn_International_Candidates_Scraper/02_Run_LinkedIn_International_Full_Automation_Pipeline.sh"
  # goto CAT_7
fi
if [[ "${C7_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts/Zlinkedin_suite.sh"
  # goto CAT_7
fi
if [[ "${C7_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts/Run_Instagram_Colleges.sh"
  # goto CAT_7
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_7


# =========================================================================================
# CATEGORY 8: CA, PARTNERSHIP & INTERNSHIP MANAGEMENT
# =========================================================================================
# --- label:CAT_8 ---
clear
echo "========================================================================================="
echo "                   [8] CA, PARTNERSHIP & INTERNSHIP MANAGEMENT"
echo "========================================================================================="
echo
echo "  1. Harvest & Bulk Import CA Contacts"
echo "  2. Send CA Outreach Emails"
echo "  3. Send Partnership Emails"
echo "  4. Run Internship Demo & Workflow"
echo
echo "  [B] Back to Main Menu"
echo "  [0] Exit"
echo
echo "========================================================================================="
C8_CHOICE=""
read -r -p "Select an option (1-4, B to go back, 0 to exit): " C8_CHOICE

if [[ "${C8_CHOICE}" == "B" ]]; then
  true  # goto MAIN_MENU
fi
# BAT: if "${C8_CHOICE}"=="0" exit /b 0
if [[ "${C8_CHOICE}" == "1" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/investment/scripts/run_ca_bulk_import.sh"
  # goto CAT_8
fi
if [[ "${C8_CHOICE}" == "2" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/investment/scripts/send_ca_emails.sh"
  # goto CAT_8
fi
if [[ "${C8_CHOICE}" == "3" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/investment/scripts/send_partnership_emails.sh"
  # goto CAT_8
fi
if [[ "${C8_CHOICE}" == "4" ]]; then
  bash "/Users/sandeepjain/Downloads/Claudes/investment/internship_runner/run_internship_demo.sh"
  # goto CAT_8
fi

echo "Invalid choice. Press any key to try again..."
read -r -p "Press Enter to continue..." _
# goto CAT_8

