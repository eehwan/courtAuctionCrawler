# court-auction-mcp

[법원경매정보(courtauction.go.kr)](https://www.courtauction.go.kr)에서 부동산 경매사건의 **사건내역 · 기일내역 · 문건/송달내역**을 조회하는 CLI이자 MCP 서버입니다. 응답은 사이트 API의 원본 JSON(`data`)을 그대로 돌려줍니다. MCP 서버는 결과가 모호할 때만 판정용 `_note` 키를 덧붙입니다(아래 참고).

## MCP 서버로 쓰기

[uv](https://docs.astral.sh/uv/)만 있으면 됩니다. Python은 uv가 알아서 받아 쓰므로 따로 설치하지 않아도 됩니다.

### Claude Code

```sh
claude mcp add court-auction -- uvx --from git+https://github.com/eehwan/courtAuctionCrawler court-auction-mcp
```

이 레포를 클론해서 열면 `.mcp.json`에 등록된 서버가 자동으로 잡힙니다(처음 실행할 때 승인 필요).

### Claude Desktop 등 다른 클라이언트

설정 파일(`claude_desktop_config.json` 등)의 `mcpServers`에 추가합니다. 클라이언트가 `uvx`를 못 찾으면 `which uvx`로 확인한 절대 경로를 `command`에 넣으세요.

```json
{
  "mcpServers": {
    "court-auction": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/eehwan/courtAuctionCrawler", "court-auction-mcp"]
    }
  }
}
```

### 제공 도구

| 도구 | 내용 |
| --- | --- |
| `list_courts` | 조회 가능한 법원(지방법원·지원) 60곳 이름 |
| `get_case_info` | 사건내역: 기본정보(`dma_csBasInf`), 매각물건, 배당요구종기, 관련사건, 당사자 등 |
| `get_case_schedule` | 기일내역: 기일별 일시·장소·최저매각가격·결과(`dlt_dxdyDtsLst`) |
| `get_case_documents` | 문건/송달내역(`dlt_dlvrDtsLst` 등) |

사건 조회 도구의 인자는 `court`(법원명, 예: `서울중앙지방법원`)와 `case_number`(예: `2022타경3944`)입니다.

## CLI로 쓰기

```sh
uv run court-auction -h
uv run court-auction                                      # 기본값: 수원지방법원 2023타경2977, 기일내역
uv run court-auction 수원지방법원 2023타경2977
uv run court-auction 서울중앙지방법원 2022타경3944 -t 사건내역
uv run court-auction 서울중앙지방법원 2022타경3944 -t 문건/송달내역
```

### uv 없이 (이전 방식)

CLI만 쓸 때는 이전처럼 venv + pip로도 됩니다(Python 3.9 이상).

```sh
python3 -m venv .venv
source .venv/bin/activate
pip3 install -r requirements.txt
python3 main.py -h
```

코드에서 가져다 쓰는 방식도 이전과 같습니다. 다만 차단·없는 사건·사이트 오류는 이제 `None`이나 `null`이 든 dict를 반환하지 않고 `court_auction.CourtAuctionError` 계열 예외를 던집니다.

```python
from main import main, COURT_CODES, URL_LIST, PAYLOAD_LIST

data = main("수원지방법원", "2023타경2977", "기일내역")
```

## 주의사항

- **IP 차단**: 짧은 시간에 요청이 몰리면 사이트가 IP를 차단합니다. 차단되면 `"해당 IP는 비정상적인 접속으로 보안정책에의하여 차단되었습니다."` 오류가 나며, 2026-12 확인 기준 15분쯤 뒤에 풀렸습니다. 그래서 요청은 한 번에 하나씩, 기본 2초 간격으로 보냅니다. 간격은 환경변수 `COURT_AUCTION_MIN_INTERVAL`(초)로 바꿀 수 있습니다. 단, 이 제한은 **프로세스 하나 안에서만** 적용됩니다. Claude 세션마다 MCP 서버가 따로 뜨므로 여러 세션이나 CLI를 동시에 쓰면 같은 IP에서 요청이 겹쳐 차단될 수 있습니다. 2초도 차단 기준을 알고 정한 값이 아닙니다.
- **기본 사건**: 인자 없이 실행하면 진행 중인 사건(수원지방법원 2023타경2977)을 조회합니다. 이 사건도 종국되면 기일내역이 비게 되니, 그때는 다른 진행 중인 사건으로 바꾸세요.
- **오류 시 종료 코드**: CLI는 차단·없는 사건·사이트 오류를 만나면 오류 메시지를 stderr에 출력하고 종료 코드 1로 끝납니다(이전에는 `null` 등을 출력하고 0으로 끝남).
- **종국 사건**: 사이트 화면은 종국 후 30일이 지난 사건의 상세내역을 숨기고, 기일내역 탭은 미종국 사건(`ultmtDvsCd == "000"`)에만 보여줍니다. API는 이와 다르게 동작합니다. 2026-12에 종국 후 13개월 된 사건 1건으로 확인한 결과입니다.
  - 사건내역(당사자, 매각물건 등)과 문건/송달내역은 계속 옵니다. 이 도구는 API 응답을 그대로 돌려줍니다.
  - 기일내역은 빈 목록이 왔습니다.
- **빈 목록과 없는 사건**: MCP 서버는 결과가 모호하면 사건내역을 한 번 더 조회해 확인합니다(요청 1건 추가).
  - 기일·문건 목록이 비면 `_note.status`(`case_ended`, `no_records`, `exception_case`, `unknown`)와 근거(종국구분코드, 종국일)를 붙입니다. 종국 여부를 판단할 정보가 없으면 단정하지 않고 `unknown`으로 둡니다.
  - 목록 키 자체가 없으면 사이트 응답 형식이 바뀐 것으로 보고 오류를 냅니다.
  - 없는 사건을 기일·문건으로 조회하면 사이트가 HTTP 500("잠시 후 다시 이용해 주십시오")을 주는데, 이를 "사건을 찾지 못했습니다" 오류로 바꿔 알립니다. 빈 목록을 받은 뒤 확인에서 사건이 없다고 나와도 같은 오류입니다.
  - CLI와 `main()`은 이 확인을 하지 않고 사이트 응답 그대로입니다.
- **사건 종류**: 부동산 경매(`타경`) 사건만 지원합니다.
- 사이트의 비공개 내부 API를 쓰므로 사이트가 개편되면 동작하지 않을 수 있습니다. 아래 라이브 테스트로 확인하세요.

## 개발

```sh
uv sync                                   # .venv 생성, 의존성 설치 (Python 3.12, .python-version으로 고정)
uv run pytest                             # 단위 테스트 (네트워크 사용 안 함)
uv run ruff check . && uv run ruff format . # 린트, 포맷
COURT_AUCTION_LIVE=1 uv run pytest -m live # 실제 사이트 스모크 테스트 (요청 4건)
uv run court-auction-mcp                  # MCP 서버 직접 실행 (stdio)
```

구조:

```
src/court_auction/
  client.py   # 사이트 API 호출, 법원 코드, 오류 처리, 요청 간격 조절
  cli.py      # court-auction 명령
  server.py   # court-auction-mcp (MCP 서버)
tests/
```

GitHub Actions(`.github/workflows/ci.yml`)가 push·PR마다 린트와 단위 테스트를 돌리고, Python 3.9 + `requirements.txt`로 `main.py` 하위호환도 확인합니다. 실사이트 라이브 테스트는 IP 차단 위험이 있어 CI에서 돌리지 않습니다.

## 다음 기능 후보 (미구현)

사이트 메뉴에서 확인된 기능입니다. 아직 API를 분석하지 않았습니다.

- 물건상세검색: 법원·소재지·용도·가격 조건으로 진행 중인 물건 검색
- 기일별검색: 날짜별 매각기일 물건 목록
- 매각예정물건 / 매각결과검색
- 물건상세조회: 기일내역의 `gdsDtlSrchYn = "Y"`인 물건의 감정평가, 현황조사, 매각물건명세서
- 다수조회물건 / 다수관심물건 순위
- 자동차·중기 검색
- 지도검색, 매각통계

## 라이선스

[MIT](LICENSE)
