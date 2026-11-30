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
