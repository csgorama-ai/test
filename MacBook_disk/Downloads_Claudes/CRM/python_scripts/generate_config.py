import json
import sys
import os
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

industries = [
    "IT", "Software", "Tech Startups", "Textile", "Manufacturing", 
    "Real Estate", "Construction", "Healthcare", "Pharmaceutical", "Logistics", 
    "Transportation", "Food and Beverage", "Agriculture", "Finance", "Banking", 
    "Marketing", "Advertising", "E-commerce", "Retail", "Hospitality", 
    "Tourism", "Energy", "Automotive", "Telecommunications", "Media", 
    "Entertainment", "Consulting", "Accounting", "Legal", "Engineering", 
    "Architecture", "Chemical", "Mining", "Oil and Gas", "Furniture", 
    "Printing", "Packaging", "Plastics", "Leather", "Sports Goods", 
    "Surgical Instruments", "Electronics", "IT Services", "Web Development", "App Development", 
    "Game Development", "AI", "Data Science", "Cyber Security", "Cloud Computing"
]

countries = {
    "pakistan": {
        "cities": ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Quetta", "Sialkot", "Gujranwala"],
        "db": r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/pakistan/companies_pakistan.db"
    },
    "india": {
        "cities": ["Mumbai", "Delhi", "Bangalore", "Hyderabad", "Ahmedabad", "Chennai", "Kolkata", "Surat", "Pune", "Jaipur"],
        "db": r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/india/companies_india.db"
    },
    "bangladesh": {
        "cities": ["Dhaka", "Chittagong", "Khulna", "Rajshahi", "Sylhet", "Bogra", "Comilla", "Mymensingh", "Barisal", "Rangpur"],
        "db": r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/bangladesh/companies_bangladesh.db"
    },
    "indonesia": {
        "cities": ["Jakarta", "Surabaya", "Bandung", "Medan", "Bekasi", "Depok", "Tangerang", "Palembang", "Semarang", "Makassar"],
        "db": r"/Users/sandeepjain/Downloads/Claudes/CRM/databases/companies/indonesia/companies_indonesia.db"
    }
}

configs_dir = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs"
os.makedirs(configs_dir, exist_ok=True)

for country, data in countries.items():
    queries = []
    for city in data["cities"]:
        for ind in industries:
            queries.append(f"top {ind.lower()} companies in {city.lower()}")
            
    config = {
        "search_queries": queries,
        "search_db": data["db"],
        "search_num": 20,
        "wiki_page": f"List of companies of {country.title()}",
        "wiki_db": data["db"]
    }
    
    cfg_path = os.path.join(configs_dir, f"config_{country}.json")
    with open(cfg_path, 'w') as f:
        json.dump(config, f, indent=4)
        
print(f"Successfully generated all {len(countries)} config files in Configs directory!")
