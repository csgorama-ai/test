import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

tweet = """Pune vs Mumbai — both major cities, but a very different experience when it comes to power supply.

Mumbai enjoys remarkably stable electricity, while Pune continues to face frequent power disruptions and outages. For a city growing as fast as Pune, reliable electricity shouldn’t be a luxury.

@MSEDCL @CMOMaharashtra @Dev_Fadnavis @PMCPune

Infrastructure needs to keep pace with growth.

#Pune #Mumbai #Maharashtra #PowerCut #Electricity #Infrastructure #MSEDCL"""

c.execute("UPDATE tweets SET tweet_text = ? WHERE category = ?", (tweet, 'MSEB_Outages'))
conn.commit()
print('Updated successfully.')
conn.close()
