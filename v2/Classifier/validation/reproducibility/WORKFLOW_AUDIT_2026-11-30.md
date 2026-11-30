# 워크플로 전수 점검 (2026-11-30, 2.62.24)

검토 세션의 요청이다. 경로 필터 때문에 몇 주씩 빨간 채로 보이지 않던 스모크 둘(물리 축, AGB 목록)이 나왔으므로, 모든 워크플로의 마지막 실행을 한 번 본다.

- **자료**: `gh api repos/{owner}/{repo}/actions/workflows`(83개)에서 워크플로마다 main의 마지막 실행과, 가지와 상관없는 마지막 실행을 읽었다. 트리거는 각 YAML의 `on:`이다.
- **표시**:
  - **굵게**: 조치가 필요했거나 필요하다.
  - "수동": workflow_dispatch만 있다. 자료를 다시 모으거나 만드는 도구라서 오래 돌지 않아도 정상이다.

## 1. 요약

- **main 마지막 실행이 실패**: 2개. 두 스모크다. 2.62.24에서 고쳤고, 가지 실행이 성공했다.
- **오늘 다시 돌려서 실패**: 탐침 둘(`v2_desi_truth_probe`, `v2_sga_probe`). 원인은 같다(Strasbourg 404, VizieR를 throttle 없이 부름). 생산 경로가 아니므로 다음 판에서 고치거나 폐기한다.
- **오늘 다시 돌려서 성공**: `evaluate-radio-xray-model`(main 마지막 10-14).
- **30일 넘게 돌지 않은 나머지**: 모두 수동 도구(자료 수집, 정답 만들기, 탐침)다. 대부분 결과를 커밋하므로 점검을 위해 다시 돌리지 않았다.

## 2. 표

