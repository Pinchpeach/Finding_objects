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
  - TAP 시도가 아직 답할 수 있는 동안에는 viewer 행을 쓰지 않는다. 시도가 실패한 뒤에만 쓰고, 실패한 시도는 viewer를 그 시도 예산만큼 기다린다.
  - 그래서 TAP이 느리기만 하고 예산 안에 답하면 TAP 행을 쓴다.
- 대체 행의 처리
  - `legacy_query_status = viewer_fallback_dr9north`로 표시하고, 캐시는 하루만 둔다(`archive_cache.FALLBACK_STATUS`).
  - DR9 North 행(release < 10000)의 i 밴드 네 열은 NaN으로 둔다.
- 북쪽 큰 원뿔(> 10′)의 재시도 예산은 hedge 원뿔과 같은 식으로 잡는다. 10′ 이하는 90초다(실패한 첫 시도 80초 안에 viewer가 답한다).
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
