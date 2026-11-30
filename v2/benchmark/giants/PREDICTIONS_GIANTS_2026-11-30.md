# 예측 (진단 측정 전에 씀): 거성(RGB/AGB)이 `STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`로 남는 이유 (과제 처, 2026-11-30)

**이미 본 것(공개).** ① 커밋된 기준 예측 파일(`Classifier/validation/independent_truth/independent_truth_predictions.csv`, 2.62.9 고정 목록, `list_sha256 15899d4e…`):
RGB 203 중 98, AGB 250 중 143이 UNKNOWN(`STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`), 나머지는 `RED_GIANT_GAIA_LOGG`(RGB 94, AGB 106)와 `GAIA_FLAME_GIANT`(RGB 11, AGB 1); 정확한 라벨(`RGB`/`AGB`)로 나온 것은 0개(전부 `RED_GIANT`). ② 코드: `axes/physical.py` 231–261행,
`subclass.star_luminosity_class`(CMD 시차 S/N ≥ 5 → LAMOST/GSP-Spec logg → GSP-Phot logg + Ciardi 경계), `GIANT_TEFF_MAX = 5500 K`. ③ **검증 도구가 모으는 근거**(`validate_independent_truth_sets.py` 의 `COLLECTORS`): RGB 정답 천체는
`gaia_dr3_physical_vizier`(Gaia `I/355/paramp`: GSP-Phot Teff·logg·[M/H], FLAME 질량·나이·진화단계, DSC 확률) **하나뿐**이고, AGB 정답 천체는 거기에 AllWISE, 2MASS, Suh(2021)를 더한다. 즉 **시차·Gaia 측광·GSP-Spec·SIMBAD 분광형은 이 검증에 들어가지 않는다**
(`star_luminosity_class`의 CMD 길과 `simbad__sp_type` 길이 닫혀 있다). ④ 6개 천체 시험 실행에서 3개가 UNKNOWN, 한 천체(KIC 10004975)는 두 Gaia 행 모두 GSP-Phot Teff·logg가 비어 있었다. 전체 행(`rows.csv.gz`)은 **아직 보지 않았다**.

**진단의 틀(측정 전에 고정).** 대상: 고정 목록 `Classifier/truth/fixed/rgb_agb_truth.csv`의 453개(RGB 203, AGB 250). 정답 목록은 **진단(어떤 입력이 빠졌나)과 마지막 확인 1회**에만 쓰고 규칙·문턱을 고르는 데 쓰지 않는다.
검증과 같은 함수(`evaluate_one`)로 천체마다 분류기가 받은 행을 보존한다(`benchmark/giants/collect_rows.py`). 세 가지 근거 구성으로 같은 453개를 본다: (B) 검증이 쓰는 근거(= 기준 재현), (P) 생산 근거에 가까운 구성
(B + 전체 Gaia DR3 `gaia_dr3`, 2MASS, AllWISE). 탈락 가지는 `physical.classify`의 순서대로 **처음 걸리는 하나**로 센다(겹치지 않는 분할).

| # | 예측 | 틀리는 조건 |
|---|---|---|
| D0 | (B)로 다시 돌린 453개의 라벨·상태가 커밋된 기준과 **95 % 이상** 같다(아카이브 갱신·이웃 선택 차이 정도만 다름) | 일치 95 % 미만 |
| D1 | 기준에서 UNKNOWN인 241개 중 **GSP-Phot의 Teff 또는 logg가 없는** 천체가 **35–65 %** | 범위 밖 |
| D2 | GSP-Phot 값이 있는 나머지 중 탈락 이유는 **logg ≥ 3.5(또는 Ciardi 경계 위)가 Teff ≥ 5500 K보다 많다**(logg가 지배, 후자는 20 % 이하) | 반대 |
| D3 | 검토 가설 "AGB는 붉고 변광이라 GSP-Phot이 더 많이 실패한다"는 **기각**: AGB의 GSP-Phot 결측 비율과 RGB의 그것이 **15 %p 안**(Vrard 2025의 Kepler AGB 후보는 조기 AGB라 RGB와 Teff가 비슷하다; 기준에서도 UNKNOWN 57 % 대 48 %) | 차가 15 %p 이상 |
| D4 | "멀어서 시차가 나쁘다" 가설: (P)에서 시차 S/N < 5인 천체는 453개 중 **10 % 이하**(Kepler 거성은 G ≈ 9–14, 거리 1–4 kpc, 시차 오차 ≈ 0.02 mas) | 10 % 초과 |
| D5 | (P)에서 `physical` 축이 RED_GIANT을 내는 비율(귀속 가능한 UNKNOWN 감소): **85 % 이상**(기준 46.8 %) | 85 % 미만 |
| D6 | (P)에서도 RGB와 AGB를 **가르는 길은 없다**: 생산 근거로 나오는 `RGB`/`AGB` 라벨(Suh 2021 일치 제외)은 0개 또는 극소수, `M_Ks`만으로 AGB와 RGB의 접합 곡선 아래 면적(AUC)은 **0.65 이하** | AUC > 0.65 |
| D7 | 기준에서 라벨이 나온 212개 중 (P)에서 **라벨이 바뀌는 것**(RED_GIANT → 다른 라벨, 예: 같은 천체가 `STAR` 쪽으로 가는 경우)은 **5 % 이하** | 5 % 초과 |

