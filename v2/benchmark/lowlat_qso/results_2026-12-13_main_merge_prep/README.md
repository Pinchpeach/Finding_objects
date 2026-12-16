# main 병합 준비(2026-12-13): main(2.68.0)과 병합한 작업 가지의 기본 출력 비교

`v2/WORK_REPORT_2026-12-13_main_merge_prep.md` §5의 측정 기록이다. 외부 서비스 요청은 0건이다(모든 실행을 외부망이 없는 네임스페이스 `unshare -n`에서 했다). 이 폴더는 저장된 결과를 대체하지 않는다.

## 무엇을 쟀나

작업 가지에 `origin/main`(2.68.0, 커밋 `e07b3f0`)을 합친 뒤(`f6b2616`), FITS 2개를 커밋한 트리(`43007c9`)가 **기본값(`V2_*` 없음)에서 main과 같은 출력을 내는지** 쟀다. 이 병합은 기본 분류기의 동작을 바꾸지 않으려는 것이므로 같음이 기대값이다.

| 측정 | 무엇을 | 결과 파일 |
|---|---|---|
| 1 | CLAUDE.md의 거친 벤치마크 두 명령(`validate_catalog_truth.py` → `evaluate_rule_baseline.py`)을 병합한 트리에서 실행(저장된 특징, 1분 40초, 종료 코드 0) | `coarse_sha256.txt` |
| 2 | **영역 경로**: 저장된 깊은 COSMOS 26개 영역(252,823행)의 원자료로 `pipeline.py --raw-dir`를 끝까지, **main 트리(`git archive e07b3f0`) × 병합한 트리(`git archive 43007c9`)**, `V2_*` 없음, `V2_CACHE=0` | `field_main_vs_head.csv` |

## 결과 (숫자만)

1. 거친 벤치마크: `benchmark_manifest.csv` `472b2a1e808e…`, `rule_baseline_metrics.json` `b528cb29c867…`, `rule_baseline_test_predictions.csv` `a58cdc8d3894…`. 2.67.0 행에 적힌 main 값, 6단계 관문(`results_2026-12-12_o3_wise_fill_reaches_classifier/gates_compare.csv`)의 값과 같다.
2. 영역 경로: 52번 실행(26영역 × 2) **모두 종료 코드 0**, 26영역 모두 `classified_objects.csv`의 SHA-256이 양쪽에서 같다. 한쪽 합계 2,334,287,758바이트(양쪽 같음). `sha256_equal` 열이 26줄 모두 `True`다.

## 읽는 법과 한계

- `seconds_main`·`seconds_head`는 **비교하지 않는다**. 동시에 3개 프로세스를 돌렸고 다른 부하도 있었다(중앙값 main 149.5 s, 병합본 137.9 s는 부하 차이로 읽는다). 속도에 대한 주장은 없다.
- 이 측정은 기본 팔만 본다. 스위치를 켠 팔(`V2_WISE_FILL=F1` 등)의 전후는 `results_2026-12-12_o3_wise_fill_reaches_classifier`가 맡는다.
- 영역 경로는 저장된 원자료 26개 영역에 대한 것이다. 새 수집이 필요한 경로(수집기 O1·O4의 오류 처리)는 요청 0건 원칙 때문에 여기서 돌리지 않았다. 그 부분은 시험(`test_vizier_status.py` 등)으로 확인했다.
- `field_main_vs_head.py.txt`는 `field_ab.py.txt`(`../results_2026-12-12_o3_wise_fill_reaches_classifier/`에 있는 것과 바이트 동일)를 `field_ab`라는 이름의 모듈로 불러 쓴다. 트리 경로(`TREES`)는 실행한 세션의 임시 폴더를 가리키므로 그대로 다시 돌리려면 두 `git archive` 경로를 고쳐야 한다.
- 도구는 `.py.txt`로 두었다(새 `--out` 도구가 아닌 측정용 임시 스크립트이므로 `run_info` 연결 대상이 아니다).
