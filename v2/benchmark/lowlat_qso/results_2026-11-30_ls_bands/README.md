# results_2026-11-30_ls_bands: 광학 밴드가 빠진 Legacy Surveys 행 (과제 커, 2.62.22)

예측은 변형을 재기 전에 `../PREDICTIONS_LS_BANDS_2026-11-30.md`(커밋 91f433d)에, 문헌은 `../LITERATURE_LS_BANDS_2026-11-30.md`에 있다. 도구: `../ls_dr10_band_map.py`(지도·표본 조회), `../ls_bands_variants.py`(변형을 저장된 원뿔에 돌림), `../ls_bands_coarse.py`(거친 벤치마크), 스위치 `V2_LS_BANDS`(`Preprocess/ls_bands.py`, 기본 꺼짐).

## 1. 하늘 범위 지도 (`sky/`)

입력: DR10 브릭 표 `survey-bricks-dr10-south.fits.gz`(366,912개 0.25° × 0.25° 브릭)와 DR9 북쪽 표 `survey-bricks-dr9-north.fits.gz`(`bricks_input.json`에 URL과 SHA-256). 브릭의 **패턴**은 `nexp_[griz] > 0`인 밴드의 집합이다. **읽은 열이 맞다는 확인**: 브릭 픽셀 히스토그램으로 센 밴드별 면적이 DR10 문서(`description` 쪽)의 "한 밴드라도 지나간 면적"과 같다.

| 밴드 | 이 표(deg²) | 문서(deg²) |
|---|---:|---:|
| g | 21,618 | 21,619 |
| r | 20,134 | 20,135 |
| i | 17,732 | 17,732 |
| z | 20,810 | 20,810 |

(`sky/area_covered_by_band.json`; 네 밴드가 다 있는 **브릭**은 15,696 deg²이고 문서의 "네 밴드 모두"(픽셀 단위) 15,342 deg²는 정의가 달라 같은 수가 아니다.)

**DR10 남쪽(Dec ≤ 32.4)의 패턴**(`sky/pattern_overall.csv`, `groups.csv`): g r i z **68.6 %**(면적), g r z(i 없음) 17.9 %, g i z 3.4 %, g i 3.3 %, i 1.8 %, g r i 1.3 %, **z만 1.03 %(235.6 deg², 브릭 3,776개)**, 광학 밴드 없음 1.0 %. **r이 없는 패턴 전체는 11.4 %(2,605 deg²)**이고 Tractor 천체의 9.1 %다(z만은 0.61 %, 1,730만 개). 북쪽 DR9(Dec > 32.4)는 g r z가 98.7 %, z만 0.07 %(`pattern_overall_north.csv`).
**어디에 있나**(`sky_map.png`, `pattern_by_absb.csv`, `pattern_by_dec_bin.csv`): 위도 |b| 10–20°에서 z만 12.1 %, r 없음 68.3 %, 네 밴드 6.2 %. |b| > 45°에서는 z만 0.0–0.03 %. z만 영역은 넓은 덩어리가 아니라 **DR10 지도의 가장자리와 은하면 띠**에 있다(지도의 빨간 점). r이 없는 큰 덩어리(주황)는 적경 0–60°, 적위 −35–0°의 넓은 지역과 마젤란 쪽이다.
**출처별(DECaLS / DES / DELVE) 지도는 만들지 못했다**: `release` 코드는 카메라와 필터 조합일 뿐 프로그램을 가르지 못한다(DR10 = 10000, DR10.1 = 10002 모두 DECam g r i z; `LITERATURE_LS_BANDS_2026-11-30.md` §1). 프로그램은 CCD 표(`survey-ccds-decam-dr10.fits.gz`, 1.2 GB)의 `propid`에서 나오는데 이번에는 받지 않았다.
DR10 문서에는 **밴드가 없는 천체의 `flux`, `flux_ivar`, `nobs`가 어떻게 저장되는지가 없다.** 이 컨테이너가 받은 DR10 행에서 직접 읽었다: 0, 0, 0(`results_2026-11-30_ls_residual/`의 z-only 행, `release` 10000).

## 2. 표본별 비율 (`samples/samples_by_pattern.csv`)

표본의 중심(영역 위치) 아래 브릭의 패턴(`ls_dr10_band_map.py lookup`; 3′ 원뿔도 한 브릭 안이 대부분이다).

