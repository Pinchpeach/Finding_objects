# 광학 밴드가 빠졌을 때의 QSO 선별 신뢰도: 쌍 실험의 근거 자료 (2026-12-06)

계획 `ROADMAP_2026-12-06.md`의 근거다. 이 문서는 코드를 바꾸지 않는다. 새 원문 읽기는 `web-fetch` 보조 에이전트가 했다(arXiv 초록 쪽과 HTML 판의 앞 약 4만 자). 아래에서 **원문 인용**(초록 또는 절을 적음), **요약으로만 본 것**(에이전트가 읽지 않은 뒷부분의 요약: 문턱·규칙에 쓰지 않는다), **찾지 못한 것**을 가른다. 저장소 수치는 해당 파일을 다시 열어 확인했다(다시 돌리지는 않았다).

## 1. 저장소가 이미 잰 것 (출발점)

| 사실 | 값 | 출처 |
|---|---|---|
| r 없는 DR10 브릭 60개, z_AB < 22.7 QSO 라벨 밀도 | 기본 4,408 → `pzr_rc` 218 deg⁻²; r 있는 짝 60개의 기본 210 | `benchmark/lowlat_qso/rless_third/results/README.md` |
| r이 관측된 천체 116,433개 | 모든 변형에서 바뀐 라벨 0개 | 같은 문서 R4 |
| 팔 A에서 `pzr_rc`가 지운 QSO 라벨 4,205개의 행선지 | GALAXY 4,125, STAR 29, UNKNOWN 51 | 같은 문서 비용 표 |
| 대조 팔에서 `pzr_rc`가 지운 QSO 라벨 | 56 / 340(전부 r이 관측되지 않은 LS 행); 보정 표본에서 지워진 46개 중 22개는 W1−W2(Vega) ≥ 0.8 | 같은 문서; `WORK_REPORT_2026-11-30j.md` §4 |
| **정답** | 분광 0개: 판정은 밀도 상한(R2·R3)과 집단 일관성(R5)이지 천체별 정답이 아니다 | 같은 문서 "한계" |
| **판정의 코드 판** | 병합 검토의 소광 수정(대체 r에 A_r을 다시 더함) **이전** 코드로 쟀다. 기본값으로 올리기 전 같은 원자료로 다시 재야 한다 | `WORK_REPORT_2026-11-30j.md` §10 |
| 대체 밴드 고르기 | `stand_in_r`은 "첫 검출 밴드"를 `flux > 0`으로 고른다(S/N 기준 아님). 사전 등록된 정의라 바꾸면 판정 무효 | 같은 절 |
| 세트 C | 99.65 %(99.40–99.85), 다수 클래스 95.24 % | `benchmark/LOCKED_TEST_SET_C.md` |
| 세트 B 분광 QSO | 200개 영역에 106개(재현율 94.3 %) | `benchmark/VALIDATION_SET_B_2026-10-26.md` |
| 어두운 QSO 사전 표 `lit` / `cos` (r 22–24) | 재현율 0.237 → 0.382 / 0.329, 순도 0.900 → 0.617 / 0.676; 사전 등록 A2 실패로 둘 다 기각 | `benchmark/qso_prior_bins/results/README.md` |
| 이미 있는 쌍 마스크 도구 | `benchmark/lowlat_qso/mask_ls_bands.py`: 같은 원자료의 LS g·r·i 열(`flux`, `flux_ivar`, `nobs`, `fiberflux_r`, `fracflux_g/r`)을 0으로 하고 `pipeline.py --raw-dir`로 다시 분류 | 도구의 독스트링 |
| 실제 r 없는 브릭의 밴드 패턴 | 세 번째 표본 팔 A 60개: giz 52, gz 3, iz 1, z 4; Dec < −30°(PS1 없음) 9개 | `benchmark/lowlat_qso/PREREG_RLESS_THIRD_2026-11-30.md` §0 |
| 밴드 없는 LS 행의 저장 방식 | `flux = 0`, `flux_ivar = 0`, `nobs = 0`(문서에 없어 받은 행에서 직접 읽음) | `benchmark/lowlat_qso/LITERATURE_LS_BANDS_2026-11-30.md` §1 |
| 보유한 DESI 정답 | `benchmark/desi_external/truth.csv` 4,795개: r 18–20 / 20–21 / 21–22 / 22–23 칸마다 STAR·GALAXY·QSO 약 400개씩(균형 표본) | 파일을 직접 셈 |

