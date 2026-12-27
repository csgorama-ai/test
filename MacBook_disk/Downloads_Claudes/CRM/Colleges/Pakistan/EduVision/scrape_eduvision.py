import sys
import os
import re
import asyncio
from urllib.parse import quote_plus
from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeoutError

# Add shared_utils to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from shared_utils import scraper_core
from shared_utils import database_core

COUNTRY = "Pakistan"
SOURCE  = "EduVision"

# All cities from the EduVision dropdown (exact spelling as shown on site)
ALL_CITIES = [
    "18-hazari", "Aba Khel", "Abbaspur [ajk]", "Abbottabad", "Abdul Hakeem",
    "Adenzai", "Ahmadabad", "Ahmadpur East", "Ahmedpur Sial", "Akhorakhatak",
    "Ali Abad", "Ali Pur", "Allai", "Alpuri", "Aranji", "Arif Wala", "Ashwat",
    "Astore", "Ath Muqam", "Attock", "Awaran", "Baba Kot", "Babu Sar",
    "Babuzai", "Badaber", "Badin", "Badini", "Badomalhi", "Bagh",
    "Bahawal Nagar", "Bahawal Pur", "Bahrain", "Baiker", "Bajaur",
    "Bajra Ghari", "Bakhshali", "Bakrani", "Balakot", "Balanari", "Balkasar",
    "Balnigor", "Baloch", "Banda Daud Shah", "Bannu", "Bara", "Barang",
    "Barikot", "Barkhan", "Barnala [ajk]", "Barshore Sub-tehsil", "Basirpur",
    "Batagram", "Batkhela", "Behrain", "Bela", "Besham", "Besima", "Bhag",
    "Bhai Pheru", "Bhakkar", "Bhalwal", "Bhawana", "Bhera", "Bhimber",
    "Bhiria", "Birmal", "Bolan", "Booni", "Buchal Kalan", "Buleda",
    "Bulri Shah Karim", "Buner", "Burewala", "Chachro", "Chad Rep.", "Chagai",
    "Chak Jhumra", "Chakar [ajk]", "Chakdara", "Chakesar", "Chaksawari [ajk]",
    "Chakwal", "Chaman", "Chamber", "Chani Goth", "Charbagh", "Charmang",
    "Charoi", "Charsadda", "Chattar", "Chaubara", "Chawinda", "Chichawatni",
    "Chikar", "Chilas", "Chinab Nagar", "Chiniot", "Chishtian", "Chitral",
    "Choa Saidan Shah", "Chori [ajk]", "Chunian", "D.g.khan", "D.i. Khan",
    "Dadu", "Dadyal", "Daggar", "Dak", "Dal Bandin", "Danna [ajk]", "Daraban",
    "Darel", "Dargai", "Darra Adam Khail", "Darya Khan", "Dasht", "Daska",
    "Dassu", "Datta Khel", "Daulat Nagar", "Daulatpur", "Daur", "Depal Pur",
    "Dera Allah Yar", "Dera Bugti", "Dera Murad Jamali", "Dhadar", "Dhali",
    "Dharki", "Dhirkot", "Digri", "Dina", "Dinga", "Diplo", "Dobandi",
    "Dokri", "Dolian Jattan", "Domail", "Dossali", "Drug", "Duki",
    "Dunyapur", "Dureji", "Ellah Abad", "Faisalabad", "Faiz Ganj",
    "Faridabad", "Farooqa", "Fatah Jang", "Fatehpur [ajk]", "Ferozewala",
    "Fort Abbas", "Gadani", "Gadap", "Gaggo Mandi", "Gagra", "Gahkoch",
    "Gakkar", "Gambat", "Gandakha", "Gandawa", "Garhi Khairo", "Garhi Yasin",
    "Garyum", "Gazg", "Gharidopatta", "Ghazi", "Ghazni Khel", "Ghorabari",
    "Ghotki", "Ghulam Khan", "Ghumbat", "Gich", "Gilgit", "Gishkore",
    "Gojra", "Gowargo", "Grasha", "Greshek", "Grisini", "Guddu",
    "Gujar Khan", "Gujranwala", "Gujrat", "Gul Abad", "Gulistan", "Gultari",
    "Gupis", "Gwadar", "Hafizabad", "Hajeera", "Hajira", "Hala", "Halimzai",
    "Hangu", "Hari Gehal", "Haripur", "Harnai", "Haroon Abad", "Harrapa",
    "Hasil Pur", "Hassanabdal", "Hattian", "Haveli (ajk)", "Haveli Lakhan",
    "Havelian", "Hazro", "Hoshab", "Hub", "Hujra Shah Muqeem", "Hurramzai",
    "Hussain Bux Marri", "Hyderabad", "Isa Khel", "Ishkoman", "ISLAMABAD",
    "Islamghar", "Islamkot", "Ismailzai", "Jaccobabad", "Jaffarabad",
    "Jahangira", "Jahanian", "Jalal Pur Jattan", "Jalalpur Pirwala",
    "Jam Nawaz Ali", "Jampur", "Jamrud", "Jamshoro", "Jand", "Jaranwala",
    "Jati", "Jatoi", "Jhal Jao", "Jhal Magsi", "Jhando Mari", "Jhang",
    "Jhat Pat", "Jhelum", "Jhuddo", "Jiwani", "Johan Sub-tehsil",
    "Joharabad", "Johi", "Judba Tehsil", "Kabal", "Kabirwala", "Kahan",
    "Kahror Pacca", "Kahuta", "Kala Shah Kaku", "Kalabagh", "Kalat",
    "Kallar Kahar", "Kallar Sayyedan", "Kaloi", "Kalur Kot", "Kamalia",
    "Kambar", "Kambar Ali Khan", "Kamoki", "Kamra", "Kandh Kot", "Kandia",
    "Kandiaro", "Kanmetharzai", "Kanraj", "Karachi", "Karak", "Karakh",
    "Karezat", "Karor Lal Esan", "Karor Pacca", "Kashatu", "Kashmore",
    "Kasur", "Katlang", "Kech", "Keti Bunder", "Khad Koocha Sub-tehsil",
    "Khadokhail", "Khair Pur", "Khairabad", "Khairpur Nathan Shah",
    "Khairpur Tamewali", "Khal", "Khan Pur Mehar", "Khander Tehsil",
    "Khanewal", "Khangarh (khanpur)", "Khanpur", "Khanpur Distt Shikarpur",
    "Khaplu", "Khar (bajor Agency)", "Khar Bajaur", "Kharan", "Kharian",
    "Kharmang", "Kharo Chan", "Khattan", "Khawaza Khela", "Khipru",
    "Khoast", "Khokhar", "Khui Rtta", "Khuiratta [ajk]", "Khurrian Wala",
    "Khurshid Abad", "Khushab", "Khuzdar", "Khwaza Khela", "Killa Abdullah",
    "Killa Saifullah", "Kingri Balochistan", "Kingri Sindh",
    "Kirdgap Sub-tehsil", "Kohat", "Kohistan", "Kohlu", "Korak Jahoo",
    "Korangi Sub-division", "Kot Addu", "Kot Chutta", "Kot Diji",
    "Kot Ghulam Mohammad", "Kot Momin", "Kot Radha Kishan", "Kotli",
    "Kotli Sattian", "Kotri", "Kubo Saeed Khan", "Kuchlak", "Kulachi",
    "Kunri", "Kurram Agency", "Kutmandai", "Lachi", "Ladha", "Lahore",
    "Lahore Distt Swabi", "Lakhi", "Lakhra", "Lakki Marwat", "Lal Qila",
    "Lala Musa", "Lalian", "Landi Kotal", "Larkana", "Lasbela", "Latamber",
    "Latifabad", "Lawa", "Layyah", "Lehri", "Liaqatabad", "Liaqatpur",
    "Liari Sub-tehsil", "Lipa", "Lodhran", "Loiband", "Loralai", "Loti",
    "Lund Khawar", "Machh", "Madol Colony Sub-division", "Mailsi",
    "Makin(charlai)", "Malakand", "Malam", "Malikwal", "Mamu Kanjan",
    "Mamund", "Mand", "Mandar", "Mandi Baha-ud-din", "Mandra", "Mang",
    "Mangla", "Mangochar", "Mangowal", "Manjhand", "Mankera", "Mansehra",
    "Mardan", "Mashabrum", "Mashkai", "Mashkhel", "Mastuj", "Mastung",
    "Matiari", "Matli", "Matta", "Matta Shamzai", "Mawand", "Mazaffarabad",
    "Mehar", "Mehrabpur", "Mekhtar", "Mian Channu", "Mianwali",
    "Minchanabad", "Mingora", "Mir Ali", "Mir Pur (ajk)", "Mir Pur Khas",
    "Mir Pur Mathelo", "Miran Shah", "Miro Khan", "Mirpur Balochistan",
    "Mirpur Bathoro", "Mirpur Sakro", "Mirwah", "Mithi", "Mohmand Agency",
    "Moola", "Moro", "Mula Ghori", "Multan", "Mumtazabad", "Muridke",
    "Murree", "Musakhel", "Muslim Bagh", "Muzafargarh", "Muzaffarabad",
    "Nag", "Nagar", "Nagar Parkar", "Nal Tehsil", "Nankana Sahib", "Nara",
    "Narang Mandi", "Narowal", "Nasirabad Balochistan", "Nasirabad Sindh",
    "Naudero", "Naurang", "Naushehra", "Naushero Feroze", "Nawab Shah",
    "Nawagai", "New Jatoi", "Nokundi", "Noorpur Thal", "Noshehra Virkan",
    "Noshki", "Nowshera", "Nowshera Virkan", "Nurpur", "Nushki", "Oghi",
    "Okara", "Orakzai Agy", "Ormarah", "Ornach Sub-tehsil", "Pabbi",
    "Paharpur", "Pak Pattan", "Palas", "Pallandri", "Panjgur", "Panjpai",
    "Pano Aqil", "Para Chinar", "Paroa", "Parome", "Pasni", "Pasroor",
    "Patika (naseerabad)", "Pattan", "Pattoki", "Peshawar", "Phalia",
    "Phelawagh", "Pind Dadan Khan", "Pindi Bhattian", "Pindi Gheb",
    "Pindiali", "Piplan", "Pir Jo Goth", "Pir Koh Sub-tehsil", "Pir Mehal",
    "Pir Pai", "Pishin", "Pithoro", "Poonch", "Pringhar", "Punial", "Puran",
    "Qamar Din Karez", "Qasimabad", "Qazi Ahmed", "Qila Didar Singh",
    "Quaidabad", "Quetta", "Rabwah", "Rahim Yar Khan", "Rai Wind",
    "Rajanpur", "Rani Pur", "Ratto Dero", "Rawala Kot", "Rawalpindi",
    "Razar", "Razmak", "Renala Khurd", "Risalpur", "Rohri", "Rojhan",
    "Rondu", "Sabirabad", "Sadiqabad", "Saeedabad", "Safdarabad", "Safi",
    "Sahiwal", "Sahiwal Distt Sargodha", "Sahnsa", "Saidu Sharif", "Sakardu",
    "Sakesar", "Sakrand", "Salarzai", "Salehpat", "Sam Ranizai", "Samahni",
    "Samarbagh(barwa)", "Samaro", "Sambaza", "Sambrial", "Samhani",
    "Sammandri", "Sangan", "Sanghar", "Sangla Hill", "Sangsillah Sub-tehsil",
    "Sanhri", "Sanni", "Sar-kharan", "Sarai Alamgir", "Saranan",
    "Sarap Zehri", "Sararogha", "Sargodha", "Saroona Sub-tehsil", "Sarwekai",
    "Sehnsa", "Sehwan", "Sehwan Sharif", "Shabqadar", "Shah Bunder",
    "Shah Pur Saddar", "Shahdad Kot", "Shahdad Pur", "Shahdadkot",
    "Shaheed Fazal Rahu", "Shahgori", "Shahkot", "Shakar Garh", "Shangla",
    "Sharda", "Sharigh", "Sharingal", "Sharqpur", "Sheerani Sub-tehsil",
    "Sheikhupura", "Sher Garh", "Shewa", "Shigar", "Shikar Pur",
    "Shinki Sub-tehsil", "Shorkot", "Shorkot Cantt", "Shounter",
    "Shuja Abad", "Shujabad Sindh", "Sialkot", "Sibi", "Sijawal",
    "Sillanwali", "Sindhri", "Sinjawi", "Sinjhoro", "Skardu", "Sobhodero",
    "Sohawa", "Sohbatpur", "Sonmiani/winder", "South Waziristan", "Spinwam",
    "Sui", "Sujawal", "Sujawal Junejo", "Sukheki", "Sukkur", "Suntsar",
    "Surab", "Swabi", "Swat", "Swat Ranizai", "Taftan", "Takhat Bhai",
    "Talagang", "Talhar", "Tall", "Tamboo", "Tandlian Wala", "Tando Adam",
    "Tando Allah Yar", "Tando Bago", "Tando Ghulam Hyder", "Tando Jam",
    "Tando Jan Mohammad", "Tando Muhammad Khan", "Tangi", "Tangir",
    "Tangwani", "Tank", "Tarar Khal", "Taunsa", "Taxila", "Thana",
    "Thano Bula Khan", "Thari Mirwah", "Tharparkar", "Thatta",
    "Thorare [ajk]", "Thul", "Tiarza", "Timergara", "Toba Tek Singh",
    "Tohumulk Sub-tehsil", "Toi Khullah", "Topi", "Toru", "Tump", "Turbat",
    "U.k", "Ubauro", "Uch Sharif", "Umerkot", "Universal City Code",
    "Upper Dir", "Usta Mohammad", "Uthal", "Utman Khel(ambar)",
    "Utmankhel(qzafi)", "Vehari", "Wadh", "Wah", "Wah Cantt", "Wana",
    "Warah", "Wari", "Washuk", "Wazirabad", "Yake Ghund", "Yasin",
    "Yazman", "Zafarwal", "Zamuran", "Zehri", "Zhob", "Ziarat",
]

