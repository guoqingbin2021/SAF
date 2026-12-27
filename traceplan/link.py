"""Active shared analysis. The original Proof replay uses the sibling _proof archive."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'span'))
from binding import summarize

