# results_2026-11-30: 거성(RGB/AGB)이 `STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`로 남는 이유와 변형 `teff_colour` (과제 처, 2.62.23)

예측은 측정 전에 `../PREDICTIONS_GIANTS_2026-11-30.md`(진단 예측 D0–D9; 변형 예측 V1–V9 커밋 6dd3e13; 가림 보정 예측 G1–G7 커밋 61f83b8)에, 문헌은 `../LITERATURE_GIANTS_2026-11-30.md`에 있다. 도구: `collect_rows.py`(검증과 같은 함수로 분류기가 받은 행을 보존), `diagnose_rows.py`(탈락 가지), `build_calibration.py`(보정 표본), `evaluate_calibration.py`, `add_extinction.py`, `leakage_coarse.py`. 스위치 `V2_GIANT_EVIDENCE`(`Classifier/axes/physical.py`, 기본 꺼짐).
정답 목록(`Classifier/truth/fixed/rgb_agb_truth.csv`, 453개)은 **진단과 마지막 확인 1회**에만 썼고 규칙·문턱을 고르는 데 쓰지 않았다. 변형의 문턱은 **정답 목록과 겹치지 않는 보정 표본**(APOGEE DR17 7,943 + Suh 2021 8,876; 3″ 안에서 정답 목록과 겹치는 11개 제외)에서 정했다(`../calibration/manifest.json`, SHA-256 잠금).

## 1. 진단: 왜 UNKNOWN인가 (정답 목록 453개 = RGB 203 + AGB 250)

두 구성으로 같은 453개를 봤다. (B) 검증 도구가 모으는 근거(= 커밋된 기준 예측의 재현): 정답 천체마다 Gaia `I/355/paramp` **하나**(AGB는 거기에 AllWISE, 2MASS, Suh). (P) 생산 근거에 가까운 구성: B + 전체 Gaia DR3 `gaia_dr3`, 2MASS, AllWISE. 탈락 가지는 `physical.classify`의 순서대로 **처음 걸리는 하나**(겹치지 않는 분할; `diagnosis_B/`, `diagnosis_P/`).

| 구성 | `RED_GIANT` (RGB / AGB) | 탈락 가지 (UNKNOWN 쪽) |
|---|---:|---|
| B 검증 근거 (기준 재현 100 %) | **212 / 453 = 46.8 %** (RGB 52 %, AGB 43 %) | `NO_INPUT` 229, `TEFF_GE_5500` 8, `OFFSET_GT_3ARCSEC` 4 |
| P 생산에 가까운 근거 | **358 / 453 = 79.0 %** (RGB 82.8 %, AGB 76.0 %) | **`LUM_III_TEFF_MISSING` 82**(AGB 50, RGB 32), `TEFF_GE_5500` 7, `OFFSET_GT_3ARCSEC` 3, `PLX_SNR_LT_5` 3 |

