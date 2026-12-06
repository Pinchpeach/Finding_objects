# r 열별 "미관측 값" 세기 — 규칙과 예측 (측정 전, 2026-12-06)

요청: 연구 방향 세션(`ccr-f5e362a7-736icf`, 동료 세션; 사용자 지시 아님)의 쌍 실험 사전 등록 초안(`v2/PREREG_DRAFT_PAIRED_MISSING_BAND_2026-12-06.md`, 9b8e9b9) §1·§7: r을 가릴 때 쓸 열 목록과 각 열의 "미관측 값"을 **재판정 자료에서 세어 시험으로 고정**하고, 기존 `mask_ls_bands.py`의 `ZERO`가 실제 미관측 행의 표기를 만드는지 확인하고, 수집기의 `COADD_FIBERSTATUS` 열 유무를 적는다. 규칙을 고르거나 마스크 도구를 쓰지 않는다(이번 일은 세기와 확인만).

**이 문서는 규칙·정의·예측만 적는다. 값을 세기 전에 커밋한다.**

## 1. 자료 (새 수집 없음)
* `validation-data:raw_archive/rless_third/rless_third_raw.tar.gz`의 구역 120개(`tA_*` 팔 A, `tB_*` 대조 팔 B)의 **Legacy Surveys DR10 수집기 원파일** `*/raw/*/desi_legacy_*.csv`. SHA-256 `bc66d831f8f8b273…`가 이관 기록과 같다(앞 16자리를 이미 확인했다). 구역 → 팔 대응은 `rless_third/arms.csv`의 `region`, `arm`.
* **이미 본 것(측정 전 공개)**: 이 파일 하나(`tA_0529p067`)의 **머리글(열 이름 49개)만** 읽었고 값은 열지 않았다. 열 이름: `flux_[g,r,i,z]`, `flux_ivar_[g,r,i,z]`, `mw_transmission_[g,r,i,z]`, `nobs_[g,r,i,z]`, `maskbits`, W1/W2 열, `sersic`, `shape_r`, `shape_r_ivar`, `dchisq_1..5`, `fiberflux_r`, `fracflux_[g,r,z]`, `ra_ivar`, `dec_ivar`, `ref_epoch`, `legacy_query_status` 등. 수집기 SQL(`Get_data/desi_legacy.py` 488–498행)과 일치한다.
* **초안 §1의 열 목록 가운데 원파일에 없는 열**(머리글 기준): `fibertotflux_r`, `apflux_*_r`(5개), `psfdepth_r`, `galdepth_r`, `psfsize_r`, `rchisq_r`, `fracmasked_r`, `fracin_r`, `anymask_r`, `allmask_r`. 수집기가 받지 않으므로 이 실험에서 가릴 대상이 아니다(값을 셀 수도 없다). `shape_r`, `shape_r_ivar`는 **반광반경**(Tractor 모형의 half-light radius, 코드 주석 `desi_legacy.py` 482행 근처)이지 r 밴드 열이 아니다: 이름이 `_r`로 끝나지만 가리지 않는다는 점을 표에 따로 표시한다.
* 값을 아직 세지 않았다.

## 2. 정의
* **행**: 원파일의 한 줄(LS 한 행). 독립 천체가 아니다(재판정이 합친 뒤의 천체 수와 다르다; 둘의 차이는 표에 같이 적는다).
* **미관측 행 U**: `nobs_r == 0`(NaN 제외). 관측 행 O: `nobs_r > 0` 그리고 `flux_ivar_r > 0`. 둘 다 아닌 행(`nobs_r` NaN, `nobs_r > 0`인데 `flux_ivar_r ≤ 0`)은 개수만 센다.
* **열별 판정(U에서)**: 모든 U 행이 **같은 값**(NaN은 NaN끼리 같은 값)이면 `constant`, 아니면 `nonconstant`(가리지 않고 "가릴 수 없음"). 99.9 %가 같아도 `nonconstant`로 두고 예외 수를 적는다(초안 §1의 규칙을 그대로: "상수가 아닌 열은 가리지 않는다"). 원파일에 열이 없으면 `absent`.
* 각 열에 같이 적는 것: U의 행 수, NaN 수, 서로 다른 값 수, 최빈값과 그 몫, 최소·최대(유한값), O에서 그 최빈값과 같은 행의 몫(가리면 값이 바뀌는 행이 얼마나 되는지), 팔 A·B 각각의 같은 항목.
* **행 확인**(팔별): 전체 행, `nobs_r == 0`, `nobs_r` NaN, `nobs_r == 0`이고 `flux_ivar_r > 0`(모순), `nobs_r > 0`이고 `flux_ivar_r ≤ 0`.
* **기존 `mask_ls_bands.ZERO`의 r 열**(`flux_r`, `flux_ivar_r`, `nobs_r`, `fiberflux_r`, `fracflux_r`)이 만드는 값(모두 0)과 U의 상수를 열마다 비교한다. 같으면 "표기가 같다", 다르면 어긋난 열과 값을 적는다. `ZERO`는 g, i 열도 0으로 만든다(z만 남기는 용도): r 전용 목록이 따로 필요하다는 초안의 판단이 맞는지 이 표가 보인다.
* **수집기의 `COADD_FIBERSTATUS`**: 이 파일은 LS 수집기 원파일이다. DESI 분광 수집기(VizieR V/161) 쪽은 PR #148 결과에서 `COADD_FIBER` 열이 있다는 것을 머리글로 확인했고(의미 미확인), 이 일에서는 새로 확인하지 않는다.

