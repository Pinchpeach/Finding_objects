# 작업 보고서 2026-11-30 (deps): 의존성 상한 한 파일 + 주간 카나리아(2.62.29), NED 고정 해제 전 측정

검토 세션은 2.62.28 뒤에 세 가지를 결정했다.

1. NED 고정 해제는 MINOR로 하되 측정을 먼저 한다.
2. 다음 NED 탐침에서 적색이동 표시 코드의 정의 원문을 남긴다.
3. 의존성은 (b) 상한 제약 파일 하나와 `PIP_CONSTRAINT`, (c) 주간 최신 판 카나리아로 관리하고, 절차를 README에 적는다.

이 보고서는 3을 2.62.29로 구현한 내용과 1·2의 측정 결과를 적는다. 1·2는 측정이라 코드가 바뀌지 않는다. 고정 해제 자체는 검토 세션 또는 사용자 승인(2.63.0 묶음 후보)을 기다린다.

## 1. 의존성 상한 (2.62.29, PATCH)

### 무엇을 했나

- **`v2/constraints.txt`(신규)**: 패키지 10개의 상한만 둔다. 패키지는 astroquery, pyvo, astropy, numpy, pandas, scipy, scikit-learn, joblib, requests, PySide6이다.
  - 각 상한은 CI가 2026-11-30에 확인한 판 바로 위의 minor다. requests만 다음 major다.
  - astroquery는 이유가 있어 `<0.4.12`를 유지한다(§2).
- **워크플로 79개**: 워크플로 수준 `env`에 `PIP_CONSTRAINT: ${{ github.workspace }}/v2/constraints.txt`를 넣었다.
  - 줄 안에 따로 적혀 있던 `"astroquery<0.4.12"` 13곳은 `astroquery`로 바꿨다.
- **`v2/app/requirements.txt`**: 첫 줄에 `-c ../constraints.txt`를 넣었다.
  - astroquery 줄의 상한은 제약 파일로 옮겼다.
  - 로컬에서 `pip install --dry-run -r v2/app/requirements.txt`를 해 astroquery가 0.4.11로 풀리는 것을 확인했다.
- **카나리아 `.github/workflows/dependency-canary.yml`(신규)**: 매주 수요일 05:37 UTC와 수동 실행, 자기 파일이 바뀐 push에 돈다.
  - `PIP_CONSTRAINT`를 비우고 requirements의 `-c` 줄을 지운 뒤 `--upgrade --no-cache-dir`로 최신 판을 깐다.
  - ① 상한을 넘은 판을 나열한다.
  - ② Qt 화면 없이 단위 시험을 돌린다(CLAUDE.md 명령, `assert_no_skips.py`로 건너뜀 = 실패).
  - ③ NED·AllWISE 수집기로 NGC 4522 2′ 원뿔을 받는다.
- **강제 시험 `Preprocess/tests/test_dependency_constraints.py`(11개)**. 다음을 확인한다.
  - pip로 까는 작업(지금 107개, `EXEMPT` 제외)마다 `PIP_CONSTRAINT` 값이 정확한지.
  - 첫 `pip install` 전에 작업 공간 루트로 checkout을 하는지. ref는 `github.sha`, `ref_name`, `ref` 또는 기본값이어야 하고, 비원뿔(non-cone) sparse는 안 된다.
  - 줄 안에 상한을 다시 적지 않는지, `==` 핀이 상한 안인지.
  - 제약 파일에 상한만 있는지.
  - requirements가 `-c`로 상한을 읽는지.
  - 카나리아가 상한 없이 깔고 월요일이 아닌지.
  - 예외 목록이 최신인지.
- **`v2/DEPENDENCIES.md`(신규)**: 구성, 예외 목록과 이유, 절차를 적었다. 절차는 카나리아가 깨지면 그 판을 상한에 넣는 PATCH → 코드 수정 → 상한 상향(PATCH, 결과가 바뀌면 MINOR)이다.

### 왜 이렇게 했나 (대안과 버린 이유)

