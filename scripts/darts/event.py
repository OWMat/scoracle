"""The event the darts scripts work on: its folder and the files in it.

Every script in this folder takes its paths from here. For next season's tournament, change
EVENT_NAME and the rules file name; nothing else needs to follow.
"""

from scoracle.core.config import PROJECT_ROOT

EVENT_NAME = "darts-2026"
EVENT = PROJECT_ROOT / "events" / EVENT_NAME
TOURNAMENT = EVENT / "tournament"  # edited by hand, or written by the fetch scripts
STATE_FILE = TOURNAMENT / "state.yaml"
ODDS_FILE = TOURNAMENT / "odds.csv"
ASSUMPTIONS_FILE = TOURNAMENT / "assumptions.yaml"
RULES_FILE = EVENT / "rules" / "scorito_darts_wc_2027.yaml"
REPORTS = EVENT / "reports"  # generated
SITE_FOLDER = PROJECT_ROOT / "website" / EVENT_NAME
