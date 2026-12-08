"""이전 main.py 사용 방식(명령행, import)이 계속 동작하는지 확인한다."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from court_auction.client import CaseNotFoundError

ROOT = Path(__file__).resolve().parent.parent

# 리팩터링 전 main.py의 상수 (커밋 3f636ad)
OLD_URL_LIST = {
    "사건내역": "https://www.courtauction.go.kr/pgj/pgj15A/selectAuctnCsSrchRslt.on",
    "기일내역": "https://www.courtauction.go.kr/pgj/pgj15A/selectCsDtlDxdyDts.on",
    "문건/송달내역": "https://www.courtauction.go.kr/pgj/pgj15A/selectDlvrOfdocDtsDtl.on",
}
OLD_PAYLOAD_LIST = {
    "사건내역": "dma_srchCsDtlInf",
    "기일내역": "dma_srchDxdyDtsLst",
    "문건/송달내역": "dma_srchDlvrOfdocDts",
}


@pytest.fixture
def legacy():
    spec = importlib.util.spec_from_file_location("legacy_main", ROOT / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_old_constants(legacy):
    assert legacy.URL_LIST == OLD_URL_LIST
    assert legacy.PAYLOAD_LIST == OLD_PAYLOAD_LIST
    assert len(legacy.COURT_CODES) == 60
    assert legacy.COURT_CODES["서울중앙지방법원"] == "B000210"


def test_old_main_signature(legacy, monkeypatch):
    calls = []

    class FakeClient:
        def fetch(self, court, cs_no, tab):
            calls.append((court, cs_no, tab))
            return {"dlt_dxdyDtsLst": []}

    monkeypatch.setattr(legacy, "CourtAuctionClient", FakeClient)
    assert legacy.main("서울중앙지방법원", "2022타경3944", "기일내역") == {"dlt_dxdyDtsLst": []}
    assert calls == [("서울중앙지방법원", "2022타경3944", "기일내역")]


def test_old_main_raises_new_errors(legacy, monkeypatch):
    class FakeClient:
        def fetch(self, court, cs_no, tab):
            raise CaseNotFoundError("없음")

    monkeypatch.setattr(legacy, "CourtAuctionClient", FakeClient)
    with pytest.raises(CaseNotFoundError):
        legacy.main("서울중앙지방법원", "2025타경100", "사건내역")


def test_run_as_file_help():
    out = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "-h"], capture_output=True, text=True, check=True
    ).stdout
    assert out.startswith(
        "usage: main.py [-h] [-t {사건내역,기일내역,문건/송달내역}] [court] [csNo]"
    )
    assert "법원 경매 정보 요청 스크립트" in out
