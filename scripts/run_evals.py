"""Run the prompt-regression eval suite. Intended as the pre-merge gate for any
prompt change (the roadmap's 'CI rule'). Exits non-zero on failure.

Usage:  python scripts/run_evals.py
"""
import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-m", "eval", "-v"]))
