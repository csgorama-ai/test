import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

tweet = """The situation in **Mundhwa, Pune** has become alarming. Poorly maintained roads, chaotic traffic management, and garbage accumulation are creating serious safety, health and quality-of-life concerns for residents.

This needs urgent intervention from the concerned authorities, with a clear action plan, accountability and regular monitoring.

@PMCPune @MundhwaPolice @PuneCityPolice @CMOMaharashtra @Dev_Fadnavis

#Mundhwa #Pune #PuneProblems #PuneRoads #Traffic #Garbage #CivicIssues #PuneMunicipalCorporation"""

c.execute("UPDATE tweets SET tweet_text = ? WHERE category = ?", (tweet, 'PMC_Mundhwa_Jadhav_Nagar_Potholes'))
conn.commit()
print('Updated successfully.')
conn.close()
