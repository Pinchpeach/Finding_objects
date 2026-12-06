# DESI DR1 목록의 DR10 밴드 상태 세기 — 규칙과 예측 (측정 전, 2026-12-06)

요청: 연구 방향 세션(`ccr-f5e362a7-736icf`, 동료 세션; 사용자 지시 아님; `PROGRAM_OWN_CRITERIA_2026-12-06.md` §18.4와 `LITERATURE_MISSING_BAND_2026-12-06.md` §5)의 쌍 실험 사전 등록 초안 재료 두 가지: (1) "DESI DR1 영역 가운데 DR10에서 g·r·i·z가 모두 관측된 곳의 수 환산", 기준 문장은 **"DESI DR1 분광이 있고 DR10 g·r·i·z가 모두 관측"**이며 **분류표를 열지 않고 DESI 목록의 개수만 센다**; (2) 가능하면 DESI 정답 객체 중 T2(g 관측-미검출; 붉은 은하·별일 것이라는 그 세션의 추정)에 해당하는 수. 표만 낸다. 규칙을 고르거나 표본 크기를 정하지 않는다(그 세션의 몫).

**이 문서는 규칙·정의·예측만 적는다. 표를 만들기 전에 커밋한다.**

## 1. 자료 (새 수집 없음; `validation-data` 브랜치에서 읽기만)
* **DESI DR1 목록** `v2/benchmark/desi_external/truth.csv`(`build_desi_truth.py`가 VizieR `V/161/zcatdr1`에서 뽑음): 항목 = DESI DR1 적색편이 목록의 **주(primary) 분광, `ZWARN=0`, `DELTACHI2>25`**인 천체. 따라서 "DESI DR1 분광이 있다"는 정의상 모두 참이다. 항목 수 4,795개(행 수만 보았음).
* **그 항목에 붙은 LS DR10 행** `v2/benchmark/desi_external/catalog_features/desi_legacy_trd.csv.gz`(`benchmark_id`로 합침): 열 `release`, `brickid`, `type`, `flux_[griz,w1,w2]`, `flux_ivar_*`, `mw_transmission_*`, `nobs_[griz]`, `maskbits`, `_sep_arcsec`. 이 파일은 분류기의 **입력 특징**이지 분류표(분류 결과)가 아니다. 이 일에서 분류표는 열지 않는다.
* 선택(2차): DR10 south 브릭 표(`survey-bricks-dr10-south.fits.gz`)와 DR9 north 브릭 표. 이전 작업(`results_2026-11-30_ls_bands/sky/bricks_input.json`)에 기록된 SHA-256과 같은지 확인한다(863e5ded…, 2edd5c29…). 위치로 브릭을 찾는 함수는 `ls_dr10_band_map.py`의 `brick_of`를 그대로 쓴다.
* **이미 본 것(측정 전 공개)**: `truth.csv`와 `desi_legacy_trd.csv.gz`의 머리글과 첫 행(STAR 하나, `release`=10000, `nobs_g,r,i,z` = 6,6,0,5 — 그 한 천체), `truth.csv`의 행 수, `coarse_metrics.json`(분류 성능 요약; 이 일과 무관), `build_desi_truth.py`의 앞부분. 표를 만드는 코드는 아직 돌리지 않았다.

## 2. 이 목록으로 알 수 있는 것과 없는 것 (미리)
* `build_desi_truth.py`는 VizieR에 **분류(STAR/GALAXY/QSO) × r 등급 4개(18–20, 20–21, 21–22, 22–23) × RA 창 8개**마다 질의해 칸마다 개수를 제한한다(`row_limit = per_window × 4`, 그 안에서 `per_window`개를 무작위 추출, `per_cell`로 자름). 그래서 **칸별 항목 수는 상한이 만든 숫자이고 하늘의 자연 밀도가 아니다.** 영역당 항목 수(밀도)와 "영역 수"의 환산에 이 목록의 개수를 그대로 쓸 수 없다. 이 목록에서 쓸 수 있는 것은 **칸 안의 몫**(예: 칸 안 항목 중 i가 관측된 몫)이며, 그것도 VizieR가 돌려준 처음 `per_window×4`행(카탈로그 순서)에서 뽑은 것이라 무작위 표본이라고 주장하지 않는다.
* 선택 기준 `Fr`은 DESI 적색편이 목록의 LS 플럭스 `FLUX_R`(r 등급 18–23)이다. 그래서 **r 플럭스가 없는 천체는 이 목록에 없다**(r이 없는 하늘의 DESI 천체를 보여 줄 수 없다).
* 영역당 자연 밀도가 필요하면 DESI DR1 목록(`V/161/zcatdr1`)에 같은 조건으로 **개수만 세는 질의**를 영역마다(또는 하늘 조각마다) 한 번씩 해야 한다. 이는 네트워크 수집이므로 이 일에서 하지 않고, 계획(요청 수·시간)만 결과에 적는다.

