import sqlite3

from tweet_paths import DB_PATH

def save_to_db(category, tweet_text, daily_handle, handles_list):
    # Pad to 31
    days = []
    for i in range(31):
        if i < len(handles_list):
            days.append(handles_list[i])
        else:
            # If we run out of handles, loop them or just keep empty
            # For Airtel's 14 handles, let's loop them. For others, keep empty.
            if handles_list and len(handles_list) < 31:
                days.append(handles_list[i % len(handles_list)])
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

def migrate_jio():
    base_tweet = "@JioCare, experiencing extremely poor signal strength inside major malls in Pune (e.g., Phoenix Marketcity, Amanora Mall). Calls drop frequently, and data connectivity is unreliable—urgently need better indoor coverage to improve user experience."
    daily_handle = "@reliancejio @TRAI @DoT_India"
    save_to_db("Jio", base_tweet, daily_handle, [])

def migrate_ub():
    base_tweet = "@UnionBankTweets Unable to register or create an account in your mobile banking app. Keeps failing at verification step. This is very frustrating as I need to use the app urgently."
    daily_handle = "@RBI @FinMinIndia @DoT_India @consumerforum"
    save_to_db("UB_Bank", base_tweet, daily_handle, [])

def migrate_mseb():
    base_tweet = "@MSEDCL @CMDMSEDCL @CollectorPune @PuneDM Why no timely alerts for power cuts? Inform us about disruptions, restoration time, when power is back, and any fluctuations."
    daily_handle = ""
    save_to_db("MSEB_Power", base_tweet, daily_handle, [])

def migrate_citizen():
    base_tweet = "Suggesting platforms for citizen participation in governance & democracy.\nThese prototypes allow citizens to engage directly with policy-making:\n\U0001f517 https://citizen-parliament-platform.vercel.app/\n\U0001f517 https://comforting-sunflower-7fee69.netlify.app/\nWould love to see such initiatives adopted officially."
    daily_handle = ""
    aap_handles = [
        "@AamAadmiParty", "@AAP_Kerala", "@AAP4Jharkhand", "@AAPChhattisgarh", 
        "@AAPDelhi", "@AAPGoa", "@AAPGujarat", "@AAPHaryana", "@AAPKarnataka", 
        "@AAPMaharashtra", "@AAPMPOfficial", "@AAPPunjab", "@AAPRajasthan", 
        "@AAPTELANGANA", "@AAPUttarPradesh", "@AatishiAAP", "@ArvindKejriwal", 
        "@BhagwantMann", "@CYSS", "@HarjotBains", "@ImranHussaain", 
        "@JasmineShahAAP", "@JSTomarAAP", "@KailashGahlot", "@KuldeepSinghAAP", 
        "@MeetHayer", "@Raghav_Chadha", "@SanjayAzadSln", "@SatyendarJain", 
        "@Saurabh_MLAgk", "@AAPBihar"
    ]
    save_to_db("Citizen_Participation", base_tweet, daily_handle, aap_handles)

def migrate_airtel():
    base_tweet = "@Airtel_Presence @airtelindia Please activate my voicemail. The short code given results in error. Screenshot already shared\n\n @TRAI @DoT_India"
    daily_handle = ""
    airtel_handles = [
        "@AshwiniVaishnaw", "@OfficeOfAshwini", "@MoC_GoI", "@GoI_MeitY",
        "@PMOIndia", "@DigitalIndia", "@CSCegov_", "@UIDAI",
        "@DARPG_GoI", "@CPGRAMS", "@mygovindia", "@MahaCyber1",
        "@MahaDGIPR", "@CMOMaharashtra"
    ]
    save_to_db("Airtel_Voicemail", base_tweet, daily_handle, airtel_handles)

if __name__ == "__main__":
    print("Starting Migration for remaining scripts...")
    migrate_jio()
    migrate_ub()
    migrate_mseb()
    migrate_citizen()
    migrate_airtel()
    print("Migration Complete.")
