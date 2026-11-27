"""Entry point: ``python -m autoprice_copilot.mcp_server`` serves the tools over stdio.

Startup errors (listings never downloaded, model never trained, index never built) are
not caught: their message already names the command to run, and it reaches the client's
log through stderr. stdout belongs to the protocol, so nothing else may write to it.
"""

import logging
import sys

from autoprice_copilot.config import Settings
from autoprice_copilot.mcp_server.server import create_server
from autoprice_copilot.wiring import build_toolbox

LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"


def main() -> None:
    """Build the tools from the environment's settings and serve them over stdio."""
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT, stream=sys.stderr)
    create_server(build_toolbox(Settings())).run("stdio")


if __name__ == "__main__":
    main()
