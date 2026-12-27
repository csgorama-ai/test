import sqlite3
import itertools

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
    'Pharma', 'Biotech', 'Mumbai', 'Delhi', 'Bangalore', 'Hyderabad', 
    'Chennai', 'Pune', 'Kolkata', 'Ahmedabad', 'Gurgaon', 'Noida'
]

combinations = [f"{role} {mod}" for role, mod in itertools.product(roles, modifiers)]

db_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/companies_india.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

inserted = 0
for query in combinations:
    try:
        cursor.execute("INSERT OR IGNORE INTO search_queries (query, status) VALUES (?, 'pending')", (query,))
        inserted += cursor.rowcount
    except Exception as e:
        print('Error:', e)
        
conn.commit()
conn.close()

print(f"Generated {len(combinations)} combinations.")
print(f"Successfully injected {inserted} NEW unique search queries into the database!")