- **한 파일 + `PIP_CONSTRAINT`(채택)**
  - 워크플로의 `pip install` 줄을 하나도 고치지 않고 모든 설치에 같은 상한을 건다. 가상환경 안의 pip에도 걸린다.
  - 상한을 바꿀 때 고칠 곳이 한 줄이다.
- **잠금 파일(버린 안)**
  - 모든 간접 의존까지 정확한 판으로 고정하는 방식이다. 2.62.28 보고서의 비용 표에서 이미 버렸다.
  - 이유 1: 워크플로마다 설치 묶음이 달라(필요한 패키지만 깔기) 잠금 파일이 여러 개 필요하다.
  - 이유 2: 보안 패치(requests, urllib3)까지 묶인다.
  - 상한은 minor 안의 patch를 허용한다. 그래서 보안 패치는 받고, 동작이 바뀌는 minor는 막는다.
- **상한을 "확인한 판 바로 위 minor"로 잡은 이유**
  - 지금 CI가 깔고 있는 판이 상한 안에 있어야 이번 변경으로 결과가 바뀌지 않는다(PATCH의 조건).
  - 이 판들은 모두 2026-11-30 Unit tests 로그에서 읽었다.
- **카나리아를 수요일 05:37로 잡은 이유**
  - 기존 예약은 모두 월요일이다(교차 검증 04:41, 스모크 7개 04:47–05:23). 같은 날을 피해 외부 서비스 부하와 실패 원인을 분리한다.
  - 분 값 37은 정시를 피한다.
- **카나리아가 결과 비교를 하지 않는 이유**
  - 결과 비교(교차 검증, 연습 영역)는 수십 분에서 수 시간이 걸린다.
  - 카나리아의 목적은 "깨지는 판"을 상한을 올리기 전에 일찍 보는 것이다.
  - 결과가 바뀌는 판(예: astroquery 0.4.12)은 상한을 올리는 MINOR에서 따로 측정한다(§2).
- **`EXEMPT` 5개**
  - 카나리아와, 일부러 0.4.12를 까는 NED 탐침 두 개가 들어간다.
  - 저장소를 checkout하지 않는 탐침 두 개도 들어간다. 읽을 제약 파일이 없어 줄 안의 고정을 유지한다.
  - 시험이 이유와 함께 목록을 들고 있고, 목록에 없는 새 워크플로는 실패한다.

### 측정

- 결과가 같은지: 이번 변경 전후로 CI가 까는 판은 같다(모두 상한 안). 강제 시험이 107개 작업을 읽는다.
- 전체 시험: 아래 §4.

## 2. NED 고정 해제 전 측정 (`v2_ned_pin_compare.yml`)

### 방법과 왜 이렇게 했나

- **원자료를 고정하고 NED만 바꾼다.**
  - 2026-11-30에 0.4.11로 수집한 연습 영역 3곳(cosmos, ngc4522, plane_l30_bm2)의 원자료를 쓴다(`validation-data`의 `practical_probe/46494872563`).
  - 이 원자료를 같은 코드로 두 번 분류한다. 한 번은 그대로, 한 번은 `ned_*.csv`만 0.4.12의 N36.1 답으로 바꾼다.
  - 다른 수집기를 다시 받으면 다른 서비스의 변화(새 행, 시간 초과)가 섞인다. 그래서 NED 파일 하나만 바꿨다.
- **짝짓기**: `objects_summary.csv`의 천체를 서로 가장 가까운 짝(0.3″ 이내)으로 1:1 맞췄다. 세 영역 모두 한쪽에만 있는 천체는 0개다(1,102 / 142 / 712 전부 짝지음).
- **객체별 표**: 바뀐 열과 양쪽 NED 행(이름, 유형, 적색이동, 표시)을 함께 적었다(`benchmark/ned_pin_compare/per_object_changes.csv`).
  - 산출물 저장소는 이 세션의 프록시가 막는다. 그래서 표를 로그에 CSV로도 찍고, 그 CSV를 커밋했다.
- 같은 내용으로 두 번 돌렸다(46519656384, 46520372402). 바뀐 수가 같았다. 두 번째에는 `n_components`를 추가했다.

