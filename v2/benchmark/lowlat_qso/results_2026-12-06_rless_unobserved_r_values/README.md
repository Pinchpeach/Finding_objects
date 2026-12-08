# r 열별 미관측 값 세기 — 결과 (2026-12-06)

요청: 연구 방향 세션(동료 세션; 사용자 지시 아님)의 쌍 실험 사전 등록 초안 §1·§7(a)(b). 규칙·예측은 `PREREG_RLESS_UNOBSERVED_VALUES_2026-12-06.md`(6f19f9a 이전 커밋)에, **ADDENDUM 1(9e0a1f0)은 첫 실행의 표를 모두 본 뒤 두 번째 정의로 세기 전에** 기록했다. 새 수집 없음, 분류 없음, 마스크를 만들거나 쓰지 않았다(세기와 확인만). 입력: `validation-data:raw_archive/rless_third/rless_third_raw.tar.gz`(SHA-256 `bc66d831f8f8b273…`, 이관 기록과 같음)의 구역 120개 LS 수집기 원파일 185,864행. 두 실행 모두 깨끗한 푸시된 커밋에서(`run_info.json` dirty=false) 한 번씩 돌렸다.

## 0. 먼저 밝힐 것
* **내 정의 오류(ADDENDUM 1)**: PREREG §2는 미관측 행 U를 `nobs_r == 0`로만 정의했는데, 초안과 원인 분해(§19)의 "r 미관측"(`nobs_r_zero`)은 **`nobs_r == 0`이고 `flux_ivar_r`가 양수가 아님**이다. 첫 실행(`first_run_nobs0/`, 6f19f9a)은 정의 오류가 든 채의 결과이고 고치지 않았다. 두 번째 실행(`second_nobs0_ivar_nonpos/`, 9e0a1f0)이 초안과 같은 정의다. **마스크 값은 두 번째 표를 읽는다.**
* **머리글 이외에는 값을 열기 전에 규칙을 커밋했다.** 그 전에 연 것은 원파일 한 개의 머리글(열 이름 49개)뿐이다.
* 6개 행의 열 값(§3.2)은 두 번째 실행 뒤에 따로 열어 본 것이다(사후 조회; 규칙·판정에는 쓰지 않았다).

## 1. 답: 가릴 수 있는 r 열과 미관측 값
수집기(`Get_data/desi_legacy.py`)가 받아 원파일에 있는 r 열만 센다. 초안 §1의 목록 가운데 **14개는 원파일에 없다**(`fibertotflux_r`, `apflux_{r,ivar_r,resid_r,masked_r,blobresid_r}`, `psfdepth_r`, `galdepth_r`, `psfsize_r`, `rchisq_r`, `fracmasked_r`, `fracin_r`, `anymask_r`, `allmask_r`: 머리글 기준 `absent`). 가릴 대상도 값도 없다.

| 열 | 미관측 행(U′ = `nobs_r == 0` ∧ `flux_ivar_r ≤ 0`; 69,247행)에서 | 마스크 후보 |
|---|---|---|
| `flux_r` | 모든 행 0 | **예: 0** |
| `flux_ivar_r` | 모든 행 0 | **예: 0** |
| `nobs_r` | 모든 행 0 (정의가 `nobs_r == 0`이라 같은 말 반복) | **예: 0** |
| `fiberflux_r` | 69,242행 0, 5행 0이 아님(최대 1,185) | 아니오(엄격 규칙) |
| `fracflux_r` | 69,242행 0, 5행 0이 아님(한 행은 1.05e16) | 아니오(엄격 규칙) |
| `mw_transmission_r` | 위치마다 다름(0.506–0.980; 서로 다른 값 67,606개) | 아니오(소광은 영상 유무와 무관) |
| `shape_r`, `shape_r_ivar` | **r 밴드 열이 아니다**(Tractor 모형의 반광반경과 그 역분산; 이름만 `_r`로 끝남). 값도 비상수 | 아니오(대상 아님) |

* 규칙은 PREREG 그대로("전부 같은 값"이면 상수). `fiberflux_r`, `fracflux_r`는 69,247행 중 6행(합집합; 4행은 둘 다)만 어긋나지만 규칙에 따라 가리지 않는 쪽에 둔다. 가리기로 할지(6행의 0.009 %를 예외로 보고 0으로 둘지)는 연구 방향 세션의 결정이다.
* 확인된 상수는 **모두 0**이고 팔 A(68,465행)와 팔 B(782행)에서 같다(열마다 판정이 같다).
* 표기: 미관측 행은 `nobs_r = 0`, `flux_ivar_r = 0`(음수·NaN 없음, 최소·최대 모두 0)이다.
* `r_mask_columns.py`(상수 모듈)가 이 표를 기록하고 `test_rless_unobserved_r_values.py::test_mask_columns_module_is_pinned_to_the_committed_results`가 커밋된 표와의 일치를 시험으로 고정한다.