SEARCH_URL = (
    "https://www.eduvision.edu.pk/institutions-search.php"
    "?name=&city={city}&level=College&cat=&pageNo={page}"
)

# File to track which cities have already been fully scraped
PROGRESS_FILE = os.path.join(os.path.dirname(__file__), "city_progress.txt")


def load_completed_cities() -> set:
    """Load the set of city names already completed in a previous run."""
    if not os.path.exists(PROGRESS_FILE):
        return set()
    with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def mark_city_done(city: str):
    """Append a city name to the progress file so it's skipped on resume."""
    with open(PROGRESS_FILE, "a", encoding="utf-8") as f:
        f.write(city + "\n")


async def wait_for_captcha_cleared(page: Page, logger) -> bool:
    """Pause and let the user solve the captcha manually in the browser."""
    scraper_core.announce("CAPTCHA detected! Please solve it in the browser window, then press Enter here.", logger)
    logger.warning("=== PAUSED: Captcha detected. Solve it in the browser, then press Enter to continue. ===")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, input, "\n>>> Press Enter after solving the captcha: ")
    await asyncio.sleep(3)
    html = await page.content()
    if scraper_core.is_captcha_blocked(html):
        logger.error("Captcha still present after manual solve. Skipping this page.")
        return False
    logger.info("Captcha cleared. Resuming scrape.")
    return True


