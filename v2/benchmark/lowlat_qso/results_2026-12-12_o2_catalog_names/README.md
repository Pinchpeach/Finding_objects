# O2 (5단계): 벤치마크 `catalogs` 열의 이름 — 전후 측정

`v2/WORK_REPORT_2026-12-12_m2_tool_fixes.md` §5의 측정 기록이다. 이 폴더는 **저장된 결과를 대체하지 않는다**(M2·C10·C13·E1·E3 결과 폴더는 건드리지 않았다).

## 무엇을 쟀나

`v2/benchmark/evaluate_rule_baseline.py`의 `wide()`가 `catalogs` 열에 적던 짧은 이름(`DESI Legacy`, `Pan-STARRS1`, `Chandra`, `XMM`, `eROSITA`)을 수집기의 이름(`DESI Legacy Surveys DR10`, `Pan-STARRS1 DR2 MeanObject`, `Chandra CSC 2.0`, `XMM 4XMM-DR13`, `eROSITA eRASS1`)으로 바꿨다(코드 커밋 `ea78790`). 바꾸기 전(`bc184f2`)과 바꾼 뒤(`ea78790`)를 **같은 입력, 깨끗한 트리(`git status` 비어 있음), 외부망 차단(`unshare -n`)** 에서 다음 다섯 가지로 쟀다. 새 천문 서비스 요청은 0건이다(장부 295/1,400 그대로).

| 측정 | 무엇을 | 결과 파일 |
|---|---|---|
| 1 | CLAUDE.md의 거친 벤치마크 두 명령(`validate_catalog_truth.py` → `evaluate_rule_baseline.py`) | `gates_compare.csv` |
| 2 | M2 기본 라벨(학습 5,848개)을 만든 원래 명령(`make_our_label.py --models fusion gbm`) | `gates_compare.csv`, `label_run_info_*.json` |
| 3 | 하늘 벤치마크 전체 9,999개(`evaluate_rule_baseline.py --split all`) | `gates_compare.csv` |
| 4 | 단계 2·3·4·5 표의 **열마다** SHA-256, 두 입력 세트(`sdss_sky`, `truth_data`) | `column_hash_compare.csv`, `column_hashes_{before,after}.json.gz` |
| 5 | 선택형 규칙 둘(`hold_rless_ls`, `zonly_independent`)의 벤치마크 발동 수와 이름 토큰 수 | `probe_{before,after}.json`, `probe_diff.csv` |

덧붙여, 저장된 C13 세기 결과(`c13_upper_limits/counts_before_values/`)를 같은 도구로 새 커밋에서 다시 세어 이름을 읽는 열 하나의 값을 비교했다(스크래치에 쓰고 저장 폴더는 건드리지 않음): `c13_by_tag_before_after.csv`.

## 결과 (숫자만)

**1–3. 결과 파일은 바이트까지 같다.** `ready/`(5개), `eval/`(2개), `sky_all/`(2개)의 모든 파일과 `our_label.csv`의 SHA-256이 전후로 같다. `our_label.csv`는 `e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c`이고 저장소에 커밋된 `results_2026-12-08_m2_label/our_label.csv`와도 같다(5,849줄 = 머리글 + 5,848). 다른 것은 표준 출력·표준 오류·로그 6개뿐이고, 임시 폴더의 무작위 이름(`/tmp/tmpXXXX`)과 pandas `DtypeWarning` 문구 속의 소스 줄 번호(167 → 158: `DISPLAY` 표를 지워 파일이 줄었다)를 같은 글자로 바꾸면 전부 같다(`gates_compare.csv`의 `note`). `label/run_info.json`은 이름만 비교했고 `argv`(출력 경로)·`commit`·시각만 다르다.

**4. 열 단위.** 8개 표(2 세트 × 단계 2·3·4·5)에서 비교한 열은 15,638개이고, SHA-256이 다른 열은 **`catalogs` 하나**뿐이다(표마다 하나).

