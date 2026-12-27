import sqlite3

def test():
    conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db")
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO companies (name, category, website, source_url)
        VALUES ('BrainStation-23', 'IT', 'https://brainstation-23.com/', 'test')
    """)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    test()
