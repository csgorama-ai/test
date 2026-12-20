import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

tweet = """Pune is one of India’s fastest-growing IT cities, yet the condition of its roads often feels like a different story.

Compare Pune’s pothole-ridden roads with many of the well-maintained stretches in Jaipur — and the gap in basic urban infrastructure is hard to ignore.

Pune deserves better roads, not just better promises.

@PMCPune @MahaDGIPR @CMOMaharashtra @Dev_Fadnavis @RajGovOfficial @DcDmJaipur

#Pune #Jaipur #PuneRoads #Roads #Potholes #Infrastructure #Maharashtra #Rajasthan #CivicIssues"""

c.execute("UPDATE tweets SET tweet_text = ? WHERE category = ?", (tweet, 'PMC_Mundhwa_Jadhav_Nagar_Potholes'))
conn.commit()
print('Updated successfully.')
conn.close()