**5. 발동 수** (정의는 `o2_probe.py.txt`; 단계 4 표, 기본 스위치. "발동"은 라벨 변화가 아니라 규칙이 걸리는 객체 수다):

| 항목 | `sdss_sky` 전체 (보정/시험/학습) | `truth_data` 전체 |
|---|---|---|
| `hold_rless_ls`가 걸리는 객체(r 미관측, r 연쇄 없음, Legacy Surveys 행 있음): 전 → 후 | 0 → **1** (1/0/0) | 0 → 0 |
| 참고: 어느 조사에도 r이 없는 객체(`hold_rless` 기준, 변하지 않음) | 38 (16/6/16) | 12 (0/1/11) |
| `zonly_independent`에서 `n_surveys`가 줄어드는 객체(Legacy Surveys 행이 z뿐): 전 → 후 | 0 → **41** (2/26/13) | 0 → 0 |
| 그 `n_surveys`를 읽는 저위도 문(`low_latitude`)이 참인 행 | 0 (위치 열이 없다) | 0 |
| `catalogs`의 Legacy Surveys 긴 이름 토큰 행 | 0 → 9,392 | 0 → 9,946 |
| `catalogs`의 Pan-STARRS1 긴 이름 토큰 행 | 0 → 9,908 | 0 → 9,937 |
| AllWISE 행이 있고 `sparse_priors.OPTICAL`의 이름이 하나도 없는 객체 | 2,772 → 8 | 1,178 → 3 |
| `sparse_priors.wise_only_galaxy` 참인 행 | 0 → 0 | 0 → 0 |

C13 세기 도구(`c13_count_upper_limits.py`)의 `f_u_w2_and_only_ir_by_tag` 열 10행(범위 4 × 클래스): 저장된 값 11–18 → 새 커밋에서 다시 센 값 전부 0. 같은 표의 다른 행, `u_counts`, `u_colour_split`, `stage3_differing_columns`는 바이트까지 같다.

## 재현

* `run_gates.sh`: 위 1–3과 5를 한 번에 돈다(저장소 루트, 깨끗한 트리, 외부망 차단). 스크립트는 만든 세션의 임시 폴더 경로(`SC`)를 쓰므로 다시 돌리려면 그 경로를 바꿔야 한다.
* `tables_dump.py.txt`: 4. `o2_probe.py.txt`: 5. `make_summary.py.txt`: 이 폴더의 요약표를 두 실행의 폴더에서 만든다. 세 스크립트는 `--out`이 있어 `test_run_info`가 훑는 `.py`가 아니라 `.py.txt`로 두었다(측정 도구로 저장소에 넣은 것이 아니고 이 측정의 기록이다).
* `tables_dump.py.txt`의 머리 설명에 있는 `--ready`는 남은 설명이고 실제 인자는 `--out` 하나뿐이다(실행한 그대로 둔 사본이다). 이 스크립트는 단계 2의 `wide`·3·4·5를 기본 스위치로 돌려 열마다 SHA-256을 쓴다.
* 입력: `v2/benchmark/truth_data/ground_truth.csv`, `v2/benchmark/catalog_features/*.gz`, `v2/benchmark/sdss_sky/{truth.csv,manifest.csv,catalog_features}` (저장소에 있는 파일만).

## 한계

* 발동 수는 **규칙이 걸리는 객체 수**다. 걸린 객체의 라벨이 실제로 바뀌는지는 이 단계에서 재지 않았다(평가 세션 조건: 과거 "변화 0" 결과를 다시 재는 일은 이 단계에 넣지 않는다).
* `hold_rless_ls`가 걸리는 1개는 보정 분할의 객체다(학습·시험 분할에는 0개).
* 위 표는 두 입력 세트(`sdss_sky` 9,999, `truth_data` 9,999)의 저장된 표에 대한 값이다. 영역 경로(1·2단계를 지나는 실제 영역)에서의 영향은 세지 않았다(그 경로는 처음부터 긴 이름을 썼다).