**이 측정이 정하지 않는 것.** 정답 목록으로 문턱을 고르지 않는다. 변형(스위치, 기본 꺼짐)은 정답 목록과 겹치지 않는 보정 표본으로 고르고 고정 목록에서는 **한 번** 잰다. 변형 예측은 변형을 만들기 전에 따로 적어 커밋한다.

## 추가 (진단 실행 도중, 전체 결과를 보기 전에 씀)

(P) 구성을 4개 천체로 시험하다가 **코드 경로 하나를 알게 됐다**: 시차 S/N 16–33인 두 Kepler 거성이 CMD 길(`star_luminosity_class` → `III`, `GAIA_CMD`)로 거성이라고 나왔는데도 `physical`은 UNKNOWN이었다. `axes/physical.py` 256행이 `lum == "III" and teff is not None and teff < 5500`을
요구하는데 `_teff`는 GSP-Spec/LAMOST 또는 **GSP-Phot** Teff만 읽고, 그 두 천체에는 GSP-Phot 값이 없었기 때문이다. 이것은 전체 결과를 보기 전의 표본 4개에서 본 것이라 **블라인드가 아니다**. 이 가지를 `LUM_III_TEFF_MISSING`으로 세어 아래를 더 예측한다.

| # | 예측 | 틀리는 조건 |
|---|---|---|
| D8 | (P)에서 UNKNOWN으로 남는 천체 중 **`LUM_III_TEFF_MISSING`이 60 % 이상**(그 천체들은 CMD 길로는 거성인데 Teff만 없다) | 60 % 미만 |
| D9 | (P)에서 `LUM_III_TEFF_MISSING` 천체의 (BP−RP)₀는 **모두 1.0 이상**(붉은 거성의 색; 파란 거성은 없다)이라, Teff 대신 색을 쓰는 변형이 같은 천체를 맞게 거성으로 부른다 | 1.0 미만의 천체가 5 % 넘게 있음 |

## 변형 `teff_colour` 예측 (측정 전에 씀; 2026-11-30 오후)

**이미 본 것(공개).** ① 보정 표본에서 **스위치 없는 기준(V0)**: APOGEE RG(`RG`, III이고 APOGEE Teff < 5500 K) 4,854개 중 3,620개(**74.6 %**)가 `RED_GIANT`, 상태는 `RED_GIANT_GAIA_CMD` 3,180, `RED_GIANT_GAIA_LOGG` 409, GSP-Spec 7, LAMOST 24, **`INSUFFICIENT_PHYSICAL_EVIDENCE` 1,234**; 색·밝기를 맞춘 왜성 대조군 779개 중 4개(**0.51 %**; 전체 왜성 2,910개 중 7개 0.24 %); HOT_GIANT 27개 0개; SUBGIANT 152개 중 72개(47.4 %); Suh AGB_O 5,301 + AGB_C 3,575는 **전부 `INSUFFICIENT_PHYSICAL_EVIDENCE`**(0개). ② 진단 (P) 구성: 453개가 `CLASSIFIED_CMD` 346, `CLASSIFIED_FLAME` 12, **`LUM_III_TEFF_MISSING` 82**(AGB 50, RGB 32), `TEFF_GE_5500` 7, `OFFSET_GT_3ARCSEC` 3, `PLX_SNR_LT_5` 3; 이것은 정답 목록 위의 관찰이고 **변형을 만든 동기**다. ③ **연기 시험(smoke)**: 거친 벤치마크 Gaia 8,782행에서 스위치를 켠 `RED_GIANT` 라벨이 바뀐 행은 0개였다(`leakage_coarse.py`를 한 번 돌려 줄 끝의 표를 봤다). 변형을 정답 목록 453개에 돌리지는 **않았다**; 보정 표본에도 **돌리지 않았다**.

