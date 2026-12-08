import json

import pytest
import requests

from court_auction.client import (
    INDEX_URL,
    ApiError,
    BlockedError,
    CaseNotFoundError,
    CourtAuctionClient,
    InvalidInputError,
    court_code,
    normalize_case_number,
)


def make_response(body, status=200):
    resp = requests.Response()
    resp.status_code = status
    resp._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    return resp


class FakeSession(requests.Session):
    def __init__(self, responses):
        super().__init__()
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, None))
        return make_response("<html></html>")

    def post(self, url, json=None, **kwargs):
        self.calls.append(("POST", url, json))
        return self.responses.pop(0)


def ok(data):
    return make_response({"status": 200, "message": "", "errors": None, "data": data})


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2022타경3944", "20220130003944"),
        ("2024타경110123", "20240130110123"),
        (" 2022 타경 3944 ", "20220130003944"),
    ],
)
def test_normalize_case_number(raw, expected):
    assert normalize_case_number(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "3944", "2022타기3944", "22타경3944", "2022타경0", "2022타경1234567"]
)
def test_normalize_case_number_rejects(raw):
    with pytest.raises(InvalidInputError):
        normalize_case_number(raw)


def test_court_code_suggests_candidates():
    assert court_code("서울중앙지방법원") == "B000210"
    with pytest.raises(InvalidInputError, match="서울중앙지방법원"):
        court_code("서울중앙")


def test_fetch_builds_site_payload_and_reuses_session():
    session = FakeSession([ok({"dlt_dxdyDtsLst": []}), ok({"dlt_dlvrDtsLst": []})])
    client = CourtAuctionClient(min_interval=0, session=session)

    assert client.get_case_schedule("서울중앙지방법원", "2022타경3944") == {"dlt_dxdyDtsLst": []}
    client.get_case_documents("고양지원", "2025타경12")

    assert session.calls[0] == ("GET", INDEX_URL, None)
    assert session.calls[1][1].endswith("/pgj/pgj15A/selectCsDtlDxdyDts.on")
    assert session.calls[1][2] == {
        "dma_srchDxdyDtsLst": {"cortOfcCd": "B000210", "csNo": "20220130003944"}
    }
    # 두 번째 호출은 첫 페이지를 다시 받지 않는다.
    assert [c[0] for c in session.calls] == ["GET", "POST", "POST"]
    assert session.calls[2][2] == {
        "dma_srchDlvrOfdocDts": {"cortOfcCd": "B214807", "csNo": "20250130000012", "srchFlag": "F"}
    }


def test_blocked_ip_is_reported():
    blocked = make_response(
        {
            "status": 200,
            "message": "해당 IP는 비정상적인 접속으로 보안정책에의하여 차단되었습니다.",
            "errors": None,
            "data": {"ipcheck": False},
        }
    )
    client = CourtAuctionClient(min_interval=0, session=FakeSession([blocked]))
    with pytest.raises(BlockedError, match="차단"):
        client.get_case_schedule("서울중앙지방법원", "2022타경3944")


def test_missing_case_raises_not_found():
    client = CourtAuctionClient(
        min_interval=0, session=FakeSession([ok({"ipcheck": True, "dma_csBasInf": None})])
    )
    with pytest.raises(CaseNotFoundError):
        client.get_case_info("서울중앙지방법원", "2025타경100")


def test_server_error_message_is_surfaced():
    err = make_response(
        {"errors": {"errorMessage": "법원사무소가 조회되지않았습니다.", "errorCode": ""}},
        status=550,
    )
    client = CourtAuctionClient(min_interval=0, session=FakeSession([err]))
    with pytest.raises(ApiError, match="법원사무소"):
        client.get_case_info("서울중앙지방법원", "2022타경3944")


def test_non_json_response():
    client = CourtAuctionClient(min_interval=0, session=FakeSession([make_response("<html>")]))
    with pytest.raises(ApiError, match="JSON"):
        client.get_case_info("서울중앙지방법원", "2022타경3944")


def test_invalid_input_sends_no_request():
    session = FakeSession([])
    client = CourtAuctionClient(min_interval=0, session=session)
    with pytest.raises(InvalidInputError):
        client.fetch("서울중앙지방법원", "2022타경3944", "없는탭")
    with pytest.raises(InvalidInputError):
        client.fetch("없는법원", "2022타경3944")
    assert session.calls == []


def test_requests_are_spaced(monkeypatch):
    clock = {"now": 100.0}
    sleeps = []
    monkeypatch.setattr("court_auction.client.time.monotonic", lambda: clock["now"])

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr("court_auction.client.time.sleep", fake_sleep)
    session = FakeSession([ok({"a": 1}), ok({"a": 2})])
    client = CourtAuctionClient(min_interval=2, session=session)

    client.get_case_schedule("서울중앙지방법원", "2022타경3944")  # GET + POST
    client.get_case_schedule("서울중앙지방법원", "2022타경3944")  # POST
    assert sleeps == [2, 2]
