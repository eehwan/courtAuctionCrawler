"""실제 사이트 대상 스모크 테스트. 사이트 API가 바뀌었는지 확인할 때만 돌린다.

    COURT_AUCTION_LIVE=1 uv run pytest -m live

요청을 많이 보내면 IP가 차단되므로 테스트 수를 늘리지 말 것.
"""

import os

import pytest

from court_auction.client import CourtAuctionClient

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("COURT_AUCTION_LIVE") != "1", reason="COURT_AUCTION_LIVE=1일 때만 실행"
    ),
]

COURT, CASE = "서울중앙지방법원", "2022타경3944"


@pytest.fixture(scope="module")
def client():
    return CourtAuctionClient()


def test_case_info(client):
    info = client.get_case_info(COURT, CASE)["dma_csBasInf"]
    assert info["userCsNo"] == CASE
    assert info["cortOfcCd"] == "B000210"


def test_documents(client):
    # 사이트 화면은 종국 30일 경과 사건의 문건/송달을 숨기지만 API는 돌려준다.
    data = client.get_case_documents(COURT, CASE)
    assert isinstance(data["dlt_dlvrDtsLst"], list) and data["dlt_dlvrDtsLst"]


def test_schedule_shape(client):
    # 종국 사건이라 사이트 화면엔 기일내역 탭이 없고, API는 빈 목록을 준다.
    assert isinstance(client.get_case_schedule(COURT, CASE)["dlt_dxdyDtsLst"], list)