**읽는 법**: 지금 근거는 "r이 없는 하늘의 QSO 라벨 수가 물리적으로 말이 되는 수준으로 돌아온다"까지다. "지워진 라벨이 실제로 무엇이었나"와 "진짜 퀘이사를 몇 개 잃나"는 재지 않았다. 쌍 실험이 메우려는 것이 이 두 가지다.

## 2. DESI 분광을 정답으로 쓸 수 있는가

### 2.1 퀘이사 분류의 신뢰도: Alexander et al. 2023 (arXiv:2208.08517; DOI 10.3847/1538-3881/acacfc)
* 초록(원문): "both pipelines achieve a good-redshift purity (reliable redshifts measured within 3000 km/s) of ~99%".
* 초록(원문): "the modified pipeline recovers ~94% of the visually inspected quasars, as compared to ~86% from the standard pipeline."
* 초록(원문): "the majority (~70%) of the main-survey targets are spectroscopically confirmed as quasars".
* **요약으로만 본 것**(문턱에 쓰지 않음): III.1절 "At the faint optical magnitudes probed by DESI, distinguishing between galaxies and QSOs becomes more challenging"; IV.2절에서 순도가 r 등급에 따라 내려간다는 서술.
* **찾지 못한 것**: r > 22 구간만의 순도·회수율 숫자.

**우리에게 주는 것**: DESI가 QSO라고 적은 천체는 약 99 %가 맞으므로 "확인된 퀘이사의 손실"을 재는 분자·분모로 쓸 수 있다. 반대로 DESI가 QSO라고 적지 않은 QSO 표적에는 진짜 퀘이사가 남는다(수정 파이프라인도 육안 검사 퀘이사의 약 6 %를 놓친다: 100 − 94, 내 산수). 그래서 **"DESI 은하" 정답 중 QSO 표적에서 온 것은 따로 표시**해야 한다.

### 2.2 DESI DR1: DESI Collaboration 2025 (arXiv:2503.14745; AJ 게재 승인)
* 초록(원문): "high-confidence redshifts for 18.7M objects, of which 13.1M are spectroscopically classified as galaxies, 1.6M as quasars, and 4M as stars"; "all data acquired during the first 13 months of the DESI main survey".
* **요약으로만 본 것**: 하늘 면적 "more than 9,000 deg²", 타일 면적 표. 수치로 쓰지 않는다.
* 저장소: 영역 판정은 공식 타일 목록 4,648개(`Get_data/desi_dr1_tiles.csv.gz`, `ALGORITHM.md`의 "DESI DR1 영역" 항목)로 한다.

**우리에게 주는 것**: DR1은 13개월 자료라 **같은 하늘에서도 표적의 일부만 관측**됐다. 영역을 고를 때 타일 겹침 수가 높은 곳을 골라야 영역당 정답 수가 충분하다(계획 3단계의 "개수만 세는 선정").

## 3. DESI 정답의 선택 편향 (쌍 실험이 말할 수 있는 범위)

| 표적 | 선택에 쓰는 것 | 한계 등급 | 출처 |
|---|---|---|---|
| QSO | "three optical bands (g, r, z)" + W1, W2; 무작위 숲 입력은 "11 input parameters: the 10 possible colors using the five optical and NIR bands"(+ r 등급); "we impose 16.5<r_AB<23.0"; "stellar morphology ('PSF' in DR9)" | r < 23.0 | Chaussidon et al. 2023, arXiv:2208.08511, 초록·III.3절(원문) |
| LRG | "selected using g, r, z, and W1 photometry"; 밀도 "605 deg-2" | "zfiber<21.60"(남), "zfiber<21.61"(북) | Zhou et al. 2023, AJ 165, 58, arXiv:2208.08515, 초록·II.2절(원문) |
| ELG | "a g-band magnitude cut and a (g-r) vs. (r-z) color box"; "about 1940 deg-2 and 460 deg-2" | **요약으로만**: g > 20, g_fiber < 24.1 | Raichoor et al. 2023, arXiv:2208.08513, 초록(원문); 등급 문턱은 표 2의 요약 |
| BGS | "a r < 19.5 magnitude-limited sample (BGS Bright)", "a fainter 19.5 < r < 20.175 sample" | r < 20.175 | Hahn et al. 2023, arXiv:2208.08512, 초록(원문) |

