import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

tweets = {
    'Pune_Livable_Roads': """Pune doesn't need more flyovers as much as it needs better roads, continuous footpaths, proper crossings and disciplined parking.

Fix the basics first. A city becomes livable when people can safely walk, cycle and drive without fighting for space every day.

@PMCPune @OfficialPMRDA @CMOMaharashtra

#Pune #PuneCity #PuneRoads #WalkablePune #LivablePune""",

    'Pune_Livable_Traffic': """Pune's traffic problem cannot be solved by building roads forever.

We need:
• Better public transport
• Proper last-mile connectivity
• Signal synchronisation
• Strict enforcement
• Intelligent parking management
• Walkable neighbourhoods

Let's make mobility, not just road construction, the priority.

@PMCPune @OfficialPMRDA @PunePolice @CMOMaharashtra

#PuneTraffic #Pune #PublicTransport #LivablePune""",

    'Pune_Livable_Clean': """A livable Pune needs clean streets, functioning garbage collection, green public spaces and serious action against illegal dumping and garbage burning.

Development shouldn't mean losing the greenery and quality of life that made Pune attractive in the first place.

@PMCPune @OfficialPMRDA @CMOMaharashtra @MahaDGIPR

#CleanPune #GreenPune #Pune #LivablePune #SustainablePune""",

    'Pune_Livable_Civic': """Pune needs a simple civic principle:

Report → Fix → Verify → Close.

Every pothole, broken footpath, overflowing garbage point, damaged streetlight or unsafe junction should have a measurable resolution timeline.

Citizens shouldn't have to complain about the same problem 10 times.

@PMCPune @OfficialPMRDA @CMOMaharashtra

#Pune #CivicSense #GoodGovernance #LivablePune""",

    'Pune_Livable_Vision': """Pune should aim to become India's most livable large city, not merely one of its fastest-growing cities.

That means:
🏙️ Planned growth
🚶 Walkable streets
🚌 Reliable public transport
🌳 Green spaces
💧 Reliable water
🛣️ Better roads
♻️ Proper waste management
⚡ Reliable civic infrastructure

Growth + quality of life must go together.

@PMCPune @OfficialPMRDA @CMOMaharashtra @MahaDGIPR

#Pune #PuneDevelopment #LivablePune #SmartPune #Maharashtra"""
}

for cat, tweet in tweets.items():
    c.execute("SELECT 1 FROM tweets WHERE category=?", (cat,))
    if c.fetchone():
        c.execute("UPDATE tweets SET tweet_text = ? WHERE category = ?", (tweet, cat))
    else:
        c.execute("INSERT INTO tweets (category, tweet_text) VALUES (?, ?)", (cat, tweet))

conn.commit()
print('Updated successfully.')
conn.close()