| 표본 | 위치 | DR10 남쪽 | DR9 북쪽 | LS 밖 | 밴드가 다 있음 | r 없음 | z만 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 실사용(NGC 4522, COSMOS 2′) | 2 | 2 | 0 | 0 | 2 | 0 | 0 |
| 깊은 COSMOS 26 | 26 | 26 | 0 | 0 | 26 | 0 | 0 |
| 세트 A(독립 영역 200, 블라인드 원자료는 validation-data) | 200 | 145 | 13 | 42 | 120 | 8 (5.1 %) | 1 |
| 세트 B(`select_fields_b.py` 200) | 200 | 126 | 29 | 45 | 115 | 19 (12.3 %) | 1 |
| 세트 C(`fields_c.csv` 60, 잠금) | 60 | 39 | 6 | 15 | 32 | 0 | 0 |
| **저위도 보정 169** | 169 | 13 | 5 | 151 | 3 | **9 (50 %)** | **4 (22 %)** |
| **저위도 확인 140** | 140 | 17 | 3 | 120 | 4 | **10 (50 %)** | **8 (40 %)** |
| 거친 벤치마크(SDSS·DESI 정답 9,999) | 9,999 | 9,429 | 570 | 0 | 8,505 | 18 (0.18 %) | 0 |

(은하면 실사용 1′ 영역은 좌표를 저장소에서 찾지 못해 넣지 못했다. 나머지 `none`·`other` 열은 `samples_by_pattern.csv`에 있다. 저위도 169와 140은 대부분(151 / 120)이 LS 밖 — LS 행이 아예 없는 하늘이다.)
**읽는 법**: z만과 r 없음은 저위도 원뿔과 일부 세트 B에 몰려 있고, 깊은 COSMOS, 세트 C, 거친 벤치마크에는 없다. 그래서 거친 벤치마크와 COSMOS는 이 문제를 보일 수 없다(어의 결론과 같다). 행 단위로 본 거친 벤치마크: LS 행 9,946개 중 z만 0개, g r i z 7,514, g r z 2,128, 광학 플럭스가 모두 비어 있는 행 260.

## 3. g·r·i 플럭스 0의 전수 (`flux_zero_audit.csv`)

**플럭스 0을 측정값으로 쓰는 곳은 없다.** 18개 사용처(수집기, 등급 변환, 특징 추출, GBM, 색 kNN, 등급 사전, 형태 규칙, 융합 특징, 연관의 밝기 순서, 보조 함수)를 읽고, 밴드가 없는 천체의 파생 열을 실제 z-only 원뿔 `lq2_012`(563개 z-only 행)에서 확인했다: `std_mag__ls_g/r/i`, 오차, `ls_r_mag`, `ls_g_r_color`, `ls_r_z_color`, `ls_zw1_excess`는 **563개 모두 NaN**이고 0이나 무한대가 아니다. 원자료 열(`flux_g/r/i`, `flux_ivar_*`, `nobs_*`, `fiberflux_r`, `fracflux_*`)만 0이고 그것은 입력 복사본이다. LS-GBM은 g r z가 관측되고 r z가 검출된 행에만 증거를 준다(2.55.0)라서 z-only 행은 트리에 닿지 않는다.
**버그가 아니라 설계의 틈 네 개**(근거가 모자라면 보호 장치가 중립으로 돌아간다):
* **G1** 색 kNN은 가진 색이 둘 이상이면 있는 색만으로 이웃을 센다(`MIN_COLORS = 2`). z만 행은 (z−W1, W1−W2) 두 적외선 색으로 판정된다. 참조 집합은 DESI 표적(이미 grzW1W2로 고른 천체)이다.
* **G2** 등급 사전은 r이 없으면 1.0(억제 없음)이다(`qso_options.r_mag`, `faint_class_prior.r_magnitude`).
* **G3** 2.55.0의 z-only 문(`detection_quality.flag_ls_z_only`)은 r이 **관측되고** 검출되지 않은 행만 잡는다(`flux_ivar_r > 0`). r이 **관측되지 않은** 행, 그리고 AllWISE도 보는 행은 잡지 않는다.
* **G4** 저위도 `surveys2`의 탐사 수는 카탈로그 이름만 센다. LS(z만) + AllWISE는 2개 탐사지만 W1·W2는 같은 WISE 영상이다.

