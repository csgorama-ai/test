import sqlite3

DB_FILE = r'/Users/sandeepjain/Downloads/Claudes/TPO/tpo_results.db'

PERFECT_NAMES = {
    1: "MES Pune",
    2: "COEP Technological University",
    3: "K. J. Somaiya College of Engineering",
    4: "DAV University",
    5: "OUTR Bhubaneswar",
    6: "Aligarh Muslim University",
    7: "IIT BHU Varanasi",
    8: "RVR & JC College of Engineering",
    9: "Jadavpur University",
    10: "Vishwakarma Government Engineering College",
    11: "Dwarkadas J. Sanghvi College of Engineering",
    12: "Veer Surendra Sai University of Technology",
    13: "MNNIT Allahabad",
    14: "IIT Bombay",
    15: "IIT Delhi",
    16: "HBTU Kanpur",
    17: "IIT Bhilai",
    18: "NIT Jalandhar",
    19: "L.D. College of Engineering",
    20: "IIT Hyderabad",
    21: "ICAI",
    22: "IIT Kanpur",
    23: "Lovely Professional University",
    24: "Ramaiah Institute of Technology",
    25: "IIT Madras",
    26: "ICMAI",
    27: "Ali Yavar Jung National Institute of Speech and Hearing Disabilities",
    28: "Sandip Foundation",
    29: "DY Patil IMCA",
    30: "Defence Institute of Advanced Technology",
    31: "DY Patil CAAC",
    32: "MIT University",
    33: "Samarth Docs",
    34: "Sunshine Group Rajkot",
    35: "Rathinam Group of Institutions",
    36: "SSVPS's College of Engineering",
    37: "MGM University",
    38: "Sentry",
    39: "PES College of Engineering",
    40: "Kawayitri Bahinabai Chaudhari North Maharashtra University",
    41: "Parul University",
    42: "IMR",
    43: "Sant Longowal Institute of Engineering and Technology",
    44: "Dayalbagh Educational Institute",
    45: "MNIT Jaipur",
    46: "COE Osmanabad",
    47: "Netaji Subhas University",
    48: "Parul University"
}

def main():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    for r_id, name in PERFECT_NAMES.items():
        c.execute("UPDATE results SET name = ? WHERE id = ?", (name, r_id))
        
    conn.commit()
    conn.close()
    print("[SUCCESS] Database college names updated with perfect verified names!")

if __name__ == '__main__':
    main()