### 결과 (바뀐 천체 188개: cosmos 187, ngc4522 1, plane_l30_bm2 0)

| 열 | 바뀐 수 | 내용 |
|---|---|---|
| `primary_class` | 5 | 모두 cosmos, STAR → GALAXY(아래 표) |
| `primary_provenance` | 4 | INFERRED → CATALOG(위 5개 중 4개) |
| `classification_status`, `classification_basis`, `secondary_class`, `host_redshift` | 0 | |
| `subclass` | 131 | "Spectroscopic z = …" 값 변화 108, 그 라벨이 생기거나 사라짐 11, "(large, resolved)" 붙음 11, 별 → 은하 1 |
| `subclass_tags` | 174 | 은하 하위 분류는 그대로이고 `spectroscopic z = …` 꼬리표 값만 바뀐 49 포함 |
| `n_components` | 26 | 대부분 0 → 1. N36.1의 새 NED 행이 큰 은하의 조각으로 접혔다. ngc4522는 NGC 4522 자신이 498 → 499 |

**주 라벨이 바뀐 5개**(모두 옛 NED 유형 VisS/IrS → N36.1 `Phys Type` G)

| 천체 | 옛 → 새 | 출처 | NED z (표시) | 비고 |
|---|---|---|---|---|
| COSMOS 1616280 | STAR → GALAXY | INFERRED → CATALOG | 3.9046 (S1L) | 분광 z 3.9인 천체를 별로 불렀었다 → 개선 |
| S-CANDELS J100027.62+021337.3 | STAR(K2) → GALAXY | INFERRED → CATALOG | 2.3037 (SUN) | 분광 z 2.3 → 개선 |
| COSMOS 1616230 | STAR(G6) → GALAXY | INFERRED → CATALOG | 0.932 (PUN) | 근거는 NED 유형과 측광 z뿐 |
| COSMOS 1623946 | STAR → GALAXY | INFERRED → CATALOG | 0.5441 (PUN) | 같음 |
| COSMOS 1616245 | STAR(K1) → GALAXY | INFERRED 그대로 | 1.36 → 1.23 (PUN) | `n_components` 0 → 3, "Early-type galaxy (large, resolved)" |

- 옛 NED에서도 이 천체들의 z(S1L 3.9046, SUN 2.3037)는 있었다. 다만 유형이 VisS/IrS(띠별 검출)뿐이라 카탈로그 라벨이 없었다. N36.1이 물리 유형 G를 주자 카탈로그 라벨이 됐다.
- 2개는 분광 z가 뒷받침하는 개선이다. 3개는 NED 유형과 측광 z만이 근거다.

**"Spectroscopic z" 값이 바뀐 108개의 NED 표시 기법(옛 → 새)**

| 옛 \ 새 | P(측광) | S(분광) | U(불명) | 합 |
|---|---|---|---|---|
| P | 81 | 7 | 0 | 88 |
| S | 11 | 7 | 1 | 19 |
| U | 1 | 0 | 0 | 1 |
| 합 | 93 | 14 | 1 | 108 |

- **108개 중 양쪽 모두 분광(S → S)인 것은 7개뿐이다.**
  - 나머지는 한쪽 이상이 측광(P) 또는 불명(U) 적색이동이다. 그런데도 출력에는 "Spectroscopic z"로 나간다(§3의 결함).
- |Δz|/(1+z)는 중앙값 0.022다. 0.1을 넘는 것이 17개이고, 그 가운데 새 쪽이 분광(S)인 것은 5개다.
  - 예: [BOL2016] COS910-3은 2.30(PUN) → 9.80(SLS)이다.
  - COSMOS 1621179는 0.64(PUN) → 6.5277(S1L)이다.
  - N36.1의 기준 적색이동은 2021년부터 자동 결정 나무가 고른다. 불확도가 가장 작은 값을 고르고, 불확도가 없으면 SPEC > PHOT > MOD > MULT > INFD > UNK 순서다(§3 원문). 그래서 같은 천체라도 옛 값과 다른 측정을 고를 수 있다.
