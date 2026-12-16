# M2 다시 채점 (2026-12-12, 도구 결함 수정 3단계) — 옛 결과와 바이트까지 같다

`results_2026-12-10_m2_scored`(옛 채점)와 **같은 입력**으로, 3단계(R2·R4·R5)를 고친 `score_m2.py`(blob `bb9cb062…`)를 다시 돌린 결과다. 옛 폴더는 그대로 두었다(잠긴 결과이고 이 폴더가 대체하지 않는다). 숫자만 담고 판정은 적지 않았다.

## 실행
- 커밋 `705ec1d`의 깨끗한 트리(`run_info.json`: `dirty` false, `dirty_files` 0)에서 외부망을 막고(`unshare -n`) **한 번** 돌렸다. 종료 코드 0, 2026-12-12T03:57:04Z–03:57:12Z, `status ok`, `stderr.txt`는 비어 있다.
- 명령은 `command.sh`다. 옛 폴더의 `command.sh`와 **`--out` 한 줄만** 다르다(`diff`로 확인).
- 입력 20개의 SHA-256(`run_info.json`의 `inputs`)이 옛 실행의 것과 모두 같다.
- 새 천문 서비스 요청은 0건이다(장부 295/1,400 그대로).

## 옛 결과와의 비교 (`cmp`, 바이트 단위)
| 파일 | 옛 폴더와 | SHA-256 |
|---|---|---|
| `m2_tests.csv` | 같음 | `7dbe1399ec85de21d6cc967577fa3c7ffc088c6f72bf031c0f05c616d74d9f86` |
| `m2_rates.csv` | 같음 | `d949386a203563fdd403a5ef7e8e59e68f776b5a69be6b6854e8a25da7954ffe` |
| `m2_paired.csv` | 같음 | `8a3b1ac44ddf6b69d6d994564a17d8f19c93d28579df7c1ec6cc96893db759b5` |
| `m2_agreement.csv` | 같음 | `ffaf0015e4fdda6f23b7673e1fd96845c49416b60fafa98ba9f0e20ecb9fe557` |
| `m2_abstain.csv` | 같음 | `313eac03bc4a9806672b5e9738c00258c073824e99bdc188a601a840039d53dd` |
| `m2_missed_inputs.csv` | 같음 | `675e3bd462bfe168aa3d1e8a58a7cec98ab13b2cca78ad77aae5b66dc3fd889c` |
| `m2_class_counts.csv` | 같음 | `9a9376b4fe5fc31c40894b7a0b41a2987f6f52e25593da655ebac8dab834f5b5` |
| `m2_info.json` | 같음 | `eb7e098462ee1eaf32fa6588aae358c4786e4c8576e6d78bc48f2407e480bc16` |
| `stdout.txt` | 같음 | – |

표 8개와 `stdout.txt`가 같다. 같은 값은 줄 수(머리글 포함)도 옛 README와 같다(730 / 94 / 406 / 99 / 10,369 / 4,105 / 4).

## 옛 실행과 다른 점 (결과에 닿지 않는 것)
- `run_info.json`의 `commit`·시각이 다르다(당연).
- `run_info.json`의 `effective`에 키 4개(`LS_BANDS`, `C1B`, `HTTP_CAP`, `GAIA_RELEASE`)가 더 있다. 옛 실행(12-10) 뒤에 커밋 `d6de991`이 `run_info.py`의 탐침을 늘렸기 때문이다. 4개 모두 기본값이다(`LS_BANDS` [], `C1B` true, `HTTP_CAP` None, `GAIA_RELEASE` DR3). 3단계는 `run_info.py`를 건드리지 않았다.

## 입력의 중복 아이디 (R4의 새 검사가 본 것)
훈련 객체(`split == train`, 5,848개) 기준으로 매니페스트 5,848행(전체 9,999행), truth 5,848행, Gaia 3,785행, 우리 라벨 5,848행 모두 **중복 아이디가 0**이다. 그래서 새 검사는 이 입력에서 멈추지 않았고 결과가 같다.