**변형.** `V2_GIANT_EVIDENCE=teff_colour`(기본 꺼짐): 광도 계급이 III인데 Teff가 없는 별은 (BP−RP)₀로부터 Mucciarelli+2021 식 1·표 1(거성; 색 0.33–1.81, σ 83 K)의 Teff를 쓰고 같은 `Teff < 5500 K` 검사를 한다(`axes/physical.py`). 색이 0.33 미만이면 추정 없음, 1.81 초과는 1.81의 값.

| # | 예측 (보정 표본, `evaluate_calibration.py`) | 틀리는 조건 |
|---|---|---|
| V1 | APOGEE RG 중 `RED_GIANT`: V0의 74.6 %에서 **88–97 %**로 오른다(INSUFFICIENT 1,234개의 **절반 이상**을 새로 부름; 다음 이유가 지배하므로: 광도 계급은 CMD가 이미 III인데 GSP-Phot Teff가 없음) | 범위 밖 |
| V2 | 색·밝기 맞춘 왜성 대조군 779개: `RED_GIANT` **1.0 % 이하**(V0 0.51 %에서 +0.5 %p 이하). 새로 부르는 것은 광도 계급이 III인 별뿐이라서 | 1.0 % 초과 |
| V3 | HOT_GIANT 27개 중 `RED_GIANT` **5개 이하**(V0 0) | 6개 이상 |
| V4 | SUBGIANT 152개 중 `RED_GIANT` 비율 증가 **15 %p 이하**(V0 47.4 %; 이 부류는 정답이 III가 아니므로 증가는 오염으로 센다) | 15 %p 초과 |
| V5 | Suh 8,876개: `RED_GIANT` **0개**(변화 없음; 이 행들은 광도 계급 III를 내는 입력이 없다) | 1개 이상 |
| V6 | 거친 벤치마크 Gaia 행(별·QSO·은하 8,782): 라벨이 바뀐 행 **0**(연기 시험과 같음; 이것은 이미 본 결과를 다시 적은 것이라 예측이 아니라 기록) | — |
| V7 | **정답 목록 453개를 한 번**(생산에 가까운 (P) 구성, 스위치 켬): `LUM_III_TEFF_MISSING` 82개 중 **90 % 이상**(74개 이상)이 `RED_GIANT`으로 바뀌어 전체 `RED_GIANT` 비율이 RGB 82.8 % → **96 % 이상**, AGB 76.0 % → **92 % 이상**; 색이 모든 천체에 있어 (BP−RP)₀ < 0.33 인 것은 없음(D9: 모두 1.0 이상) | 어느 쪽이든 미달 |
| V8 | 정답 목록에서 **새로 `RED_GIANT`이 아닌 라벨**로 가는 천체(RED_GIANT → 다른 라벨)는 **0개**(변형은 UNKNOWN을 부르기만 한다) | 1개 이상 |
| V9 | RGB/AGB를 가르는 근거는 이 변형에도 없다: 변형 뒤에도 `RGB`/`AGB` 라벨은 **0개**(전부 `RED_GIANT`) | 1개 이상 |

**이 측정이 정하지 않는 것.** `RED_GIANT` 호출이 맞는 것이지(APOGEE III·Teff < 5500 K가 정답이라는 점에서) RGB/AGB 구분이 아니다. 정답 목록의 AGB는 조기 AGB 후보이고 약 24 %가 RGB일 것으로 저자들이 예상한다(`LITERATURE_GIANTS` 1.4)라서 RGB/AGB 정답은 상한이 없다. 문턱(5500 K)과 색 구간은 새로 정한 것이 없고 코드의 `GIANT_TEFF_MAX`와 문헌의 보정 구간이다.

## `teff_colour` 첫 측정을 본 뒤의 두 번째 예측 (측정 전에 씀; 첫 측정 V1–V5는 이미 봤다)