- 바뀐 188개 중 169개는 한쪽 이상에 P/U 표시가 있다.

**세트 C에는 안 보인다**

- 세트 C 블라인드 채점(`score_independent_fields.py --which blind`)은 `ned_*` 파일을 빼고 분류한 표(`objects_blind`)로 점수를 낸다(`v2_locked_set_c.yml` 150–151행, `v2_independent_truth.yml` 301행).
- 그래서 **NED 고정 해제는 세트 C 블라인드 점수를 바꾸지 않는다.** NED 변화는 이 비교처럼 NED를 넣은 연습 영역(그리고 앱 사용자의 결과)에서만 보인다.
- 고정 해제 MINOR의 측정치는 이 표다. 세트 C 점수는 "변화 없음(구조상)"으로 적는다.

### 판단 (고정 해제 MINOR에 대한 의견)

- 주 라벨 변화는 5/1,956(세 영역 요약 천체 합)이다. 그중 2개는 분광 z가 뒷받침하는 개선이고, 나머지 3개는 NED 유형에만 기댄다.
- 하위 분류 변화의 대부분(108개 중 101개)은 **측광 z를 분광 z로 읽는 결함**(§3) 때문에 보이는 것이다.
  - 그 결함을 먼저 고치면 고정 해제의 하위 분류 변화가 크게 줄어든다.
  - 그러면 남는 변화가 N36.1 내용 자체의 차이인지 따로 볼 수 있다.
- 그래서 순서는 **표시 코드 결함 수정(작업 세션) → 같은 비교를 다시 → 고정 해제 MINOR**를 제안한다. 비교 워크플로는 그대로 다시 쓸 수 있다(`workflow_dispatch`, `probe_run` 입력).

## 3. NED 적색이동 표시 코드의 정의 (원문)

