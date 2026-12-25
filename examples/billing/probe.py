"""Conventional test driver. No dependency on the framework."""

import json
import os

from worker import main


def record(step, **fields):
    with open(os.environ["EVIDENCE"], "a") as stream:
        stream.write(json.dumps({"step": step, **fields}) + "\n")
    if step == os.getenv("BREAK_AT"):
        os._exit(73)


main(record)