**이미 본 것(공개): 보정 표본에서 `teff_colour`(가림 보정 없음)의 결과(스위치 없는 V0와 비교).** APOGEE RG 4,854개 중 `RED_GIANT` 74.6 % → **87.3 %**(새로 부른 616개); 왜성 전체 2,910개 중 7 → 22개, **색·밝기를 맞춘 왜성 779개 중 4 → 12개(0.51 % → 1.54 %)**; HOT_GIANT 0 → 0; SUBGIANT 47.4 % → 55.3 %; **Suh AGB_C 3,575개 중 0 → 1,417개, AGB_O 5,301개 중 0 → 34개**. 새로 `RED_GIANT`이 된 왜성 15개는 APOGEE Teff 9,000–20,000 K(중앙값 10,400 K)의 **뜨겁고 가려진 별**이고 그중 12개가 |b| < 5°다(`truth_apogee_teff`로 확인). 원인은 이 보정 행에 소광 열이 없어(`std_ebv`, GSP-Phot `ebpminrp` 없음) (BP−RP)₀가 **가림 보정 없는 관측 색**이라 가려진 뜨거운 별이 붉게 보이고 Teff가 낮게 추정되는 것이다(`subclass._bprp0`가 `"not dereddened"`를 돌려주는 경우). V1(88 % 이상), V2(1.0 % 이하), V5(Suh 0)는 틀렸다(V1은 87.3 %로 0.7 %p 모자람).

**원인에 대한 조치(측정 전에 정함).**
* 토큰 `teff_colour`(가림 보정 없음)는 그대로 둔다(측정한 것). **새 토큰 `teff_colour_guarded`**: 색이 **가림 보정된 경우**(GSP-Phot E(BP−RP) 또는 SFD E(B−V)) 또는 **|b| ≥ 10°**일 때만 색으로 Teff를 낸다(`TEFF_COLOUR_MIN_ABSB = 10°`; 근거: 먼지층 눈금 높이 188 pc, |b| < 10°에서는 SFD E(B−V)가 0.3 이상까지 가므로 BP−RP가 0.4 mag 이상 틀릴 수 있다; 10°는 첫 측정에서 오염 15개 중 13개가 |b| < 10°였다는 것을 보고 정한 **보정 표본 기반 값**이다). 위도를 모르면(ra, dec 없음) 쓰지 않는다.
* 가림 보정이 있는 경우를 시험하려고 APOGEE 7,943개에 IRSA 먼지 서비스의 SFD E(B−V)(`refPixelValueSFD`; 파이프라인의 `std_ebv`와 같은 양)를 붙였다(`add_extinction.py`, `calibration/apogee_sfd_ebv.csv.gz`). Suh 행에는 붙이지 않았다.

| # | 예측 | 틀리는 조건 |
|---|---|---|
| G1 | 가림 보정 **없는** 행, `teff_colour_guarded`: 색·밝기 맞춘 왜성 779개 중 `RED_GIANT` **7개 이하**(V0 4개; 가려진 별 12개 중 |b| < 10°인 11–13개가 빠짐) | 8개 이상 |
| G2 | 같은 행에서 RG `RED_GIANT` 비율 **80–84 %**(87.3 %에서 |b| < 10°의 새로 부른 약 275개, 5.7 %p가 빠짐) | 범위 밖 |
| G3 | **SFD E(B−V)를 붙인** 행(V0e, 스위치 없음)에서 RG 비율은 V0 74.6 %와 **±3 %p 안**(가림 보정은 CMD 길의 색·등급도 바꾼다) | 3 %p 초과 |
| G4 | SFD E(B−V)를 붙이고 `teff_colour`(가드 없음): 색·밝기 맞춘 왜성의 `RED_GIANT`는 V0e의 **+0.4 %p 이하**(가려진 뜨거운 별이 가림 보정으로 푸르러진다) | +0.4 %p 초과 |
| G5 | 같은 조건에서 RG `RED_GIANT` 비율 **85–92 %** | 범위 밖 |
| G6 | `teff_colour_guarded`와 `teff_colour`는 SFD E(B−V)가 붙은 행에서 **같은 라벨**(가림 보정이 있으면 가드가 통과하므로) | 다른 행이 1개라도 있음 |
| G7 | Suh AGB_C·AGB_O의 새 `RED_GIANT`(가림 보정 없음; 위도 가드로 일부 빠짐): 가드 있는 쪽이 가드 없는 쪽(1,451개)의 **40 % 이하** (Suh는 대부분 |b| < 5°) | 40 % 초과 |
