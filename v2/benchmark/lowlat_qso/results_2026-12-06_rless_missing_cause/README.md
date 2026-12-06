# r 결측 원인 분해 — 결과 (2026-12-06)

요청: 연구 방향 세션(`ccr-f5e362a7-736icf`, 동료 세션; 사용자 지시 아님)과 평가 세션이 정한 순서(M3b → DR4 값 정하기 도구 → **r 결측 원인 분해** → M2). 요청 문장: 재판정의 A 팔 r 미관측 83,363개와 B 팔 13,447개를 `nobs_r`=0 / 관측됐으나 S/N<3 / 마스크·기타로 나누고, 팔별 개수·z 등급 분포·형태(PSF/REX/기타) 구성을 표로, 천체별 표에는 ra/dec를 넣어 달라. 추가 요청(같은 세션): 팔 A r 미관측 천체의 g·i·z 상태, `prior_gi` 세 단 T1/T2/T3 몫, `nobs` 진단.

**이 문서는 표와 예측 채점만 적는다. 값을 보고 규칙을 고르거나 제안하지 않는다(C3와 `prior_gi`의 결정은 연구 방향 세션의 몫). 팔 사이를 비교하는 문장은 쓰지 않는다.** 규칙·정의·예측은 측정 전에 `../PREREG_RLESS_MISSING_CAUSE_2026-12-06.md`에 커밋했다(§1–6: 7dfe3d2, ADDENDUM 1: 4836229, ADDENDUM 2: 7a74f95, ADDENDUM 3: b75a7e8).

## 0. 순서와 공개해야 할 것 (먼저 읽어 주세요)
* **분류**(재판정 Q 설정 `V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy`, 변형 `none`, 120개 원뿔)는 커밋 50b4944에서 한 번 돌았다(09:05:25–09:10:23Z, `classification_run.txt`). 이후 `git diff 50b4944..b75a7e8`은 도구 `rless_missing_cause.py`, 그 시험, 사전 등록 문서 세 파일만 바꾼다(분류 단계의 코드는 바뀌지 않았다).
* **내 사전 등록의 오류와 정정(ADDENDUM 2).** 사전 등록 §3 표 1·4·7에 "바뀐" 천체를 "`none` ≠ `pzr_rc`(Q), 재판정과 같은 정의"로 적은 것은 **틀렸다.** 재판정 README의 "바뀐 1,022 / 10"은 같은 변형 `pzr_rc`의 라벨이 이전 판정(`rless_third/results/objects_slim.csv.gz`)과 Q 사이에서 바뀐 천체 수다. 첫 표 단계(커밋 be80cd8의 출력)에서 `reconcile.csv`와 `cause_by_arm.csv` 두 파일만 열었을 때 개수(3,818 / 83,363 / 112,615 / 13,447)는 맞았으나 "바뀐"이 39,708 / 494로 달라 오류를 알았고, 규칙을 맞춘 뒤(ADDENDUM 2를 먼저 커밋) 도구를 고쳤다. 이 때 다른 표(밴드 상태, T1/T2/T3, `nobs`, `criteria`, z·형태·maskbits)는 **열지 않았다.** 두 정의를 모두 내고(표 1), 같은 Q 안의 `none` ≠ `pzr_rc`는 `differs_none_pzr_rc`로 이름을 바꿔 남겼다.
* **정정한 도구(1c2b6a6)를 깨끗한 커밋에서 다시 돌린 뒤에야** ADDENDUM 1의 표와 z·형태·maskbits 표를 처음 열었다. 이 시점에 확인한 것: (a) `reconcile.csv`가 README 숫자와 맞는다(0 / 1,022 / 0 / 10); (b) 첫 표 단계(50b4944)의 출력은 요청 후 한 번도 열지 않은 채 두었다가, 정정 때문에 바뀌어야 하는 표를 뺀 모든 표가 같은지만 센 결과 같다(z·형태·유형·maskbits·`ivar_pos_nobs0` 바이트 동일, 객체표는 압축을 푼 내용이 동일; 비교 스크립트가 열 이름과 행 수를 찍었고, README를 쓰며 로그 마지막 6줄에 찍힌 원인별 개수도 보았다 — 같은 개수가 `cause_by_arm.csv`에 있다).
* **사후 추가(ADDENDUM 3, 표를 연 뒤).** (1) `t2_nobs_diag.csv`의 `nobs_g=0`을 `flux_ivar_g>0` / `≤0`으로 나눈 두 열 — 요청 (b)의 "T2 조건 천체 중 `nobs=0`이고 `flux_ivar>0`"가 빠져 있었다. (2) C4가 틀린 뒤 위치를 세는 `ivar_pos_nobs0_by_arm_cause.csv`. 기존 표는 바이트까지 같고(`objects_cause.csv.gz`는 gzip 머리 시각만 다름) 이 두 가지만 더해졌다. 값을 고르는 데 쓰지 않았다.
* 재현: 커밋 b75a7e8, `dirty=false`(`run_info.json`); 이전 두 단계의 `run_info`는 `first_run_info.json`(50b4944)와 `corrected1_run_info.json`(1c2b6a6).

