import sys
import os
import asyncio

# 1. main.py faylini avtomatik qidirish (asosiy papka yoki biror ichki papka bo'lsa ham topadi)
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.abspath(os.path.join(current_dir, '..'))

candidates = [
    parent_dir,
    os.path.join(parent_dir, 'bot_files'),
    os.path.join(parent_dir, 'bot imtihon'),
    current_dir,
]

found_dir = None
for c in candidates:
    if os.path.exists(os.path.join(c, 'main.py')):
        found_dir = c
        break

if not found_dir:
    for root, dirs, files in os.walk(parent_dir):
        if 'main.py' in files and '.venv' not in root:
            found_dir = root
            break

if found_dir:
    os.chdir(found_dir)
    if found_dir not in sys.path:
        sys.path.insert(0, found_dir)
else:
    # Agar hech qayerda topilmasa, parent_dir qo'shiladi
    os.chdir(parent_dir)
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)

# main.py ni ishga tushirish
from main import main

if __name__ == "__main__":
    asyncio.run(main())


