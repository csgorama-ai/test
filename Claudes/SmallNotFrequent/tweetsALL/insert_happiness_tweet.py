import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

tweet = """Finland is the happiest country in the world.

India ranks 116th out of 147 countries on the 2026 World Happiness Report.

Maybe the goal of a nation shouldn’t just be becoming the world’s 3rd-largest economy.

Maybe it should be helping its people become some of the happiest on Earth.

GDP measures the size of an economy. Happiness measures the quality of a society

#India #Finland #HappinessReport #Economy #GDP #QualityOfLife #Society #PoliticalSatire"""

# Check if Political_Satire exists
c.execute("SELECT 1 FROM tweets WHERE category='Political_Satire'")
if c.fetchone():
    c.execute("UPDATE tweets SET tweet_text = ? WHERE category = ?", (tweet, 'Political_Satire'))
else:
    c.execute("INSERT INTO tweets (category, tweet_text) VALUES (?, ?)", ('Political_Satire', tweet))

conn.commit()
print('Updated successfully.')
conn.close()
