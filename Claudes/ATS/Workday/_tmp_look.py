import re, sys
html = open(sys.argv[1], encoding="utf8", errors="ignore").read()
i = html.find(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
print("at", i)
seg = html[i - 2500:i + 2500]
seg = re.sub(r'class="[^"]*"', '', seg)
seg = re.sub(r'<svg.*?</svg>', '', seg, flags=re.S)
seg = re.sub(r'<(div|span|p)\s*>|</(div|span|p)>', '', seg)
print(seg)
