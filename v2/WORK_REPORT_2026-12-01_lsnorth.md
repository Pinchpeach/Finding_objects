# 작업 보고서 2026-12-01 (lsnorth): LS DR9 North의 viewer 대체 경로 (2.63.0, 작업 #74)

## 1. 요청과 결정

- 북쪽 영역(DR9 North, Dec ≥ 32.375°이고 b > 0)에서 Data Lab TAP이 실패하면 Legacy Surveys 행이 통째로 빠졌다. 2026-11-30 필드 검증(RA 245°, Dec 43°)이 이것 때문에 실패했다.
- 검토 세션 결정(2026-11-30): 따로 MINOR로 병합한다. 조건은 다음과 같다.
  - 같은 원뿔을 TAP 행과 viewer 행으로 분류했을 때 1차 라벨 변화가 0이거나, i 밴드·fracflux로 설명되는 극소수(목록 첨부)여야 한다.
  - 설명되지 않는 변화가 나오면 병합하지 않고 보고한다.

## 2. 무엇을 했나

- `desi_legacy.viewer_fallback_usable(ra, dec, r)`: viewer 크기 조건(≤ 20′, 극 근처 제외, 타일 ≤ 4)을 만족하면서 DR10 South에 다 들어가지 않는 원뿔이다. 기존 `viewer_usable`(hedge, DR10 South)과 겹치지 않는다.
- `_query_with_retries(fallback=True)`
  - viewer를 hedge와 같은 때(TAP 무응답 `hedge_delay_s` 또는 첫 실패)에 시작한다.
  - 첫 시도가 아직 답할 수 있는 동안에는 viewer 행을 쓰지 않는다. 시도가 실패한 뒤에만 쓴다: 실패한 그때, 다음 시도 전 쉬는 동안, 또는 다음 시도가 `hedge_delay_s`(10′ 이하 30초) 동안 답하지 않았을 때다(§6, Codex 검토로 고침).
  - 그래서 TAP이 느리기만 하고 예산 안에 답하면 TAP 행을 쓴다. 실패 뒤 다시 살아난 TAP도 정상 응답 시간 안에 답하면 TAP 행을 쓴다.
- 대체 행의 처리
  - `legacy_query_status = viewer_fallback_dr9north`로 표시하고, 캐시는 하루만 둔다(`archive_cache.FALLBACK_STATUS`).
  - DR9 North 행(release < 10000)의 i 밴드 네 열은 NaN으로 둔다.
- 북쪽 큰 원뿔(> 10′)의 재시도 예산은 hedge 원뿔과 같은 식으로 잡는다. 10′ 이하는 90초다(viewer 상자 하나는 약 15초에 답한다).
- 대체 행으로 끝난 검색은 축소된 대체 원천으로 보고한다(`catalog_coverage.ALTERNATIVE`; §6). 그래서 `--retry-failed`가 장애가 끝난 뒤 Data Lab에 다시 묻는다.
- 측정 워크플로 `v2_ls_north_fallback_compare.yml`
  - 원뿔: 북쪽 8곳, 남쪽 hedge 4곳. 세트 C 영역 중심에서 3–22° 떨어진 곳이다.
  - 출력: 원뿔별 LS 행 비교(열 차이, 위치 ″, 위치 오차, FITS 형식, 한쪽에만 있는 열), 천체 1:1 비교, 연관 상대가 바뀐 LS 행.

## 3. 왜 이렇게 했나

- **hedge가 아니라 대체 경로로 쓴 이유**
  - 2.57.0 비교와 2026-11-30 비교에서 북쪽의 viewer 행은 TAP 행과 같은 ls_id·같은 위치였다. 그러나 i 밴드(viewer에 없거나 0), fracflux(최대 3 %, 깊은 북쪽에서 0 대 값), 광속(≤ 3e-4)이 달랐다.
  - 같지 않은 행으로 정상 응답을 대신하지 않도록, TAP이 실패했을 때만 쓴다.
- **i 밴드를 NaN으로 둔 근거**
  - DR9 North는 BASS(g, r)와 MzLS(z)로 찍었다(Dey et al. 2019, AJ 157, 168). DECam i는 DR10 South에만 있다.
  - viewer가 분할선 근처에서 채우는 0은 관측이 아니다.
- **분류 특징에 미치는 영향**
  - i 밴드·fracflux는 LS-GBM 특징이 아니다(`ls_gbm.FEATURES` 등).
  - i 밴드는 QSO i 등급의 세 번째 대안(`subclass.qso_i_mag`)으로만 쓰인다.