비교 워크플로의 첫 단계가 NED "About NED" 데이터베이스 안내(https://ned.ipac.caltech.edu/Documents/Guides/Database)를 읽어 로그에 남겼다. 이 컨테이너에서는 NED에 직접 접속하지 못한다(프록시 403). 전문은 `benchmark/ned_pin_compare/ned_redshift_flags_about_ned.txt`에 있다. 요점의 원문은 다음과 같다.

> The codes following the redshift is a flag to indicate the technique (1 character) and method (2 characters) used to acquire the redshifts, and the quality (1 character) of the values if available. For example, if a redshift is determined through spectroscopy (S) using multiple spectral lines (LS), the corresponding redshift flag would be "SLS " if it's a secured measurement; "SLS?" if it's a questionable measurement.

- 기법(technique)
  - S = SPEC "a spectroscopic redshift measurement"
  - **P = PHOT "a photometric redshift estimate"**
  - M = MOD "a modelled value"
  - L = MULT "determined using multiple techniques"
  - I = INFD "an inferred value"
  - U = UNK "unknown or not clearly stated in the publication"
- 방법(method)
  - 1L = 1LIN "spectroscopic redshift estimated from a single spectral line, assuming the line is known"
  - LS = LINS "spectroscopic redshift utilizing multiple spectral lines"
  - SE = SED "estimated from a spectral energy distribution"
  - ST = STAT "statistically acquired value, e.g., average based on N measurements"
  - UN = UNK "unknown or not clearly stated in the publication"
  - 그 밖에 CO, FO, LE, LU, MF, ML, MU, PA, SN, TO가 있다.
- 품질(quality)
  - 빈칸 = "a secure value"
  - ? = "an uncertain (questionable, tentative, noisy) value as indicated by the authors"

검토 세션이 물은 코드를 풀면 다음과 같다.

| 코드 | 뜻 | 분광인가 |
|---|---|---|
| SLS | 분광, 여러 선 | 예 |
| S1L | 분광, 한 선 | 예 |
| SUN | 분광, 방법 불명 | 예 |
| SST | 분광, 통계값(N개 평균) | 예 |
| **PUN** | **측광, 방법 불명** | **아니오** |
| **PSE** | **측광, SED 맞춤** | **아니오** |
| **UUN** | **기법·방법 모두 불명** | **알 수 없음** |

**결함 확인**

- `Preprocess/units.py`의 `std_z_spec`과 `Classifier/subclass.py`의 `spectroscopic_z`는 표시에 `PHOT`이나 `PZ`가 들어 있지 않으면 NED 적색이동을 분광으로 읽는다.
- 그런데 NED 표시는 세 글자 코드라 `PHOT`이 들어갈 수 없다. 그래서 PUN·PSE·PST(측광)와 UUN(불명)이 모두 분광으로 읽힌다.
- 측정(`ned_redshift_flag_audit.csv`)
  - cosmos에서 `std_z_spec`이 NED에서 온 행은 1,082개(옛 NED)다. 그 가운데 P 표시가 740개(68 %), S가 아닌 것이 757개(70 %)다. N36.1에서는 1,157개 중 806개, 829개다.
  - ngc4522는 2개 중 1개다.
- 고치는 방향: 기법 글자가 S인 것만 분광으로 읽는다. 품질 `?`를 어떻게 다룰지는 정해야 한다.
- 검토 세션 결정대로 수정은 작업 세션에 넘긴다. 이 PATCH는 코드를 바꾸지 않는다.

## 4. 시험

- 로컬 전체 시험(`cd v2 && python -m pytest -q Preprocess/tests Classifier/tests app/tests`): 870 통과.
  - 새 강제 시험 11개를 포함한다.
  - 로컬 수집 수는 Preprocess 709 + Classifier 144 + app 17 = 870이다. CI 목록(`ci_test_inventory.csv`)을 다시 만들었고, 시험 874개 모두 CI가 돌린다.
- push로 도는 워크플로 27개(이번에 파일이 바뀐 것)의 결과는 PR에 적는다. 모두 `PIP_CONSTRAINT` 아래에서 설치한다. 카나리아 첫 실행도 여기에 들어간다.

### 카나리아 첫 실행(46520802663)과 고친 것

- 첫 실행이 상한을 넘은 판으로 나열한 것은 `astroquery 0.4.12`뿐이다. 다른 9개는 상한 안이다.
- 네트워크 스모크는 0.4.12로 NED 206행, AllWISE 42행을 받았다. 2.62.28의 N36.1 대응이 최신 판에서도 돈다.
- **단위 시험 13개 실패는 카나리아 설정 잘못이었다.**
  - 원인: 작업(job) 전체에 `V2_CACHE=0`을 걸어 수집 캐시와 실패 기억이 꺼졌다. 그래서 `test_archive_cache.py` 5개, `test_collector_waits.py` 6개, `test_incomplete_run_and_retry.py` 2개가 깨졌다.
  - 로컬에서 `V2_CACHE=0`으로 같은 13개가 재현됐다. 새 판 때문이 아니다.
  - 고침: `V2_CACHE=0`은 네트워크 스모크 단계에만 건다(캐시된 답이 아니라 서비스에 묻기 위해).
  - 강제 시험이 카나리아의 작업·시험 단계에 `V2_CACHE`가 없는지도 확인한다.
- 참고로 `V2_CACHE=0`을 셸에 켜 둔 채 CLAUDE.md 시험 명령을 돌리면 같은 13개가 깨진다(시험이 기본 캐시 설정을 가정함). 이 PATCH에서는 바꾸지 않는다.

### push로 돈 워크플로 중 실패한 것

- `v2 real-field end-to-end validation`(46520802625)은 "Compare with DESI DR1 spectroscopy in the field" 단계에서 실패했다. 이 PR 때문이 아니다.
  - 영역이 RA 245°, Dec 43°로 DR9 North 쪽이다. Legacy Surveys Data Lab TAP이 시간 초과(246 s, `TapTimeout`)됐다.
  - main에서도 같은 원인으로 이미 실패한다(46494487991, 2026-11-30 19:22, `desi_legacy timeout 246.179`).
  - 북쪽 영역의 viewer 대체 경로(작업 #74, 다음 순서)가 이 실패를 고칠 것이다.
