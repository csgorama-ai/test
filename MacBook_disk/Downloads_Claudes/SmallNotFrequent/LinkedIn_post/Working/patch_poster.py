import re

path = r'/Users/sandeepjain/Downloads/Claudes/LinkedIn_post/linkedin_poster - Copy.py'

with open(path, encoding='utf-8') as f:
    content = f.read()

# 1. Remove the hardcoded POST_CONTENT block
content = re.sub(r'\nPOST_CONTENT = """.*?"""', '', content, flags=re.DOTALL)

# 2. In main(), insert DB load and pass result as POST_CONTENT
old = (
    "def main():\n"
    "    logger.info(\"🚀 Starting LinkedIn Auto-Poster (Visual GUI Mode)\")\n"
    "    \n"
    "    # 1. Grab Browser Focus"
)
new = (
    "def main():\n"
    "    logger.info(\"🚀 Starting LinkedIn Auto-Poster (Visual GUI Mode)\")\n"
    "\n"
    "    POST_CONTENT = load_post_for_today()\n"
    "    if not POST_CONTENT:\n"
    "        return\n"
    "\n"
    "    # 1. Grab Browser Focus"
)
content = content.replace(old, new)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Patch applied successfully!")