## 2. 두 번째 정의(U′) — 열별 표 (`second_nobs0_ivar_nonpos/`)
| 열 | r 밴드 열 | 판정 | 최빈값 | 미관측 행 수 | 예외 행 수 | 서로 다른 값 수 | 최소 | 최대 | 관측 행 중 최빈값과 같은 몫 |
|---|---|---|---|---|---|---|---|---|---|
| flux_r | 예 | constant | 0 | 69,247 | 0 | 1 | 0 | 0 | 0 |
| flux_ivar_r | 예 | constant | 0 | 69,247 | 0 | 1 | 0 | 0 | 0 |
| nobs_r | 예 | constant | 0 | 69,247 | 0 | 1 | 0 | 0 | 0 |
| fiberflux_r | 예 | nonconstant | 0 | 69,247 | 5 | 6 | 0 | 1185 | 0.005694 |
| fracflux_r | 예 | nonconstant | 0 | 69,247 | 5 | 6 | 0 | 1.048e+16 | 0.2023 |
| mw_transmission_r | 예 | nonconstant | 0.8856 | 69,247 | 69,243 | 67,606 | 0.5064 | 0.9796 | 0 |
| shape_r | 아니오 | nonconstant | 0 | 69,247 | 32,693 | 32,589 | 0 | 33.09 | 0.5078 |
| shape_r_ivar | 아니오 | nonconstant | 0 | 69,247 | 32,693 | 32,683 | 0 | 97,237,550 | 0.5078 |

팔별 판정(두 팔 모두 같음):

| column | ALL | A_rless | B_control |
|---|---|---|---|
| fiberflux_r | nonconstant | nonconstant | nonconstant |
| flux_ivar_r | constant | constant | constant |
| flux_r | constant | constant | constant |
| fracflux_r | nonconstant | nonconstant | nonconstant |
| mw_transmission_r | nonconstant | nonconstant | nonconstant |
| nobs_r | constant | constant | constant |
| shape_r | nonconstant | nonconstant | nonconstant |
| shape_r_ivar | nonconstant | nonconstant | nonconstant |

관측 행(`nobs_r > 0`, `flux_ivar_r > 0`)에서 최빈값(0)과 같은 몫: `flux_r` 0, `flux_ivar_r` 0, `nobs_r` 0 → 가리면 **모든 r 관측 행의 값이 바뀐다**. `fiberflux_r`는 0.57 %, `fracflux_r`는 20.2 %가 이미 0이라 그 행에서는 가려도 값이 같다.

## 3. 첫 실행(정의 오류가 든 U) — 그대로 둔 표 (`first_run_nobs0/`)
행 확인(팔별):

| 팔 | 행 수 | nobs_r=0 | nobs_r NaN | nobs_r=0 이고 ivar>0 | nobs_r>0 이고 ivar≤0 | 관측(nobs>0, ivar>0) |
|---|---|---|---|---|---|---|
| ALL | 185,864 | 69,413 | 0 | 166 | 19 | 116,432 |
| A_rless | 72,286 | 68,507 | 0 | 42 | 0 | 3,779 |
| B_control | 113,578 | 906 | 0 | 124 | 19 | 112,653 |

`nobs_r == 0`인데 `flux_ivar_r > 0`인 행이 **166개**(A 42, B 124)다. 이것은 r 결측 원인 분해 ADDENDUM 3의 `ivar_r > 0 with nobs_r == 0 = 166`(A: detected 15 + low_sn 27, B: detected 41 + low_sn 83)과 **같은 개수**이고 같은 천체로 보인다(id로 대조하지는 않았다). 유형: PSF 88, REX 54, EXP 15, DEV 5, SER 4; `maskbits ≠ 0` 25개. 이 행들 때문에 첫 실행에서는 `flux_r`, `flux_ivar_r`, `fiberflux_r`, `fracflux_r`도 `nonconstant`였다(예외 166·166·114·106행).

| 열 | r 밴드 열 | 판정 | 최빈값 | 미관측 행 수 | 예외 행 수 | 서로 다른 값 수 | 최소 | 최대 | 관측 행 중 최빈값과 같은 몫 |
|---|---|---|---|---|---|---|---|---|---|
| flux_r | 예 | nonconstant | 0 | 69,413 | 166 | 167 | -1.212e+04 | 3.486e+04 | 0 |
| flux_ivar_r | 예 | nonconstant | 0 | 69,413 | 166 | 167 | 0 | 184.4 | 0 |
| nobs_r | 예 | constant | 0 | 69,413 | 0 | 1 | 0 | 0 | 0 |
| fiberflux_r | 예 | nonconstant | 0 | 69,413 | 114 | 115 | 0 | 2.715e+04 | 0.005694 |
| fracflux_r | 예 | nonconstant | 0 | 69,413 | 106 | 107 | -1295 | 1.048e+16 | 0.2023 |
| mw_transmission_r | 예 | nonconstant | 0.8856 | 69,413 | 69,409 | 67,766 | 0.5064 | 0.9796 | 0 |
| shape_r | 아니오 | nonconstant | 0 | 69,413 | 32,771 | 32,666 | 0 | 33.09 | 0.5078 |
| shape_r_ivar | 아니오 | nonconstant | 0 | 69,413 | 32,771 | 32,761 | 0 | 1,174,230,100 | 0.5078 |