| 워크플로 | 트리거 | main 마지막 | 어디서든 마지막 | 메모 |
|---|---|---|---|---|
| `build-catalog-truth-features.yml` | dispatch | 2026-10-11 cancelled | 2026-10-11 cancelled (claude/code-review-7ox8zn) | 10-11 취소가 마지막 main 실행. 2.6.4부터 수동 전용(13개 작업, 수 시간). 의도대로 |
| `evaluate-radio-xray-model.yml` | push any (3 paths), dispatch | 2026-10-14 success | 2026-10-14 success (main) | main 마지막 10-14(경로가 안 바뀜). 오늘 다시 돌리니 성공(46474644820) |
| `v2_agb_catalog_smoke.yml` | push main (3 paths), dispatch | 2026-11-30 failure | 2026-11-30 success (claude/code-review-7ox8zn) | **실패(11-24부터 3번)**: 시드 행 질의가 Strasbourg로 바로 가서 404. **2.62.24에서 고침**(throttle 미러 순환). 가지 실행 46474113696 성공 |
| `v2_classifier_physical_smoke.yml` | push main (5 paths), dispatch | 2026-11-30 failure | 2026-11-30 success (claude/code-review-7ox8zn) | **실패(11-10부터 5번)**: 의존성 설치 없음 → `subclass.py`의 numpy import 실패. **2.62.24에서 고침**(`pip install numpy pandas`). 가지 실행 46474108623 성공 |
| `v2_desi_truth_probe.yml` | push any (1 paths), dispatch | 2026-10-09 success | 2026-10-09 success (main) | main 마지막 10-09. **오늘 다시 돌리니 실패**(46474650702): VizieR를 Strasbourg로 바로 불러 404. throttle로 고치거나 폐기 — 다음 판 |
| `v2_field_validation.yml` | push any (1 paths), dispatch | 2026-10-20 success | 2026-10-20 success (main) | main 마지막 10-20. push 경로가 자기 워크플로 파일뿐이라 사실상 수동 진단. 결과를 커밋하므로 다시 돌리지 않음 |
| `v2_sga_probe.yml` | push any (2 paths), dispatch | 2026-10-17 success | 2026-10-17 success (main) | main 마지막 10-17. **오늘 다시 돌리니 실패**(46474656142): 같은 Strasbourg 404. 고치거나 폐기 — 다음 판 |
| `validate-radio-xray-benchmark.yml` | push any (5 paths), dispatch | 2026-11-30 in_progress | 2026-11-30 in_progress (ccr-68f28268-l0opfu) | 진행 중(46450699494). `collect (desi_legacy)`가 15:47부터 돌고, 작업 한도 120분 |
| `archive-health.yml` | dispatch | 없음 | 2026-11-17 success (claude/code-review-7ox8zn) |  |
| `augment-gbm-truth.yml` | dispatch | 없음 | 2026-10-30 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `augment-ls-columns.yml` | dispatch | 없음 | 2026-10-30 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-agb-chemistry-truth.yml` | dispatch | 없음 | 2026-10-10 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-agb-contamination.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-agb-gcvs-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-app.yml` | push main,claude/code-review-7ox8zn (3 paths), dispatch | 2026-11-30 success | 2026-11-30 success (claude/code-review-7ox8zn) |  |
| `build-bright-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-desi-galaxy-activity.yml` | dispatch | 없음 | 2026-10-16 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-desi-gbm-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-desi-lines-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-lamost-star-external-truth.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `build-mira-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-pulsar-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-radio-xray-benchmark.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `build-reference-objects.yml` | dispatch | 없음 | 2026-11-07 success (claude/code-review-7ox8zn) |  |
| `build-rr-ew-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-sdss-sky-benchmark.yml` | dispatch | 없음 | 2026-11-12 success (claude/code-review-7ox8zn) |  |
| `build-spectro-truth.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `build-star-branch-truth.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `build-truth-dataset.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `build-wd-subtype-xp-model.yml` | push any (5 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-26568828-102ory) |  |
| `check-gaia-release.yml` | push claude/code-review-7ox8zn (1 paths), dispatch | 없음 | 2026-11-25 success (claude/code-review-7ox8zn) |  |
| `collect-truth-radio-xray.yml` | dispatch | 없음 | 2026-10-15 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `compare-archive-alternatives.yml` | push any (5 paths), dispatch | 없음 | 2026-11-27 success (ccr-26568828-102ory) |  |
| `compare-ls-viewer.yml` | (file removed) | 없음 | 2026-11-23 success (claude/code-review-7ox8zn) |  |
| `evaluate-preprocess-coarse.yml` | push any (14 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-26568828-102ory) |  |
| `evaluate-wd-hr-gates.yml` | push any (5 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-68f28268-l0opfu) |  |
| `experiment-ab-fields.yml` | dispatch | 없음 | 2026-11-30 in_progress (claude/code-review-7ox8zn) |  |
| `experiment-ab-score.yml` | dispatch | 없음 | 2026-11-13 success (claude/code-review-7ox8zn) |  |
| `literature-excerpts.yml` | push any (3 paths), dispatch | 2026-11-10 success | 2026-11-10 success (claude/code-review-7ox8zn) |  |
| `probe-collectors.yml` | push any (1 paths), dispatch | 없음 | 2026-11-07 success (claude/code-review-7ox8zn) |  |
| `probe-desi-fastspec.yml` | push any (1 paths), dispatch | 없음 | 2026-11-23 success (ccr-68f28268-l0opfu) |  |
| `probe-flame-giants.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `recollect-ls-features.yml` | dispatch | 2026-10-09 success | 2026-10-12 cancelled (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `recollect-ps1-features.yml` | dispatch | 없음 | 2026-10-22 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `test-classifier-routing.yml` | push any (8 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-26568828-102ory) |  |
| `test-preprocess.yml` | push any (5 paths), dispatch | 2026-11-30 success | 2026-11-30 success (claude/code-review-7ox8zn) |  |
| `unit-tests.yml` | push main (4 paths), dispatch, PR | 2026-11-30 success | 2026-11-30 success (main) |  |
| `v2_atnf_pulsar_smoke.yml` | push main (4 paths), dispatch | 2026-11-25 success | 2026-11-25 success (main) |  |
| `v2_classifier_multi_axis_smoke.yml` | push main (8 paths), dispatch | 2026-11-30 success | 2026-11-30 success (main) |  |
| `v2_collect_parallel_probe.yml` | push any (2 paths), dispatch | 2026-11-25 success | 2026-11-27 success (ccr-26568828-102ory) |  |
| `v2_column_probe.yml` | push claude/code-review-7ox8zn (1 paths), dispatch | 없음 | 2026-10-13 success (claude/code-review-7ox8zn) | 경로가 오래 바뀌지 않음 |
| `v2_commit_frozen_truth.yml` | dispatch | 없음 | 2026-11-28 success (claude/code-review-7ox8zn) |  |
| `v2_compact_simbad_smoke.yml` | push main (3 paths), dispatch | 2026-11-24 success | 2026-11-24 success (main) |  |
| `v2_controller_ngc4522_test.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `v2_deep_cosmos.yml` | dispatch | 2026-11-24 success | 2026-11-24 success (main) |  |
| `v2_deep_cosmos_literature.yml` | dispatch | 없음 | 없음 | 수동(30일 넘게 돌지 않음) |
| `v2_desi_external_validation.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `v2_fastspec_probe.yml` | push claude/code-review-7ox8zn (1 paths), dispatch | 없음 | 2026-10-11 success (claude/code-review-7ox8zn) | 경로가 오래 바뀌지 않음 |
| `v2_independent_truth.yml` | dispatch | 없음 | 2026-11-09 success (claude/code-review-7ox8zn) |  |
| `v2_independent_truth_b.yml` | dispatch | 없음 | 2026-10-31 success (validation-data) |  |
| `v2_locked_set_c.yml` | dispatch | 없음 | 2026-11-27 success (claude/code-review-7ox8zn) |  |
| `v2_lowlat_qso.yml` | dispatch | 없음 | 없음 | 수동(30일 넘게 돌지 않음) |
| `v2_nebula_probe.yml` | push claude/code-review-7ox8zn (4 paths), dispatch | 없음 | 2026-11-01 success (claude/code-review-7ox8zn) |  |
| `v2_new_targets.yml` | dispatch | 없음 | 2026-10-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `v2_ngc4522_e2e_classifier.yml` | push main (8 paths), dispatch | 2026-11-30 success | 2026-11-30 success (main) |  |
| `v2_ngc4522_small.yml` | dispatch | 2026-10-14 success | 2026-10-14 success (main) | 수동(30일 넘게 돌지 않음) |
| `v2_phenomenon_simbad_smoke.yml` | push main (4 paths), dispatch | 2026-11-24 success | 2026-11-24 success (main) |  |
| `v2_practical_probe.yml` | push claude/code-review-7ox8zn (2 paths), dispatch | 2026-11-28 success | 2026-11-28 success (main) |  |
| `v2_ps1_var.yml` | dispatch | 없음 | 2026-10-22 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `v2_r_undetected_cosmos.yml` | push claude/code-review-7ox8zn (2 paths), dispatch | 없음 | 2026-11-17 success (claude/code-review-7ox8zn) |  |
| `v2_real_sample_validation.yml` | dispatch | 2026-09-28 success | 2026-09-28 success (main) | 수동(30일 넘게 돌지 않음) |
| `v2_scientific_cross_validation.yml` | push main (12 paths), dispatch, cron 41 4 * * 1 | 2026-11-30 success | 2026-11-30 success (main) |  |
| `v2_u_band.yml` | dispatch | 없음 | 2026-10-22 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `v2_vizier_batch_probe.yml` | push any (2 paths), dispatch | 없음 | 2026-11-30 success (ccr-26568828-102ory) |  |
| `v2_vizier_form_probe.yml` | push claude/code-review-7ox8zn (2 paths), dispatch | 없음 | 2026-11-30 success (claude/code-review-7ox8zn) |  |
| `v2_vizier_units.yml` | dispatch | 2026-11-28 success | 2026-11-28 success (claude/code-review-7ox8zn) |  |
| `validate-reference-objects.yml` | push any (1 paths), dispatch | 없음 | 2026-11-09 success (claude/code-review-7ox8zn) |  |
| `validate-star-diverse.yml` | push any (5 paths), dispatch | 2026-11-14 success | 2026-11-15 success (ccr-26568828-102ory) |  |
| `validate-star-wd-classifier.yml` | push any (4 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-68f28268-l0opfu) |  |
| `validate-star-wd-external.yml` | push any (3 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-26568828-102ory) |  |
| `validate-wd-subtype-xp-external.yml` | push any (3 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-26568828-102ory) |  |
| `validate-wd-subtype-xp.yml` | dispatch | 2026-10-14 success | 2026-11-14 success (claude/code-review-7ox8zn) | 수동(30일 넘게 돌지 않음) |
| `validate-wd-subtype.yml` | push any (4 paths), dispatch | 2026-11-30 success | 2026-11-30 success (ccr-68f28268-l0opfu) |  |

## 3. 재발을 막는 방안: 경로 필터 스모크를 주 1회 예약 실행 (제안, 아직 넣지 않음)

**문제**: main push에서 경로가 바뀔 때만 도는 스모크는 그 경로가 몇 주 동안 바뀌지 않으면 깨져도 아무도 모른다.
- 물리 축 스모크는 의존성이 빠진 채 11-10부터 실패했다.
- AGB 스모크는 외부 서비스(Strasbourg)가 바뀌어 11-24부터 실패했다.

**제안**: 경로 필터가 걸린 main 스모크 일곱에 교차검증 주간 실행과 같은 예약(`cron: '41 4 * * 1'`, 월요일 04:41 UTC)을 더한다.

| 워크플로 | 평균 실행 시간 | 외부 요청 |
|---|---:|---|
| `v2_agb_catalog_smoke.yml` | < 1분 | VizieR 몇 번 |
| `v2_atnf_pulsar_smoke.yml` | < 1분 | HEASARC |
| `v2_classifier_multi_axis_smoke.yml` | < 1분 | 없음 |
| `v2_classifier_physical_smoke.yml` | < 1분 | 없음 |
| `v2_compact_simbad_smoke.yml` | < 1분 | SIMBAD |
| `v2_phenomenon_simbad_smoke.yml` | < 1분 | SIMBAD |
| `v2_ngc4522_e2e_classifier.yml` | 약 2분 | 없음(커밋된 자료) |

- **비용**: 주에 실행 7번, 러너 약 10분이다. 외부 서비스에는 주에 수십 번 이하의 요청이 간다. 교차검증 주간 실행(전체 클래스, 수 시간)에 비하면 무시할 만하다.
- **알림**: 예약 실행의 실패는 Actions 화면에 남는다. GitHub는 예약을 마지막으로 바꾼 사람에게 알린다. 월요일 교차검증 보고 때 이 일곱의 상태를 함께 보는 것으로 충분하다.
- **더 넓힐 수 있는 것**(비용 순):
  - (a) `evaluate-wd-hr-gates.yml` 기본 경로(26초, 커밋된 표, 외부 요청 없음)와 `test-classifier-routing.yml`, `test-preprocess.yml`(몇 분)을 같은 예약에 넣는다.
  - (b) 수십 분짜리 검증(`validate-radio-xray-benchmark.yml` 평균 73분 등)은 넣지 않는다. 외부 수집이 크고, 교차검증이 이미 주 1회 같은 수집기들을 지난다.
- **실행 방법**: 각 YAML의 `on:`에 `schedule:` 두 줄을 더한다. push 경로 필터와 workflow_dispatch는 그대로 둔다. 검토 세션이 정하면 넣는다.

## 4. 다음 판으로 미룬 것

- `v2_desi_truth_probe.yml`, `v2_sga_probe.yml`: VizieR를 throttle 없이 부른다(Strasbourg 404). 앞부분에 `throttle.install()`을 넣거나, 더 쓰지 않는 탐침이면 폐기한다.
