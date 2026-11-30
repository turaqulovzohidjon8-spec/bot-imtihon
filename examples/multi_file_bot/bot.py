import sys
import os
import shutil
import asyncio

base_dir = "/home/container"
current_dir = os.path.dirname(os.path.abspath(__file__))

# 1. Eski shablon handlers papkasini o'chirish
dummy_handlers = os.path.join(current_dir, "handlers")
if os.path.exists(dummy_handlers):
    try:
        shutil.rmtree(dummy_handlers)
    except Exception:
        pass

# 2. Asosiy loyihani sys.path birinchi o'rniga qo'yish
while current_dir in sys.path:
    sys.path.remove(current_dir)

if base_dir in sys.path:
    sys.path.remove(base_dir)
sys.path.insert(0, base_dir)

if 'handlers' in sys.modules:
    del sys.modules['handlers']

# 3. dls_generator.py dan ortiqcha numpy importini avtomatik tuzatish
dls_file = os.path.join(base_dir, "services", "dls_generator.py")
if os.path.exists(dls_file):
    try:
        with open(dls_file, "r", encoding="utf-8") as f:
            code = f.read()
        if "import numpy as np" in code:
            code = code.replace("import numpy as np", "def linspace(s,e,n): return [s+i*(e-s)/(n-1) for i in range(n)] if n>1 else [s]")
            code = code.replace("np.linspace", "linspace")
            with open(dls_file, "w", encoding="utf-8") as f:
                f.write(code)
    except Exception:
        pass

os.chdir(base_dir)

from main import main

if __name__ == "__main__":
    asyncio.run(main())
