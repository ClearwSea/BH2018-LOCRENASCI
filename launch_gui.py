"""Entry point invoked by BH-LOCRENASCI-Builder (host_api=1)."""
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from packager24.desktop import main

if __name__ == "__main__":
    main()