## 4. 변형의 측정

**약어**: ko = `knn_optical`, ki = `knn_imaged`, kr = `knn_robserved`(post hoc: g, i, z 행처럼 r만 없는 행도), pz = `prior_z`, pzq = `prior_z_qso`(post hoc: pz에서 QSO 사전의 r만), zi = `zonly_independent`. `+s2`는 `V2_LOWLAT_QSO=surveys2`를 같이 켠 것. "바뀐 천체"는 스위치 없는 기본과 1차 라벨이 다른 천체 수. 모든 표는 같은 디렉터리 안 CSV(`variants_total_*.csv`, `variants_by_cone_*.csv`)에서 왔다. 기본값은 어디서도 바꾸지 않았다.

**post hoc로 만든 것**(측정을 본 뒤): 처음 변형 4개(ko, ki, pz, zi)와 묶음 all3의 측정에서 (a) pz가 별/은하 사전도 건드려 STAR → GALAXY 194개를 만든다는 것(표 4.2의 `pz_sg`: QSO 라벨은 그대로 99인데 369개가 바뀜), (b) ki가 g i z 행(r만 없음)을 놓친다는 것을 보고 pzq와 kr을 추가했다. 확인 세트에 쓸 후보(ki_pz, all3, ki_pzq, kr_pzq)는 확인 원뿔을 분류하기 **전에** 정했다(커밋 fe76aab).

### 4.1 짝 마스크 시험 (밴드가 다 있는 원뿔 5개, 5,643개 독립 천체(재세기 전 5,813); g, r, i를 지움)

| 변형 | 지우지 않음: QSO 라벨(표본 퀘이사 제외) 기본 / `+s2` | 지움: 기본 / `+s2` | 지움: 바뀐 천체 | 지움: 잃은 / 얻은 QSO |
|---|---:|---:|---:|---:|
| 스위치 없음 | 15 / 10 | **165 / 57** | 0 | 0 / 0 |
| ko | 14 / 10 | 47 / 44 | 314 | 124 / 6 |
| ki (= ko, 지운 행에서) | 15 / 10 | 47 / 44 | 314 | 124 / 6 |
| pz | 15 / 10 | 21 / 20 | 1,605 | 144 / 0 |
| zi | 15 / 10 | 23 / 9 | 2,094 | 142 / 0 |
| all3 | 15 / 10 | 10 / 9 | 2,332 | 157 / 2 |
| ki + zi | 15 / 10 | 13 / 10 | 2,189 | 154 / 2 |
| ki + pz | 15 / 10 | 11 / 10 | 1,611 | 156 / 2 |
| pz + zi | 15 / 10 | 15 / 8 | 2,322 | 150 / 0 |
| **ki + pzq** | 15 / 10 | **11 / 10** | 452 | 156 / 2 |
| kr + pzq | 15 / 10 | 11 / 10 | 452 | 156 / 2 |
| kr | 15 / 10 | 47 / 44 | 314 | 124 / 6 |

지우지 않은 상태에서 바뀐 천체: ko 5, ki 0, pz 2, zi 1, all3 1, ki + pz 2, ki + pzq 1, kr + pzq 1(`variants_total_unmasked*.csv`); 표본 퀘이사 5개는 모든 변형에서 5개 다 QSO로 남는다.
**읽는 법**: 마스크는 QSO 라벨을 165로 늘리고(어), 색 kNN을 막는 것(ki, ko, kr)은 47에서 멈추며(kNN을 막아도 다른 증거가 QSO를 남긴다 — 어디서 남는지는 측정하지 않았다), pz 21과 zi 23과 모든 쌍은 30 이하를 통과하고, ki + pzq는 11(`+s2`로 10)이다. 표본 퀘이사 5개는 모든 변형에서 남는다. 변형을 가르는 것은 마스크 시험이 아니라 아래 실제 행(4.2)이다.

### 4.2 저위도 보정 LS 원뿔 14개 (15,186개 독립 천체(재세기 전 15,719), 표본 퀘이사 14개)

