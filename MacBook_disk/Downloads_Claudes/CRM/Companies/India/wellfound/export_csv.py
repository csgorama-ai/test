import csv
import database

def export_to_csv():
    conn = database.init_db()
    
    # Fetch companies and their emails
    # Using LEFT JOIN so even companies with no emails are exported (but you can change to JOIN to only get successes)
    rows = conn.execute('''
        SELECT c.name, c.website, c.status, GROUP_CONCAT(e.email) as emails
        FROM companies c
        LEFT JOIN emails e ON c.id = e.company_id
        GROUP BY c.id
        ORDER BY c.name
    ''').fetchall()
    
    output_file = 'wellfound_exported.csv'
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['Company Name', 'Website', 'Status', 'Emails'])
        for r in rows:
            writer.writerow([r['name'], r['website'], r['status'], r['emails']])
            
    print(f"[EXPORT] Successfully exported {len(rows)} companies to {output_file}")
    conn.close()

if __name__ == '__main__':
    export_to_csv()