### 3.1 기존 `mask_ls_bands.ZERO`와의 비교(질문: 마스크 도구가 실제 미관측 행의 표기를 만드는가)
`ZERO`의 r 열 다섯 개(`flux_r`, `flux_ivar_r`, `nobs_r`, `fiberflux_r`, `fracflux_r`)는 모두 0으로 만든다. 두 번째 정의 기준:

| 열 | 판정 | ZERO가 만드는 값 | 미관측 행의 최빈값 | 표기가 같다 |
|---|---|---|---|---|
| flux_r | constant | 0 | 0 | 예 |
| flux_ivar_r | constant | 0 | 0 | 예 |
| nobs_r | constant | 0 | 0 | 예 |
| fiberflux_r | nonconstant | 0 | 0 | 아니오 |
| fracflux_r | nonconstant | 0 | 0 | 아니오 |

* **표기는 거의 같다**: `flux_r`, `flux_ivar_r`, `nobs_r`은 실제 미관측 행과 정확히 같고, `fiberflux_r`·`fracflux_r`도 69,247행 중 69,242행에서 0이다(5행만 어긋남). 즉 `ZERO`가 만드는 표기는 실제 미관측 행을 따른다. 첫 실행(정의 오류)의 같은 표는 `first_run_nobs0/zero_vs_constants.csv`: 거기서는 3개가 "표기가 다르다"로 보였으나 정의 오류 탓이다.
* **그러나 `ZERO`는 r 전용이 아니다**: g, i 열도 같이 0으로 만든다(z만 남기는 용도). 초안의 판단대로 r 전용 목록이 따로 필요하고 §1의 상수 모듈이 그 목록이다.
* 마스크가 건드리지 못하는 r 정보가 남는다: `maskbits`, `type`, `sersic`, `shape_r*`, `dchisq_*`, `mw_transmission_r`(초안 §6 1-1과 같은 말).

### 3.2 두 번째 정의에서 `fiberflux_r`·`fracflux_r`가 0이 아닌 행(6개; 사후 조회)
모두 `type = PSF`, 릴리스 10000(south). 5개는 밝은 PSF(`flux_g` 37–945 nmgy)이고 `maskbits` ≠ 0이 5개(2048 등), `nobs_g`·`nobs_z` 1–5다. 한 행(`tB_3005m202`)만 어둡고(`flux_g` 0.011) `fracflux_r` = 1.05e16, `fiberflux_r` = 0이다. 원인은 확인하지 않았다(✗미확인): LS가 r 영상 없이도 모형에서 `fiberflux`를 계산한 행일 수 있다.

## 4. 예측 채점 (PREREG §4와 ADDENDUM 1; 앞의 P는 측정 전, Q는 첫 실행 표를 본 뒤)
| # | 예측 | 결과 | 채점 |
|---|---|---|---|
| P1 | `flux_r`, `flux_ivar_r`, `nobs_r` 상수 0 (첫 정의) | `nobs_r`만 상수(정의 자체) | ✗ |
| P2 | `fiberflux_r`, `fracflux_r` 상수 0 (첫 정의) | 비상수(예외 114, 106행) | ✗ |
| P3 | `mw_transmission_r` 비상수 | 비상수 | ✓ |
| P4 | `shape_r`, `shape_r_ivar` 비상수 | 비상수 | ✓ |
| P5 | 모순 행(`nobs_r=0`, ivar>0) 0개, NaN 0개 | 166개, NaN 0개 | ✗ |
| P6 | `ZERO`의 r 열 다섯이 U의 상수와 표기가 같다 | 1/5 | ✗ |
| P7 | 열마다 팔 A·B 판정이 같다 | 같다 | ✓ |
| P8 | U 행 수 ≥ 68,465(A) | 68,507 (U′는 정확히 68,465) | ✓ |
| Q1 | U′에서 `flux_r`, `flux_ivar_r`, `nobs_r` 상수 0 | 그렇다 | ✓ |
| Q2 | U′에서 `fiberflux_r`, `fracflux_r` 상수 0 | 5행 예외 | ✗ |
| Q3 | `mw_transmission_r`, `shape_r*` 비상수 | 그렇다 | ✓ |
| Q4 | `ZERO`의 r 열 다섯이 U′의 상수와 표기가 같다 | 3/5 | ✗ |
| Q5 | U′ 행 수 69,247, A 68,465 | 그렇다 | ✓ |

