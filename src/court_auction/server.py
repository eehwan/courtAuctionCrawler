"""법원경매 사건 조회 MCP 서버 (stdio)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .client import COURT_CODES, CourtAuctionClient, CourtAuctionError

CourtName = Annotated[
    Literal[tuple(COURT_CODES)],  # type: ignore[valid-type]
    Field(description="법원명. list_courts가 돌려주는 이름 중 하나 (예: 서울중앙지방법원)"),
]
CaseNumber = Annotated[
    str,
    Field(description="경매 사건번호 '연도타경번호' (예: 2022타경3944)"),
]

mcp = MCPServer(
    name="court-auction",
    instructions=(
        "대법원 법원경매정보(courtauction.go.kr)에서 부동산 경매사건을 조회한다. "
        "응답은 사이트 API의 원본 JSON(data)이며, 이 서버가 덧붙이는 키는 `_note` 하나뿐이다. "
        "사이트는 요청이 몰리면 IP를 차단한다. 서버가 요청 간격을 두지만 이 서버 프로세스 안에서만 "
        "적용되므로, 필요한 조회만 하고 같은 사건을 반복 조회하지 말 것. "
        "사이트 화면은 종국 후 30일이 지난 사건의 상세를 숨기지만 API는 계속 돌려준다. "
        '종국 여부는 get_case_info의 dma_csBasInf.ultmtDvsCd("000"이면 미종국)로 판단한다.'
    ),
)

_client = CourtAuctionClient()
_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)


def _call(tab: str, court: str, case_number: str) -> dict[str, Any]:
    try:
        return _client.fetch_checked(court, case_number, tab)
    except CourtAuctionError as err:
        raise ToolError(str(err)) from err


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True))
def list_courts() -> list[str]:
    """조회할 수 있는 법원(지방법원·지원) 이름 목록."""
    return list(COURT_CODES)


@mcp.tool(annotations=_READ_ONLY)
def get_case_info(court: CourtName, case_number: CaseNumber) -> dict[str, Any]:
    """사건내역. 날짜는 'YYYYMMDD', 시간은 'HHMM' 문자열, 금액은 원 단위 숫자다.

    주요 키 (필드 이름은 사이트 화면 정의 기준):
    - dma_csBasInf 사건 기본정보: csNm 사건명, userCsNo 사건번호, csRcptYmd 접수일,
      csCmdcYmd 개시결정일, clmAmt 청구금액, ultmtDvsCd 종국구분코드("000"=미종국, 그 외 종국),
      csUltmtYmd 종국일, csProgStatCd 진행상태코드, cortAuctnJdbnNm 담당 경매계,
      jdbnTelno 경매계 전화, expCsNo 예외처리사건번호
    - dlt_dspslGdsDspslObjctLst 매각물건: dspslGdsSeq 물건번호, aeeEvlAmt 감정평가금액,
      dspslDxdyYmd 매각기일, fstDspslHm 매각시각, dspslGdsRmk 비고(특별매각조건 등)
    - dlt_rletCsGdsDtsDxdyInf 물건별 기일: dxdyYmd 일자, dxdyHm 시각, dxdyPlcNm 장소,
      auctnDxdyKndCd 기일종류코드, auctnDxdyRsltCd 기일결과코드
    - dlt_rletCsDspslObjctLst 매각목적물(부동산), dlt_dstrtDemnLstprdDts 배당요구종기,
      dlt_rletCsIntrpsLst 이해관계인(auctnIntrpsDvsNm 구분, intrpsNm 이름은 마스킹됨),
      dlt_rletReltCsLst 관련사건, dlt_csApalRaplDts 항고, dlt_rletCsSugtExclBldLst 제시외건물

    코드값(…Cd)은 원본 코드 그대로이며, 의미가 확인된 것은 ultmtDvsCd의 "000"뿐이다.
    """
    return _call("사건내역", court, case_number)


@mcp.tool(annotations=_READ_ONLY)
def get_case_schedule(court: CourtName, case_number: CaseNumber) -> dict[str, Any]:
    """기일내역. 사이트 표와 같이 서식이 적용된 문자열로 온다.

    dlt_dxdyDtsLst 항목: dspslGdsSeq 물건번호, auctnDxdyKndNm 기일종류(매각기일, 매각결정기일 등),
    dxdyTime 일시(예: "2023.12.05(10:00)"), dxdyPlcNm 장소, aeeEvlAmt 감정평가금액(원, 숫자 문자열),
    tsLwsDspslPrc 그 회차 최저매각가격(예: "166,600,000원"), dxdyRslt 결과(예: 유찰, 변경;
    아직 열리지 않은 기일은 빈 문자열), gdsDtlSrchYn 물건상세 조회 가능 여부.

    목록이 비면 서버가 사건내역을 한 번 더 조회해 `_note`를 붙인다. status는 case_ended(종국 사건,
    사이트는 기일내역을 표시하지 않음), no_records(진행 중이나 내역 없음), exception_case(예외처리사건),
    unknown(확인 실패 또는 종국 판단 근거 부족) 중 하나다.
    응답에 목록 키가 없으면 사이트 형식 변경으로 보고 오류를 돌려준다. 없는 사건이면 '찾지 못했습니다' 오류를 돌려준다.
    """
    return _call("기일내역", court, case_number)


@mcp.tool(annotations=_READ_ONLY)
def get_case_documents(court: CourtName, case_number: CaseNumber) -> dict[str, Any]:
    """문건/송달내역.

    - dlt_ofdocDtsLst 문건 접수: ofdocRcptYmd 접수일, rcptDts 접수내역, rcptRslt 결과
    - dlt_dlvrDtsLst 송달: dlvrbkRegYmd 송달일('YYYYMMDD'), dlvrDts 송달내역,
      lastDlvrblRchYmd 송달결과(예: "2022.12.09 도달")
    - dma_trnscsBfCsInfo 이송 전 사건, dlt_mrgDpcnSbxLst 병합·중복 사건 목록

    두 목록이 모두 비면 get_case_schedule과 같은 방식으로 `_note`를 붙인다.
    없는 사건이면 '찾지 못했습니다' 오류를 돌려준다.
    """
    return _call("문건/송달내역", court, case_number)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
