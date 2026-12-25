"""Build the add-on package and run every test, in Chinese and in English.

    BPY_PATH=/path/to/bpy/site-packages python3 tests/run_all.py [zh|en] [test_name ...]

Needs Python with the bpy module (pip install bpy) of the Blender version in
blender_manifest.toml. test_core_plain.py needs no Blender at all.
"""
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIP_DIRS = {".git", "__pycache__", "tests", "tools", "dist"}
# messages the tests provoke on purpose (an invalid config file is refused)
EXPECTED = re.compile(r"$^")  # no tracebacks are expected


def build(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                rel = os.path.relpath(os.path.join(d, f), ROOT)
                if rel.startswith("docs" + os.sep) and rel.endswith(".md"):
                    continue
                if f.endswith((".pyc", ".blend1")):
                    continue
                z.write(os.path.join(d, f), os.path.join("lfsim", rel))


def failed(out, code):
    if code != 0 or "TEST FAIL" in out:
        return True
    blocks = out.split("Traceback (most recent call last):")[1:]
    return any(not EXPECTED.search(b[:1500]) for b in blocks)


def main(argv):
    langs = [a for a in argv if a in ("zh", "en")] or ["zh", "en"]
    names = [a for a in argv if a.startswith("test_")]
    tests = sorted(f for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))
    if names:
        tests = [t for t in tests if t[:-3] in [n.removesuffix(".py") for n in names]]
    zp = os.environ.setdefault("LFSIM_ZIP", os.path.join(ROOT, "dist", "lfsim.zip"))
    build(zp)
    bad = 0
    for lang in langs:
        for t in tests:
            env = dict(os.environ, LFSIM_LANG=lang)
            r = subprocess.run([sys.executable, os.path.join(HERE, t)], cwd=HERE, env=env,
                               capture_output=True, text=True, timeout=1800)
            out = r.stdout + r.stderr
            bad_one = failed(out, r.returncode)
            bad += bad_one
            print("%s  %-22s %s" % (lang, t, "FAIL" if bad_one else "ok"), flush=True)
            if bad_one:
                print("\n".join(out.strip().splitlines()[-15:]))
    print("all passed" if not bad else "%d failed" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
