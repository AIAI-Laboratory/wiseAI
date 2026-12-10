"""Configure UTF-8 output for command-line scripts when using terminal streams."""

import sys
from io import TextIOWrapper


def configure_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
