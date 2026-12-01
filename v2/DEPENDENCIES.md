# 의존성 상한과 주간 카나리아 (2.62.29)

## 왜 필요한가

- 2026-11-30에 astroquery 0.4.12가 나왔다. 이 판은 NED를 N36.1 API로 옮겼고, 그날 시험 4개가 깨졌다(2.62.25).
- 그때 고정(`astroquery<0.4.12`)은 워크플로 13개와 `app/requirements.txt`에 따로따로 적혀 있었다.
  - 상한을 올리거나 내릴 때 한 곳이라도 빠뜨리면 워크플로마다 다른 판이 깔린다.
- 다른 패키지(numpy, pandas, astropy, scikit-learn …)에는 상한이 전혀 없었다.
  - 그래서 새 판이 나오면 다음 예약 실행에서 바로 깔렸다.
  - 이 저장소의 측정은 "같은 코드, 같은 입력이면 같은 결과"를 전제로 하는데, 패키지 판이 바뀌면 그 전제가 깨진다.
- 검토 세션의 결정은 다음 두 가지다.
  - (b) 상한 제약 파일 하나와 `PIP_CONSTRAINT`.
  - (c) 상한 없이 최신 판을 까는 주간 카나리아.

## 구성

| 부분 | 파일 | 하는 일 |
|---|---|---|
| 상한 | `v2/constraints.txt` | 패키지별 상한(`<`)만 둔다. 각 상한은 CI가 2026-11-30에 확인한 판 바로 위의 minor다(requests만 다음 major). |
| CI | 워크플로의 `env: PIP_CONSTRAINT: ${{ github.workspace }}/v2/constraints.txt` | 워크플로 안의 모든 `pip install`(가상환경 안의 pip 포함)이 상한을 따른다. |
| 앱·로컬 | `v2/app/requirements.txt` 첫 줄 `-c ../constraints.txt` | `pip install -r v2/app/requirements.txt`도 같은 상한을 따른다. |
| 카나리아 | `.github/workflows/dependency-canary.yml` | 매주 수요일 05:37 UTC에 돈다. 상한 없이 최신 판을 깔고 다음을 한다. ① 상한을 넘은 판을 나열한다. ② 단위 시험(CLAUDE.md 명령, 건너뛴 시험이 있으면 실패)을 돌린다. ③ NED·AllWISE 수집기로 NGC 4522 2′ 원뿔을 받는다. |
| 강제 | `v2/Preprocess/tests/test_dependency_constraints.py` | 아래 규칙이 지켜지는지 확인한다. |

시험이 확인하는 규칙은 다음과 같다.

- pip로 까는 모든 작업(job)에 `PIP_CONSTRAINT`가 있어야 한다.
- 그 작업의 첫 `pip install` 전에 작업 공간 루트로 checkout을 해야 한다(ref는 `github.sha`, `github.ref_name`, `github.ref` 또는 기본값). 제약 파일이 없으면 pip가 멈추기 때문이다.
- 워크플로 안에 상한을 다시 적지 않는다. 고정 환경의 `==` 핀은 상한 안이어야 한다(`validate-star-diverse.yml`).
- `constraints.txt`에는 상한만 둔다.
- `requirements.txt`는 `-c`로 상한을 읽는다.
- 카나리아는 상한 없이 깔고, 월요일에는 돌지 않는다.

예약 시각은 월요일 교차 검증(04:41)과 월요일 스모크(04:47–05:23)를 피해 수요일 05:37로 잡았다.

### 상한을 따르지 않는 워크플로 (시험의 `EXEMPT`)

| 워크플로 | 이유 |
|---|---|
| `dependency-canary.yml` | 카나리아 자체. 일부러 상한 없이 깐다. |
| `v2_ned_api_probe.yml` | astroquery 0.4.12를 일부러 깐다(2.62.28 NED N36.1 탐침). |
| `v2_ned_pin_compare.yml` | 고정을 풀기 전 측정이다. 0.4.11과 0.4.12를 나란히 깐다. |
| `v2_desi_truth_probe.yml` | 은퇴한 탐침이다. 저장소를 checkout하지 않아 읽을 제약 파일이 없으므로 줄 안의 고정을 유지한다. |
| `v2_fastspec_probe.yml` | 저장소를 checkout하지 않는다. 줄 안의 고정을 유지한다. |

## 절차

### 카나리아가 깨졌을 때