| 변형 | QSO 라벨 기본 / `+s2` | 표본 퀘이사 QSO(기본) | 바뀐 천체(기본) | 잃은 / 얻은 QSO |
|---|---:|---:|---:|---:|
| 스위치 없음 | 99 / **46** | 14 / 14 | 0 | 0 / 0 |
| ko | 39 / 30 | 13 / 14 | 195 | 63 / 2 |
| ki | 51 / 31 | 14 / 14 | 159 | 49 / 1 |
| kr | 39 / 29 | 13 / 14 | 189 | 62 / 1 |
| pz | 36 / 26 | 14 / 14 | 418 | 63 / 0 |
| pz_sg (pz의 별/은하 사전 부분) | 99 / 46 | 14 / 14 | 369 | 0 / 0 |
| pz_qso (= pzq) | 36 / 26 | 14 / 14 | 140 | 63 / 0 |
| zi | 51 / **24** | 14 / 14 | 965 | 48 / 0 |
| all3 | 27 / 17 | 14 / 14 | 1,136 | 72 / 0 |
| ki + zi | 39 / 19 | 14 / 14 | 1,034 | 60 / 0 |
| ki + pz | 27 / 17 | 14 / 14 | 400 | 72 / 0 |
| pz + zi | 35 / 22 | 14 / 14 | 1,129 | 64 / 0 |
| **ki + pzq** | 27 / **17** | 14 / 14 | **215** | 72 / 0 |
| kr + pzq | 27 / 17 | 13 / 14 | 225 | 73 / 0 |

(`+s2`의 표본 퀘이사는 모두 14/14, ko는 13/14. 클래스 전이는 `class_transitions_cal14.csv`: all3은 STAR → UNKNOWN 936개가 가장 크다. ki 단독은 같은 전이가 4개뿐이므로 936개는 zi에서 온 것으로 **추정**한다(zi 단독의 전이 표는 안 만들었다; zi가 z-only 행 전체를 UNKNOWN으로 두는 코드와 일치). ki는 UNKNOWN → STAR 57, QSO → STAR 33이고, pz는 STAR → GALAXY 194, UNKNOWN → GALAXY 97이다.)
**남은 라벨**(ki + pzq + `surveys2`, 17개; `remaining_labels_ki_pzq_s2.csv`): `bands` 열로 g r z가 11개(그중 `AllWISE|Legacy Surveys`만 보는 것 5개), z만 4개(모두 Pan-STARRS1 짝이 있어 zi도 안 걸렸을 것), i만 1개, g r 1개다. 즉 이 변형이 줄이는 것은 "광학 밴드가 없는 행"의 라벨이고 **밴드가 있는 행의 QSO 라벨(11개)은 이 과제의 범위 밖**이다.

### 4.3 사전에 정한 선택 규칙의 적용 (보정 14개와 거친 벤치마크와 COSMOS 9개만으로)

규칙: (i) 밴드가 다 있는 천체(COSMOS, 거친 벤치마크)의 1차 라벨이 **0개** 바뀐다, (ii) 마스크 상태 기본 라벨 ≤ 30, (iii) 보정 `+s2` 남는 라벨 ≤ 23이고 표본 퀘이사를 하나 넘게 잃지 않는다. 가장 작은 묶음을 쓴다.

* (i): COSMOS 1–9번 영역(83,782개 독립 천체(재세기 전 86,143))에서 all3, kr, **ki + pzq**는 바뀐 천체 **0**(ki, pz, zi 단독은 따로 안 돌렸다: all3이 셋을 다 켠 것이고 바뀐 것이 0이다), ko는 10(QSO 7개를 잃음)이라 탈락. 거친 벤치마크 테스트 분할 1,991개: ko, ki, pz, zi, all3 모두 **0**(`coarse_changes.csv`).
* (ii): ko, ki, kr(47)은 탈락. pz(21), zi(23)와 모든 쌍은 통과.
* (iii): 단독 변형은 모두 탈락(zi 24가 가장 가깝다). 쌍 중 **ki + zi 19, ki + pz 17, pz + zi 22, ki + pzq 17**이 통과한다.
* 통과한 쌍 중 최소 선택은 사전 규칙만으로는 하나로 정해지지 않아서 **바뀐 천체가 가장 적은 쌍**(ki + pzq 215; ki + pz 400; ki + zi 1,034; pz + zi 1,129)을 고른 것은 **post hoc 타이브레이크**다. zi가 들어간 쌍은 z-only 행 전체(별 포함)를 UNKNOWN으로 두어 바뀐 천체가 5배 많다.

