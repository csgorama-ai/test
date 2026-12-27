import sqlite3
import re
from urllib.parse import urlparse

DB_FILE = r'/Users/sandeepjain/Downloads/Claudes/TPO/tpo_results.db'

# Mapping of email/URL domains to clean, recognized college names
DOMAIN_MAP = {
    "coeptech": "COEP Technological University",
    "vssut": "VSSUT Burla",
    "mnnit": "MNNIT Allahabad",
    "iitb": "IIT Bombay",
    "iitd": "IIT Delhi",
    "hbtu": "HBTU Kanpur",
    "iitbhilai": "IIT Bhilai",
    "nitj": "NIT Jalandhar",
    "ldce": "L.D. College of Engineering",
    "iith": "IIT Hyderabad",
    "icai": "ICAI",
    "iitk": "IIT Kanpur",
    "lpu": "Lovely Professional University",
    "msrit": "Ramaiah Institute of Technology",
    "iitm": "IIT Madras",
    "icmai": "ICMAI",
    "sandipfoundation": "Sandip Foundation",
    "dypimca": "DY Patil IMCA",
    "dypcaac": "DY Patil CAAC",
    "dypiu": "DY Patil International University",
    "rathinam": "Rathinam Group of Institutions",
    "ssvpsengg": "SSVPS's College of Engineering",
    "mgmu": "MGM University",
    "pescoe": "PES College of Engineering",
    "imr": "IMR",
    "coeosmanabad": "COE Osmanabad",
    "outr": "OUTR Bhubaneswar",
    "amu": "Aligarh Muslim University",
    "jadavpuruniversity": "Jadavpur University",
    "djsce": "Dwarkadas J. Sanghvi College of Engineering",
    "rvrjc": "RVR & JC College of Engineering",
    "mespune": "MES Pune",
    "somaiya": "K. J. Somaiya College of Engineering",
    "kjsce": "K. J. Somaiya College of Engineering",
    "davuniversity": "DAV University",
    "vgecg": "Vishwakarma Government Engineering College",
    "ayjnishd": "Ali Yavar Jung National Institute of Speech and Hearing Disabilities",
    "diat": "Defence Institute of Advanced Technology",
    "mituniversity": "MIT University",
    "samarth": "Samarth Docs",
    "nmu": "Kavayitri Bahinabai Chaudhari North Maharashtra University",
    "paruluniversity": "Parul University",
    "sliet": "Sant Longowal Institute of Engineering and Technology",
    "dei": "Dayalbagh Educational Institute",
    "mnit": "MNIT Jaipur",
    "nsuniv": "Netaji Subhas University",
    "iitbhu": "IIT BHU Varanasi",
    "sunshinegrouprajkot": "Sunshine Group Rajkot"
}

def clean_college_name(text):
    if not text:
        return ""
    
    # Pre-clean known patterns
    text_clean = text.strip()
    
    # Regex to remove generic TPO descriptions (case-insensitive)
    tpo_keywords = [
        r'(?i)\b(?:training\s+and\s+placement|training\s+&\s+placement|t\s*&\s*p|t\s+and\s+p|tnp)\s+(?:cell|office|department|dept|activities|portal|policy|procedure|services|committee|coordinator|officer|activities|events?|coordinator|coordinators|head|chief|general|manager|officers|team|group|association|forum|club|society|chapter|hub)?\b',
        r'(?i)\b(?:placement\s+and\s+training|training\s+and\s+placements?)\b',
        r'(?i)\b(?:placement|placements)\s+(?:cell|office|department|dept|activities|portal|policy|procedure|services|committee|coordinator|officer|activities|events?|coordinator|coordinators|head|chief|general|manager|officers|team|group|association|forum|club|society|chapter|hub)?\b',
        r'(?i)\b(?:career\s+services|office\s+of\s+career\s+services|ocs)\b',
        r'(?i)\b(?:students?\'?\s+placement\s+office|spo)\b',
        r'(?i)\b(?:training\s+and\s+placement\s+officer)\b',
        r'(?i)\btpo\b',
        r'(?i)\b(?:central\s+corporate\s+relations)\b',
        r'(?i)\b(?:industry,\s+training\s+and\s+placement\s+\(itp\))\b',
        r'(?i)\b(?:standard\s+operating\s+procedure\s+for)\b',
        r'(?i)\b(?:brief\s+profile\s+of)\b'
    ]
    
    for pattern in tpo_keywords:
        text_clean = re.sub(pattern, '', text_clean)
        
    # Clean up delimiters like -, |, ,, :, (, ), etc.
    text_clean = re.sub(r'[\-|:,\(\)\/]', ' ', text_clean)
    
    # Strip common filler words if they are left hanging
    text_clean = re.sub(r'(?i)\b(?:and|of|the|to|a|an|at|in|on|with|by|from|for)\b', ' ', text_clean)
    
    # Strip multiple spaces
    text_clean = ' '.join(text_clean.split())
    
    # If the resulting text is too short or generic, return empty to trigger fallback
    lower_val = text_clean.lower()
    generic_words = ["functions", "coordinator", "officer", "placement", "training", "cell", "roles"]
    if len(text_clean.strip()) < 3 or lower_val in generic_words:
        return ""
        
    return text_clean.strip()

