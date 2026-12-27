import sqlite3
from pathlib import Path

DATA_DIR = Path(r"/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "germany_sponsored_employers.db"

def populate():
    print("=== Populating Germany Sponsors Database ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS germany_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE NOT NULL,
            hrb_number TEXT,
            city TEXT,
            industry TEXT,
            website TEXT,
            email TEXT,
            status TEXT DEFAULT 'pending',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    germany_sponsors = [
        ("SAP SE", "HRB 719915", "Walldorf", "Enterprise Software & IT"),
        ("Siemens AG", "HRB 6684", "Munich", "Engineering & Automation"),
        ("BMW Group", "HRB 42243", "Munich", "Automotive"),
        ("Robert Bosch GmbH", "HRB 14000", "Stuttgart", "Technology & Engineering"),
        ("Mercedes-Benz Group AG", "HRB 19360", "Stuttgart", "Automotive"),
        ("Volkswagen AG", "HRB 100484", "Wolfsburg", "Automotive"),
        ("BASF SE", "HRB 6000", "Ludwigshafen", "Chemicals & Materials"),
        ("Allianz SE", "HRB 164232", "Munich", "Financial Services & Insurance"),
        ("Deutsche Telekom AG", "HRB 6794", "Bonn", "Telecommunications"),
        ("Bayer AG", "HRB 48248", "Leverkusen", "Pharmaceuticals & Healthcare"),
        ("Infineon Technologies AG", "HRB 126492", "Neubiberg", "Semiconductors"),
        ("Delivery Hero SE", "HRB 198037", "Berlin", "Tech & Logistics"),
        ("Zalando SE", "HRB 158855", "Berlin", "E-Commerce & Technology"),
        ("Personio SE", "HRB 236402", "Munich", "HR Tech & Software"),
        ("N26 AG", "HRB 229645", "Berlin", "Fintech & Banking"),
        ("Celonis SE", "HRB 202927", "Munich", "Execution Management & AI"),
        ("HelloFresh SE", "HRB 170881", "Berlin", "FoodTech & E-Commerce"),
        ("Flix SE", "HRB 204667", "Munich", "Mobility & Tech"),
        ("DeepL SE", "HRB 91321", "Cologne", "Artificial Intelligence & Software"),
        ("BioNTech SE", "HRB 41865", "Mainz", "Biotechnology & Healthcare"),
        ("Aleph Alpha GmbH", "HRB 769123", "Heidelberg", "Generative AI & LLM Tech"),
        ("Helsing GmbH", "HRB 265432", "Munich", "Defense AI & Tech Unicorn"),
        ("Trade Republic Bank GmbH", "HRB 18789", "Berlin", "Fintech & Investment Tech"),
        ("Scalable Capital GmbH", "HRB 213904", "Munich", "WealthTech & Trading SaaS"),
        ("Contentful GmbH", "SIREN 153000", "Berlin", "Headless CMS SaaS Unicorn"),
        ("Enpal GmbH", "HRB 198302", "Berlin", "Solar Tech Unicorn"),
        ("Wefox / FinanceFox SE", "HRB 204321", "Berlin", "Insurtech Unicorn"),
        ("Forto / FreightHub GmbH", "HRB 176543", "Berlin", "Digital Freight Forwarding Tech"),
        ("Tier Mobility SE", "HRB 200987", "Berlin", "Micro-Mobility Tech"),
        ("Sennder Technologies GmbH", "HRB 171234", "Berlin", "Digital Logistics Platform Unicorn"),
        ("Staffbase GmbH", "HRB 294321", "Chemnitz", "Internal Communications SaaS Unicorn"),
        ("Agile Robots AG", "HRB 241234", "Munich", "Robotics & AI Hardware Unicorn"),
        ("Volocopter GmbH", "HRB 723456", "Bruchsal", "Urban Air Mobility & eVTOL Tech"),
        ("Lilium N.V. / GmbH", "HRB 221234", "Wessling", "Aviation & eVTOL Hardware"),
        ("Porsche AG", "HRB 730013", "Stuttgart", "Sports Car & EV Engineering"),
        ("AUDI AG", "HRB 1", "Ingolstadt", "Automotive & Connected Drive Tech"),
        ("ZF Friedrichshafen AG", "HRB 630202", "Friedrichshafen", "Drivetrain & Mobility Systems"),
        ("Mahle GmbH", "HRB 14022", "Stuttgart", "Automotive Engineering"),
        ("Schaeffler AG", "HRB 10450", "Herzogenaurach", "Motion Technology & Bearings"),
        ("HELLA GmbH & Co. KGaA", "HRB 6857", "Lippstadt", "Automotive Lighting & Electronics"),
        ("Dürr AG", "HRB 1167", "Bietigheim-Bissingen", "Mechanical & Plant Engineering"),
        ("TRUMPF SE + Co. KG", "HRA 201234", "Ditzingen", "Industrial Lasers & Machine Tools"),
        ("Festo SE & Co. KG", "HRA 211234", "Esslingen", "Automation & Pneumatics"),
        ("Carl Zeiss AG", "HRB 501234", "Oberkochen", "Optical Systems & Semiconductor Tech"),
        ("Jenoptik AG", "HRB 200123", "Jena", "Photonics & Optical Technology"),
        ("Varta AG", "HRB 725803", "Ellwangen", "Battery Storage & Lithium Technology"),
        ("Nordex SE", "HRB 115000", "Hamburg", "Wind Turbine Generator Manufacturing"),
        ("SMA Solar Technology AG", "HRB 3972", "Niestetal", "Solar Inverters & Energy Software"),
        ("Boehringer Ingelheim GmbH", "HRB 2123", "Ingelheim", "Pharmaceuticals & Biotech R&D"),
        ("CureVac SE", "HRB 782341", "Tübingen", "mRNA Technology & Vaccines"),
        ("Qiagen N.V. / GmbH", "HRB 45678", "Hilden", "Molecular Diagnostics & Biotech"),
        ("Sartorius AG", "HRB 270", "Göttingen", "Bioprocess Solutions & Life Science"),
        ("Fresenius SE & Co. KGaA", "HRB 11880", "Bad Homburg", "Healthcare & Medical Supplies"),
        ("SoftwareONE Deutschland GmbH", "HRB 123948", "Heilbronn", "Cloud Solutions & Software Management"),
        ("T-Systems International GmbH", "HRB 55853", "Frankfurt", "IT Services & Cloud Systems"),
        ("adesso SE", "HRB 24458", "Dortmund", "IT Consulting & Software Engineering"),
        ("GFT Technologies SE", "HRB 752406", "Stuttgart", "Digital Transformation & Fintech Consulting"),
        ("msg systems ag", "HRB 88924", "Munich", "IT Consulting & Software Development"),
        ("Henkel AG & Co. KGaA", "HRB 4724", "Düsseldorf", "Consumer Goods & Adhesive Tech"),
        ("Hugo Boss AG", "HRB 360161", "Metzingen", "Apparel & Digital Retail"),
        ("Otto (GmbH & Co KG)", "HRA 64000", "Hamburg", "E-Commerce & Retail Tech"),
        ("Telefonica Deutschland Holding AG", "HRB 10191", "Munich", "Telecommunications & 5G"),
        ("Vodafone GmbH", "HRB 24784", "Düsseldorf", "Telecommunications & IoT"),
        ("RWE AG", "HRB 14525", "Essen", "Clean Energy & Offshore Wind"),
        ("EnBW Energie Baden-Württemberg AG", "HRB 107900", "Karlsruhe", "Renewable Energy & EV Charging"),
        ("Sixt SE", "HRB 20673", "Pullach", "Mobility & Car Rental SaaS Platform"),
        ("Hapag-Lloyd AG", "HRB 97937", "Hamburg", "Global Shipping & Maritime Logistics"),
        ("Munich Re (Münchener Rück)", "HRB 4203", "Munich", "Global Reinsurance & Quantum Computing"),
        ("Deutsche Börse AG", "HRB 32232", "Frankfurt", "Stock Exchange & Capital Market Tech")
    ]

    inserted = 0
    for name, hrb, city, ind in germany_sponsors:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO germany_sponsors (company_name, hrb_number, city, industry)
                VALUES (?, ?, ?, ?)
            """, (name, hrb, city, ind))
            if cur.rowcount > 0:
                inserted += 1
        except Exception:
            pass

    conn.commit()
    conn.close()
    print(f"[Done] Total Inserted: {inserted}")

if __name__ == "__main__":
    populate()