* **찾지 못한 것**: QSO 표적이 g, r, z 모두의 관측(`NOBS_* > 0`)을 요구한다는 문장(읽은 범위 I–III.3절에는 없다; 뒷부분 요약에도 없다). 다만 무작위 숲 입력이 r 등급과 r이 든 색이므로 **r이 없는 천체는 DESI QSO 표적이 될 수 없다**는 것은 위 인용에서 따라 나온다(내 추론; 문장이 아니다).

**여기서 따라 나오는 한계 세 가지(내 추론)**

1. **QSO 쪽은 한쪽으로 치우친 표본이다.** DESI 퀘이사는 grz·W 색과 PSF 형태로 "r이 있을 때 퀘이사답게 보인" 천체다. 쌍 실험의 손실률은 **"밴드가 다 있을 때 선별됐을 퀘이사 중 r이 빠져서 놓치는 비율"**이고, 색이 특이하거나 퍼져 보이는 퀘이사의 손실은 말하지 않는다.
2. **은하 쪽은 오염원을 대표하지 못한다.** 거짓 라벨의 집단은 z 21.5–22.7의 LS 형태 REX다(§1). LRG는 z_fiber < 21.6, BGS는 r < 20.175에서 끝나고, 이 등급의 DESI 은하는 사실상 ELG(색 상자 안의 별 생성 은하)뿐이다. 따라서 **DESI 은하에서 잰 "QSO로 잘못 뽑힌 비율"은 색 상자 안의 값**이고 전체 오염 감소의 추정치가 아니다. 전체 오염은 정답 없는 천체의 밀도·행선지(§1과 같은 방식)와 COSMOS(보조)로 따로 본다.
3. **학습 자료와의 독립성.** `LS-GBM-001`(DESI DR1 149,769행 학습), 색 kNN의 참조 집합, 융합 가중치가 모두 DESI 분광에서 왔다(`ALGORITHM.md`의 LS-GBM-001 행, `SCIENTIFIC_REVIEW_2026-11-11.md` 표). 새 영역은 **천체 중복(1.5″)과 영역 중복이 없어야** 하고, 그래도 "같은 선택 모집단"이라는 한계는 남는다고 적는다.

## 4. 마스크 모사는 실제 r 없는 하늘과 무엇이 다른가

| 항목 | 실제 r 없는 브릭 | LS r만 가린 모사 | 계획의 대응 |
|---|---|---|---|
| 남는 LS 밴드 | giz 87 %, gz·iz·z 13 %(세 번째 표본 60개) | DR9 북쪽은 i가 없다(DR10만 i 제공: `LITERATURE_LS_BANDS` §1 원문) | 남쪽 DR10 영역(griz)에서 고르고, 주 패턴은 r만 가림(giz 모사). z만 남기는 패턴은 탐색 팔 |
| 다른 탐사의 r | Dec < −30°는 PS1 없음(60개 중 9개); SDSS는 대부분 없음 | DESI 영역은 대부분 PS1(·SDSS) r이 있다 | LS r과 PS1·SDSS r을 함께 가린 팔을 따로 둔다 |
| 검출 자체 | r 없이 검출된 천체 목록(검출 밴드가 다르다) | r로 검출된 천체가 그대로 남는다 | 모사의 한계로 적는다. 전이는 실제 r 없는 표본(`rless_third`)의 재판정으로 확인 |
| 깊이·시상 | 프로그램(DES, DELVE 등)에 따라 다르다 | 원래 영역의 값 | 영역별 깊이를 층으로 보고 |
| 저장 값 | `flux = flux_ivar = nobs = 0` | `mask_ls_bands.py`가 같은 열을 0으로 | 실제 z-only 행과 열 단위로 같은지 시험으로 확인(이미 있는 방식) |

