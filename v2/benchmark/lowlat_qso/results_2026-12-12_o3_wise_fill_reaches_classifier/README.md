# O3 (6단계): C10 채움(F1)의 W1·W2가 영역 경로의 분류기 읽기에 닿는다 — 전후 측정

`v2/WORK_REPORT_2026-12-12_m2_tool_fixes.md` §6의 측정 기록이다. 이 폴더는 **저장된 결과를 대체하지 않는다**(M2·C10·C13·E1·E3 결과 폴더는 건드리지 않았다). 새 천문 서비스 요청은 0건이다(장부 295/1,400 그대로).

## 무엇을 쟀나

`V2_WISE_FILL=F1`(C10 채움)이 AllWISE 행이 없는 천체의 `allwise__W1mag`·`allwise__W2mag`를 채워 놓아도 영역 경로의 세부 분류(`Classifier/subclass.py`, `Classifier/axes/phenomenon.py`)는 조화 열 `std_mag__wise_w1`·`w2`가 비었다는 이유로 그 값을 읽지 않았다. 코드 커밋 `9d6729e`가 표지(`wise_photometry_source = LS_FORCED_UNWISE_FILL`)가 달린 행에 한해 채운 값을 읽게 했다. 바꾸기 전은 `be05161`, 바꾼 뒤는 `9d6729e`이다.

| 측정 | 무엇을 | 결과 파일 |
|---|---|---|
| 1 | CLAUDE.md의 거친 벤치마크 두 명령(`validate_catalog_truth.py` → `evaluate_rule_baseline.py`) | `gates_compare.csv` |
| 2 | M2 기본 라벨(학습 5,848개)을 만든 원래 명령(`make_our_label.py --models fusion gbm`, `V2_*` 없음) | `gates_compare.csv`, `label_run_info_default.json` |
| 3 | 같은 라벨 명령을 `V2_WISE_FILL=D`, `V2_WISE_FILL=F1`로 | `gates_compare.csv`, `label_run_info_F1.json` |
| 4 | 하늘 벤치마크 전체 9,999개(`evaluate_rule_baseline.py --split all`) | `gates_compare.csv` |
| 5 | **영역 경로**: 저장된 깊은 COSMOS 26개 영역(r = 6′)의 원자료로 `pipeline.py --raw-dir`를 끝까지, **전 트리(`be05161`) × 후 트리(`9d6729e`) × 기본 팔(`V2_*` 없음) × F1 팔(`V2_WISE_FILL=F1`)** = 영역마다 4번, 모두 104번. 최종 `classified_objects.csv`를 칸 단위로(글자 그대로) 비교 | `field_*.csv`, `field_summary.json` |

측정 1–4는 깨끗한 트리(`git status` 비어 있음)에서 외부망을 막고(`unshare -n`) 돌렸다. 이 측정은 커밋 메시지만 고치기 전의 `2b39473`에서 돌렸고(`gates_commit.txt`, `label_run_info_*.json`의 `commit`), 메시지를 고친 `9d6729e`와 **트리가 같다**(`5f355c0a14e2c6a1f7b44bba21cde04e2889046d`). 측정 5의 후 트리는 `9d6729e`의 저장소 체크아웃, 전 트리는 `be05161`의 `v2/`(벤치마크 폴더 제외)를 `git archive`로 푼 사본이다. 두 트리는 `Classifier/_rowutil.py`, `Classifier/subclass.py`, `Classifier/axes/phenomenon.py`와 새 시험 파일만 다르다(`diff -rq`). 측정 5도 외부망을 막고 `V2_CACHE=0`으로 돌렸고 `V2_*` 환경 변수는 모두 지웠다(팔 스위치만 따로 넣었다).

## 결과 (숫자만)

**1–4. 벤치마크 경로의 결과는 바이트까지 같다.** `gates_compare.csv`의 17개 항목(`ready/` 5, `eval/` 2, `sky_all/` 2, `label/` 2, 표준 출력·오류 4, `V2_WISE_FILL` 라벨 둘)이 모두 기준과 같다.