* **기준의 UNKNOWN 241개 중 229개(95 %)는 `NO_INPUT`**이다: 검증 도구가 RGB·AGB 정답 천체에 시차·Gaia 측광을 주지 않아서 `star_luminosity_class`가 입력이 없다. 즉 **기준의 46.8 %는 이 분류기의 거성 적용 범위가 아니라 이 검증 도구의 근거 범위**다(검증이 쓰는 근거 구성의 한계). 같은 천체에 생산 근거를 주면 79.0 %가 된다.
* **P에서 남는 UNKNOWN 95개의 86 %(82개)는 "광도 계급 III인데 Teff가 없다"**: CMD 길로는 거성인데 `physical.classify`가 `Teff < 5500 K`를 요구하고 `_teff`는 GSP-Spec/LAMOST/**GSP-Phot** Teff만 읽는데 GSP-Phot이 없다. GSP-Phot 값이 있는 것은 정답 목록 453개의 약 절반이다(RGB 51.2 %, AGB 46.4 %; `diagnosis_P/gspphot_vs_plx_snr.csv`는 시차 S/N 구간별: S/N < 5에서 0 %, 10–20에서 59 %, 80 초과에서 23 %). 문헌: GSP-Phot은 5개 걸러짐 조건 중 하나라도 걸리면 값이 없다(Andrae+2023 3.3절: G < 19의 81.7 %만 남음).
* RGB와 AGB 사이: GSP-Phot 결측 비율은 AGB 53.6 %, RGB 48.8 %로 5 %p 차이다(P).

### 진단 예측 채점 (`../PREDICTIONS_GIANTS_2026-11-30.md`)
| # | 예측 | 결과 | 채점 |
|---|---|---|---|
| D0 | B가 기준과 95 % 이상 같음 | 라벨·상태 100 % | 맞음 |
| D1 | 기준 UNKNOWN 241개 중 GSP-Phot 결측 35–65 % | **95.9 %**(231/241) | **틀림** |
| D2 | 나머지 탈락은 logg가 Teff ≥ 5500 K보다 많음 | 나머지 10개 중 `TEFF_GE_5500` 8 | **틀림** |
| D3 | AGB의 GSP-Phot 결측 비율이 RGB와 15 %p 안 | 53.2 % 대 48.3 % (B), 53.6 % 대 48.8 % (P) | 맞음 |
| D4 | P에서 시차 S/N < 5가 10 % 이하 | 4 / 453 = 0.9 % | 맞음 |
| D5 | P에서 `RED_GIANT` 85 % 이상 | **79.0 %** | **틀림** |
| D6 | M_Ks로 AGB/RGB를 가르는 AUC ≤ 0.65 | **AUC 0.665**(AGB 243, RGB 195) | 틀림(근소) |
| D7 | 기준 라벨 212개 중 P에서 바뀐 것 5 % 이하 | 1개(0.5 %) | 맞음 |
| D8 | P의 UNKNOWN 중 `LUM_III_TEFF_MISSING` 60 % 이상 | 82/95 = 86 % | 맞음 |
| D9 | `LUM_III_TEFF_MISSING`의 (BP−RP)₀가 1.0 미만인 것이 5 % 이하 | 1/82 = 1.2 % (최소 0.79) | 맞음 |
5개를 틀렸다(D1, D2, D5, D6 근소; 맞은 것 D0, D3, D4, D7, D8, D9). D8과 D9는 표본 4개를 본 뒤 쓴 것이라 블라인드가 아니다(예측 파일에 적었다).

## 2. 변형 `teff_colour`: 보정 표본에서 (정답 목록과 겹치지 않음)

`teff_colour`: 광도 계급이 III인데 Teff가 없는 별은 (BP−RP)₀로 Teff를 구해(Mucciarelli, Bellazzini & Massari 2021 식 1·표 1, 색 0.33–1.81, σ 83 K; `../LITERATURE_GIANTS_2026-11-30.md` 1.6) 같은 `Teff < 5500 K` 검사를 한다. 측정한 구성: V0 = 스위치 없음, V1 = `teff_colour`, V2 = `teff_colour_guarded`(아래); "e" = APOGEE 행에 IRSA 먼지 서비스의 SFD E(B−V)(`calibration/apogee_sfd_ebv.csv.gz`; 파이프라인의 `std_ebv`와 같은 양)를 붙여 색이 가림 보정된 경우. APOGEE 행은 소광 열이 없어 e가 아닌 구성은 **가림 보정 없는 관측 색**으로 돈다(`evaluate_calibration.py` 머리말).

| 구성 | RG `RED_GIANT` | 왜성 대조군 (색·밝기 맞춤) | 왜성 전체 | HOT_GIANT | SUBGIANT | Suh AGB_C / AGB_O |
|---|---:|---:|---:|---:|---:|---:|
| V0 스위치 없음 | 3620/4854 = 74.6 % | 4/779 = 0.51 % | 7/2910 | 0/27 | 72/152 = 47.4 % | 0 / 0 |
| V1 `teff_colour`, 가림 보정 없음 | 4236/4854 = **87.3 %** | 12/779 = **1.54 %** | 22/2910 | 0/27 | 84/152 = 55.3 % | 1417 / 34 |
| V2 `teff_colour_guarded`, 가림 보정 없음 | 3961/4854 = 81.6 % | 5/779 = 0.64 % | 9/2910 | 0/27 | 83/152 = 54.6 % | 319 / 0 |
| V0e 스위치 없음, E(B−V) 붙임 | 3617/4854 = 74.5 % | 4/779 = 0.51 % | 6/2910 | 0/27 | 64/152 = 42.1 % | 0 / 0 |
| V1e `teff_colour` + E(B−V) | 4209/4854 = **86.7 %** | 6/779 = **0.77 %** | 8/2910 | 0/27 | 72/152 = 47.4 % | 1417 / 34 |
| V2e `teff_colour_guarded` + E(B−V) | 4209/4854 = 86.7 % | 6/779 = 0.77 % | 8/2910 | 0/27 | 72/152 = 47.4 % | 319 / 0 |

(`calibration/v0 … v2e/`: `by_group.csv`, `by_status.csv`, 천체별 `rows.csv.gz`. Suh 행에는 E(B−V)를 붙이지 않았다.)

* **새로 `RED_GIANT`이 된 APOGEE RG는 616개(V1)** 모두 상태 `RED_GIANT_GAIA_CMD_COLOUR_TEFF`다(CMD로는 이미 III이던 별의 Teff 결측만 메웠다). 남은 RG 618개(V1)의 65 %는 시차 S/N < 5다(CMD 길이 없음).
* **오염**: V1은 왜성 대조군의 `RED_GIANT`을 4 → 12개로 늘렸다. 새로 `RED_GIANT`이 된 왜성 15개는 **APOGEE Teff 9,000–20,000 K의 뜨겁고 가려진 별**(중앙값 10,400 K)이고 12개가 |b| < 5°, 13개가 |b| < 10°다: 가림 보정이 없는 색이 붉게 읽혀 Teff가 낮게 나오기 때문이다. **SFD E(B−V)로 가림을 보정하면 오염은 6개(0.77 %)로 줄어든다**(V1e). 가림 정보가 없는 구성에는 **위도 가드**를 둔 `teff_colour_guarded`가 5개(0.64 %)다. 같은 색 범위의 SUBGIANT(정답이 III가 아님)는 +5–8 %p 늘어난다(오염으로 센다; HOT_GIANT는 0).
* **`teff_colour_guarded`** = 색이 **가림 보정된 경우**(GSP-Phot E(BP−RP) 또는 SFD E(B−V)가 행에 있음)이거나 **|b| ≥ 10°**일 때만 색으로 Teff를 낸다. 10°는 첫 측정(V1)에서 오염 15개 중 13개가 |b| < 10°였다는 **보정 표본 값**이고, 문헌이 정한 문턱이 아니다. 가림 보정이 있는 행에서는 V1과 V2가 **같은 라벨**(APOGEE 7,943개 중 다른 행 0).
* **Suh AGB**(Suh 2021 은하 AGB 목록; V0에서는 전부 UNKNOWN이고 새로 부르는 것은 CMD 길의 `RED_GIANT_GAIA_CMD_COLOUR_TEFF`): V1이 1,451개(16 %)를 `RED_GIANT`으로 부른다. 이것은 Suh 별이 AGB라서 **옳은 호출**이지만(RGB/AGB를 가르는 것은 아니다) 가림 보정이 없는 값이라 V2는 |b| ≥ 10°인 319개만 부른다. 나머지는 UNKNOWN으로 남는다.
* **누수**(`leakage_teff_colour/`, `leakage_teff_colour_guarded/`; 거친 벤치마크의 Gaia 행 8,782개 STAR 3,310, QSO 3,287, GALAXY 2,185): 라벨이 바뀐 행 **0**. 단 이 행들에는 위치가 없어 V2에서는 가드가 모든 행을 막으므로 **V1의 0만 의미가 있다**. `primary_class`가 없는 행이라 QSO·은하가 `NOT_STELLAR_ROUTE`에서 막히는 것은 여기서 시험하지 못했다(상한).

### 변형 예측 채점
| # | 예측 | 결과 | 채점 |
|---|---|---|---|
| V1 | RG `RED_GIANT` 88–97 % | 87.3 % (INSUFFICIENT 1,234개 중 616개 = 49.9 %) | **틀림**(0.7 %p 모자람) |
| V2 | 왜성 대조군 1.0 % 이하 | 1.54 % | **틀림** |
| V3 | HOT_GIANT 5개 이하 | 0 | 맞음 |
| V4 | SUBGIANT 증가 15 %p 이하 | +7.9 %p | 맞음 |
| V5 | Suh `RED_GIANT` 0개 | 1,451개 | **틀림**(좋은 쪽 오류: 이 호출은 옳다) |
| V6 | 누수 0(이미 본 값) | 0 | 기록 |
| V7 | 정답 목록 P: `LUM_III_TEFF_MISSING`의 90 % 이상 → RGB ≥ 96 %, AGB ≥ 92 % | 아래 3절: 가드 있는 변형에서 RGB 94.1 %, AGB 90.4 % | **틀림** |
| V8 | RED_GIANT → 다른 라벨 0개 | 0 | 맞음 |
| V9 | `RGB`/`AGB` 라벨 0개 | 0 | 맞음 |
| G1 | 가림 보정 없음, 가드: 왜성 대조군 7개 이하 | 5 | 맞음 |
| G2 | 같은 행에서 RG 80–84 % | 81.6 % | 맞음 |
| G3 | V0e RG가 V0 74.6 %의 ±3 %p | 74.5 % | 맞음 |
| G4 | V1e 왜성 대조군 V0e의 +0.4 %p 이하 | +0.26 %p | 맞음 |
| G5 | V1e RG 85–92 % | 86.7 % | 맞음 |
| G6 | E(B−V)가 있는 행에서 V1e = V2e | 다른 행 0 | 맞음 |
| G7 | Suh에서 가드 쪽이 가드 없는 쪽의 40 % 이하 | 319/1,451 = 22 % | 맞음 |
V1, V2, V5는 첫 측정에서 틀렸고 **그 결과를 보고 가림 보정 가드를 추가했다**(G1–G7은 가드를 만들기 전에 커밋). G는 첫 결과를 본 뒤의 예측이라 블라인드가 아니다.

## 3. 정답 목록에서 한 번 (`frozen_list_Pg/`, 453개; P 구성 + `teff_colour_guarded`)

| | P 스위치 없음 | P + `teff_colour_guarded` |
|---|---:|---:|
| RGB `RED_GIANT` | 168/203 = 82.8 % | **191/203 = 94.1 %** |
| AGB `RED_GIANT` | 190/250 = 76.0 % | **226/250 = 90.4 %** |
| 전체 | 358/453 = 79.0 % | **417/453 = 92.1 %** |
| 라벨이 바뀐 천체 | | 59 (모두 UNKNOWN → `RED_GIANT`, 상태 `RED_GIANT_GAIA_CMD_COLOUR_TEFF`) |
| `RED_GIANT` → 다른 라벨 | | **0** |
| `RGB` / `AGB` 라벨 | 0 / 0 | **0 / 0** |

* 새로 부른 59개 = `LUM_III_TEFF_MISSING` 58개 + `OFFSET_GT_3ARCSEC` 1개(AGB 36, RGB 23). 이 모두 |b| ≥ 10.3°다.
* **남은 UNKNOWN 36개**: `LUM_III_TEFF_MISSING` 24개(**23개가 |b| < 10°**: 정답 목록 행에는 가림 보정 열이 없어(`std_ebv` 0 %) 가드가 막았다; 1개는 (BP−RP)₀ = 0.79로 색 Teff ≥ 5500 K), `TEFF_GE_5500` 7, `PLX_SNR_LT_5` 3, `OFFSET_GT_3ARCSEC` 2. 정답 목록은 Kepler 시야(|b| 5.8–20.9°, 29.8 %가 |b| < 10°)에 있어 **가드가 비용을 낸다**: 가드 없이 `teff_colour`를 돌리면 더 부르겠지만 정답 목록을 두 번 쓰는 것이라 돌리지 않았다.
* RGB와 AGB를 가르는 근거는 이 변형에도 없다(`RGB`/`AGB` 라벨 0). D6의 AUC 0.665는 **상한**이다: 정답 목록의 AGB는 조기 AGB 후보이고 저자들이 약 24 %가 RGB일 것으로 예상한다(`../LITERATURE_GIANTS_2026-11-30.md` 1.4); 그 AUC로 문턱을 만들어도 오분류가 크고(M_Ks의 겹침), 기준이 되는 정답 자체가 불확실하다. 문헌 1.3(Lebzelter+2018)도 "RGB와 조기 AGB"를 한 묶음으로 둔다. **결론: `RED_GIANT` 유지, `RGB`/`AGB`를 내는 규칙은 만들지 않았다.**

## 4. 못 한 것과 정직한 한계
1. **가림 보정이 없는 천체에서 변형은 위도 가드가 있어야 한다.** 파이프라인에서 `std_ebv`는 Legacy Surveys `mw_transmission_g` 또는 GALEX E(B−V)에서 온다. LS 영역 밖이고 GALEX가 없는 Gaia 전용 천체에는 없다: 정답 목록 행 453개 중 `std_ebv`가 있는 것은 0개다. 이런 천체에서는 |b| < 10°의 거성이 색 Teff 길을 못 쓴다(정답 목록 중 약 5 %, 24개). 근본 해결은 먼지 지도를 수집기로 넣는 것이다(IRSA SFD 또는 3차원 지도; 이번에 만들지 않았다).
2. **가드의 10°와 변형의 효과는 보정 표본(APOGEE; 광학 거성 위주, Gaia 겉보기 G 10–16)에서 정했다.** 정답 목록(Kepler 거성)에서 한 번 확인했지만 두 표본 모두 밝은 거성이다. 어두운 거성(G > 16)과 시차 S/N < 5인 것(보정 표본의 RG 중 17.3 %)은 이 변형이 다루지 않는다.
3. **색–Teff 관계는 [Fe/H] = 0, 1.81 초과 색에서는 상한값**을 쓴다(GSP-Phot [M/H]가 있으면 그 값). 관계의 σ = 83 K는 문헌 값이고 가림 보정이 틀리면 이보다 크다.
4. **정답 목록의 AGB는 조기 AGB 후보이고 24 %가 RGB일 수 있다.** 따라서 "AGB 226/250"은 "정답이 AGB인 천체에 `RED_GIANT`을 부르는 비율"이지 RGB/AGB 분류의 정확도가 아니다.
5. **누수 시험은 8,782개 Gaia 행에서 위치가 없어 V2는 vacuous**(위 2절). 가림 보정이 있는 V1e와 왜성 대조군(779개; 0.77 %)이 오염의 근거다.
6. **LPV 66개(26.4 %)는 근거가 없는 채로다**(`NO_EVIDENCE`): 세 변광성 수집기가 모두 비었고, 이것은 Gaia LPV 카탈로그의 ASAS-SN LPV 회수율(Lebzelter+2023 표 5의 78.6 %)과 같은 크기다. 이 변형은 변광 근거를 쓰지 않는다.
7. **검증 도구의 근거 부족**: 위 1절의 대로 기준 46.8 %는 도구의 한계다. 검증 수집기에 `gaia_dr3`(시차·측광), 필요하면 2MASS를 RGB·AGB 정답 천체에도 주면 기준이 79 %로 올라간다(변형 없이). **그 결정은 계획 세션 몫이다.**
