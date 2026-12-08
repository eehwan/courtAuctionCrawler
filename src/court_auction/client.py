"""법원경매정보(courtauction.go.kr) 경매사건 조회 클라이언트."""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Any

import requests

BASE_URL = "https://www.courtauction.go.kr"
INDEX_URL = f"{BASE_URL}/pgj/index.on"

# 사이트의 법원 선택 목록(pgjUtil.getCortOfcLst('B'))과 같은 순서·코드. 2026-12 기준.
COURT_CODES: dict[str, str] = {
    "서울중앙지방법원": "B000210",
    "서울동부지방법원": "B000211",
    "서울서부지방법원": "B000215",
    "서울남부지방법원": "B000212",
    "서울북부지방법원": "B000213",
    "의정부지방법원": "B000214",
    "고양지원": "B214807",
    "남양주지원": "B214804",
    "인천지방법원": "B000240",
    "부천지원": "B000241",
    "수원지방법원": "B000250",
    "성남지원": "B000251",
    "여주지원": "B000252",
    "평택지원": "B000253",
    "안산지원": "B250826",
    "안양지원": "B000254",
    "춘천지방법원": "B000260",
    "강릉지원": "B000261",
    "원주지원": "B000262",
    "속초지원": "B000263",
    "영월지원": "B000264",
    "청주지방법원": "B000270",
    "충주지원": "B000271",
    "제천지원": "B000272",
    "영동지원": "B000273",
    "대전지방법원": "B000280",
    "홍성지원": "B000281",
    "논산지원": "B000282",
    "천안지원": "B000283",
    "공주지원": "B000284",
    "서산지원": "B000285",
    "대구지방법원": "B000310",
    "안동지원": "B000311",
    "경주지원": "B000312",
    "김천지원": "B000313",
    "상주지원": "B000314",
    "의성지원": "B000315",
    "영덕지원": "B000316",
    "포항지원": "B000317",
    "대구서부지원": "B000320",
    "부산지방법원": "B000410",
    "부산동부지원": "B000412",
    "부산서부지원": "B000414",
    "울산지방법원": "B000411",
    "창원지방법원": "B000420",
    "마산지원": "B000431",
    "진주지원": "B000421",
    "통영지원": "B000422",
    "밀양지원": "B000423",
    "거창지원": "B000424",
    "광주지방법원": "B000510",
    "목포지원": "B000511",
    "장흥지원": "B000512",
    "순천지원": "B000513",
    "해남지원": "B000514",
    "전주지방법원": "B000520",
    "군산지원": "B000521",
    "정읍지원": "B000522",
    "남원지원": "B000523",
    "제주지방법원": "B000530",
}

# 탭 이름 -> (요청 경로, 요청 dataMap 키). 사이트 화면 PGJ15AF01~03의 submission 정의와 같다.
TABS: dict[str, tuple[str, str]] = {
    "사건내역": ("/pgj/pgj15A/selectAuctnCsSrchRslt.on", "dma_srchCsDtlInf"),
    "기일내역": ("/pgj/pgj15A/selectCsDtlDxdyDts.on", "dma_srchDxdyDtsLst"),
    "문건/송달내역": ("/pgj/pgj15A/selectDlvrOfdocDtsDtl.on", "dma_srchDlvrOfdocDts"),
}

# 탭별로 "내역 없음"을 판단할 응답 목록 키
RECORD_LISTS: dict[str, tuple[str, ...]] = {
    "기일내역": ("dlt_dxdyDtsLst",),
    "문건/송달내역": ("dlt_ofdocDtsLst", "dlt_dlvrDtsLst"),
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": INDEX_URL,
}

_CASE_NO_RE = re.compile(r"^(\d{4})타경(\d{1,6})$")
# 세션 쿠키가 만료됐을 수 있으니 이 시간 넘게 쉬었으면 첫 페이지를 다시 받는다.
_SESSION_REFRESH_SECONDS = 600


class CourtAuctionError(Exception):
    """조회 실패의 공통 상위 예외."""


class InvalidInputError(CourtAuctionError, ValueError):
    """법원명·사건번호·탭 입력이 잘못됨."""


class BlockedError(CourtAuctionError):
    """사이트가 요청 IP를 비정상 접속으로 차단함."""


class CaseNotFoundError(CourtAuctionError):
    """해당 법원에 그 사건번호가 없음."""


