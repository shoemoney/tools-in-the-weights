"""Tests run against the real tools in the folders named in tools.py; everything is offline (the web tools talk only
to the fake web in fakeweb.py through their replay mode)."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
