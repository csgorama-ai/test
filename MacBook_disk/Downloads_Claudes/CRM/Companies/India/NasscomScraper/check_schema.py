import sqlite3
import pprint

conn = sqlite3.connect(r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/nasscom_companies.db")
cursor = conn.cursor()
cursor.execute("SELECT sql FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
pprint.pprint(tables)