P가 너무 낙관적이었던 이유: 미관측 행의 정의를 원인 분해의 `nobs_r_zero`와 맞추지 않아서 생긴 오류가 대부분이다(P1, P2, P5, P6). 이 정의 오류를 고친 Q는 `fiberflux_r`·`fracflux_r`의 소수 예외(Q2)와 그에 따른 Q4만 틀렸다.

## 5. 행 수 대조
U′의 행 수 69,247(A 68,465, B 782)은 원인 분해의 `nobs_r_zero` 천체 수와 **같다**(A 68,465, 합계 69,247). 개수가 같다(일대일인지는 id로 대조하지 않았다; P8의 "행 ≥ 천체"는 같음으로 맞았다).

## 6. `COADD_FIBERSTATUS`(초안 §7 (b))
이 일의 대상(LS 수집기)이 아니다. DESI 분광 수집기(VizieR V/161)의 저장된 결과(머리글만)에 `COADD_FIBER` 열이 있고 `COADD_FIBERSTATUS`의 줄인 이름일 가능성이 높으나 VizieR ReadMe를 못 읽어 의미는 미확인이다(PR #148 결과 README §6). 수집기는 그 열을 쓰지 않는다.

## 7. 한계
* LS 수집기가 받는 열만 센다(14개 열은 원파일에 없다). 쌍 실험에서 가릴 수 있는 r 정보는 엄격 규칙으로는 **세 열(`flux_r`, `flux_ivar_r`, `nobs_r`)**이고, 두 열(`fiberflux_r`, `fracflux_r`)은 6행 예외를 허용하느냐의 결정이었다(그 결정은 §9).
* 미관측 행은 |b| > 20°의 120개 원뿔(실제 r 없는 브릭 위주) 것이다. 쌍 실험의 가림 값이 "실제 r 없는 하늘"과 같다는 보장은 초안 §6 1의 한계다.
* `mw_transmission_r`은 가리지 않으므로 r 대체값을 소광 보정에 쓰는 코드(`prior_zr`)는 그 열을 그대로 읽는다.

## 8. 파일
`first_run_nobs0/`(PREREG 정의; 6f19f9a), `second_nobs0_ivar_nonpos/`(ADDENDUM 1 정의; 9e0a1f0): 각각 `r_columns_unobserved.csv`(열 × ALL/A/B), `row_checks.csv`, `zero_vs_constants.csv`, `r_only_mask.json`, `run_info.json`, `run_log.txt`. 상수 모듈 `../r_mask_columns.py`.

## 9. 후속: 마스크 열 결정(연구 방향 세션; 새 측정이 아니라 규칙 변경)
연구 방향 세션이 위 §3의 수를 보고(초안 §1, b6e83bc) 규칙을 "실제 미관측 행의 **99.9 % 이상**이 같은 값이면 그 값으로 가린다"로 정했다. 위 표·측정값·예측 채점(§4)은 그대로이고 **다시 센 것이 없다**. 달라진 것은 `../r_mask_columns.py`뿐이다.

| 열 | 엄격 규칙(PREREG) | 99.9 % 규칙(결정) | 근거 수 |
|---|---|---|---|
| `flux_r`, `flux_ivar_r`, `nobs_r` | 가림(0) | 가림(0) | 69,247행 중 69,247행이 0 |
| `fiberflux_r`, `fracflux_r` | 안 가림(`nonconstant`) | **가림(0)** | 69,247행 중 69,242행이 0 = 99.993 %(5행 예외는 표에 그대로) |
| `mw_transmission_r` | 안 가림 | 안 가림 | 위치마다 다름(0.506–0.980) |
| `shape_r`, `shape_r_ivar` | 안 가림 | 안 가림 | r 밴드 열이 아님 |

* `r_mask_columns.R_ONLY_MASK`는 다섯 열(모두 0.0)이고, 시험이 (a) 커밋된 표에서 `MASK_MIN_SHARE = 0.999`를 적용한 결과와 같은 목록인지, (b) PREREG의 엄격 규칙 결과(`r_only_mask.json`, 세 열)가 그 부분집합인지, (c) 이 다섯이 기존 `mask_ls_bands.ZERO`의 r 열과 같은 집합인지를 확인한다.
* 99.9 % 문턱은 이 측정 전에 정해진 값이 아니라 수를 본 뒤 정한 결정이다(연구 방향 세션). 5행 예외(최대 1,185 nmgy, 한 행은 1.05e16)는 가림 값 0으로 덮어써지므로 "실제 미관측 행의 값을 그대로 재현"하는 것은 아니다.
