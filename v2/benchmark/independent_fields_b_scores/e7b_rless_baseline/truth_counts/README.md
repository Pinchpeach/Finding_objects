# E7b 20개 영역 — 저장된 분광 정답 개수 (2026-12-10)

연구방향 세션 요청: E7b 새 수집 전에, 영역별로 저장된 `truth/`에 분광 QSO·STAR·GALAXY가 몇 개 있는지(정답 개수만, 우리 라벨 없이).

- 파일: `truth_counts.csv` (영역 20개 = 표적 10 + 대조 10, `controls/controls_v1.csv`와 같은 명단), `run_info.json`
- 도구: `v2/benchmark/e7b_truth_counts.py` (커밋 7957a24, 이 결과는 깨끗한 작업 트리에서 실행)
- 입력: `validation-data` 가지(bc25816…)의 `v2/benchmark/independent_fields_b/<영역>/{field.json, truth/*.csv.gz}`만. **우리 라벨 표(`objects*.csv.gz`)는 열지 않았다**(시험이 열면 실패하도록 고정).
- 정의: `score_independent_fields.truth_table`이 만드는 정답 객체(1″ 묶음, 서로 다른 탐사가 클래스를 달리 말하는 묶음은 버림 = `n_conflicts_dropped`).
  - `stored_*` = 저장된 `truth/` 전체(영역 사각 질의 범위; 12′ 원 밖 포함)
  - `inside_*` = `field.json`의 `radius_arcmin`(=12′) 원 안 = 채점(`field_matches`)이 실제로 쓰는 범위
- 합계: inside QSO 19 / STAR 199 / GALAXY 307; stored QSO 170 / STAR 1,385 / GALAXY 2,059.
- 분광 QSO가 원 안에 있는 영역은 4곳뿐(bsgp_332m28 8, bsgp_045m32 6, bsgp_345m29 4, bsgp_336m32 1; 합 19)이고 나머지 16곳은 0개다. 즉 이 영역 집합으로 QSO 재현율을 채점하면 분모가 19개다.