## 3. 표
1. `r_columns_unobserved.csv`: 열 × (전체, 팔 A, 팔 B): 위 §2의 항목.
2. `row_checks.csv`: 팔별 행 확인.
3. `r_only_mask.json`: `constant`이고 밴드 열인 열 → 값(쌍 실험 마스크 후보 목록의 재료. 마스크 도구는 이번에 쓰지 않는다).
4. `run_info.json`.

## 4. 예측 (측정 전; 근거는 `desi_legacy.py`·`mask_ls_bands.py` 코드 읽기와 LS DR10 열 의미에 대한 일반 지식(✗미확인))
| # | 예측 | 확률 | 틀리는 조건 |
|---|---|---|---|
| P1 | `flux_r`, `flux_ivar_r`, `nobs_r`은 U에서 `constant` = 0 | 0.95 | 어느 하나라도 상수 0이 아니다 |
| P2 | `fiberflux_r`, `fracflux_r`는 U에서 `constant` = 0 | 0.8 | NaN이 섞이거나 0이 아닌 값이 있다 |
| P3 | `mw_transmission_r`은 U에서 `nonconstant`(소광은 영상 유무와 무관한 EBV에서 나온다) | 0.9 | 상수다 |
| P4 | `shape_r`, `shape_r_ivar`는 `nonconstant`(r 밴드 열이 아니므로 가리지 않는다) | 0.9 | 상수다 |
| P5 | `nobs_r == 0`이고 `flux_ivar_r > 0`인 모순 행은 0개, `nobs_r` NaN 행도 0개 | 0.85 | 1개 이상 |
| P6 | `mask_ls_bands.ZERO`의 r 열 다섯 개는 U의 상수(P1·P2)와 표기가 같다 | 0.75 | 어긋나는 열이 있다 |
| P7 | 팔 A와 B에서 `constant` 판정이 열마다 같다 | 0.9 | 어느 열이든 팔 사이에 다르다 |
| P8 | U 행 수는 재판정이 합친 뒤 `nobs_r_zero` 천체 수(팔 A 68,465; 이 일의 `cause_by_arm.csv`)보다 많거나 같다(조각 병합으로 행 ≥ 천체) | 0.7 | 적다 |

## 5. 하지 않는 것
* 마스크 도구·`prior_gi`·`knn` 구현, 분류, 새 수집, 기본값·`stand_in_r`·`VERSION` 변경.
* 값을 본 뒤 규칙(`constant` 판정)을 바꾸지 않는다. 바꿀 일이 생기면 ADDENDUM으로 적는다.

## 6. 한계 (미리)
* 이 표는 LS 수집기가 받은 열만 센다(§1). 초안의 목록 중 수집기에 없는 열은 값을 모른다.
* 형태(`type`, `sersic`, `shape_r`, `dchisq_*`)와 `maskbits`에는 r 영상이 반영돼 있고 가릴 수 없다(초안 §6 1-1).
* 재판정 표본은 |b| > 20°의 120개 원뿔(팔 A: 실제 r 없는 브릭, B: 대조)이고, U는 "실제로 r이 없는 행"이라 쌍 실험에서 가릴 값으로 바르다는 보장은 초안의 한계 1에 속한다.
