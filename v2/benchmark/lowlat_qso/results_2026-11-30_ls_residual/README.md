# results_2026-11-30_ls_residual: `surveys2` 뒤에도 남는 QSO 라벨, 저위도 Legacy Surveys 원뿔의 천체별 해부 (과제 어, 2.62.16)

측정만 했고 변형(스위치·문턱)은 만들지 않았다. 예측은 측정 전에 `../PREDICTIONS_LS_RESIDUAL_2026-11-30.md`(커밋 1798464)에 적었다. 도구: `../dissect_ls_cones.py`, `../mask_ls_bands.py`, `../ls_band_coverage_sky.py`.

**대상.** 계획 세션의 335 deg⁻²는 확인 세트의 값(19원뿔, 50개)이다. 지시가 "보정 영역의 LS 원뿔 것만"이라 보정 세트의 같은 양을 열었다: Legacy Surveys DR10 행이 있는 보정 원뿔 16개(0.1257 deg²), `surveys2` 뒤 표본 퀘이사가 아닌 QSO 라벨 **46개 = 366 deg⁻²**. 이 46개는 14개 원뿔에 있다(나머지 LS 원뿔 2개는 거짓 라벨이 0개). 확인 세트는 열지 않았다.

**재현.** 14개 원뿔을 이 컨테이너에서 다시 모으고(`V2_SKIP_COLLECTORS=blind`, 3′ 원뿔) 같은 원자료를 기본 스위치와 `V2_LOWLAT_QSO=surveys2`로 분류했다. 표본 퀘이사가 아닌 QSO 라벨은 영역마다 **커밋된 값과 정확히 같다**: base 99개, `surveys2` 46개(`cones/reproduction.csv`, 14개 영역 모두). 그래서 아래의 천체별 읽기는 커밋된 라벨에 대한 것이다.

## 한 줄 결론

**원인은 위도도 "깊은 LS"도 아니고, DR10 행의 광학 밴드가 빠진 것이다.** 남은 46개의 31개(67 %)가 **z 밴드와 WISE 강제측광만 가진 LS 행**(g, r, i 플럭스가 0)이고, 이런 행은 이 원뿔들의 LS 행 11,667개 중 2,989개(26 %)다. 위도 |b| > 45°의 무작위 24개 원뿔의 LS 행 25,363개에는 하나도 없다.

## 1. 발견

**1.1 z-only 행이 라벨의 대부분을 만든다** (`cones/by_band_coverage.csv`; LS 행 단위, 1000행당 `surveys2` 라벨):

| LS 행의 광학 밴드 | LS 행 | base 라벨 | `surveys2` 라벨 | `surveys2` 1000행당 |
|---|---:|---:|---:|---:|
| **z만** | 2,989 | 64 | **31** | **10.4** |
| g, r, i, z | 2,777 | 9 | 7 | 2.5 |
| g, r, z | 1,738 | 7 | 4 | 2.3 |
| i, z | 1,660 | 11 | 1 | 0.6 |
| r, z | 1,069 | 0 | 0 | 0 |
| g, r | 888 | 1 | 1 | 1.1 |
| i | 524 | 1 | 1 | 1.9 |
| 나머지(g, gri, gz) | 22 | 1 | 1 | |

(g, r, z를 가진 행: 4,515행에서 11개, 2.4 / 1000. z-only는 그것의 **4.3배**.) z-only 행 가운데 WISE 색(z−W1, W1−W2)이 있는 것은 1,295개뿐이고 나머지 1,694개는 W1 측광이 없어 색 kNN이 아무것도 못 낸다. 라벨 31개는 모두 색이 있는 1,295개 안에 있다(2.4 %). 이 행들의 LS `release`는 10000(DR10 새 DECam 자료)이고 g, r, i의 플럭스·역분산·관측 횟수(`nobs`)가 0이다.

**1.2 같은 천체에서 밴드만 지우면 라벨이 늘어난다** (`mask_test/mask_test.csv`; 전부 g, r, z(i) 밴드가 있는 원뿔 5개, 5,813개 천체의 같은 원자료): LS 행의 g, r, i 열(플럭스, 역분산, `nobs`, `fiberflux_r`, `fracflux_g/r`)을 진짜 z-only 행처럼 0으로 만들면

| | base | `surveys2` |
|---|---:|---:|
| 원래 | 15 | 10 (1.7 / 1000 천체) |
| g, r, i를 지움 | **165** | **57** (9.8 / 1000 천체) |

