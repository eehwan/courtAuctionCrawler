"""법원경매 사건 조회 명령행 도구."""

from __future__ import annotations

import argparse
import json
import sys

from .client import COURT_CODES, TABS, CourtAuctionClient, CourtAuctionError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="법원 경매 정보 요청 스크립트",
    )
    parser.add_argument(
        "court",
        nargs="?",
        default="수원지방법원",
        choices=COURT_CODES.keys(),
        metavar="court",
        help="법원명 (예: 서울중앙지방법원)",
    )
    parser.add_argument(
        "csNo",
        nargs="?",
        default="2023타경2977",
        metavar="csNo",
        help="사건번호 (예: 2022타경3944)",
    )
    parser.add_argument(
        "-t",
        "--tab",
        default="기일내역",
        choices=TABS.keys(),
        help="가져올 정보 탭 (기본값: 기일내역)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = CourtAuctionClient().fetch(args.court, args.csNo, args.tab)
    except CourtAuctionError as err:
        print(f"오류: {err}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
