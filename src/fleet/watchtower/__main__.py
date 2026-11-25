"""`python -m src.fleet.watchtower` starts the hub on an admin PC (see hub.py)."""

import sys

from src.fleet.watchtower.hub import main

if __name__ == "__main__":
    sys.exit(main())
