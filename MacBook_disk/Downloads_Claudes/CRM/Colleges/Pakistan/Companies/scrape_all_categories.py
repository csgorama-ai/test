import sqlite3

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db"

# A curated list of prominent companies in Pakistan to kickstart your database!
COMPANIES = [
    ("Systems Limited", "IT", "https://www.systemsltd.com/"),
    ("NetSol Technologies", "IT", "https://netsoltech.com/"),
    ("TRG Pakistan", "IT", "https://trgintl.com/"),
    ("Arbisoft", "IT", "https://arbisoft.com/"),
    ("10Pearls", "IT", "https://10pearls.com/"),
    ("Folio3", "IT", "https://www.folio3.com/"),
    ("Contour Software", "IT", "https://www.contoursoftware.com/"),
    ("Afiniti", "IT", "https://www.afiniti.com/"),
    ("Ovex Technologies", "IT", "https://ovextech.com/"),
    ("Xavor Corporation", "IT", "https://www.xavor.com/"),
    ("Gul Ahmed", "Garments", "https://www.gulahmed.com/"),
    ("Nishat Mills", "Garments", "https://nishatmillsltd.com/"),
    ("Sapphire", "Garments", "https://pk.sapphireonline.pk/"),
    ("Khaadi", "Retail", "https://khaadi.com/"),
    ("Lucky Cement", "Construction", "https://www.lucky-cement.com/"),
    ("Engro Corporation", "Chemicals & Energy", "https://www.engro.com/"),
    ("Fauji Fertilizer", "Agriculture", "https://www.ffc.com.pk/"),
    ("Dawlance", "Electronics", "https://www.dawlance.com.pk/"),
    ("PEL", "Electronics", "https://pel.com.pk/"),
    ("Jazz", "Telecom", "https://jazz.com.pk/"),
    ("Telenor Pakistan", "Telecom", "https://www.telenor.com.pk/"),
    ("Zong", "Telecom", "https://www.zong.com.pk/"),
    ("Daraz Pakistan", "E-commerce", "https://www.daraz.pk/"),
    ("Zameen", "Real Estate", "https://www.zameen.com/"),
    ("Rozee.pk", "Employment", "https://www.rozee.pk/"),
    ("Habib Bank Limited (HBL)", "Finance", "https://www.hbl.com/"),
    ("Meezan Bank", "Finance", "https://www.meezanbank.com/"),
    ("MCB Bank", "Finance", "https://www.mcb.com.pk/"),
    ("Careem Pakistan", "Transport", "https://www.careem.com/"),
    ("Bykea", "Transport", "https://bykea.com/"),
    ("Foodpanda Pakistan", "Food Delivery", "https://www.foodpanda.pk/"),
    ("Getz Pharma", "Health", "https://getzpharma.com/"),
    ("Martin Dow", "Health", "https://martindow.com/"),
    ("English Biscuit Manufacturers", "FMCG", "https://ebm.com.pk/"),
    ("National Foods", "FMCG", "https://nfoods.com/"),
    ("Tapal Tea", "FMCG", "https://tapaltea.com/")
]

def main():
    print(f"Loading {len(COMPANIES)} top Pakistan companies into the database...")
    print("=" * 60)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    count = 0
    for name, category, website in COMPANIES:
        cursor.execute("SELECT 1 FROM companies WHERE website = ?", (website,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO companies (name, category, website, source_url)
                VALUES (?, ?, ?, 'Pre-loaded List')
            """, (name, category, website))
            count += 1
            print(f"  [+] Added: {name} ({category})")
            
    conn.commit()
    conn.close()
            
    print("\n" + "=" * 60)
    print(f"Success! Inserted {count} new companies.")
    print("You can now run your Email Scraper to find their contact info.")

if __name__ == "__main__":
    main()