`pzr_rc`의 r − 밴드 오프셋은 대조 원뿔 120개의 색 중앙값 상수다(확장 +0.84, PSF +1.21: `WORK_REPORT_2026-11-30j.md` §3). 퀘이사의 r − z는 은하보다 작으므로(대조 팔 QSO 라벨의 중앙값 약 0.3: `LITERATURE_LS_BANDS` §5; 라벨의 성질이지 독립 색이 아니다) **대체 r은 퀘이사를 실제보다 어둡게 취급하는 쪽**이다. 손실이 생긴다면 어두운 쪽 PSF 퀘이사에서 먼저 생길 것이라는 예측이 여기서 나온다(사전 등록에 예측으로 적을 것; 아직 측정 없음).

## 5. 문턱 5 %와 표본 크기 (내 계산)

사용자 결정(2026-12-06): **확인된 퀘이사의 손실 ≤ 5 %**, DESI가 주 판정, COSMOS는 보조(이미 한 번 판정에 쓴 표본이라 탐색 수치). 5 %는 이 저장소가 r 없는 과제에서 쓴 비용 문턱(R4: 잃은 QSO 라벨 ≤ 5 %, `PREREG_RLESS_THIRD` §3)과 같은 값이다.

정확 이항 분포로, "단측 95 % 상한이 5 % 미만"이 되려면 분모 n에서 잃어도 되는 최대 개수와, 참 손실률이 p일 때 그렇게 될 확률:

| n (기준 팔에서 QSO로 뽑힌 확인 퀘이사) | 허용 손실 개수 | p = 1 % | p = 2 % | p = 3 % |
|---:|---:|---:|---:|---:|
| 100 | 1 | 0.74 | 0.40 | 0.19 |
| 200 | 4 | 0.95 | 0.63 | 0.28 |
| 300 | 8 | 1.00 | 0.85 | 0.45 |
| 400 | 12 | 1.00 | 0.94 | 0.58 |
| 600 | 20 | 1.00 | 0.99 | 0.73 |
| 1,000 | 38 | 1.00 | 1.00 | 0.94 |

* **읽는 법**: 어두운 층(가장 위험한 층)에서만 n ≥ 400이면 참 손실 2 %를 94 % 확률로 5 % 아래로 확정한다. 참 손실이 3 % 이상이면 1,000개로도 부족할 수 있다: 그때는 "점 추정 ≤ 5 %, 상한은 5 %를 넘음"으로 정직하게 적는다.
* 영역 안 천체는 독립이 아니므로(같은 깊이·소광) 실제 구간은 **영역 단위 부트스트랩**으로 낸다(`benchmark/field_stats.py`, `qso_prior_bins/bootstrap_scores.py`와 같은 방식). 위 표는 필요한 규모의 하한이다.
* 영역 수 환산은 하지 않았다: DR1의 영역별 완결도를 모르기 때문이다. Chaussidon의 "more than 200 QSOs per sq. deg."는 완결된 탐사의 값이다. 3단계에서 **분류표를 열지 않고 DESI 목록의 개수만 세어** 정한다.
* 쌍 비교(같은 천체의 기본 대 `pzr_rc`)는 정확 McNemar 검정으로 낸다(`field_stats.py`에 있다).

## 6. 읽지 못했거나 확인이 남은 것
* Alexander+2023 IV절의 등급별 순도 숫자, Raichoor+2023 표 2의 등급 문턱(요약만), DESI DR1 논문의 면적 표(요약만).
* Chaussidon+2023 III.3절 이후(표적의 관측 수 조건이 있는지).
* DESI DR1에서 QSO 표적의 영역별 관측 완결도(영역 선정 때 자료로 직접 센다).
* "밴드를 인위로 지운 쌍 실험" 자체의 방법론 문헌은 찾아보지 않았다. 근거는 이 저장소의 선례(`mask_ls_bands.py`, `partial_data_compare.py`의 탐사 제거 시나리오)다.
* 이 문서가 새로 인용한 논문(Alexander 2023, Raichoor 2023, Hahn 2023, Zhou 2023, DESI DR1 2025)은 아직 `document/papers.csv`·`PAPERS.md`에 없다(코드 작업 때 함께 넣는다).
