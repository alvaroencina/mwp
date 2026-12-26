"""Claude Code hook launcher. Importing mwp lets Python cache its bytecode, which keeps hooks fast."""
import sys

import mwp

sys.exit(mwp.cmd_hook())