| 항목 | SHA-256 | 기준 |
|---|---|---|
| `ready/benchmark_manifest.csv` | `472b2a1e808e…` | 5단계(O2) 후 값 |
| `eval/rule_baseline_metrics.json` | `b528cb29c867…` | 같음 |
| `eval/rule_baseline_test_predictions.csv` | `a58cdc8d3894…` | 같음 |
| 기본 라벨 `label/our_label.csv` | `e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c` | O2 후 값, 저장된 `results_2026-12-08_m2_label/our_label.csv` |
| `V2_WISE_FILL=D` 라벨 | `e9ede0e2…`(위와 같음) | 저장된 C10 `arms/arm_D/our_label.sha256` |
| `V2_WISE_FILL=F1` 라벨 | `6f65747caea72cd51c1d27aef448caeb8612b91b147270d2b34797e2a8f50934` | 저장된 C10 `arms/arm_F1/our_label.sha256` |
| `sky_all/` 지표·예측 | `849459c1…` / `4d79d7b8…` | O2 후 값 |

여섯 명령(위 1–4와 라벨 두 번 더)이 모두 종료 코드 0이었고 걸린 시간은 합쳐 256 s다.

**5. 영역 경로, 26개 영역** (출력 행 252,823개; 영역 하나는 8,485–10,763개):

* **기본 팔은 전후가 같다.** 26개 영역 모두에서 `classified_objects.csv`의 SHA-256이 같고(열 수·행 수·키·모든 칸 같음), 달라진 행은 0이다(`field_compare_rows.csv`의 `default_before_vs_after`).
* **F1 팔에서 채움 단계의 출력은 전후가 같다**(`[wise_fill]` 보고 줄이 26개 영역 모두 같다). 채워진 행은 31,866개(AllWISE 행이 없는 241,280개 가운데; 단계 3 입력 252,938행; maskbits 8·9가 서 있는 채움 행 393개)이고 출력의 표지 달린 행 수도 31,866개다. 기본 팔의 표에는 표지 열이 없다.
* **F1 팔의 전후 차이는 589개 행**이다(출력 252,823행의 0.23%, 표지 달린 31,866행의 1.85%; 영역마다 12–38개, 0개인 영역 없음).
  * 달라진 칸은 **`subclass`로 시작하는 8개 열뿐**이다(`subclass`, `subclass_code`, `subclass_rule`, `subclass_provenance`, `subclass_status`, `subclass_basis`, `subclass_tags`, `subclass_json`). `primary_class`, 확률, `high_confidence` 등 나머지 열은 전부 같다.
  * **달라진 589행은 전부 표지가 달린 행이다**(표지 없는 행 0). 달라진 행의 1차 분류: QSO 573, GALAXY 16. 표지 달린 행의 1차 분류(31,866): GALAXY 27,201, STAR 3,479, QSO 736, UNKNOWN 450. 즉 달라진 행은 표지 달린 QSO 736개 가운데 573개, GALAXY 27,201개 가운데 16개이고, STAR·UNKNOWN은 0개다.
  * `subclass` 값이 바뀌는 행은 **543개**, 값은 그대로이고 `subclass_tags`·`subclass_json`만 바뀌는 행은 46개다. 표는 `field_F1_transitions.csv`:

    | 이전 → 이후 | 규칙 | 1차 분류 | 행 |
    |---|---|---|---|
    | (빈 값, `NO_SUBCLASS_EVIDENCE`) → `Obscured (red) quasar candidate` | `HICKOX07` | QSO | 527 |
    | 값 그대로, 태그 `obscured (red) quasar candidate` 추가 | `PHOT_Z_KNN` 37, `XRAY` 9 | QSO | 46 |
    | 은하 하위 분류 → `Agn host …`(원래 값이 있던 것 13, 빈 값 3) | `WISE_STERN12` | GALAXY | 16 |

  * 달라진 589행의 채운 W2(Vega) 등급은 14.0–17.9(중앙값 16.8), W2 S/N은 2.8–85.6(중앙값 7.5; 5 미만 30행, 10 미만 420행)이다. `HICKOX07` 527행의 W2 S/N은 2.8–45.6(중앙값 7.2; 5 미만 30행). 달라진 행 가운데 채움의 maskbits 표지(`wise_fill_artifact`)가 1.0인 행은 10개다(`field_F1_changed_rows.csv`).