## 1. 한눈에 (개수만)
r 미관측(재판정의 정의 `flux_ivar_r ≤ 0` 또는 NaN)을 원인으로 나눈 개수와 그 묶음 안의 몫:

| 팔 | r 미관측 | `no_ls_row` | `nobs_r_zero` | `nobs_r_missing` | `masked_ivar0` | `other_ivar0` |
|---|---|---|---|---|---|---|
| A_rless | 83,363 | 14,898 (17.9 %) | 68,465 (82.1 %) | 0 | 0 | 0 |
| B_control | 13,447 | 12,649 (94.1 %) | 782 (5.8 %) | 0 | 16 (0.12 %) | 0 |

r 관측 묶음(`flux_ivar_r > 0`): A 3,818 = `detected` 3,360 + `low_sn` 458; B 112,615 = `detected` 105,617 + `low_sn` 6,998.

`no_ls_row`는 분류 표의 `catalogs`에 "DESI Legacy Surveys DR10"이 없는 독립 천체다(LS 행 자체가 없다). 이 천체들의 z_AB는 모두 "z 없음" 구간이다(표 2).

## 2. 재판정과의 일치 (C5, C7)
| item | n | readme |
|---|---|---|
| independent objects of the re-run | 213,243 |  |
| objects of the re-judgement Q run (objects_slim) | 213,243 |  |
| objects of the earlier judgement (objects_slim) | 213,243 |  |
| key matched with Q | 213,243 |  |
| key matched and z_AB, LS type, ivar_r, none label agree (the re-judgement's rule) | 213,243 |  |
|   of the key matched: z_AB differs | 0 |  |
|   LS type differs | 0 |  |
|   ivar_r differs | 0 |  |
|   none label differs | 0 |  |
| re-run objects without a key match | 0 |  |
| slim objects not in the re-run | 0 |  |
| re-run objects matched with the earlier judgement (the re-judgement's rule) | 213,243 |  |
| A_rless r_observed: matched with the earlier judgement (re-run) | 3,818 | 3,818 |
| A_rless r_observed: pzr_rc changed, earlier judgement -> Q (re-run) | 0 | 0 |
| A_rless r_observed: none != pzr_rc inside Q (not the README's changed) | 0 |  |
| A_rless r_not_observed: matched with the earlier judgement (re-run) | 83,363 | 83,363 |
| A_rless r_not_observed: pzr_rc changed, earlier judgement -> Q (re-run) | 1,022 | 1,022 |
| A_rless r_not_observed: none != pzr_rc inside Q (not the README's changed) | 39,708 |  |
| B_control r_observed: matched with the earlier judgement (re-run) | 112,615 | 112,615 |
| B_control r_observed: pzr_rc changed, earlier judgement -> Q (re-run) | 0 | 0 |
| B_control r_observed: none != pzr_rc inside Q (not the README's changed) | 0 |  |
| B_control r_not_observed: matched with the earlier judgement (re-run) | 13,447 | 13,447 |
| B_control r_not_observed: pzr_rc changed, earlier judgement -> Q (re-run) | 10 | 10 |
| B_control r_not_observed: none != pzr_rc inside Q (not the README's changed) | 494 |  |

## 3. 표 1 — 원인 × 팔 (`cause_by_arm.csv`)
"바뀐"은 두 가지를 모두 낸다. `n_changed_old_to_Q_pzr_rc` = 재판정 README의 정의(같은 변형 `pzr_rc`의 라벨이 이전 판정과 Q 사이에서 바뀜; 재판정과 같은 맞춤 규칙). `n_differs_none_pzr_rc` = 같은 Q 안에서 `none` 라벨 ≠ `pzr_rc` 라벨(변형이 이 천체들의 라벨을 얼마나 다르게 만드는가; README의 "바뀐"이 아님).

| arm | group | cause | n | share_in_arm | n_changed_old_to_Q_pzr_rc | share_changed_old_to_Q | n_differs_none_pzr_rc | share_differs_none_pzr_rc |
|---|---|---|---|---|---|---|---|---|
| A_rless | r_not_observed | no_ls_row | 14,898 | 17.1 % | 0 | 0.0 % | 5 | 0.0 % |
| A_rless | r_not_observed | nobs_r_zero | 68,465 | 78.5 % | 1,022 | 1.5 % | 39,703 | 58.0 % |
| A_rless | r_not_observed | nobs_r_missing | 0 | 0.0 % | 0 |  | 0 |  |
| A_rless | r_not_observed | masked_ivar0 | 0 | 0.0 % | 0 |  | 0 |  |
| A_rless | r_not_observed | other_ivar0 | 0 | 0.0 % | 0 |  | 0 |  |
| A_rless | r_not_observed | (group total) | 83,363 | 95.6 % | 1,022 | 1.2 % | 39,708 | 47.6 % |
| A_rless | r_observed | low_sn | 458 | 0.5 % | 0 | 0.0 % | 0 | 0.0 % |
| A_rless | r_observed | detected | 3,360 | 3.9 % | 0 | 0.0 % | 0 | 0.0 % |
| A_rless | r_observed | (group total) | 3,818 | 4.4 % | 0 | 0.0 % | 0 | 0.0 % |
| B_control | r_not_observed | no_ls_row | 12,649 | 10.0 % | 0 | 0.0 % | 3 | 0.0 % |
| B_control | r_not_observed | nobs_r_zero | 782 | 0.6 % | 10 | 1.3 % | 488 | 62.4 % |
| B_control | r_not_observed | nobs_r_missing | 0 | 0.0 % | 0 |  | 0 |  |
| B_control | r_not_observed | masked_ivar0 | 16 | 0.0 % | 0 | 0.0 % | 3 | 18.8 % |
| B_control | r_not_observed | other_ivar0 | 0 | 0.0 % | 0 |  | 0 |  |
| B_control | r_not_observed | (group total) | 13,447 | 10.7 % | 10 | 0.1 % | 494 | 3.7 % |
| B_control | r_observed | low_sn | 6,998 | 5.6 % | 0 | 0.0 % | 0 | 0.0 % |
| B_control | r_observed | detected | 105,617 | 83.8 % | 0 | 0.0 % | 0 | 0.0 % |
| B_control | r_observed | (group total) | 112,615 | 89.3 % | 0 | 0.0 % | 0 | 0.0 % |

`share_in_arm`은 **그 팔의 독립 천체 전체**(A 87,181, B 126,062)에 대한 몫이다. §1의 몫은 분모가 r 미관측 묶음(A 83,363, B 13,447)이다.

이전 → Q `pzr_rc`가 바뀐 1,032개(A 1,022 + B 10)는 모두 `nobs_r_zero`에 있다. 라벨 이동(`cause_changed_matrix.csv`):

| cause | 이전 `pzr_rc` | Q `pzr_rc` | n |
|---|---|---|---|
| nobs_r_zero | GALAXY | STAR | 427 |
| nobs_r_zero | GALAXY | UNKNOWN | 7 |
| nobs_r_zero | STAR | GALAXY | 512 |
| nobs_r_zero | STAR | UNKNOWN | 35 |
| nobs_r_zero | UNKNOWN | GALAXY | 49 |
| nobs_r_zero | UNKNOWN | STAR | 2 |

같은 Q 안의 `none` ≠ `pzr_rc`의 라벨 이동은 `cause_differs_none_pzr_rc_matrix.csv`에 있다(40,202개 중 `nobs_r_zero` 40,191, `no_ls_row` 8, `masked_ivar0` 3).

## 4. 표 2 — z 구간 × 원인 (`cause_by_z.csv`; 구간은 사전 등록에서 고정)
A_rless
| cause | <20 | 20-21 | 21-21.5 | 21.5-22 | 22-22.7 | 22.7-23.5 | >=23.5 | no z | total |
|---|---|---|---|---|---|---|---|---|---|
| detected | 519 | 404 | 255 | 274 | 512 | 581 | 797 | 18 | 3,360 |
| low_sn | 7 | 11 | 11 | 18 | 63 | 188 | 149 | 11 | 458 |
| no_ls_row | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 14,898 | 14,898 |
| nobs_r_zero | 9,944 | 8,299 | 5,526 | 7,286 | 12,991 | 12,498 | 7,658 | 4,263 | 68,465 |

B_control
| cause | <20 | 20-21 | 21-21.5 | 21.5-22 | 22-22.7 | 22.7-23.5 | >=23.5 | no z | total |
|---|---|---|---|---|---|---|---|---|---|
| detected | 10,694 | 8,914 | 6,072 | 7,901 | 14,796 | 19,460 | 28,450 | 9,330 | 105,617 |
| low_sn | 67 | 118 | 117 | 268 | 1,191 | 2,130 | 2,413 | 694 | 6,998 |
| masked_ivar0 | 2 | 0 | 2 | 0 | 1 | 1 | 2 | 8 | 16 |
| no_ls_row | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 12,649 | 12,649 |
| nobs_r_zero | 71 | 48 | 51 | 56 | 99 | 73 | 30 | 354 | 782 |

## 5. 표 3 — 형태 × 원인 (`cause_by_morph.csv`, 원래 `ls_type`별은 `cause_by_type.csv`)
A_rless
| cause | PSF | REX | other |
|---|---|---|---|
| detected | 1,934 | 1,043 | 383 |
| low_sn | 327 | 123 | 8 |
| no_ls_row | 0 | 0 | 14,898 |
| nobs_r_zero | 36,125 | 25,361 | 6,979 |

B_control
| cause | PSF | REX | other |
|---|---|---|---|
| detected | 52,461 | 39,602 | 13,554 |
| low_sn | 4,376 | 2,503 | 119 |
| masked_ivar0 | 9 | 0 | 7 |
| no_ls_row | 0 | 0 | 12,649 |
| nobs_r_zero | 427 | 288 | 67 |

`no_ls_row`는 LS 행이 없으므로 형태가 모두 "기타"에 들어간다(A 14,898, B 12,649).

## 6. `maskbits` 비트 번호별 (`maskbits_bits.csv`; `masked_ivar0` 16개, 모두 B)
비트 번호만 적는다. **각 비트의 뜻은 이번 작업에서 원문을 읽지 않았다(✗미확인).**

| bit | n | share_of_masked | n_A_rless | n_B_control |
|---|---|---|---|---|
| 1 | 4 | 25.0 % | 0 | 4 |
| 2 | 4 | 25.0 % | 0 | 4 |
| 3 | 2 | 12.5 % | 0 | 2 |
| 4 | 2 | 12.5 % | 0 | 2 |
| 5 | 4 | 25.0 % | 0 | 4 |
| 6 | 9 | 56.2 % | 0 | 9 |
| 7 | 3 | 18.8 % | 0 | 3 |
| 8 | 3 | 18.8 % | 0 | 3 |
| 9 | 3 | 18.8 % | 0 | 3 |
| 11 | 4 | 25.0 % | 0 | 4 |
| 12 | 6 | 37.5 % | 0 | 6 |
| 14 | 1 | 6.2 % | 0 | 1 |

## 7. 밴드 상태와 `prior_gi` 세 단의 입구 조건 (ADDENDUM 1; `band_status.csv`, `band_status_joint_A.csv`, `tier_share.csv`)
상태: `det` = `flux_ivar>0`이고 S/N≥3, `obs_undet` = 검출이 아니고 `nobs>0`, `unobs` = 검출이 아니고 `nobs`가 0 또는 NaN (M3b의 `photometry_b`와 같은 정의). T1 = g·i 검출. T2 = T1이 아니고 z·i 검출, g `obs_undet`. T3 = 그 밖. `T2_strict` = g가 `nobs_g>0`이고 `flux_ivar_g>0`인 T2. 상수·보간은 계산하지 않았다(입구 조건만).

**팔 A, r 미관측 83,363개, 밴드 상태**
| band | det | obs_undet | unobs | n_stratum | observed_share |
|---|---|---|---|---|---|
| g | 47,984 | 13,575 | 21,804 | 83,363 | 73.8 % |
| i | 57,734 | 2,377 | 23,252 | 83,363 | 72.1 % |
| z | 53,064 | 11,905 | 18,394 | 83,363 | 77.9 % |

같은 팔 A에서 `nobs_r_zero` 68,465개만 보면:
| band | det | obs_undet | unobs | n_stratum | observed_share |
|---|---|---|---|---|---|
| g | 47,984 | 13,575 | 6,906 | 68,465 | 89.9 % |
| i | 57,734 | 2,377 | 8,354 | 68,465 | 87.8 % |
| z | 53,064 | 11,905 | 3,496 | 68,465 | 94.9 % |

참고로 B_control r 미관측 13,447개:
| band | det | obs_undet | unobs | n_stratum | observed_share |
|---|---|---|---|---|---|
| g | 654 | 131 | 12,662 | 13,447 | 5.8 % |
| i | 538 | 86 | 12,823 | 13,447 | 4.6 % |
| z | 386 | 55 | 13,006 | 13,447 | 3.3 % |

**팔 A r 미관측의 (g, i, z) 상태 조합** 위 8개(전체 23개 조합은 `band_status_joint_A.csv`):
| st_g | st_i | st_z | n | share |
|---|---|---|---|---|
| det | det | det | 31,443 | 37.7 % |
| unobs | unobs | unobs | 14,903 | 17.9 % |
| obs_undet | det | det | 8,374 | 10.0 % |
| det | det | obs_undet | 7,973 | 9.6 % |
| unobs | det | det | 4,172 | 5.0 % |
| det | unobs | det | 4,159 | 5.0 % |
| det | det | unobs | 2,468 | 3.0 % |
| obs_undet | det | obs_undet | 2,321 | 2.8 % |

**T1/T2/T3 몫, 팔 A r 미관측** (원인별·형태별·z 구간별):
| stratum_type | stratum | n_stratum | n_T1 | n_T2 | n_T3 | n_T2_strict | share_T1 | share_T2 | share_T3 | share_T1_T2 |
|---|---|---|---|---|---|---|---|---|---|---|
| all | all | 83,363 | 41,884 | 8,374 | 33,105 | 8,369 | 50.2 % | 10.0 % | 39.7 % | 60.3 % |
| cause | no_ls_row | 14,898 | 0 | 0 | 14,898 | 0 | 0.0 % | 0.0 % | 100.0 % | 0.0 % |
| cause | nobs_r_zero | 68,465 | 41,884 | 8,374 | 18,207 | 8,369 | 61.2 % | 12.2 % | 26.6 % | 73.4 % |
| morph | PSF | 36,125 | 19,388 | 4,805 | 11,932 | 4,804 | 53.7 % | 13.3 % | 33.0 % | 67.0 % |
| morph | REX | 25,361 | 17,022 | 3,296 | 5,043 | 3,293 | 67.1 % | 13.0 % | 19.9 % | 80.1 % |
| morph | other | 21,877 | 5,474 | 273 | 16,130 | 272 | 25.0 % | 1.2 % | 73.7 % | 26.3 % |
| zbin | <20 | 9,944 | 6,729 | 34 | 3,181 | 34 | 67.7 % | 0.3 % | 32.0 % | 68.0 % |
| zbin | 20-21 | 8,299 | 5,455 | 343 | 2,501 | 342 | 65.7 % | 4.1 % | 30.1 % | 69.9 % |
| zbin | 21-21.5 | 5,526 | 3,701 | 810 | 1,015 | 810 | 67.0 % | 14.7 % | 18.4 % | 81.6 % |
| zbin | 21.5-22 | 7,286 | 4,465 | 1,554 | 1,267 | 1,554 | 61.3 % | 21.3 % | 17.4 % | 82.6 % |
| zbin | 22-22.7 | 12,991 | 7,464 | 3,310 | 2,217 | 3,307 | 57.5 % | 25.5 % | 17.1 % | 82.9 % |
| zbin | 22.7-23.5 | 12,498 | 7,167 | 2,188 | 3,143 | 2,187 | 57.3 % | 17.5 % | 25.1 % | 74.9 % |
| zbin | >=23.5 | 7,658 | 4,002 | 135 | 3,521 | 135 | 52.3 % | 1.8 % | 46.0 % | 54.0 % |
| zbin | no z | 19,161 | 2,901 | 0 | 16,260 | 0 | 15.1 % | 0.0 % | 84.9 % | 15.1 % |

팔 B r 미관측(전체·원인별):
| stratum_type | stratum | n_stratum | n_T1 | n_T2 | n_T3 | n_T2_strict | share_T1 | share_T2 | share_T3 | share_T1_T2 |
|---|---|---|---|---|---|---|---|---|---|---|
| all | all | 13,447 | 421 | 84 | 12,942 | 84 | 3.1 % | 0.6 % | 96.2 % | 3.8 % |
| cause | no_ls_row | 12,649 | 0 | 0 | 12,649 | 0 | 0.0 % | 0.0 % | 100.0 % | 0.0 % |
| cause | nobs_r_zero | 782 | 416 | 83 | 283 | 83 | 53.2 % | 10.6 % | 36.2 % | 63.8 % |
| cause | masked_ivar0 | 16 | 5 | 1 | 10 | 1 | 31.2 % | 6.2 % | 62.5 % | 37.5 % |

팔·묶음별 전체:
| arm | group | n_stratum | n_T1 | n_T2 | n_T3 | n_T2_strict | share_T1_T2 |
|---|---|---|---|---|---|---|---|
| A_rless | r_not_observed | 83,363 | 41,884 | 8,374 | 33,105 | 8,369 | 60.3 % |
| A_rless | r_observed | 3,818 | 1,060 | 685 | 2,073 | 685 | 45.7 % |
| A_rless | all | 87,181 | 42,944 | 9,059 | 35,178 | 9,054 | 59.6 % |
| B_control | r_not_observed | 13,447 | 421 | 84 | 12,942 | 84 | 3.8 % |
| B_control | r_observed | 112,615 | 58,085 | 10,926 | 43,604 | 10,924 | 61.3 % |
| B_control | all | 126,062 | 58,506 | 11,010 | 56,546 | 11,008 | 55.1 % |

## 8. `nobs` 진단과 두 기준의 값 (`nobs_diag.csv`, `t2_nobs_diag.csv`, `criteria.csv`)
표본: `m3_control` = M3·M3b와 같은 대조 원뿔 120개의 독립 천체; `rless_third_*` = 이번 분해의 팔. `nobs` NaN은 LS 행이 없는 천체(no_ls_row)다.

| sample | band | n | nobs_pos_ivar_pos | nobs_pos_ivar_nonpos | nobs_zero_ivar_pos | nobs_zero_ivar_nonpos | nobs_nan_ivar_pos | nobs_nan_ivar_nonpos |
|---|---|---|---|---|---|---|---|---|
| m3_control | g | 240,181 | 209,132 | 11 | 159 | 1,132 | 0 | 29,747 |
| m3_control | i | 240,181 | 204,090 | 21 | 422 | 5,901 | 0 | 29,747 |
| m3_control | z | 240,181 | 206,898 | 25 | 238 | 3,273 | 0 | 29,747 |
| rless_third_A_rless | g | 87,181 | 65,261 | 9 | 180 | 6,833 | 0 | 14,898 |
| rless_third_A_rless | i | 87,181 | 62,005 | 5 | 69 | 10,204 | 0 | 14,898 |
| rless_third_A_rless | z | 87,181 | 68,649 | 16 | 241 | 3,377 | 0 | 14,898 |
| rless_third_B_control | g | 126,062 | 110,523 | 22 | 135 | 2,733 | 0 | 12,649 |
| rless_third_B_control | i | 126,062 | 108,519 | 11 | 275 | 4,608 | 0 | 12,649 |
| rless_third_B_control | z | 126,062 | 109,183 | 14 | 297 | 3,919 | 0 | 12,649 |

T2 조건(z·i 검출, g 미검출) 천체를 g의 (`nobs`, `flux_ivar`)로 나눈 표. A = (`nobs>0`, ivar>0), B = (`nobs>0`, ivar≤0 또는 NaN), C = `nobs=0`, D = `nobs` NaN; 마지막 두 열은 C를 ivar로 나눈 ADDENDUM 3의 추가:

| sample | n_objects | n_t2_condition | A_nobs_pos_ivar_pos | B_nobs_pos_ivar_nonpos | C_nobs_zero | D_nobs_nan | mismatch_share_B_over_AB | mismatch_share_B_over_condition | C_nobs_zero_ivar_pos | C_nobs_zero_ivar_nonpos |
|---|---|---|---|---|---|---|---|---|---|---|
| m3_control | 240,181 | 28,519 | 27,661 | 0 | 858 | 0 | 0 | 0 | 65 | 793 |
| rless_third_A_rless | 87,181 | 13,255 | 9,054 | 5 | 4,196 | 0 | 0.0006 | 0.0004 | 79 | 4,117 |
| rless_third_B_control | 126,062 | 12,987 | 11,008 | 2 | 1,977 | 0 | 0.0002 | 0.0002 | 41 | 1,936 |

**연구 방향 세션이 수를 보기 전에 정한 두 기준(그대로 옮김)과 값, 산술 비교만** (판정은 내리지 않는다):

| 기준 문장 | 값(산술) | 비교 |
|---|---|---|
| "T1+T2 몫이 20 % 미만이면 `prior_gi`를 후보에서 내린다" (팔 A r 미관측) | (41,884 + 8,374) / 83,363 = 50,258 / 83,363 = 0.6029 | 0.20보다 작지 않음(`not_below_threshold`) |
| "T2의 g 관측 = `nobs_g>0`은 그대로 두되 불일치가 T2 천체의 1 %를 넘으면 '두 조건 모두'로 좁힌다" — `m3_control` | B / (A + B) = 0 / 27,661 = 0 | 0.01 초과 아님(`not_above_threshold`) |
| 같은 기준 — `rless_third_A_rless` | 5 / (9,054 + 5) = 5 / 9,059 = 0.000552 | 0.01 초과 아님 |
| 같은 기준 — `rless_third_B_control` | 2 / (11,008 + 2) = 2 / 11,010 = 0.000182 | 0.01 초과 아님 |

분모를 T2 조건 천체 전체(C·D 포함)로 잡으면 값은 0 / 28,519, 5 / 13,255 = 0.000377, 2 / 12,987 = 0.000154이고(`mismatch_share_B_over_condition`) 비교 결과는 같다. `T1+T2_strict` 몫은 0.6028(정보). T2 조건 천체 중 g의 `nobs=0`은 `m3_control` 858개(65개는 `flux_ivar_g>0`), A 4,196개(79개), B 1,977개(41개)다.

## 9. 예측 채점 (사전 등록 §4, §7.3, §8의 문구 그대로)
| 예측 | 내용 | 값 | 채점 |
|---|---|---|---|
| C1 | A의 r 미관측 중 `nobs_r_zero` ≥ 90 % | 68,465 / 83,363 = 82.1 % (LS 행이 있는 68,465개 중에서는 100 %) | **틀림** (분모를 r 미관측 전체로 적었는데 `no_ls_row` 17.9 %가 있었다) |
| C2 | B의 r 미관측 중 `nobs_r_zero` < 50 %, `masked_ivar0` + `other_ivar0` ≥ 30 % | 782 / 13,447 = 5.8 % ; 16 / 13,447 = 0.12 % | **틀림**(앞은 맞고 뒤가 틀림; `no_ls_row` 94.1 %) |
| C3 | r 관측 중 `low_sn` 몫: A ≥ 50 %, B < 20 % | A 458 / 3,818 = 12.0 % ; B 6,998 / 112,615 = 6.2 % | **틀림**(A가 틀림, B는 맞음) |
| C4 | `ivar_r > 0` & `nobs_r == 0`이 0개 | 166개 (A 42 = `detected` 15 + `low_sn` 27; B 124 = 41 + 83; `maskbits`≠0은 25개) | **틀림** |
| C5 | 재판정 Q와 일치(213,243 / 다른 천체 0) | 213,243 / 0 | 맞음 |
| C6 | `maskbits`≠0인 `masked_ivar0`가 `masked_ivar0 + other_ivar0`의 과반 | 16 / (16 + 0) = 100 % (n=16, 모두 B) | 맞음(표본이 작다) |
| C7 | 바뀐(이전 → Q `pzr_rc`) 개수가 README의 0 / 1,022 / 0 / 10 | 0 / 1,022 / 0 / 10 | 맞음 |
| E1 | 팔 A r 미관측의 T1+T2 몫 ≥ 20 % | 60.3 % | 맞음 |
| E2 | 같은 천체 중 i 관측(`det` 또는 `obs_undet`) 몫 ≥ 80 % | 60,111 / 83,363 = 72.1 % (LS 행이 있는 68,465개 중 87.8 %) | **틀림** |
| E3 | T2 조건 천체의 불일치 몫(B / (A+B)) < 1 % (`m3_control` 120개 원뿔) | 0 / 27,661 = 0 | 맞음 (A·B 팔에서도 0.055 %, 0.018 %) |

C4의 166개(`ivar_pos_nobs0_by_arm_cause.csv`):
| arm | cause | n | n_maskbits_nonzero |
|---|---|---|---|
| A_rless | detected | 15 | 2 |
| A_rless | low_sn | 27 | 1 |
| B_control | detected | 41 | 10 |
| B_control | low_sn | 83 | 12 |
S/N_r는 −343에서 1,503까지(중앙 1.26)다. `ivar_r>0`인데 `nobs_r=0`인 이유는 이번에 조사하지 않았다(✗미확인).

## 10. 한계
* 이 120개 원뿔은 `pzr_rc`를 고를 때 쓴 표본이다. 표의 개수는 서술이며 일반화하지 않는다.
* 분류 표의 독립 천체(`parent_object_id` 비어 있음)만 센다(재판정과 같다).
* `nobs`의 정의("중심 픽셀에 기여한 영상 수"라는 문장은 연구 방향 세션이 전한 것)와 `maskbits` 각 비트의 뜻은 이번 작업에서 원문을 읽지 않았다(✗미확인).
* `no_ls_row`(LS 행 없음)는 LS 측정의 성질이 아니라 분류 표에 LS DR10 행이 붙지 않은 천체의 수다. 왜 붙지 않았는지는 조사하지 않았다.
* DESI DR1 필드 수 환산과 DESI 정답 객체의 T2 해당 수 추정은 별도 요청이며 이 폴더에 없다.

## 11. 파일
`reconcile.csv`, `cause_by_arm.csv`, `cause_by_z.csv`, `cause_by_morph.csv`, `cause_by_type.csv`, `cause_changed_matrix.csv`, `cause_differs_none_pzr_rc_matrix.csv`, `maskbits_bits.csv`, `ivar_pos_nobs0.csv`, `ivar_pos_nobs0_by_arm_cause.csv`, `band_status.csv`, `band_status_joint_A.csv`, `tier_share.csv`, `nobs_diag.csv`, `t2_nobs_diag.csv`, `criteria.csv`, `objects_cause.csv.gz`(천체별 표: 구역, `object_id`, **ra, dec**, 팔, `cause`, z_AB, `ls_type`, `nobs_r`, `flux_r`, `ivar_r`, `maskbits`, `none`, `pzr_rc`, `differs_none_pzr_rc`, `old_pzr_rc`, `changed_old_to_Q_pzr_rc`, 맞춤 표시 열; 스펙트럼·원자료 없음), `run_info.json`, `first_run_info.json`, `corrected1_run_info.json`, `classification_run.txt`.

재현: `cd v2/benchmark/lowlat_qso && python rless_missing_cause.py --scratch <분류 결과> --arms rless_third/arms.csv --slim rless_third/results_2026-12-06_rejudge/Q/objects_slim.csv.gz --old-slim rless_third/results/objects_slim.csv.gz --out <출력> --control-cones density=<root> confirm=<root> --control-arms density=rless_density/arms.csv confirm=rless_confirm/arms.csv` (환경 `V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy`; 분류는 `ls_bands_variants.py classify ... --variants none`).
