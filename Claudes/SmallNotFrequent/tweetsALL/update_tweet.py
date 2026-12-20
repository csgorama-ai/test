import sqlite3

db_path = '/Users/sandeepjain/Downloads/Claudes/SmallNotFrequent/tweetsALL/tweets.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("SELECT id, tweet_text FROM tweets WHERE category='Political_Satire' ORDER BY id DESC LIMIT 1")
row = c.fetchone()
if row:
    tweet_id = row[0]
    tweet = row[1]
    
    tweet = tweet.replace(
        'I want inflation.', 
        'I want inflation. I want taxes. I want bureaucracy. I want excuses. I want Jumlas.'
    )
    
    c.execute('UPDATE tweets SET tweet_text = ? WHERE id = ?', (tweet, tweet_id))
    conn.commit()
    print('Updated successfully.')
else:
    print('No tweet found.')

conn.close()
