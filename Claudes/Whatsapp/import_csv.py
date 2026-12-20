import csv, sqlite3, re

conn = sqlite3.connect('whatsapp_tracker.db')
c = conn.cursor()

try:
    with open('Contact18Jul.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)
        count = 0
        for row in reader:
            timestamp = row[0]
            username = row[1]
            name = row[2]
            mobile_raw = row[3]
            
            # Format mobile
            phone_str = str(mobile_raw).strip()
            digits = re.sub(r'\D', '', phone_str)
            if digits.startswith('0'): digits = digits[1:]
            if len(digits) == 10: mobile_formatted = '91' + digits
            elif len(digits) == 12 and digits.startswith('91'): mobile_formatted = digits
            else: mobile_formatted = digits if len(digits) >= 10 else None
            
            if not mobile_formatted: continue
            
            try:
                c.execute('INSERT INTO candidates (timestamp, username, name, mobile_raw, mobile_formatted, status) VALUES (?, ?, ?, ?, ?, ?)', (timestamp, username, name, mobile_raw, mobile_formatted, 'pending'))
                count += 1
            except sqlite3.IntegrityError:
                pass # Already exists
except Exception as e:
    print(e)
    
conn.commit()
print(f'Imported {count} new contacts.')