class ApiError(CourtAuctionError):
    """사이트가 오류를 돌려주었거나 응답을 해석할 수 없음."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def normalize_case_number(case_number: str) -> str:
    """'2022타경3944'를 API가 받는 14자리 형식('20220130003944')으로 바꾼다."""
    compact = re.sub(r"\s+", "", case_number or "")
    match = _CASE_NO_RE.match(compact)
    if not match:
        raise InvalidInputError(
            f"사건번호 형식이 올바르지 않습니다: {case_number!r} (예: 2022타경3944)"
        )
    year, serial = match.groups()
    if int(serial) == 0:
        raise InvalidInputError(f"사건번호의 번호 부분은 1 이상이어야 합니다: {case_number!r}")
    return f"{year}0130{serial.zfill(6)}"


def is_ended(case_basic: dict[str, Any]) -> bool | None:
    """사건내역의 dma_csBasInf로 종국 여부를 판단한다. 근거가 없으면 None.

    사이트 화면은 종국구분코드 "000"을 미종국으로 본다.
    """
    code = case_basic.get("ultmtDvsCd")
    if (code and code != "000") or case_basic.get("csUltmtYmd"):
        return True
    if code == "000":
        return False
    return None


def court_code(court: str) -> str:
    """법원명을 법원 코드로 바꾼다."""
    name = (court or "").strip()
    if name in COURT_CODES:
        return COURT_CODES[name]
    candidates = [n for n in COURT_CODES if name and name in n]
    hint = f" 혹시: {', '.join(candidates)}" if candidates else ""
    raise InvalidInputError(f"알 수 없는 법원명입니다: {court!r}.{hint}")


class CourtAuctionClient:
    """세션을 재사용하고 요청 간격을 지키며 법원경매정보 사이트를 조회한다.

    사이트는 짧은 시간에 요청이 몰리면 IP를 차단하므로, 요청은 한 번에 하나씩
    최소 ``min_interval``초 간격으로 보낸다. 기본값은 환경변수
    ``COURT_AUCTION_MIN_INTERVAL``(초) 또는 2초. 간격은 이 인스턴스 안에서만 지켜지며,
    여러 프로세스가 같은 IP로 요청하는 것은 막지 못한다.
    """

    def __init__(
        self,
        min_interval: float | None = None,
        timeout: float = 15.0,
        session: requests.Session | None = None,
    ) -> None:
        if min_interval is None:
            min_interval = float(os.environ.get("COURT_AUCTION_MIN_INTERVAL", "2"))
        self.min_interval = max(0.0, min_interval)
        self.timeout = timeout
        self._session = session or requests.Session()
        self._session.headers.update(DEFAULT_HEADERS)
        self._lock = threading.Lock()
        self._last_request_at: float | None = None

    def _wait_turn(self) -> None:
        if self._last_request_at is not None:
            remaining = self.min_interval - (time.monotonic() - self._last_request_at)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_at = time.monotonic()

    def _ensure_session(self) -> None:
        idle_too_long = (
            self._last_request_at is None
            or time.monotonic() - self._last_request_at > _SESSION_REFRESH_SECONDS
        )
        if idle_too_long:
            self._wait_turn()
            self._session.get(
                INDEX_URL,
                headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
                timeout=self.timeout,
            )

    def fetch(self, court: str, case_number: str, tab: str = "기일내역") -> dict[str, Any]:
        """사건의 한 탭(사건내역·기일내역·문건/송달내역)을 조회해 응답의 ``data``를 돌려준다."""
        if tab not in TABS:
            raise InvalidInputError(f"알 수 없는 탭입니다: {tab!r} (가능: {', '.join(TABS)})")
        path, map_key = TABS[tab]
        params: dict[str, str] = {
            "cortOfcCd": court_code(court),
            "csNo": normalize_case_number(case_number),
        }
        if tab == "문건/송달내역":
            params["srchFlag"] = "F"

        try:
            with self._lock:
                self._ensure_session()
                self._wait_turn()
                response = self._session.post(
                    BASE_URL + path, json={map_key: params}, timeout=self.timeout
                )
        except requests.RequestException as err:
            raise ApiError(f"사이트에 연결하지 못했습니다: {err}") from err

        return self._parse(response, court, case_number, tab)

    @staticmethod
    def _parse(
        response: requests.Response, court: str, case_number: str, tab: str
    ) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError as err:
            raise ApiError(
                f"JSON이 아닌 응답입니다 (HTTP {response.status_code}): {response.text[:200]}"
            ) from err
        if not isinstance(body, dict):
            raise ApiError(f"예상하지 못한 응답 형식입니다: {str(body)[:200]}")

        data = body.get("data")
        # 차단되면 HTTP 200에 data.ipcheck=false로 온다.
        if isinstance(data, dict) and data.get("ipcheck") is False:
            raise BlockedError(
                (body.get("message") or "요청 IP가 차단되었습니다.")
                + " 15분 이상 기다린 뒤 다시 시도하세요."
            )
        errors = body.get("errors")
        if response.status_code != 200 or errors:
            message = errors.get("errorMessage") if isinstance(errors, dict) else errors
            raise ApiError(
                f"사이트 오류 (HTTP {response.status_code}): {message or body}",
                status_code=response.status_code,
            )
        if not isinstance(data, dict):
            raise ApiError(f"응답에 data가 없습니다: {str(body)[:200]}")
        if tab == "사건내역" and not data.get("dma_csBasInf"):
            raise CaseNotFoundError(f"{court}에서 사건 {case_number}을(를) 찾지 못했습니다.")
        return data

    def fetch_checked(self, court: str, case_number: str, tab: str) -> dict[str, Any]:
        """``fetch``와 같되, 결과가 모호하면 사건내역을 한 번 더 조회해 확인한다.

        - 내역 목록이 모두 비면 응답에 ``_note``(이 라이브러리가 붙인 판정)를 넣는다.
        - 없는 사건이면 경로와 관계없이 CaseNotFoundError를 던진다. 사이트는 이 경우
          기일·문건 조회에 HTTP 500을 준다.
        - 내역 목록 키가 없거나 목록이 아니면 응답 형식이 바뀐 것으로 보고 ApiError를 던진다.
        """
        if tab not in RECORD_LISTS:
            return self.fetch(court, case_number, tab)
        try:
            data = self.fetch(court, case_number, tab)
        except ApiError as err:
            if err.status_code != 500:
                raise
            try:
                self.get_case_info(court, case_number)
            except CaseNotFoundError as not_found:
                raise not_found from err
            except CourtAuctionError:
                pass
            raise
        for key in RECORD_LISTS[tab]:
            if not isinstance(data.get(key), list):
                raise ApiError(
                    f"응답에 {key} 목록이 없습니다. 사이트 응답 형식이 바뀌었을 수 있습니다."
                )
        if any(data[key] for key in RECORD_LISTS[tab]):
            return data
        return {**data, "_note": self._explain_empty(court, case_number, tab)}

    def _explain_empty(self, court: str, case_number: str, tab: str) -> dict[str, Any]:
        try:
            basic = self.get_case_info(court, case_number)["dma_csBasInf"]
        except CaseNotFoundError:
            raise
        except CourtAuctionError as err:
            return {"status": "unknown", "message": f"사건내역으로 확인하지 못했습니다: {err}"}

        facts = {key: basic.get(key) for key in ("ultmtDvsCd", "csUltmtYmd", "expCsNo")}
        ended = is_ended(basic)
        if basic.get("expCsNo"):
            status = "exception_case"
            message = "예외처리사건으로 지정된 사건입니다. 사이트는 이런 사건의 상세내역을 표시하지 않습니다."
        elif ended is None:
            status = "unknown"
            message = "사건내역에 종국 여부를 판단할 정보(ultmtDvsCd, csUltmtYmd)가 없어 판정하지 못했습니다."
        elif ended:
            status = "case_ended"
            message = (
                f"종국된 사건입니다(종국일 {basic.get('csUltmtYmd')}, "
                f"종국구분코드 {basic.get('ultmtDvsCd')})."
            )
            if tab == "기일내역":
                message += " 사이트는 종국 사건의 기일내역을 표시하지 않습니다."
        else:
            status = "no_records"
            message = "진행 중(미종국)인 사건이며, 이 탭에 등록된 내역이 없습니다."
        return {"status": status, "message": message, **facts}

    def get_case_info(self, court: str, case_number: str) -> dict[str, Any]:
        return self.fetch(court, case_number, "사건내역")

    def get_case_schedule(self, court: str, case_number: str) -> dict[str, Any]:
        return self.fetch(court, case_number, "기일내역")

    def get_case_documents(self, court: str, case_number: str) -> dict[str, Any]:
        return self.fetch(court, case_number, "문건/송달내역")