### 4.4 확인 LS 원뿔 20개 (한 번만 열었다; 20,161개 독립 천체(재세기 전 21,159), 표본 퀘이사 21개)

| 변형 | QSO 라벨 기본 / `+s2` | 표본 퀘이사 QSO(기본) | 바뀐 천체 | 잃은 QSO 기본 / `+s2` |
|---|---:|---:|---:|---:|
| 스위치 없음 | 122 / **51** | 19 / 21 | 0 | 0 / 0 |
| ki + pz | 30 / 15 | 18 / 21 | 562 | 93 / 37 |
| all3 | 30 / 15 | 18 / 21 | 1,668 | 93 / 37 |
| **ki + pzq** | **30 / 15** | 18 / 21 | **295** | 93 / 37 |
| kr + pzq | 30 / 15 | 18 / 21 | 296 | 93 / 37 |

확인에서도 라벨은 122 → 30(`+s2` 51 → 15)로 줄었다(보정 99 → 27, 46 → 17과 같은 방향; 3.7–4.1배). 표본 퀘이사는 19 → 18로 **하나를 잃었다(`lqc3_031`)**: 규칙의 허용치(≤ 1)와 같다. 그 원뿔에서는 천체 42개가 바뀌고 QSO 12개(표본 퀘이사 1개 포함)가 사라진다. 원뿔 20개 중 **11개는 한 천체도 안 바뀌고**(lqc2_010, 014, lqc3_000, 001, 013, 014, 015, 016, 017, 021, 027), 변화는 나머지 9개(lqc2_023 49, 027 65, 037 3, lqc3_004 46, 005 7, 018 67, 029 2, 031 42, 033 14개)에 있다(`confirmation/variants_by_cone_conf20.csv`). 표본 퀘이사 21개 중 기본이 QSO로 두는 것은 19개이고(lqc3_005, 029의 표본 퀘이사는 기본에서도 QSO가 아니다), ki + pzq는 그중 lqc3_031의 것을 잃는다.

### 4.5 고위도 24개 원뿔과 거친 벤치마크

* **고위도 |b| > 45° 무작위 24개 원뿔**(27,911개 독립 천체(재세기 전 28,558); 표본 퀘이사 없음): ki와 zi는 **0개** 바꾼다(고위도에는 z-only가 없어서, 4.6). pz는 **1,142개**를 바꾸고 QSO 라벨 170 → 112(재세기 전 171 → 113; 58개 소멸. ki + pzq와 같은 수이고, 바뀐 천체 수 차이 950개는 별/은하 사전 부분이다 — 보정에서 `pz_sg`가 QSO 라벨을 0개 바꾸고 369개를 바꾼 것과 같은 모양), ki + pzq는 192개를 바꾸고 170 → 112(171 → 113). ko는 69개(QSO 47개 소멸, 4개 새로 생김; 라벨 127(128)). pz가 바꾸는 행은 **전부 r이 없는 패턴**이다(`highlat24/by_ls_band_pattern.csv`): g r i z 21,898행(재세기 전 21,932)은 **0개** 바뀐다(ko는 g r i z 행 8개를 바꾼다 — 그래서 ko를 탈락시킨 이유가 고위도에서도 보인다). g i z 행 1,437개(5.7 %)가 QSO 라벨 64개(천체 1,000개당 44.5개)를 만들고 pz는 그것을 6개로 줄인다; 같은 표에서 g r i z 행은 1,000개당 2.5개다. g i 행(982개)은 1,000개당 37.7개(37개)이고 변하지 않는다(z가 없어서 pz가 읽을 값이 없다).
* **거친 SDSS/DESI 벤치마크**(테스트 분할 1,991개): ko, ki, pz, zi, all3 모두 **0개** 바뀐다(`coarse_changes.csv`). 이 벤치마크에는 r 없는 브릭의 천체가 18 / 9,999개뿐이라(2절) 이 문제를 시험할 수 없다는 어의 결론과 같다.

### 4.6 문제는 "z-only"만이 아니라 "r이 없는 행" 전체다 (검토 정정에 대한 답)

