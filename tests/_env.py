"""Where the tests find things. Override with environment variables:

LFSIM_ZIP  the packaged add-on to install (default: ../dist/lfsim.zip, built by run_all.sh)
BPY_PATH   extra folders to put on sys.path so `import bpy` works (the bpy wheel's site-packages)
LFSIM_LANG zh or en: which interface language to test
"""
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ZIP = os.environ.get("LFSIM_ZIP", os.path.join(ROOT, "dist", "lfsim.zip"))
TMP = os.path.join(tempfile.gettempdir(), "lfsim_test")
os.makedirs(TMP, exist_ok=True)
for p in os.environ.get("BPY_PATH", "").split(os.pathsep):
    if p and p not in sys.path:
        sys.path.append(p)
