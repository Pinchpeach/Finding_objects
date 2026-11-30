# 작업 보고서 2026-11-30: 2.62.28 (NED N36.1 API 대응 준비, 원자료 옮기기 워크플로)

검토 세션의 제안에 따른 PATCH다.
- 분류 결과는 바뀌지 않는다. astroquery는 여전히 `<0.4.12`로 고정돼 있어 수집기가 옛 NED를 부른다.
- 이 판은 0.4.12(NED N36.1 API)에서도 수집기가 옳게 돌도록 코드를 맞추고, 차이를 잰다.
- 고정 해제는 결과를 바꾸므로 다음 MINOR에서 실사용 영역의 분류 차이를 잰 뒤에 한다.

## 1. NED가 직접 말한 것

탐침(`v2_ned_api_probe.yml`, Actions에서 NED History 페이지를 읽음, 실행 46500661368)이 뽑은 원문 줄이다.
- ". NED Legacy API is deprecated."
- "Legacy NED URLs (e.g., /cgi-bin/objsearch) used as "web APIs" are now deprecated, and as of January 2026 the database contents they access is no longer being updated. We encourage the community to update web links and applications as soon as possible to use the new APIs and ensure you are accessing the latest NED content and services."

셧다운 날짜는 없다. astroquery 0.4.11은 `https://ned.ipac.caltech.edu/cgi-bin/objsearch`를 부른다(탐침의 요청 로그). **그래서 지금 파이프라인과 배포 앱 v2.60.2의 NED 근거는 2026년 1월에 멈춘 자료다.** astroquery 0.4.12의 변경 기록은 "Updated NED queries to match the NED N36.1 API release"(#3606)다.

## 2. 0.4.12에서 무엇이 달랐나 (탐침 세 번)

- **요청**: `NED::API/ConeSearchByPosition`에 `LON`/`LAT`를 단위 글자와 함께 보낸다(`1.33333376h`, `4.8e-07d`).
  - 0.4.12도 작은 좌표를 지수로 쓴다(`str(round(x, 8))`). 2.33.0에서 옛 NED가 Dec +4.85로 잘못 읽은 꼴이다.
  - 우리 고정 소수점 보정은 소문자 `lon`/`lat`만 봤다. 이제 `LON`/`LAT`에도 적용하고 단위 글자를 지킨다.
  - 요청 로그에서 실제로 들어간 것을 확인했다: RA 20, Dec 0 → `LAT=0.00000048d`, RA 0 → `LON=0.000000490h`.
- **열 이름**(1회차: 모든 원뿔에서 `KeyError('DEC')`): `Dec`, `Phys Type`, `Redshift (z)`, `cz`, `z flag`, `Reference`, 그리고 개수 열 `Redshift`.
  - `ned.legacy_columns`가 이것들을 옛 이름으로 동시에 바꾼다. 그래서 아래(`units.py`, `03_extract_features.py`, `04_build_evidence.py`, `literature.py`, `subclass.py`, `host_groups.py`)는 그대로다.
- **`Type`의 뜻**(3회차 교차표, 6개 원뿔에서 이름으로 맞춘 2,519개):
  - 옛 `Type`은 물리 유형(G, QSO, * …)과 띠별 검출(IrS, VisS, UvS, XrayS, RadioS, SmmS)을 한 열에 섞었다.
  - N36.1은 이것을 `Phys Type`(띠별 검출은 비어 있음)과 `EM Region`(띠, 예: "IR,Vis")으로 나눈다.
  - 옛 띠 유형은 모두 빈 `Phys Type`과 그 띠의 `EM Region`으로 나온다: IrS → IR 835, VisS → Vis 209, UvS → UV 35, XrayS → X-ray 8, RadioS → Radio 5, SmmS → SMM 2.
  - 띠가 여럿이면 옛 코드는 IR,Vis → VisS, IR,UV → UvS, IR,SMM → IrS를 골랐다.
  - `legacy_columns`가 이 순서로 옛 `Type`을 다시 만들고, N36.1이 보낸 값은 `Phys Type`으로 그 옆에 남긴다(탐침이 다시 만든 값이 아니라 원래 값을 비교하도록; Codex 검토). 3회차 교차표는 재구성 전 코드로 돌았으므로 순환이 아니다.
  - 재구성 순서는 위 교차표에서 정했다. v2는 이 띠 유형들을 모두 "검출만"(`literature.DETECTION_ONLY`)으로 읽으므로 순서는 글자에만 영향이 있다.
- **적색이동 표시**: 같은 체계다(PUN, SLS, S1L, SUN, SST, PSE, UUN, 뒤의 `?`). 다른 것은 내용 갱신이다(예: SUN → PUN 12).
- **내용 갱신(1월 이후)**: 이것은 형식 차이가 아니라 NED가 바꾼 것이다.
  - 옛 VisS 중 105 + 39개, IrS 중 55 + 8개가 이제 `G`다. `!*` → `*`, `V*` → `SN`.
  - COSMOS 원뿔은 1,635 → 1,713행이다(COSMOS2020, HIE2025 등 새 천체). COSMOS 위치 222개가 최대 12″ 다르다.
  - 이런 차이 때문에 고정 해제는 결과를 바꾼다(NED-TYPE-001의 GALAXY 근거가 늘어난다).

| 원뿔 | 행 0.4.11 / 0.4.12 | 둘 다 | 0.4.11만 / 0.4.12만 | 초 0.4.11 / 0.4.12 |
|---|---:|---:|---:|---:|
| ngc4522 | 205 / 206 | 205 | 0 / 1 | 4.8 / 6.6 |
| cosmos | 1,635 / 1,713 | 1,625 | 10 / 88 | 13.7 / 11.2 |
| plane_l30_bm2 | 95 / 95 | 95 | 0 / 0 | 4.9 / 5.9 |
| field_245_43 | 266 / 266 | 264 | 2 / 2 | 10.9 / 7.5 |
| ra20_dec0 | 192 / 192 | 190 | 2 / 2 | 6.4 / 7.2 |
| ra0_dec10 | 140 / 140 | 140 | 0 / 0 | 4.9 / 6.7 |

(3회차 실행 46511256025. 원뿔 밖 행은 두 판 모두 0이다. 0.4.12는 원뿔마다 요청 한 번이다. 0.4.11은 field_245_43에서 한 번 다시 물었다(10.9초). 쉼 규칙은 `throttle.install()` 그대로다.)

## 3. 왜 이렇게 나눴나

- **고정을 이 판에서 풀지 않았다**: 0.4.12로 가면 NED 내용이 1월 이후 것으로 바뀌어 근거가 달라진다(위 `G` 갱신). CLAUDE.md 규칙 7로는 MINOR다. 그래서 이 판은 "두 판에서 모두 옳게 도는 코드"(결과가 같은 PATCH)로 두었다. 고정 해제는 실사용 3개 영역에서 1차 라벨과 하위 분류의 차이를 잰 뒤 따로 낸다.
  - 대안은 지금 고정을 풀고 차이를 나중에 재는 것이었다. 버린 이유: 결과가 바뀌는 판을 측정 없이 내게 된다.
- **옛 `Type`을 다시 만들었다**: `Phys Type`만 `Type`에 넣으면 띠별 검출(IrS 등)이 빈 유형이 된다. 그러면 `literature.py`가 NED 문헌 행을 만들지 않고, "검출만" 표시도 사라진다.
  - 대안은 아래쪽 코드를 N36.1 열에 맞추는 것이었다. 버린 이유: 다섯 곳 이상을 고쳐야 하고, 옛 자료(`rawdata/ned_*.csv`, 저장된 캐시)와 새 자료가 섞이는 동안 두 형식을 모두 읽어야 한다.
- **탐침을 저장소 도구로 남겼다**: NED는 이 세션 컨테이너에서 닿지 않는다. 그래서 같은 비교를 다시 하려면 Actions가 필요하다. 커밋은 하지 않고 로그만 남긴다.

## 4. 원자료 옮기기 워크플로 (검토 세션 결정)

`transfer-raw-to-validation-data.yml`, workflow_dispatch 전용이다.
- 입력: 40자 커밋 SHA와 과제 이름(`[A-Za-z0-9_-]`, 경로 구분자 없음).
- 그 커밋의 `v2/benchmark/_raw_transfer/<과제>/`만 sparse checkout한다.
- 모든 파일을 같은 폴더의 README나 SHA256SUMS에 적힌 SHA-256과 대조한다. 없거나 다르거나 100 MB 이상이면 멈춘다.
  - 목록의 한 줄은 SHA-256 하나와 **과제 폴더 기준 상대 경로 그대로인** 파일 이름 하나로 읽는다. 하위 폴더의 같은 이름 파일이 서로의 해시를 받지 않는다(Codex 검토).
- 같은 과제를 다시 옮기면 `raw_archive/<과제>/`를 통째로 지우고 새로 복사한다. 새 원본에 없는 옛 파일이 새 `TRANSFER.txt` 아래 남지 않는다(Codex 검토).
- 표(파일, 크기, 해시)를 로그에 찍고 `validation-data:raw_archive/<과제>/`에 `push_with_retry.sh`로 커밋한다(`TRANSFER.txt`에 출처 커밋과 실행 번호).
- 이 세션은 자기 가지 말고는 push하지 않는다. 그래서 저장소가 이미 데이터를 `validation-data`에 커밋하는 방식(practical probe)을 따랐다.
- 대조 논리는 가짜 폴더로 시험했다.
  - 맞음 → 통과. 다른 해시 → 멈춤. 빠진 해시 → 멈춤.
  - 하위 폴더 두 파일의 내용을 바꿔치기 → 멈춤. 하위 폴더 파일을 이름만으로 적은 README → 멈춤.
  - 목록에서 빼는 것은 과제 폴더 맨 위의 목록 파일(SHA256SUMS, README*)뿐이다. 하위 폴더의 README는 자료로 대조하고, 해시가 틀리면 멈춘다(Codex 검토).
  - 대조 전에 거부한다: 심볼릭 링크(끊긴 것, 폴더 링크), 일반 파일·폴더가 아닌 것, 맨 위의 `TRANSFER.txt`(이 워크플로가 쓰는 출처 기록의 이름이라 대조한 파일을 덮어쓴다). 세 경우 모두 시험에서 멈췄다(Codex 검토).
  - 다시 옮기기에서 옛 파일 삭제를 확인했다.
  - 커밋할 때 `git add -f`로 넣고, 디스크의 파일과 색인의 파일이 같지 않으면 멈춘다. 과제나 `validation-data`의 `.gitignore`가 대조한 파일을 빠뜨리지 못한다. `*.csv`를 무시하는 `.gitignore`로 시험했다(Codex 검토).
  - 색인에 넣을 때 바꿈이 없도록 `.git/info/attributes`(모든 `.gitattributes`보다 우선)에 `* -text -filter -ident -eol -working-tree-encoding`을 둔다. 색인의 각 blob SHA-256이 복사한 파일과 같지 않으면 멈춘다. CRLF CSV와 `*.csv text eol=lf`로 시험했다. 덮어쓰기가 있으면 CRLF 그대로 커밋되고, 없으면 대조가 멈춘다(Codex 검토). 비ASCII 이름(`측정.csv`)은 NUL 구분 경로로 비교한다.

## 5. 잠금 파일 검토 (검토 세션 질문, 비용과 함께; 이 판에서는 넣지 않음)

| 방식 | 하는 일 | 비용 |
|---|---|---|
| (a) 전체 잠금(pip-tools, 정확한 판 + 해시) | 모든 의존성을 한 파일로 고정 | 워크플로 64개가 저마다 다른 패키지 묶음을 깐다. 하나의 잠금에 맞추려면 설치 줄을 모두 바꿔야 한다. 매달 갱신 PR이 필요하고, 보안 수정이 늦어진다 |
| (b) 제약 파일 하나(`v2/constraints.txt`, 위험한 패키지의 상한만) + 워크플로의 `PIP_CONSTRAINT` | 설치 줄은 그대로 두고 판만 막는다 | 워크플로 64개에 환경 변수 한 줄(한 번), 상한을 올리는 PR |
| (c) 주간 최신 판 실행(카나리아) | 고정 없이 단위 시험과 실사용 영역 하나를 돌려 새 판이 깨는 것을 미리 본다 | 주 1회 약 10분 |

**권고**: (b) + (c).
- 이번 astroquery 같은 일은 (b)가 한 줄로 막는다. (c)가 다음 판이 깨는 것을 배포 전에 알린다.
- (a)는 워크플로마다 패키지 구성이 달라 이 저장소에서는 비용이 크다.
- 넣을지는 검토 세션이 정한다.

## 6. 따로 보고하는 결함 후보 (이 판에서 고치지 않음)

`units.py`(std_z_spec)와 `subclass.spectroscopic_z`는 NED 적색이동을 표시에 "PHOT"이나 "PZ"가 없으면 분광으로 본다.
- 그런데 실제 NED 표시에는 그런 글자가 없다(3회차: PUN 832, SLS, S1L, SUN, SST, PSE, UUN).
- 형태로 보면 첫 글자가 S(분광)와 P(측광)를 가르는 것 같다. 그렇다면 PUN 같은 측광 적색이동이 분광으로 쓰이고 있다.
- NED 문서로 표시의 정의를 확인하기 전에는 고치지 않는다(CLAUDE.md 규칙 1). 다음 과제로 제안한다.

## 7. 시험

- `test_request_format.py`: NED 중심 시험이 두 판(`lon`/`LON`)을 받는다. 단위 글자 시험, N36.1 열 이름 시험, 띠 유형 재구성 시험을 더했다.
- `test_vizier_mirrors.py`: VizieR 파서를 두 판에서 찾는다.
- 0.4.11과 0.4.12에서 모두 통과한다.