`surveys2` 57개 중 **55개는 등급 사전이 없다**(`prior_qso_magnitude` = 1: r 등급이 없어서). 지운 뒤의 라벨 밀도 9.8 / 1000은 실제 z-only 행의 10.4 / 1000과 같다. 같은 하늘, 같은 천체, 같은 위도에서 바뀐 것은 밴드뿐이므로 효과는 밴드 부재가 만든다.

**1.3 파이프라인 안에서 무슨 일이 일어나나** (`cones/objects.csv`, `cones/summary_by_voters.csv`, `cones/magnitude_prior_by_coverage.csv`):
* QSO에 표를 던진 규칙: `LS-CKNN-001`(LS 색 kNN)이 **45 / 46**에, 그것만 있는 것이 **30개**. `LS-GBM-001` 9개, `PS1-CKNN-001` 9개, `WISE-AGN-R90-001` 8개, `DSC-001` 5개, `AST-EXT-002` 4개. 색 kNN(`color_knn.py`)은 가진 색이 2개 이상이면(`MIN_COLORS = 2`) **있는 색만으로** 이웃을 찾으므로 z-only 행은 (z−W1, W1−W2) 두 색의 평면에서 판정된다.
* 어두운 QSO의 등급 사전(`qso_options.magnitude_prior`, 실제 하늘의 r 구간별 QSO 비율)은 r 등급이 없으면 **1.0**(억제 없음)이다. 남은 46개 중 **33개(72 %)**가 1.0이다(z-only 31개 중 26개). z-only 행 2,989개의 52 %(1,546개)에 등급 사전이 없고, `p_qso ≥ 0.5`인 행은 68개(2.3 %)로 g, r, z 행의 21개(0.5 %)의 4.9배다.
* 색 평면 위치(`cones/by_colour_plane.csv`; **LS 색은 AB 등급**이고 Stern의 W1−W2 ≥ 0.8은 Vega라 같은 숫자가 아니다: AB W1−W2 ≈ Vega − 0.64): z-only 라벨 31개 중 27개가 LS AB W1−W2 < 0.3(≈ Vega 0.94 미만), 1개만 ≥ 0.8이다.

**1.4 z-only 행은 DR10 지도의 성질이다** (`sky_coverage/`): 위도 |b| > 45°, Dec −60 ~ +30°의 무작위 24개 원뿔(3′, 25,363개 LS 행)의 밴드 구성은 g, r, i, z 86.5 %, g, i, z 5.7 %, g, i 3.9 %, g, r, z 3.8 %, i 0.2 %이고 **z-only는 0개**(`ls_band_coverage_sky.py`, 시드 20261130). 부분 구성(`giz`, `gi`)은 고위도에도 있다. 그러므로 COSMOS(g, r, i, z 전부)는 이 문제를 보일 수 없다. 이 결과에서 "z-only 행은 DR10의 낮은 위도 지도 영역에 몰려 있다"는 말은 24개 원뿔 표본의 한도에서만 말할 수 있고, DR10의 z-only 영역 전체 지도는 만들지 않았다.

**정정·보충(2.62.22, 과제 커)**: ① 이 24개 원뿔 값(z-only 0)은 빈 칸을 "있음"으로 세던 규칙의 값이어서 다시 셌다. 원자료가 이 컨테이너에 남아 있어 고친 규칙(`flux_ivar > 0`이고 유한한 값만 "있음")으로 센 결과는 같다(25,363행; 빈 플럭스 칸이 한 칸도 없고 옛 규칙과 다른 행 0개, `../results_2026-11-30_ls_bands/sky_rows_recount/`). ② 그러나 **"고위도에 z-only가 없다"는 24개 원뿔의 말이다**: DR10 브릭 표 전체로는 |b| > 45°에도 z만 브릭이 26개(1.6 deg²) 있고, **r이 없는 브릭은 면적의 5.1 %(615 deg²), Tractor 천체의 3.4 %**다(`../results_2026-11-30_ls_bands/sky/pattern_by_latitude_south_and_north.csv`). ③ z-only 영역의 전체 지도는 이제 있다(`../results_2026-11-30_ls_bands/README.md` 1절). ④ 24개 고위도 원뿔을 끝까지 분류해 보니 라벨의 비율이 LS 행의 밴드 구성에 따라 크게 다르다(g r i z 1000행당 2.5, g r z 6.3, **g i z 44.5, g i 37.7**): z-only만이 아니라 **r이 없는 모든 행**이 문제다(`../results_2026-11-30_ls_bands/highlat24/by_ls_band_pattern.csv`).

