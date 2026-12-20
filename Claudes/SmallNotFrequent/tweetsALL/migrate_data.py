import os
import sqlite3
import re
import glob

from tweet_paths import DB_PATH

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    columns = ["id INTEGER PRIMARY KEY AUTOINCREMENT", 
               "category TEXT UNIQUE", 
               "tweet_text TEXT", 
               "daily_handle TEXT"]
    for i in range(1, 32):
        columns.append(f"day_{i} TEXT")
        
    query = f"CREATE TABLE IF NOT EXISTS tweets ({', '.join(columns)})"
    cursor.execute(query)
    conn.commit()
    conn.close()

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
        print(f"[{category}] already exists in DB. Skipping.")
        conn.close()
        return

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

def migrate_cricket():
    path = r"Cricket\criclens_tweet.py"
    if not os.path.exists(path): return
    
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
        
    # Extract Base Tweet
    base_match = re.search(r'BASE_TWEET\s*=\s*\(\s*"([^"]+)"\s*"([^"]+)"\s*"([^"]+)"\s*"([^"]+)"\s*"([^"]+)"\s*\)', content)
    base_tweet = ""
    if base_match:
        base_tweet = "".join(base_match.groups())
    else:
        # Fallback simpler regex
        base_tweet = "Built CricLens — AI-powered T20 cricket analytics. Compare Kohli vs Rohit vs Babar. Filter by phase, bowler type, match stage & venue. Live strike rates & averages. 3,500+ matches, GPT-4o-mini, Next.js 14. https://criclens.vercel.app/"
        
    # Extract handles
    org_match = re.search(r'ORG_HANDLES\s*=\s*\[(.*?)\]', content, re.DOTALL)
    player_match = re.search(r'PLAYER_HANDLES\s*=\s*\[(.*?)\]', content, re.DOTALL)
    
    handles = []
    if org_match and player_match:
        orgs = re.findall(r'"(@[^"]+)"', org_match.group(1))
        players = re.findall(r'"(@[^"]+)"', player_match.group(1))
        for o, p in zip(orgs, players):
            handles.append(f"{o} {p}")
            
    if base_tweet and handles:
        save_to_db("Cricket", base_tweet, "", handles)

def migrate_pmc_road():
    path = r"PMC\APMC_Road_Safety_Tweet.py"
    if not os.path.exists(path): return
    
    base_tweet = "Ban unregulated speed breakers that damage vehicles, waste fuel, delay ambulances, and force high ground clearance. Adopt milled/transverse and modular rumble strips instead—safer and standard."
    daily_handle = "@PMCPune"
    save_to_db("PMC_Road_Safety", base_tweet, daily_handle, [])

def migrate_pmc():
    path = r"PMC\pmc.py"
    if not os.path.exists(path): return
    
    base_tweet = "The roads outside Hadapsar Railway Station are very narrow, leading to traffic congestion whenever a train arrives. The cross-road near Deccan Paper Mill which was dug up for past 3 months, is now being covered but it is not being paved, plus the junction of this road with Rly Station is very small making it difficult to make a turn."
    daily_handle = "@pmcpune @PuneCityTraffic @PuneCityPolice"
    save_to_db("PMC_Hadapsar", base_tweet, daily_handle, [])

if __name__ == "__main__":
    print("Starting Migration...")
    init_db()
    migrate_cricket()
    migrate_pmc_road()
    migrate_pmc()
    print("Migration Complete.")
