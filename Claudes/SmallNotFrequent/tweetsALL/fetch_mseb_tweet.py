import sqlite3
db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()
c.execute("SELECT tweet_text FROM tweets WHERE category='MSEB_Outages'")
print(c.fetchone())
conn.close()
