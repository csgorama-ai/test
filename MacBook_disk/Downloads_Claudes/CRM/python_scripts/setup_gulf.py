import os
import sqlite3
import itertools

# 1. Setup Directories
base_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM'
gulf_dir = os.path.join(base_dir, 'Companies', 'Gulf')
os.makedirs(gulf_dir, exist_ok=True)
launchers_dir = os.path.join(base_dir, 'Launchers', 'Gulf Company')
os.makedirs(launchers_dir, exist_ok=True)

# 2. Setup Database
db_path = os.path.join(gulf_dir, 'companies_gulf.db')
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute('''
    CREATE TABLE IF NOT EXISTS companies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE,
        category TEXT,
        website TEXT,
        source_url TEXT
    )
''')
cursor.execute('''
    CREATE TABLE IF NOT EXISTS emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER,
        email TEXT,
        source_page TEXT,
        FOREIGN KEY(company_id) REFERENCES companies(id)
    )
''')
cursor.execute('''
    CREATE TABLE IF NOT EXISTS search_queries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT UNIQUE,
        status TEXT DEFAULT 'pending'
    )
''')
conn.commit()

# 3. Populate Gulf Search Queries
roles = [
    'Data Scientist', 'Product Manager', 'QA Engineer', 'DevOps', 
    'System Administrator', 'Network Engineer', 'Business Analyst', 
    'HR Manager', 'Sales Executive', 'Marketing Manager', 'Operations Manager', 
    'Project Manager', 'Graphic Designer', 'UI UX Designer', 'Content Writer', 
    'SEO Executive', 'Digital Marketing', 'Accountant', 'Finance Manager', 
    'Legal Advisor', 'Customer Support', 'Technical Support', 'Mobile Developer', 
    'iOS Developer', 'Android Developer', 'Cloud Engineer', 'Cyber Security', 
    'Data Analyst', 'Machine Learning', 'Artificial Intelligence', 'Blockchain', 
    'Full Stack Developer', 'Frontend Developer', 'Backend Developer', 
    'Python Developer', 'Java Developer', 'C++ Developer', 'Embedded Systems'
]

modifiers = [
    'IT', 'Software', 'Technology', 'Healthcare', 'Finance', 'Banking', 
    'Retail', 'E-commerce', 'Manufacturing', 'Automotive', 'Real Estate', 
    'Construction', 'Education', 'Logistics', 'Supply Chain', 'Telecom', 
    'Media', 'Entertainment', 'Hospitality', 'Consulting', 'BPO', 'FMCG', 
    'Pharma', 'Biotech', 
    # Gulf specific modifiers
    'Dubai', 'Abu Dhabi', 'UAE', 'Saudi Arabia', 'Riyadh', 'Jeddah', 
    'Qatar', 'Doha', 'Oman', 'Muscat', 'Kuwait', 'Bahrain', 'Middle East'
]

combinations = [f"{role} {mod}" for role, mod in itertools.product(roles, modifiers)]

inserted = 0
for query in combinations:
    try:
        cursor.execute("INSERT OR IGNORE INTO search_queries (query, status) VALUES (?, 'pending')", (query,))
        inserted += cursor.rowcount
    except Exception:
        pass
        
conn.commit()
conn.close()

print(f"Created Database and injected {inserted} Gulf search queries.")
