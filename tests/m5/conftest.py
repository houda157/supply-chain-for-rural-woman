import os
import sys

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(RACINE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
ICI = os.path.dirname(__file__)
if ICI not in sys.path:
    sys.path.insert(0, ICI)