1. 카나리아 로그의 "above the bounds" 줄에서 상한을 넘은 판을 찾는다. 깨진 단계(설치, 단위 시험, 네트워크 스모크)도 확인한다.
2. **깨뜨린 판을 상한에 넣는 PATCH를 만든다.**
   - 그 판이 상한 안이면(예: numpy 2.5.6이 깨뜨림) 상한을 그 판 아래로 내린다(`numpy<2.5.6`). 지금 CI도 그 판을 깔고 있으므로 바로 내린다.
   - 그 판이 이미 상한 밖이면(예: numpy 2.6.0) 상한은 그대로 둔다. 그 상한 줄의 주석에 깨뜨린 판과 깨진 곳을 적는다. 고칠 때까지 아무도 상한을 그 위로 올리지 않게 하려는 것이다.
   - VERSION PATCH와 CHANGELOG 행을 쓴다(결과가 같다).
3. 코드를 새 판에 맞춘다. 2.62.28의 `ned.py`처럼 두 판 모두에서 돌게 하는 것이 좋다.
4. **상한을 올린다.**
   - 분류 결과가 같으면 PATCH다. 단위 시험, 관련 탐침, 연습 영역 비교로 확인한다.
   - 결과가 바뀌면 MINOR다. 측정을 먼저 한다.
     - 예: astroquery 0.4.12는 NED가 주는 내용을 바꾼다. 그래서 `v2_ned_pin_compare.yml`의 객체별 비교를 먼저 하고, 고정 해제는 MINOR로 한다.

### 카나리아가 통과하고 새 판이 상한 밖일 때

- 카나리아는 단위 시험과 작은 스모크만 돌린다. **분류 결과가 같은지는 보지 않는다.**
- 상한을 올리려면 위 4번과 같이 결과 비교를 한 뒤 PATCH 또는 MINOR로 올린다.

### 로컬에서

- `pip install -r v2/app/requirements.txt`는 이미 상한을 따른다.
- 다른 패키지를 따로 깔 때는 `export PIP_CONSTRAINT=$PWD/v2/constraints.txt`(저장소 루트에서)를 먼저 한다.

## 2026-11-30 기준 확인된 판 (Unit tests 워크플로)

| 패키지 | 판 | 상한 |
|---|---|---|
| astroquery | 0.4.11 | `<0.4.12` (NED 이유, 2.62.25·2.62.28) |
| pyvo | 1.10.0 | `<1.11` |
| astropy | 8.0.3 | `<8.1` |
| numpy | 2.5.5 | `<2.6` |
| pandas | 3.1.2 | `<3.2` |
| scipy | 1.18.1 | `<1.19` |
| scikit-learn | 1.9.1 | `<1.10` (동결 모델 pickle `frozen_star_wd_classifier.joblib`이 1.9 판) |
| joblib | 1.6.0 | `<1.7` |
| requests | 2.34.2 | `<3` |
| PySide6 | 6.12.0 | `<6.13` |

## 2.64.0: astroquery 0.4.12 허용

- 상한을 `astroquery<0.4.12`에서 `astroquery<0.4.13`으로 올렸다. 검토·계획 세션이 전한 사용자 승인(2026-11-30, 2.64.0 묶음)에 따른 것이다.
- 근거
  - NED의 옛 API는 2026년 1월부터 멈춰 있다. 0.4.11은 그 멈춘 내용을 읽는다. 0.4.12는 N36.1 API로 지금의 내용을 읽는다.
  - `ned.py`는 2.62.28부터 두 판 모두에서 같은 열을 낸다(N36.1 열을 옛 열 이름에 대응).
  - 고정을 풀기 전 측정(`benchmark/ned_pin_compare/`, 실행 46520372402): 연습 영역 3곳에서 바뀐 천체는 188개(cosmos 187, ngc4522 1)였다. 그중 169개는 한쪽 이상의 NED 적색이동이 측광(P)이나 불명(U) 표시였다(`WORK_REPORT_2026-11-30_deps.md` §2). 측광 z를 분광으로 읽던 결함은 2.62.30의 `V2_SPEC_Z`가 다루고, 2.64.0은 그 기본값도 `ned,warnings`로 바꾼다.
- 세트 C 블라인드 채점은 NED를 빼므로 이 변화가 세트 C 점수에 나타나지 않는다(`benchmark/ned_pin_compare/README.md`).
- 확인한 판: 이 PR의 Unit tests 워크플로가 0.4.12로 돈다. 로컬 시험도 0.4.12로 돌렸다.

