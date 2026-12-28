"""Claude Code hook launcher. Importing the script lets Python cache its bytecode, which keeps hooks fast."""
import sys

import workspace

sys.exit(workspace.cmd_hook())