**1.5 밴드가 다 있는 저위도 깊은 LS 행에는 과잉이 없다** (`cones/compare_cosmos.csv`; 같은 r 구간, LS r이 있는 행만 = 광학 밴드가 있는 행): 표본 퀘이사가 아닌 `surveys2` 라벨을 LS 천체 1000개당으로 보면 저위도 원뿔 1.0 / 5.9 / 1.2 / 1.5 / 0.56, 고위도 COSMOS 6.2 / 16.0 / 9.5 / 2.6 / 0.15(r < 20 / 20–21 / 21–22 / 22–23 / 23–24). 비는 0.17 / 0.37 / 0.13 / 0.58 / 3.7이고 23–24 구간은 1개의 라벨이다. COSMOS의 높은 비율은 진짜 퀘이사(Chandra 제1형 AGN)를 포함한다(`cones/truth_cosmos.csv`: 라벨 중 제1형의 비율 0.60–0.85, 오염의 상한 0.15–0.41).

**1.6 남은 46개는 어떤 천체들인가** (`cones/summary_by_ls_type.csv`, `summary_by_reading.csv`, `objects.csv`):
* LS 형태: `REX` 25개(54 %), `PSF` 20개(43 %), `DEV` 1개. z-only 31개는 `REX`가 다수.
* 고정한 읽기(예측 문서의 정의, 한 칸에만): 은하형(`REX`/`DEV`) 26개(57 %), AGN색(AllWISE W1−W2 ≥ 0.8) 11개(24 %), 점원형·판정 불가 9개(20 %), 별형(Gaia 시차·고유운동) **0개**, 분광 **0개**. 겹침을 허용하면 AllWISE W1−W2 ≥ 0.8(Vega)은 W1, W2가 있는 37개 중 20개(54 %).
* 분광: 14개 원뿔 전체에 SDSS 1개, DESI 3개, LAMOST 32개의 분광이 있고(`cones/spectra_counts.csv`) **남은 46개 중 분광이 있는 것은 없다**. 그래서 **이 라벨들이 진짜 퀘이사인지는 이 측정으로 판정할 수 없다**. 고위도 퀘이사 총 밀도 약 300 deg⁻²(r < 23)에서 0.1257 deg²의 기대는 약 38개이고 라벨은 46개다. 진짜 퀘이사가 한 개도 없다는 증거도, 다 진짜라는 증거도 없다.
* Gaia 행이 있는 것은 5개뿐, z 등급 중앙값 21.4(10–90 %: 20.3–22.1), 33 %가 z ≥ 21.5, E(B−V) 중앙값 0.06, |b| 중앙값 16.5°.
* 분포: 영역 3곳(`lq2_012` 12개, `lq3_003` 7개, `lq3_035` 6개)에 25개(54 %). 영역별 LS 행의 밴드 구성은 `cones/by_band_coverage_region.csv`에 있고 z-only 영역은 `lq2_012`, `lq3_003`, `lq3_020`, `lq3_035`, `lq3_036`(그리고 `lq3_004`의 6행, `lq3_016`의 314행)이다.

## 2. 예측 판정 (`../PREDICTIONS_LS_RESIDUAL_2026-11-30.md`)

| # | 예측 | 결과 |
|---|---|---|
| Q1 | LS 형태 PSF 60–85 % | **틀림**: PSF 43 %, REX 54 % |
| Q2 | LS r 중앙값 21.5–23.0, 70 % 이상이 r ≥ 21.5 | **전제가 틀림**: 46개 중 36개는 LS r이 **아예 없다**(z-only). r이 있는 10개의 값은 19.0–25.7; z 등급으로 보면 중앙값 21.4, ≥ 21.5가 33 % |
| Q3 | 물체당 라벨 비율의 비 0.5–3 (21–22, 22–23, 23–24) | **틀림**: 0.13 / 0.58 / 3.7 (LS r이 있는 행만; 라벨이 1–2개씩이라 구간별 비는 불안정) |
| Q4 | LS 천체 밀도 비 1.5–4 (r 21–24) | **틀림**: 0.97 / 0.69 / 0.40 (LS r이 있는 천체만이라 z-only 행이 빠진다) |
| Q5 | r < 24 라벨 밀도가 COSMOS `surveys2`(207 deg⁻²)의 1.5–3배 | **맞음**: 46개 / 0.1100 deg² = 418 deg⁻²(14개 원뿔), 366 deg⁻²(16개 원뿔)는 1.8–2.0배. 단 r이 없는 36개를 포함한 값 |
| Q6 | 분광이 있는 것 ≤ 10개, 그중 절반 이상이 QSO 아님 | 앞부분 **맞음**(0개), 뒷부분은 **검증 불가** |
| Q7 | 은하형 20–45 %, 별형 ≤ 10 %, AGN색 40–60 %, 점원형·판정 불가 ≥ 30 % | 은하형 **틀림**(57 %), 별형 **맞음**(0 %), AGN색 **틀림**(24 %; 겹침을 허용한 54 %는 정의가 달라 인정 안 함), 판정 불가 **틀림**(20 %) |
| Q8 | 결론 규칙(세 구간 모두 비 ≤ 3이면 "일반 + 증폭"), 예측은 "일반 + 증폭" | **틀림**: 규칙으로는 "판단 보류"이고, 진짜 원인(밴드 부재)은 예측의 틀(위도냐 깊이냐) 밖에 있었다 |