async def get_total_pages(page: Page) -> int:
    """Read the 'Showing X / Y' counter and compute number of pages."""
    try:
        content = await page.inner_text("body")
        match = re.search(r"Showing\s+(\d+)\s*/\s*(\d+)", content)
        if match:
            per_page = int(match.group(1))
            total    = int(match.group(2))
            if per_page > 0:
                return max((total + per_page - 1) // per_page, 1)
    except Exception:
        pass
    return 1


async def extract_colleges_from_page(page: Page, city_name: str) -> list:
    """
    Extract college entries using anchor links that contain the '-ins-' pattern
    (institution profile URLs on EduVision).
    """
    colleges = []
    links    = await page.query_selector_all("a[href*='-ins-']")
    seen     = set()

    for link in links:
        try:
            href = await link.get_attribute("href")
            text = (await link.inner_text()).strip()

            if not text or not href:
                continue
            if href.startswith("/"):
                href = "https://www.eduvision.edu.pk" + href
            if href in seen:
                continue
            seen.add(href)

            # Name and city split: "Abbot Group Of Colleges, Islamabad"
            if "," in text:
                parts = text.rsplit(",", 1)
                name  = parts[0].strip()
                city  = parts[-1].strip()
            else:
                name = text
                city = city_name.strip().title()

            colleges.append({
                "name":        name,
                "city":        city,
                "website":     href,
                "affiliation": "Unknown",
                "type":        "College",
            })
        except Exception:
            continue

    return colleges


async def scrape_city(page: Page, city: str, conn, args, logger,
                      scraped_count_ref: list) -> int:
    """
    Scrape all pages of college results for a single city.
    scraped_count_ref is a one-element list used as a mutable counter.
    Returns number of records saved for this city.
    """
    city_count  = 0
    city_encoded = quote_plus(city)

    page_num    = 1
    total_pages = None

    while True:
        if scraped_count_ref[0] >= args.limit:
            break

        url = SEARCH_URL.format(city=city_encoded, page=page_num)
        logger.info(f"  [{city}] Page {page_num}: {url}")

        try:
            await page.goto(url, timeout=60000)
        except PlaywrightTimeoutError:
            logger.error(f"  [{city}] Timeout on page {page_num}. Skipping city.")
            break

        await asyncio.sleep(2)

        html = await page.content()

        # Captcha check disabled

        if total_pages is None:
            total_pages = await get_total_pages(page)
            logger.info(f"  [{city}] Total pages: {total_pages}")

        colleges = await extract_colleges_from_page(page, city)
        logger.info(f"  [{city}] Page {page_num}/{total_pages}: {len(colleges)} colleges found.")

        if not colleges:
            break   # Empty page → done with this city

        for c in colleges:
            if scraped_count_ref[0] >= args.limit:
                break

            success = database_core.insert_college(
                conn, COUNTRY, c["name"], c["city"],
                "",           # website — blank, to be filled by a later script
                c["affiliation"], c["type"], SOURCE,
                profile_url=c["website"]   # EduVision profile URL
            )

            if success:
                scraped_count_ref[0] += 1
                city_count += 1
                logger.info(
                    f"  [{scraped_count_ref[0]}/{args.limit}] Saved: {c['name']} ({c['city']})"
                )

                if scraped_count_ref[0] % args.announce_every == 0:
                    scraper_core.announce(
                        f"{scraped_count_ref[0]} colleges scraped in {COUNTRY}", logger
                    )

                await scraper_core.human_sleep(
                    args.delay_min, args.delay_max, "between records", logger
                )

        page_num += 1
        if total_pages and page_num > total_pages:
            break

        await scraper_core.human_sleep(
            args.delay_min, args.delay_max, f"between pages in {city}", logger
        )

    return city_count


async def main():
    parser = scraper_core.get_base_args()
    # Override default limit to something large; user can pass --limit to reduce
    parser.set_defaults(limit=99999)
    args = parser.parse_args()

    logger = scraper_core.setup_logger(SOURCE, log_file="scrape_eduvision.log")
    logger.info(
        f"Starting {SOURCE} scraper for {COUNTRY}. "
        f"Cities: {len(ALL_CITIES)}. Limit: {args.limit}"
    )

    db_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), '..', '..', 'colleges.db')
    )
    conn = database_core.init_db(db_path)

    completed_cities = load_completed_cities()
    logger.info(f"Already completed cities: {len(completed_cities)}")

    # Mutable counter shared across city calls
    scraped_count_ref = [0]

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            )
        )
        page = await context.new_page()

        try:
            for idx, city in enumerate(ALL_CITIES, 1):
                if scraped_count_ref[0] >= args.limit:
                    logger.info("Global limit reached. Stopping.")
                    break

                if city in completed_cities:
                    logger.info(f"[{idx}/{len(ALL_CITIES)}] Skipping (already done): {city}")
                    continue

                logger.info(f"[{idx}/{len(ALL_CITIES)}] Scraping city: {city}")
                city_saved = await scrape_city(
                    page, city, conn, args, logger, scraped_count_ref
                )
                logger.info(f"  [{city}] Done. Saved {city_saved} new records this city.")
                mark_city_done(city)

                # Slightly longer pause between cities
                await scraper_core.human_sleep(
                    args.delay_min + 1, args.delay_max + 2, f"after city {city}", logger
                )

        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
        finally:
            await browser.close()
            conn.close()

    logger.info(
        f"Scrape completed. Total saved this session: {scraped_count_ref[0]}"
    )


if __name__ == "__main__":
    asyncio.run(main())