## 3. 정의 (항목 하나에 대해)
* `has_row`: 항목에 LS DR10 행이 붙었다(`_sep_arcsec`는 파일의 일치 기준 `match_threshold_arcsec` 이내).
* 릴리스 묶음: `south` = `release` ∈ {10000, 10002}; `north` = {9010, 9011}(DR9 north: g, r, z뿐 i 없음); 그 밖은 `other`; 행 없음 = `no_row`.
* 밴드 상태 `det` / `obs_undet` / `unobs`와 T1·T2·T3는 `rless_missing_cause.py`(`band_state`, `assign_tier`)와 같고, 검출·S/N은 M3의 `photometry`(S/N = flux × sqrt(ivar), ivar > 0일 때, 문턱 3)를 쓴다. T2 = T1이 아니고 z·i 검출, g `obs_undet`(`nobs_g > 0`); `T2_strict`는 `flux_ivar_g > 0`도 요구.
* **"g·r·i·z 모두 관측"의 두 판독**(둘 다 낸다; 어느 쪽이 맞는지는 연구 방향 세션이 정한다): `all4_nobs` = 네 밴드 모두 `nobs > 0`(그 세션의 §18.1 정의 "중심 픽셀에 기여한 영상 수"에 따름; 원문은 내가 읽지 않았다 ✗미확인), `all4_ivar` = 네 밴드 모두 `flux_ivar > 0`. 참고로 `all4_det` = 네 밴드 모두 S/N ≥ 3.
* **브릭 수준 판독(2차)**: 항목의 위치가 든 브릭의 패턴(`nexp_[griz] > 0`인 밴드); `south_griz` / `south_grz` / `south_other` / `north`(i 없음) / `outside`. "곳"의 판독이다.

## 4. 표 (개수와 몫만)
1. `desi_band_counts.csv`: 분류(STAR, GALAXY, QSO, ALL) × r 등급(4개 + ALL): 항목 수, `has_row`, 릴리스 묶음별, `all4_nobs`, `all4_ivar`, `all4_det`, 밴드별 미관측(`nobs` 0 또는 NaN) 개수, 각각 칸 안 몫.
2. `desi_nobs_pattern.csv`: 분류 × `nobs>0`인 밴드의 조합(예 griz, grz, gz …) 개수.
3. `desi_tiers.csv`: 분류 × r 등급 × 부분집합(`has_row` 전체 / `all4_nobs` / `south`) × T1, T2, T3, `T2_strict` 개수와 몫.
4. `desi_bricks.csv`(2차, 브릭 표를 받았을 때만): 분류 × r 등급 × 브릭 수준 묶음 개수.
5. `desi_cells.csv`: 분류 × r 등급 × RA 창 8개의 항목 수(상한이 칸 개수를 정함을 보이려는 표).
6. `desi_items.csv.gz`: 항목별 표(`benchmark_id`, `desi_targetid`, ra, dec, 분류, r 등급, 릴리스, 밴드별 상태, `all4_*`, 티어; 분광·원자료 없음).

## 5. 예측 (측정 전; 맞고 틀림을 그대로 채점한다)
* **D1** `has_row` 몫이 95 % 이상이다. (근거: 목록은 LS 플럭스로 골랐다.)
* **D2** `has_row` 항목 중 `all4_nobs` 몫이 70 % 미만이다. (근거: RA 창 125–235°에는 DR10 south 한계 Dec 32.375° 위의 DR9 north가 들어오고 거기엔 i가 없다; 연구 방향 세션의 §18.2 판단 4.)
* **D3** `has_row` 항목 중 `north` 묶음이 25 % 이상이다. (D2와 같은 근거; 약함.)
* **D4** QSO 항목 중 `all4_nobs`인 것에서 T2 몫이 2 % 미만이고, GALAXY 항목의 같은 몫(`all4_nobs`인 GALAXY 중 T2)이 QSO의 그것보다 크다. (연구 방향 세션의 §18.2 판단 3 "T2는 주로 별·은하에서 보일 것"을 수 앞에서 적어 둔 것.)
* **D5** r 22–23 칸에서 `all4_det`(네 밴드 모두 S/N≥3) 몫이 50 % 미만이다. (근거 약함: 어두운 칸에서는 g나 i의 S/N이 낮을 것.)

## 6. 하지 않는 것
* "영역 수"나 표본 크기를 계산하거나 권고하지 않는다(위 §2의 이유: 이 목록으로는 영역당 밀도를 알 수 없다). 필요한 수집의 계획(요청 수·시간)만 결과에 적는다.
* 새 수집, 새 분류 실행, 분류표 열기, 기본값·`stand_in_r`·`VERSION` 변경을 하지 않는다. 규칙을 고르거나 `prior_gi`를 구현하지 않는다.

## 7. 한계 (미리)
* 분류 × r 등급 칸마다 상한이 있는 추출이고, 추출 방식이 무작위가 아닐 수 있다(§2). 개수는 서술이며 DESI DR1 전체나 영역으로 일반화하지 않는다.
* 이 목록의 천체는 모두 LS의 r 플럭스가 있고(선택 기준) 영역은 RA 창 8개다.
* 분류 × r 등급 칸 안의 몫이며, ALL 행은 칸 수가 인위적으로 정해져 있어 하늘의 분류 비율이 아니다.
