import re
with open('debug_comment.html', encoding='utf-8', errors='ignore') as f:
    html = f.read()

idx = html.find('contenteditable="true"')
if idx != -1:
    snippet = html[idx:idx+2500]
    btns = re.findall(r'<button.*?</button>', snippet, re.DOTALL)
    for i, b in enumerate(btns):
        clean_btn = re.sub(r'\s+', ' ', b.replace('\n', ' '))
        print(f'Button {i}:', clean_btn[:200])
else:
    print('Contenteditable not found.')