* 고위도 24개 원뿔의 `flux_ivar > 0` 규칙으로 센 값은 옛 규칙과 같다(`sky_rows_recount/`): g r i z 86.5 %, g i z 5.7 %, g i 3.9 %, g r z 3.8 %, i 0.2 %. **z-only 행은 24개 표본에 0개**인데, 브릭 표로는 |b| > 45°에도 z-only 브릭 26개(1.6 deg², 0.013 %)가 있고 r이 없는 브릭은 5.1 %(615 deg²)다. 즉 "고위도에 z-only 없음"은 **표본 24개에 대한 말**이고, 전체 하늘의 결함은 **r이 없는 행**(g i z, g i, i)이 어디서나 있다는 것이다: r이 없으면 색 kNN의 광학 색 둘(g−r, r−z)이 모두 NaN이 되어 z−W1과 W1−W2 두 색만 남고(`MIN_COLORS = 2`는 통과), 등급 사전은 1.0이 된다(G1, G2).
* 그 행들의 QSO 라벨 비율이 g r i z 행보다 15–20배 높다(44.5 및 37.7 / 2.5 per 1,000). 고위도 24개 원뿔에는 정답이 없어서(표본 퀘이사 0개) **그 라벨이 거짓이라는 증거는 아니다**(r 없는 행이 어두운 퀘이사를 더 많이 담았을 가능성이 남는다). 증거는 저위도 보정·확인에서 나온다: 표본 퀘이사 35개(보정 14 + 확인 21) 중 ki + pzq가 잃는 것은 1개이고 라벨 수는 3.7–4.1배 줄어든다. 고위도 무작위 표본에서 이 "라벨 줄이기"가 거짓 제거인지는 **알 수 없다**.

### 4.7 예측 채점 (`../PREDICTIONS_LS_BANDS_2026-11-30.md`, 측정 전 커밋 91f433d)

| # | 예측 | 결과 | 채점 |
|---|---|---|---|
| L1 | 마스크 기본: ki = ko, 15–60 | 47 = 47 | **맞음** |
| L2 | pz 80–140 | 21 | 틀림(예측보다 훨씬 적음) |
| L3 | zi 70–130 | 23 | 틀림(예측보다 훨씬 적음) |
| L4 | all3 ≤ 40 | 10 | 맞음 |
| L5 | 지우지 않으면 ki, pz, zi, all3은 15 그대로, ko ≤ 15 | 15, 15, 15, 15; ko 14 | 맞음(라벨 수 기준. 천체는 pz 2, zi 1개 바뀜) |
| L6 | 보정 `+s2`: ki ≤ 23, zi ≤ 30, pz 30–46, all3 ≤ 15 | 31, 24, 26, 17 | **틀림** 4개 중 1개(zi)만 맞음 |
| L7 | 표본 퀘이사 잃는 것 ≤ 1 | ko 1, 나머지 0 | 맞음 |
| L8 | COSMOS: ki, pz, zi 0개 바뀜; ko는 50–3,000개 바뀌고 Chandra 제1형 재현 −5 % | all3 0, kr 0, ki + pzq 0(1–9번 영역) / ko 10(QSO 7개 소멸); Chandra 재현율은 다시 안 쟀다 | 앞부분 맞음(all3으로 확인), ko 부분 **틀림** |
| L9 | 거친 벤치마크: ki, pz, zi ≤ 5개, ko는 더 많음 | 모두 0 | 앞부분 맞음, ko 부분 틀림 |
| L10 | 가장 작은 묶음은 ki 단독이 아니고 zi와 함께 | ki 단독은 탈락(맞음). 통과한 쌍 4개 중 zi 쌍은 2개; 채택한 것은 ki + pzq | 일부 맞음, "zi와 함께"는 **틀림**(바뀐 천체 수 때문에 zi 없는 쌍을 고름) |

**예측이 틀린 곳이 알려 준 것**: (L2, L3) 마스크 상태에서 pz와 zi가 예측보다 훨씬 잘 들었는데(21, 23) 실제 보정 행에서는 `+s2` 뒤 26과 24로 불충분했다(문턱 23). **원인은 측정하지 않았다**. 가설: 마스크 시험은 모든 행의 g, r, i를 같은 방식으로 지워서 행의 모양이 단순하지만 실제 보정 행은 카탈로그 조합(AllWISE만 / PS1·SDSS 있음)이 섞여 있다. (L6) kNN을 막아도 라벨이 많이 남는다는 점은 마스크(165 → 47)와 보정(`+s2` 31) 둘 다 같다 — 예측은 그 정도를 낮게 봤다.

