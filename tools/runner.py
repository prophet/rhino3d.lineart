#! python3
"""Runs job.py (next to this file) inside Rhino and writes its stdout and any
traceback to job.log. Used by rhino_run.sh; not meant to be run directly."""
import io
import os
import runpy
import sys
import traceback

D = os.path.dirname(os.path.abspath(__file__))
buf = io.StringIO()
old = sys.stdout
sys.stdout = buf
try:
    runpy.run_path(os.path.join(D, "job.py"), run_name="__main__")
except BaseException:
    traceback.print_exc(file=buf)
finally:
    sys.stdout = old
    with open(os.path.join(D, "job.log"), "w") as f:
        f.write(buf.getvalue() + "\n[END]\n")