* **채움 자체의 효과(`after_F1_vs_default`)는 이번 수정과 따로 있다.** F1 팔과 기본 팔의 출력은 252,823행 모두 다르고(`field_prior_*` 열이 모든 행에서 다르다) `primary_class`가 다른 행이 1,200개다. `subclass*` 8개 열을 뺀 모든 열의 차이 수는 전 트리의 같은 비교(`before_F1_vs_default`)와 같다. 그러니 이번 수정이 채움과 기본 팔 사이의 차이에 더한 것은 `subclass*` 8개 열의 차이뿐이다(`subclass` 열 기준 461 → 905행).
* **시간**: 같은 조건(3 작업 동시)에서 영역당 `pipeline.py` 실행 시간의 중앙값은 기본 팔 전 101.4 s·후 98.8 s, F1 팔 전 99.8 s·후 97.5 s이다. 차이는 측정 잡음 안이다(동시 실행이라 정밀한 시간 측정은 아니다).

## 재현

* `run_gates.sh TAG`: 위 1–4를 한 번에 돈다(저장소 루트, 깨끗한 트리, 외부망 차단). 스크립트는 만든 세션의 임시 폴더 경로(`SC`)를 쓰므로 다시 돌리려면 그 경로를 바꿔야 한다.
* `field_ab.py.txt`: 측정 5의 드라이버. 영역마다 전·후 트리 × 두 팔의 `pipeline.py --raw-dir`를 돌려 `classified_objects.csv`의 SHA-256과 gzip 사본을 만들고 칸 단위 비교(`compare`) 뒤 표를 지운다. `make_summary.py.txt`: 영역별 결과를 이 폴더의 표로 모은다(사용법: `python make_summary.py FIELD_DIR OUT_DIR`). 두 스크립트는 `--out`이 있어 `test_run_info`가 훑는 `.py`가 아니라 `.py.txt`로 두었다(측정 도구로 넣은 것이 아니고 이 측정의 기록이다). 드라이버의 머리 설명에 있는 `2b39473`은 메시지를 고치기 전 이름이고 지금은 `9d6729e`이다.
* 입력: 깊은 COSMOS 26개 영역의 저장된 원자료 `deep_cosmos_1..26.tar.gz`(영역마다 r = 6′; 받는 법은 `v2/benchmark/gaia_dr4/PREREG_DR4_PAIRED_2026-12-03.md` 80–81행의 `git cat-file` 명령). SHA-256은 `input_tarballs_sha256.txt`. 원자료는 저장소에 두지 않는다(CLAUDE.md: 원자료는 `validation-data` 가지에만).

## 한계

* **정답과 맞춰 본 정확도는 재지 않았다.** 이 측정은 "달라지는 라벨의 수"(RS 요청)이고, 새로 붙는 `Obscured (red) quasar candidate`·`Agn host …`가 맞는지는 말하지 않는다.
* 표본은 깊은 COSMOS 26개 영역(r = 6′)뿐이다. 다른 하늘·다른 은위도·다른 채움 깊이에서의 개수는 재지 않았다.
* `HICKOX07`(R − W2 > 6.1)은 W2의 S/N 문턱이 없고 채움의 W2 S/N은 밴드마다 2 이상(목록 S/N은 W1 또는 W2가 5 이상)이다. 위 표대로 `HICKOX07` 527행 가운데 30행의 W2 S/N이 5 미만이다.
* **내 비교 코드(`field_ab.py.txt`의 `compare`)의 버그**: maskbits 표지 열 `wise_fill_artifact`는 1.0/0.0 실수인데 글자 `"true"`/`"1"`과 비교해 모두 거짓으로 세었다. 그래서 `comparison.json`에 있던 `marked_rows_artifact_flag`·`changed_rows_artifact_flag`는 0으로 틀렸고, 이 폴더의 표에는 싣지 않았다. 달라진 행의 표지 수 10개는 `field_F1_changed_rows.csv`에서, 채움 행 전체의 표지 수 393개는 `[wise_fill]` 보고 줄의 `artifact_masked`에서 다시 셌다. 표지 달린 채움 행(31,866) 가운데 표지가 선 행의 출력 수는 따로 세지 않았다(보고 줄의 393은 단계 3 입력의 수).
* 전·후 비교는 영역마다 한 번씩 돌린 것이다. 같은 트리를 두 번 돌려 확률적 흔들림이 없음을 보인 것은 아니다. 다만 기본 팔 26개 영역이 바이트까지 같다는 것이 결정적 출력의 증거다.
