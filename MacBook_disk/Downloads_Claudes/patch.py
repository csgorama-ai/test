import sys
import os

folder = r'/Users/sandeepjain/Downloads/Claudes/CollegeFaculty/CollegeFaculty'
scripts = [
    'scrape_faculty_emails.py',
    'campaign_email_sender.py',
    'import_colleges.py'
]

code_to_add = """
import ctypes
if sys.platform == "win32":
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        mode.value &= ~0x0040
        kernel32.SetConsoleMode(handle, mode)
    except:
        pass
"""

for s in scripts:
    p = os.path.join(folder, s)
    if not os.path.exists(p):
        continue
    with open(p, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if "ctypes.windll.kernel32" not in content:
        content = content.replace("import sys", "import sys\n" + code_to_add)
        
    if "if __name__ == '__main__':\n    main()" in content:
        content = content.replace("if __name__ == '__main__':\n    main()", "if __name__ == '__main__':\n    try:\n        main()\n    except Exception as e:\n        import traceback\n        traceback.print_exc()\n        input('\\n[FATAL ERROR] Press Enter to exit...')")
    elif 'if __name__ == "__main__":\n    sys.exit(main())' in content:
        content = content.replace('if __name__ == "__main__":\n    sys.exit(main())', 'if __name__ == "__main__":\n    try:\n        sys.exit(main())\n    except Exception as e:\n        import traceback\n        traceback.print_exc()\n        input("\\n[FATAL ERROR] Press Enter to exit...")')

    with open(p, 'w', encoding='utf-8') as f:
        f.write(content)
