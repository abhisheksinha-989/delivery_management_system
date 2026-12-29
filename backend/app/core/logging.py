import logging
import sys

from rich.console import Console
from rich.logging import RichHandler


def setup_logging() -> None:
    # every module logs under "app.", so one handler here covers all of them
    logger = logging.getLogger("app")

    if logger.handlers:  # already set up (uvicorn reload, tests)
        return

    handler = RichHandler(
        # the real stderr, because celery swaps out sys.stderr
        console=Console(file=sys.__stderr__),
        show_path=False,
        rich_tracebacks=True,
        log_time_format="%H:%M:%S",
    )
    handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))

    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # otherwise some lines show up twice