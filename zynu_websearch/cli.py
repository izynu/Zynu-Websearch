"""CLI entry point for Zynu-Websearch."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .server import run, get_client
from .aggregate import (
    search,
    check_engines,
    list_engines,
    server_info,
    expand_query,
)
from .fetch import fetch
from . import __version__


logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
for noisy in ("httpx", "httpcore", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def cmd_list(verbose: bool) -> int:
    print(json.loads(list_engines(verbose)))
    return 0


def cmd_selftest(query: str, timeout: float) -> int:
    import asyncio

    async def run_test():
        client = get_client()
        result = await check_engines(query, timeout, client)
        report = json.loads(result)
        print(f"selftest query: {query!r}\n")
        for row in report["engines"]:
            if row["ok"]:
                print(f"[ OK ] {row['engine']:16} {row['count']:>2} in {row['seconds']:5.2f}s | {row['top'][:56]}")
            else:
                print(f"[FAIL] {row['engine']:16} {row['seconds']:5.2f}s | {row['error'][:70]}")
        print(f"\n{report['ok']}/{report['total']} engines returned results")
        return 0 if report["ok"] else 1

    return asyncio.run(run_test())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Zynu-Websearch: Universal keyless web-search MCP server")
    ap.add_argument("--transport", default="stdio", choices=["stdio", "http", "sse"],
                    help="MCP transport (default: stdio)")
    ap.add_argument("--host", default="127.0.0.1", help="bind host for http/sse")
    ap.add_argument("--port", type=int, default=8000, help="bind port for http/sse")
    ap.add_argument("--selftest", action="store_true", help="health-check every engine and exit")
    ap.add_argument("--query", default="python tutorial", help="query for --selftest")
    ap.add_argument("--timeout", type=float, default=15.0, help="per-engine timeout for --selftest")
    ap.add_argument("--list", action="store_true", help="list engines and exit")
    ap.add_argument("--verbose", action="store_true", help="show config with --list")
    ap.add_argument("--search", metavar="QUERY", help="one-shot search, prints JSON")
    ap.add_argument("--engines", default="", help="engine spec for --search")
    ap.add_argument("--limit", type=int, default=10, help="result limit for --search")
    ap.add_argument("--site", default="", help="restrict --search to a domain")
    ap.add_argument("--fetch", metavar="URL", help="one-shot page fetch, prints JSON")
    ap.add_argument("--max-chars", type=int, default=20000, help="char cap for --fetch")
    ap.add_argument("--fmt", default="markdown", choices=["markdown", "text", "html"],
                    help="output format for --fetch")
    ap.add_argument("--version", action="store_true", help="print version and exit")
    args = ap.parse_args(argv)

    if args.version:
        print(__version__)
        return 0
    if args.list:
        return cmd_list(args.verbose)
    if args.selftest:
        return cmd_selftest(args.query, args.timeout)
    if args.search:
        import asyncio

        async def run_search():
            client = get_client()
            resp = await search(args.search, limit=args.limit, engines=args.engines,
                                site=args.site, client=client)
            _print(resp.as_dict())
            return 0

        return asyncio.run(run_search())
    if args.fetch:
        import asyncio

        async def run_fetch():
            client = get_client()
            _print(await fetch(args.fetch, max_chars=args.max_chars, fmt=args.fmt, client=client))
            return 0

        return asyncio.run(run_fetch())

    run(args.transport, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