- **대안: 깊은 북쪽에서는 쓰지 않고 분할선 근처만 허용하는 안 → 버렸다.**
  - 진단 측정에서 깊은 북쪽 원뿔(n_150p50, n_200p60, goodsn)도 분류가 같았다.
  - 그리고 장애 때 LS가 통째로 빠지는 쪽이 훨씬 큰 손실이다.

## 4. 측정 (`benchmark/ls_viewer_check/north_fallback_2026-12-01/`)

| 실행 | 비교한 원뿔 | 1차 라벨 변화 | 연관 상대가 바뀐 LS 행 | 최대 위치 차이 |
|---|---|---|---|---|
| 46538264594 (진단) | 북쪽 5곳 + 남쪽 hedge 4곳 | **0** | 0 | 북 0″, 남 ≤ 2.8e-10″ |
| 46525109889 (첫 측정) | 북쪽 7곳 | 6곳 0, `n_150p50` 5 | (재지 않음) | (재지 않음) |

- **첫 측정의 `n_150p50`**: TAP 쪽은 수집이 대체 행으로 끝난 뒤 TAP만으로 다시 받은 응답이었다(파이프라인 천체 342개, 대체 쪽 346개).
  - 진단 실행에서 같은 원뿔은 TAP 쪽(정상 수집)과 대체 쪽이 모두 346개이고 변화가 0이다.
  - 두 실행이 출력한 열 차이는 같다(광속 2.6e-4 이하, i 밴드 NaN, fracflux 0 대 값 10–11행). 그러므로 그 열들로는 첫 측정의 변화를 설명할 수 없다.
  - 남는 것은 그 비교가 건너뛴 한쪽에만 있는 열이다. 가장 유력한 원인은 Data Lab이 위치 오차 열을 거부할 때 `fetch`가 그 열 없이 다시 묻는 경로(`legacy_astrometry_query_status = missing`)다. 위치 오차가 빠지면 연관이 달라진다.
  - 소거법에 의한 추론이고 직접 증명은 못 했다. 워크플로는 이제 한쪽에만 있는 열과 TAP의 위치 오차 열 상태를 출력한다.
  - 즉 이 변화는 viewer 대체 행 때문이 아니라 장애 중 TAP 응답의 질 때문이다. 북쪽 대체 경로가 있으면 이 경우 viewer 행(위치 오차 열 있음)을 쓰게 된다.
- **남쪽 hedge(2.57.0, 기본 동작)**: 검토 세션의 반올림 가설을 확인했다.
  - viewer FITS의 ra/dec는 `D`(float64)이고, 같은 ls_id의 위치 차이는 2.8e-10″ 이하다.
  - ra_ivar·dec_ivar는 `E`(float32) 반올림뿐이다.
  - 남쪽 4곳의 분류도 모든 열이 같다. **기본 동작의 결함은 없다.**
  - 2.57.0 비교가 상대오차 1e-6(RA 150°에서 약 0.5″)으로만 걸렀다는 한계는 이번 측정으로 메웠다.
- **실제 장애에서의 동작**
  - 두 실행 동안 Data Lab TAP은 여러 번 답하지 않았다.
  - 그때 대체 경로가 LS 행을 채웠다(`viewer_fallback_dr9north`). 첫 실행에서는 3곳(fv_245p43, n_150p50, split_180p32.45), 진단 실행에서는 5곳(fv_245p43, split_180p32.45, goodsn, lockman, n_200p60)이다.

## 5. 시험

- `Preprocess/tests/test_legacy_viewer_path.py`에 대체 경로 시험 7개를 더했다.
  - 원뿔 구분
  - 느리지만 답하는 TAP이 이김
  - 실패 뒤에만 viewer
  - 둘 다 실패하면 TAP 오류
  - fetch의 북쪽·남쪽 분기
  - DR9 North 행 i 밴드 NaN과 상태
  - 하루 캐시
- `test_the_retry_budget_fits_the_viewer_of_large_cones`의 북쪽 20′ 단언은 새 예산으로 바꿨다(북쪽 큰 원뿔도 viewer 시간을 받는다).
- 결과 변화: **정상일 때(TAP이 답할 때) 출력은 바뀌지 않는다.** 장애 때만 "북쪽 LS 없음"이 "viewer 행"으로 바뀐다(MINOR).

## 6. Codex 검토(f39ad4b)에서 고친 것

