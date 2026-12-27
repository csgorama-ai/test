import sys
from faculty_db import connect

def main():
    priority_states = [
        "Kerala",
        "Tamil Nadu",
        "Assam",
        "Goa",
        "Andhra Pradesh",
        "Telangana",
        "Rajasthan",
        "Tripura",
        "Mizoram",
        "Jammu and Kashmir"
    ]
    conn = connect()
    
    # 1. Check priority states first
    for s in priority_states:
        count = conn.execute(
            '''SELECT COUNT(*) FROM scrape_queue q 
               JOIN colleges c ON c.aishe_code = q.aishe_code 
               WHERE q.status = 'pending' AND c.web_url IS NOT NULL AND TRIM(c.web_url) != '' AND c.state = ?''',
            (s,)
        ).fetchone()[0]
        if count > 0:
            print(s)
            sys.exit(0)
            
    # 2. If priority states are fully processed, find ANY state that still has pending colleges
    next_state = conn.execute(
        '''SELECT c.state FROM scrape_queue q 
           JOIN colleges c ON c.aishe_code = q.aishe_code 
           WHERE q.status = 'pending' AND c.web_url IS NOT NULL AND TRIM(c.web_url) != '' 
           GROUP BY c.state 
           ORDER BY COUNT(*) DESC LIMIT 1'''
    ).fetchone()
    
    if next_state:
        print(next_state[0])
        sys.exit(0)

    # 3. If no pending colleges found in the entire database
    print("")

if __name__ == "__main__":
    main()
