import sqlite3

DB_PATH = r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db"

# A curated list of prominent companies in Bangladesh to kickstart your database!
COMPANIES = [
    ("Brain Station 23", "IT", "https://brainstation-23.com/"),
    ("TigerIT Bangladesh", "IT", "https://www.tigerit.com/"),
    ("Enosis Solutions", "IT", "https://enosisbd.com/"),
    ("DataSoft Systems", "IT", "https://datasoft-bd.com/"),
    ("BJIT Group", "IT", "https://bjitgroup.com/"),
    ("Kaz Software", "IT", "https://kaz.com.bd/"),
    ("REVE Systems", "IT", "https://www.revesoft.com/"),
    ("Vivasoft", "IT", "https://www.vivasoftltd.com/"),
    ("Southtech Group", "IT", "https://www.southtechgroup.com/"),
    ("LeadSoft Bangladesh", "IT", "https://leadsoft.com.bd/"),
    ("Pridesys IT", "IT", "https://pridesys.com/"),
    ("Therap BD", "IT", "https://therapbd.com/"),
    ("Walton Group", "Electronics", "https://waltonbd.com/"),
    ("PRAN-RFL Group", "FMCG", "https://pranfoods.net/"),
    ("Square Pharmaceuticals", "Health", "https://www.squarepharma.com.bd/"),
    ("Beximco Pharmaceuticals", "Health", "https://www.beximcopharma.com/"),
    ("Renata Limited", "Health", "https://renata-ltd.com/"),
    ("DBL Group", "Garments", "https://www.dbl-group.com/"),
    ("Ha-Meem Group", "Garments", "https://www.hameemgroup.net/"),
    ("Envoy Textiles", "Textiles", "https://www.envoytextiles.com/"),
    ("Apex Footwear", "Retail", "https://apexfootwearltd.com/"),
    ("Bata Shoe Bangladesh", "Retail", "https://www.batabd.com/"),
    ("ACI Limited", "Agriculture", "https://www.aci-bd.com/"),
    ("Rahimafrooz", "Energy", "https://www.rahimafrooz.com/"),
    ("Energypac", "Energy", "https://www.energypac.com/"),
    ("Bashundhara Group", "Construction", "https://www.bashundharagroup.com/"),
    ("Meghna Group", "FMCG", "https://www.meghnagroup.biz/"),
    ("City Group", "FMCG", "https://www.citygroup.com.bd/"),
    ("Akij Group", "FMCG", "https://www.akij.net/"),
    ("BRAC Bank", "Finance", "https://www.bracbank.com/"),
    ("Dutch-Bangla Bank", "Finance", "https://www.dutchbanglabank.com/"),
    ("Grameenphone", "Telecom", "https://www.grameenphone.com/"),
    ("Robi Axiata", "Telecom", "https://www.robi.com.bd/"),
    ("Banglalink", "Telecom", "https://www.banglalink.net/"),
    ("Pathao", "Transport", "https://pathao.com/"),
    ("Shohoz", "Transport", "https://www.shohoz.com/"),
    ("Chaldal", "E-commerce", "https://chaldal.com/"),
    ("Daraz Bangladesh", "E-commerce", "https://www.daraz.com.bd/"),
    ("Bikroy", "E-commerce", "https://bikroy.com/")
]

def main():
    print(f"Loading {len(COMPANIES)} top Bangladesh companies into the database...")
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
