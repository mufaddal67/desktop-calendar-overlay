"""macOS launcher: reuses the shared app in src/main.py."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from main import main  # src/main.py

if __name__ == "__main__":
    main()
