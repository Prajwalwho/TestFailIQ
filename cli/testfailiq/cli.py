"""Command line interface:  python -m testfailiq.cli diagnose build.log"""

import argparse
import json
import os
import sys

from testfailiq import __version__, core


def _read_input(path):
    if path == "-":
        return sys.stdin.buffer.read().decode("utf-8", "replace")
    with open(path, "rb") as handle:
        return handle.read().decode("utf-8", "replace")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="testfailiq", description="Diagnose failed CI and test logs.")
    parser.add_argument("--version", action="version", version=f"testfailiq {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    diagnose = sub.add_parser("diagnose", help="diagnose a failed CI or test log")
    diagnose.add_argument("file", nargs="?", default="-", help="log file, or - to read standard input")
    diagnose.add_argument("--api-url", default=os.environ.get("TESTFAILIQ_API_URL", core.DEFAULT_API_URL),
                          help="API base URL (or set TESTFAILIQ_API_URL) when you self-host")
    diagnose.add_argument("--json", action="store_true", help="print the raw API response")
    diagnose.add_argument("--full", action="store_true", help="send the whole log instead of the failure excerpt")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    try:
        log_text = _read_input(args.file)
    except OSError as error:
        print(f"testfailiq: cannot read {args.file}: {error}", file=sys.stderr)
        return 2
    if not log_text.strip():
        print("testfailiq: the log is empty.", file=sys.stderr)
        return 2

    try:
        result = core.diagnose(core.prepare_log(log_text, full=args.full), api_url=args.api_url)
    except core.DiagnoseError as error:
        print(f"testfailiq: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2) if args.json else core.to_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())