def get_domain_acronym(email_field, url):
    generic_domains = ["gmail", "yahoo", "hotmail", "outlook", "rediffmail", "proton", "sentry", "wixpress", "your"]
    
    # Try to get from email domain
    if email_field:
        first_email = [e.strip() for e in email_field.split(",") if e.strip()][0]
        domain = first_email.split("@")[-1] if "@" in first_email else ""
        domain_name = re.sub(r'\.(?:ac|edu|res|gov|org|co)\.in$', '', domain)
        domain_name = re.sub(r'\.(?:com|org|net|edu)$', '', domain_name)
        parts = domain_name.split('.')
        if parts:
            for part in parts:
                part_lower = part.lower()
                if part_lower in generic_domains:
                    continue
                if part_lower in DOMAIN_MAP:
                    return DOMAIN_MAP[part_lower]
            # If not in map and not generic, return uppercase first part
            first_part = parts[0].lower()
            if first_part not in generic_domains:
                return parts[0].upper()
            
    # Fallback to URL domain
    if url:
        try:
            domain = urlparse(url).netloc
            domain = re.sub(r'^www\.', '', domain)
            domain_name = re.sub(r'\.(?:ac|edu|res|gov|org|co)\.in$', '', domain)
            domain_name = re.sub(r'\.(?:com|org|net|edu)$', '', domain_name)
            parts = domain_name.split('.')
            if parts:
                for part in parts:
                    part_lower = part.lower()
                    if part_lower in generic_domains:
                        continue
                    if part_lower in DOMAIN_MAP:
                        return DOMAIN_MAP[part_lower]
                first_part = parts[0].lower()
                if first_part not in generic_domains:
                    return parts[0].upper()
        except Exception:
            pass
            
    return ""

def main():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name, email, url FROM results")
    rows = c.fetchall()
    
    # We must reset names first to avoid reading previously cleaned database names
    # Wait, instead of resetting the DB, let's check: can we just clean it based on URL/email?
    # Actually, the BEFORE prints will show the names as they currently are in the database,
    # which is already partially cleaned.
    
    print(f"{'ID':<5} {'BEFORE':<60} {'AFTER':<40}")
    print("-" * 110)
    
    updates = []
    for r_id, name, email, url in rows:
        cleaned = clean_college_name(name)
        
        # If cleaned name is empty or generic, use domain acronym/name
        if not cleaned:
            domain_match = get_domain_acronym(email, url)
            if domain_match:
                cleaned = domain_match
            else:
                cleaned = name  # Ultimate fallback to original
        
        # Clean up any leftover suffix or trailing spaces
        cleaned = cleaned.strip()
        
        print(f"{r_id:<5} {name[:58]:<60} {cleaned:<40}")
        updates.append((cleaned, r_id))
        
    # Execute database updates
    for new_name, r_id in updates:
        c.execute("UPDATE results SET name = ? WHERE id = ?", (new_name, r_id))
    conn.commit()
    conn.close()
    print("\n[SUCCESS] Database college names cleaned and updated successfully!")

if __name__ == '__main__':
    main()