두 지적 모두 코드로 확인했고 고쳤다. 새 시험 3개는 고치기 전 코드에서 실패한다.

- **(a) 대체 행을 축소된 대체 원천으로 등록하지 않았다.**
  - 증상: 북쪽 검색이 대체 행으로 끝나면 수집 요약은 `ok`였다. 그러면 `catalog_coverage.summarize`는 `complete`를 냈고, `controller.failed_collectors`는 `--retry-failed all`에서도 LS를 빼 버렸다. 장애가 끝나도 Data Lab의 행을 되찾을 길이 없었다.
  - 남쪽 hedge를 등록하지 않은 근거는 "행과 열이 같다"였다. 북쪽 대체 행은 i 밴드와 fracflux가 다르므로 그 근거가 서지 않는다.
  - 고침: `catalog_coverage.ALTERNATIVE`에 `desi_legacy`(`legacy_query_status = viewer_fallback_dr9north`)를 넣었다. 잃는 것으로 "DR9 North 행의 i 밴드"와 "Data Lab의 fracflux_*"를 적는다.
  - 결과: 그 검색은 `degraded`, `run_archives_missing = desi_legacy:alternative_source`가 되고 경고 한 줄이 붙는다. `--retry-failed`(key·all 모두)가 LS를 다시 묻는다. 재시도는 하루 캐시를 건너뛰고 Data Lab에 묻는다(`archive_cache.fallback`, 2.57.0).
  - 영향: 검증 워크플로의 `retry_failed_archive.py`(2분 뒤 `desi_legacy` 한 번 더)와 `collect_deep_cosmos.py`(재시도 횟수 제한)도 이 검색을 다시 묻는다. 둘 다 횟수가 정해져 있어 끝없이 돌지 않는다.
- **(b) 실패한 시도가 viewer를 시도 예산(80초)만큼 기다렸다.**
  - 증상: 재시도나 최근 실패 뒤의 검색은 `controller._budget`이 90초만 준다. 첫 시도가 곧바로 실패(HTTP 502)하고 viewer가 멈추면 다음 TAP 시도가 약 82초에야 시작했다. 다시 살아난 TAP(10′에 5–16초)이 답하기 전에 controller가 끊었다. 대체 경로가 생기기 전에는 2초 쉬고 다음 시도를 했다.
  - 고침: 그 기다림을 없앴다. 다음 시도는 평소처럼 2·4초 쉬고 시작한다. 쉬는 동안에는 viewer 답이 오는 즉시 쓴다(시도가 돌고 있지 않다).
  - 다음 시도가 돌 때 viewer 답을 언제 쓸지가 남는다. 곧바로 쓰면 다시 살아난 TAP이 10초 뒤 답할 수 있어도 viewer 행이 이긴다. 대체 경로의 원칙("TAP이 제때 답하면 TAP 행")과 맞지 않는다. 그래서 그 시도가 `hedge_delay_s`(정상 응답 시간의 약 두 배, 10′ 30초) 동안 답하지 않았을 때만 쓴다.
  - 비용: 장애가 이어질 때 viewer 행이 최대 `hedge_delay_s`만큼 늦게 나온다. 10′ 이하에서 최악은 약 32초로 90초 예산 안이다. 첫 시도는 전처럼 예산 전체를 받는다(실패의 증거가 아직 없다).
  - 남쪽 hedge는 바뀌지 않는다. 같은 행을 주므로 전처럼 먼저 온 답을 쓰고, 쉬는 동안 온 답을 그때 쓰게 된 것만 다르다(같은 행이 조금 일찍 나온다).
- **시험**
  - `test_a_pending_fallback_does_not_hold_back_the_next_tap_attempt`: 502 뒤 다시 살아난 TAP이 멈춘 viewer에 막히지 않는다(고치기 전 6.3초, 지금 약 2.3초).
  - `test_after_a_failure_the_next_attempt_keeps_its_healthy_answering_time`: 다음 시도 중 온 viewer 답은 그 시도가 정상 응답 시간 안에 답하면 버려지고, 답하지 않으면 쓰인다.
  - `test_a_northern_ls_search_served_by_the_viewer_fallback_is_reduced_and_retryable`: 대체 행은 `degraded`이고 다시 묻는 대상이며, 남쪽 hedge와 Data Lab 자체 답은 `complete`다.
- **기본 출력**: 저장된 원자료(COSMOS, NGC 4522)로 main과 이 브랜치를 돌려 csv·json이 바이트 단위로 같았다. 두 고침은 TAP이 실패한 경우에만 동작한다.

