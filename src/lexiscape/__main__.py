"""Run from the project root with python -m lexiscape."""

import argparse
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from pathlib import Path
from sqlite3 import Error as DatabaseError

from .audit import UNIT, client
from .batch import run
from .catalog import export, load
from .daily import HOURS, ZONE, current, draw, selected, site, slot
from .models import Transport


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="lexiscape", description="词库、定时壁纸与本地审核"
    )
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="列出公开词库")
    commands.add_parser("export", help="从审核库导出词库").add_argument(
        "--count", type=int, default=1000
    )
    pages = commands.add_parser("site", help="构建 Pages 站点")
    pages.add_argument("--date", type=date.fromisoformat)
    gen = commands.add_parser("render", help="按需渲染壁纸")
    for cmd in (pages, gen):
        cmd.add_argument("--offline", action="store_true", help="仅使用本地图片缓存")
    which = gen.add_mutually_exclusive_group(required=True)
    which.add_argument("--all", action="store_true")
    which.add_argument("--id")
    which.add_argument("--word")
    which.add_argument("--today", action="store_true")
    which.add_argument("--current", action="store_true")
    which.add_argument("--date", type=date.fromisoformat)
    batch = commands.add_parser("batch", help="本地审核和相簿导出")
    batch.add_argument(
        "--name",
        "--batch",
        dest="batch",
        required=True,
        help="完整相簿名，同名重新生成",
    )
    batch.add_argument("--count", type=int, default=24, help="全局目标总数")
    mode = batch.add_mutually_exclusive_group()
    mode.add_argument(
        "--download", action="store_true", help="仅下载已审核的高清图，不调用模型"
    )
    mode.add_argument(
        "--dry-run", action="store_true", help="只计算已审核的全局配对，不写文件"
    )
    mode.add_argument(
        "--live", action="store_true", help="下载照片并向北京区百炼发送裁切图及候选词义"
    )
    batch.add_argument(
        "--review-only", action="store_true", help="只审核入库，不下载高清图或渲染"
    )
    batch.add_argument("--budget", help="本批累计人民币限额，在线必填")
    return root


def run_batch(p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.review_only and not args.live:
        p.error("--review-only requires --live")
    send: Transport | None = None
    budget = 0
    if args.live:
        try:
            amount = Decimal(args.budget or "0")
        except InvalidOperation:
            p.error("Invalid --budget")
        if not amount.is_finite() or amount <= 0:
            p.error("--live requires a positive --budget")
        budget = int(amount * UNIT)
        send = client(
            os.getenv("DASHSCOPE_WORKSPACE_ID", ""), os.getenv("DASHSCOPE_API_KEY", "")
        )
    elif args.budget is not None:
        p.error("--budget requires --live")
    result = run(
        Path.cwd(),
        args.batch,
        args.count,
        dry=args.dry_run,
        download=args.download,
        review_only=args.review_only,
        send=send,
        budget=budget,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def dispatch(argv: list[str]) -> None:
    p = parser()
    # Preserve the existing flag-only invocation for batch users.
    if argv and argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["batch", *argv]
    args = p.parse_args(argv)
    if args.command == "batch":
        run_batch(p, args)
        return
    if args.command == "export":
        if args.count < 1:
            p.error("count must be positive")
        print(f"{export(args.count)} items -> catalog.json")
        return
    catalog = load()
    items = catalog["items"]
    now = datetime.now(ZONE)
    if args.command == "list":
        for r in items:
            print(
                r["id"], r["lemma"], r["phonetic"], r["gloss"], r["photo_id"], sep="\t"
            )
        return
    if args.command == "site":
        return site(catalog, args.date or now.date(), args.offline)
    if args.current:
        plan = [slot(catalog, *current(now))]
    elif args.today or args.date:
        plan = [slot(catalog, args.date or now.date(), h) for h in HOURS]
    else:
        plan = [
            (f"{r['id']:04}-{r['lemma']}.jpg", r)
            for r in selected(items, args.id, args.word)
        ]
    folder = Path("output/render")
    folder.mkdir(parents=True, exist_ok=True)
    for name, row in plan:
        draw(row, folder / name, args.offline)
        print(folder / name)


def main() -> None:
    try:
        dispatch(sys.argv[1:])
    except (ValueError, RuntimeError, OSError, DatabaseError, HTTPException) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
