"""`python -m src.fleet.sentry ...` starts SENTRY on a training PC (see agent.py)."""

import sys

from src.fleet.sentry.agent import main

if __name__ == "__main__":
    sys.exit(main())