## Codex review before the merge (2.62.22): what changed in the tools, and which committed tables predate it

1. **`samples/samples_by_pattern.csv`, column `other`**: `none` is a pattern without r, so it is already in `no_r`; the tool subtracted it a second time. Regenerated from `samples_positions.csv.gz` with the fixed rule (no other column changes): set A 6 → 8, set B 1 → 3, low-latitude calibration 0 → 3, confirmation 1 → 3.
2. **Variant tables (`calibration/`, `confirmation/`, `mask_test/`, `highlat24/`, `cosmos9/`)**: `ls_bands_variants.py tables` counted every row of `classified_objects.csv`, also the components grouped under a parent (`parent_object_id`). The tool now counts the top-level objects only, as `dissect_ls_cones.top_level`, `score_lowlat_qso.score_regions` and `faint_cost.py` do. **The committed tables were counted before this fix**: the classified outputs of the cones are not in the repository, so they are not recounted here. The numbers quoted from them (for example 46 → 17, 51 → 15) are counts over all rows. A recount with the fixed tool is open for the work session.
3. **`prior_z` / `prior_z_sg` in the faint star / galaxy prior**: `faint_class_prior.r_magnitude` gave the z stand-in also to an object that Gaia, PS1 or SDSS measures, against the switch's own description. It now keeps such an object without r (a neutral prior), as without the switch. The tables of `prior_z`, `prior_z_sg` and `all3` were measured before this fix. The candidate's `prior_z_qso` uses `qso_options.r_mag`, which already looked at every survey, so it is not affected.
4. **`ls_bands_coarse.py`** read `rule_baseline_<split>_predictions.csv`, but the evaluator writes `rule_baseline_test_predictions.csv` for every split. The committed `coarse_changes.csv` used the default split (test), so it is not affected.

### 4.8 독립 천체만 다시 센 값 (검토 세션의 정정, 2.62.25)
검토 세션이 `ls_bands_variants.py tables`가 부모에 묶인 성분 행(`parent_object_id`가 있는 행)도 천체로 센 것을 찾았다. 고친 도구(`dissect_ls_cones.top_level`)로 이 절의 모든 표를 같은 원뿔 분류 출력에서 다시 셌다(`recount_old_vs_new.csv`; 125개 표 행). 결과:
* **분모(독립 천체 수)만 줄었다**: 마스크 5개 원뿔 5,813 → 5,643, 보정 14개 15,719 → 15,186, 확인 20개 21,159 → 20,161, 고위도 24개 28,558 → 27,911, COSMOS 1–9번 86,143 → 83,782.
* **QSO 라벨 수와 바뀐 천체 수는 보정·확인·마스크의 모든 표에서 그대로다**(예: 보정 후보 `surveys2` 뒤 46 → 17, 확인 51 → 15, 마스크 57 → 10, 바뀐 천체 215 / 295). 성분 행은 이 원뿔들에서 QSO 라벨을 갖지 않았다.
* **고위도와 COSMOS에서 QSO 라벨이 하나씩 줄었다**(성분 행의 라벨 1개): 고위도 기본 171 → **170**, `prior_z` 113 → **112**, `knn_optical` 128 → **127**, `knn_robserved` 131 → 130, `knn_robserved,prior_z_qso` 110 → 109; COSMOS 1–9번 기본(과 `all3`, `knn_robserved`, 후보) 89 → **88**, `knn_optical` 82 → 81(검토 때 `recount_old_vs_new.csv`의 17개 행에서 보탬). 바뀐 천체 수와 잃은/얻은 QSO 수는 같다.
* 보조 표도 다시 셌다: `by_ls_band_pattern.csv`(g r i z 21,932 → 21,898, 나머지 같음), `class_transitions_cal14.csv`와 `remaining_labels_ki_pzq_s2.csv`(같음).
* 이 문서의 결론은 바뀌지 않는다. 다시 센 도구는 `ls_bands_aux_tables.py`(보조 표)와 고친 `ls_bands_variants.py tables`다.
