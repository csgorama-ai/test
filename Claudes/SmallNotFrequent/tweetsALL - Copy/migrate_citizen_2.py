import sqlite3

from tweet_paths import DB_PATH

def save_to_db(category, tweet_text, daily_handle, handles_list):
    # Pad to 31
    days = []
    for i in range(31):
        if i < len(handles_list):
            days.append(handles_list[i])
        else:
            days.append("")
            
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id FROM tweets WHERE category=?", (category,))
    if cursor.fetchone():
        print(f"[{category}] already exists in DB. Deleting to recreate.")
        cursor.execute("DELETE FROM tweets WHERE category=?", (category,))

    insert_query = "INSERT INTO tweets (category, tweet_text, daily_handle"
    for i in range(1, 32):
        insert_query += f", day_{i}"
    insert_query += ") VALUES (?, ?, ?"
    for i in range(1, 32):
        insert_query += ", ?"
    insert_query += ")"
    
    params = [category, tweet_text, daily_handle] + days
    cursor.execute(insert_query, tuple(params))
    conn.commit()
    conn.close()
    print(f"Migrated [{category}]")

def migrate_inc():
    base_tweet = "Suggesting platforms for citizen participation in governance & democracy.\nThese prototypes allow citizens to engage directly with policy-making:\n\U0001f517 https://citizen-parliament-platform.vercel.app/\n\U0001f517 https://comforting-sunflower-7fee69.netlify.app/\nWould love to see such initiatives adopted officially."
    daily_handle = ""
    inc_handles = [
        "@INCIndia", "@RahulGandhi", "@priyankagandhi", "@kharge", 
        "@Jairam_Ramesh", "@kcvenugopalmp", "@ShashiTharoor", "@SachinPilot", 
        "@Pawankhera", "@supriya_sule", "@KartiPC", "@GauravGogoiAsm", 
        "@DrAMSinghvi", "@Rajeev_Gowda", "@salman7khurshid", "@deependerSHooda", 
        "@ManickamTagore", "@AdhirRanjanINC", "@INCKarnataka", "@INCMaharashtra", 
        "@INCUttarPradesh", "@DhruvRathee", "@RavishKumar", "@TheDeshBhakt", 
        "@AkashBanerjee", "@AbhiandNiyu", "@Deshbhakt_", "@SarthakGoswami", 
        "@PrashantKanojia", "@zoo_bear", "@rohini_sgh"
    ]
    save_to_db("Citizen_Participation_INC", base_tweet, daily_handle, inc_handles)

def migrate_others():
    base_tweet = "Suggesting platforms for citizen participation in governance & democracy.\nThese prototypes allow citizens to engage directly with policy-making:\n\U0001f517 https://citizen-parliament-platform.vercel.app/\n\U0001f517 https://comforting-sunflower-7fee69.netlify.app/\nWould love to see such initiatives adopted officially."
    daily_handle = ""
    others_handles = [
        "@arivalayam", "@mkstalin", "@KanimozhiDMK", "@AIADMKOfficial", 
        "@EPSTamilNadu", "@BRSparty", "@KTRBRS", "@KCRBRSparty", 
        "@YSRCParty", "@ysjagan", "@JaiTDP", "@ncbn", 
        "@AITCofficial", "@MamataOfficial", "@bjd_odisha", "@Naveen_Odisha", 
        "@JmmJharkhand", "@HemantSorenJMM", "@RJDforIndia", "@yadavtejashwi", 
        "@JKNC_", "@OmarAbdullah", "@jkpdp", "@MehboobaMufti", 
        "@Akali_Dal_", "@officeofssbadal", "@JJPofficial", "@Dchautala", 
        "@ShivSenaUBT_", "@OfficeofUT", "@NCPspeaks"
    ]
    save_to_db("Citizen_Participation_Others", base_tweet, daily_handle, others_handles)

if __name__ == "__main__":
    print("Starting Migration for remaining Citizen scripts...")
    migrate_inc()
    migrate_others()
    print("Migration Complete.")
