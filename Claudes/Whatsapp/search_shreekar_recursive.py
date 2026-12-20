import os

directory = r"/Users/sandeepjain/Downloads/Claudes/Whatsapp"

print("Searching recursively...")
for root, dirs, files in os.walk(directory):
    for file in files:
        if file.endswith((".csv", ".txt", ".json", ".py", ".bak")):
            path = os.path.join(root, file)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for i, line in enumerate(f):
                        if "Shreekar" in line or "shreekar" in line or "Nyayapathi" in line:
                            print(f"Found in {path} at line {i+1}: {line.strip()}")
            except UnicodeDecodeError:
                pass
            except Exception as e:
                print(f"Error reading {path}: {e}")