공통 원인: 나는 색 kNN의 "밀도를 모름"이라는 일반 기제만 생각했고 **LS 행의 밴드 구성**을 확인하지 않았다. 예측 전에 본 커밋된 표(카탈로그 목록, 투표 규칙)에 `LS-CKNN-001` 단독이 30개라는 힌트가 있었으나 "r이 있다"고 가정했다. 정직하게: 8개 중 맞음은 Q5와 Q6의 앞부분과 Q7의 별형뿐이다.

## 3. 한계

* 보정 세트(169개 영역에서 원뿔 3′, 정답은 중심 퀘이사 하나)의 14개 원뿔이고 영역 3곳이 라벨의 54 %를 가진다. 영역을 단위로 한 구간 추정은 하지 않았다(영역이 너무 적다).
* 이 라벨들이 진짜 퀘이사인지는 판정할 수 없다(분광 0개). "거짓"은 "표본 퀘이사가 아니다"의 뜻이다.
* 마스크 시험은 z-only 행이 가진 g, r, i 열의 0 값을 흉내 낸 것이고 DR10의 실제 z-only 천체의 색·형태가 같다는 보장은 아니다. 같은 천체에서 밴드만 바꾼 것이라 인과를 말하지만, z-only 행의 실제 천체 집단(더 어두운 천체)과 같은 양을 재는 것은 아니다. 그래도 라벨 밀도가 실제 z-only 행과 같다(9.8 대 10.4 / 1000).
* 고위도의 z-only 부재는 24개 원뿔 25,363행의 결과다(0건; 이 밀도로 한 점당 평균 1,057행이라 점이 몇 곳 더 있어도 z-only가 있을 수 있다). DR10 z-only 영역 지도는 만들지 않았다.
* COSMOS 쪽 r 구간 비교는 LS r이 있는 행(광학 밴드가 있는 행)만 쓰고 COSMOS 면적은 26 × π × 6′² = 0.817 deg²(가장자리 0.25′ 제외 시 약 8 % 작다)다.
* 변형은 제안하지 않았다.

## 재현

```
cd v2/benchmark/lowlat_qso
# per cone of cones/regions.csv: V2_SKIP_COLLECTORS=blind python v2/pipeline.py --ra RA --dec DEC --radius 3 --work ROOT/work/NAME
#                                 V2_LOWLAT_QSO=surveys2 python v2/pipeline.py --raw-dir ROOT/work/NAME/raw/<tag> --ra RA --dec DEC --radius 3 --work ROOT/work_s2/NAME
# spectra: python collect_spectra.py --regions cones/regions.csv --out ROOT/spectra --jobs 2
python dissect_ls_cones.py --root ROOT --regions cones/regions.csv --truth lowlat_truth.csv.gz \
    --committed results_2026-11-27b/calibration/qso_labelled_not_sample_by_variant.csv.gz --spectra ROOT/spectra --cosmos results_2026-11-30/inputs --out cones
python mask_ls_bands.py --root ROOT --regions cones/regions.csv --truth lowlat_truth.csv.gz --names lq3_001 lq3_007 lq3_013 lq3_029 lq3_039 --out mask_test
python ls_band_coverage_sky.py draw --n 24 --seed 20261130 --min-abs-b 45 --out sky_coverage/points.json
python ls_band_coverage_sky.py collect --points sky_coverage/points.json --work SKYWORK
python ls_band_coverage_sky.py tally --work SKYWORK --points sky_coverage/points.json --out sky_coverage
```
