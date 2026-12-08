"""
법원 경매 정보 요청 스크립트

이전 사용법을 그대로 지원하는 진입점이다. 구현은 src/court_auction에 있다.

    python main.py [court] [csNo] [-t 탭]      # 명령행
    from main import main, COURT_CODES        # 코드에서 사용
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from court_auction import cli
from court_auction.client import BASE_URL, COURT_CODES, TABS, CourtAuctionClient

URL_LIST = {tab: BASE_URL + path for tab, (path, _) in TABS.items()}
PAYLOAD_LIST = {tab: map_key for tab, (_, map_key) in TABS.items()}

__all__ = ["COURT_CODES", "PAYLOAD_LIST", "URL_LIST", "main"]

_client = None


def main(court, cs_no, tab):
    """
    법원 경매 정보를 요청한다.

    :param court: 법원명 (예: '서울중앙지방법원')
    :param cs_no: 사건번호 (형식: '2022타경3944')
    :param tab: 가져올 정보 탭 ('사건내역', '기일내역', '문건/송달내역')
    :return: 응답의 data (dict)
    :raises court_auction.CourtAuctionError: IP 차단, 없는 사건, 사이트 오류, 잘못된 입력
    """
    global _client
    if _client is None:
        _client = CourtAuctionClient()
    return _client.fetch(court, cs_no, tab)


if __name__ == "__main__":
    sys.exit(cli.main())
