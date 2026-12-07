# M2: 발표된 퀘이사 목록 4종의 정의 (문헌 확인, 2026-12-07)

- 작성: 조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-07
- 요청: 평가 세션 `session_01UbDfvSkB4YcELWFzSuCWo3` (사용자 승인된 M2 수집), 결과 공유 대상: 연구 방향 세션 `session_01UbDfvS7vj8Hhsyu6ABnmp3`
- 범위: 문헌 원문과 카탈로그 설명만 확인. **자료 내려받기 없음** (FITS·VizieR 행 파일 미열람). 채점 사전 등록은 쓰지 않았다.
- 참고 계획서 대조: 작업 가지 `v2/benchmark/lowlat_qso/PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md` §2·§4 (이번 조사 세션 워크트리에서는 열지 않았고, 행 수만 요청 목록에서 대조).

## 표기

- ✔ 원문으로 확인 / ✗ 원문과 다름 / ? 미확인 / 찾지 못함
- **[인용]**: 원문 그대로 (영문 유지). 출처 URL 표시.
- **[요약]**: 원문을 읽고 정리.
- 원문 대조는 arXiv HTML 판본(본문 LaTeX 기호가 공백으로 남는 경우 있음)과 Shu+2019는 PDF 텍스트 추출본을 사용했다.

## 0. 행 수 대조 (계획서 값 대비)

| 목록 | 계획서 값 | 원문 값 | 판정 |
|---|---|---|---|
| Quaia G<20.5 | 1,295,502 | 1,295,502 | ✔ |
| Quaia G<20.0 | 755,850 | 755,850 | ✔ |
| Shu+2019 C75 | 2,734,464 | 2,734,464 | ✔ |
| Shu+2019 R85 (참고) | — | 2,182,193 | ✔ |
| CatNorth | 150만 이상 | 1,545,514 ("more than 1.5 million") | ✔ |
| CatGlobe | 약 190만 | 1,889,813 (본문), "nearly 1.9 million" (초록) | ✔ |

- 행 수는 논문 본문·초록 값이다. 파일 실제 행 수는 내려받지 않아 **확인하지 않았다** (?).

---

## 1. Quaia (Storey-Fisher et al. 2024; arXiv:2306.17749)

**(a) 표의 뜻과 문턱**
- ✔ **[인용] 초록**: "The final catalog has 1,295,502 quasars with G < 20.5, and 755,850 candidates in an even cleaner G < 20.0 sample, with accompanying rigorous selection function models."
- ✔ **[인용] 본문**: "a maximum G magnitude of G < 20.6. This magnitude cut was chosen to be slightly deeper than our desired catalog magnitude limit of G < 20.5 , in order to provide a buffer for redshift estimation. This results in a superset with 1,518,782 sources."
- ✔ **[인용] 본문 (선택 방법)**: "To filter out contaminants, we apply color cuts based on the Gaia and WISE photometry, as well as a proper motion cut."
- ✔ **[인용] 본문 (PM 컷 규모)**: "The proper motion cut excludes 39470 sources, 2.6 % of the superset."
- ✔ 결론: G<20.0 판은 G<20.5 판과 **같은 카탈로그에서 등급 한계로 자른 것**이라는 읽기가 맞아 보인다. 원문은 "even cleaner"라고만 쓰므로 [요약]으로 둔다.
- ? 높은 문턱용 확률 열이 표에 있는지: 확인 못함. 원문 열 표(Table 2)는 일부만 확인 (`source_id`, `unwise_objid`, `redshift_quaia`, `redshift_quaia_err` 등).

**(b) 영역**
- ✔ **[인용] 본문**: "If we exclude the regions with very high extinction A_V > 0.5 mag, the quasars nearly uniformly cover the remaining sky area, which comprises 30277.52 deg^2 (f_sky = 0.73)."
  - 주의: 이 면적은 **밀도 계산용 면적**이다. 카탈로그 자체를 A_V로 자른다는 문장은 아니다.
- ? 은하면·마젤란운 마스크: 본문 검색에서 "Magellanic" 항목 없음. 은하면은 선택함수 모형의 성분으로 다뤄지며 (dust extinction map, NSIDE=64), 카탈로그 행의 은하면 컷 여부는 **확인 못함**.
- ✔ 선택함수는 별도 파일 `selection_function_NSIDE64_G20.X.fits` (Zenodo 목록).

**(c) 등급과 다른 조건**
- ✔ G<20.5 (카탈로그), G<20.0 (부분집합), 상위집합 G<20.6 (✔ 위 인용).
- ✔ 색 컷(Gaia·WISE), PM 컷: "color cuts based on the Gaia and WISE photometry, as well as a proper motion cut" (위 인용). 구체 문턱값: ? 미확인.
- ✔ 적색편이: kNN이 SDSS 적색편이로 학습 (초록: "training a k-nearest neighbors model on SDSS redshifts").

**(d) 식별자**
- ✔ **[인용] Table 2**: "source_id Gaia DR3 source identifier", "unwise_objid unWISE DR1 source identifier" (예: 0453p000o0014479).
  - 즉 Gaia **DR3**, unWISE **DR1** 식별자.
- ? 좌표 기원(epoch): Table 2 본문에서 확인 못함.

**(e) 순도·완전도와 정의**
- ✔ **[인용] 본문**: "The Gaia quasar candidate sample was constructed for completeness over purity, and has an estimated purity of 52% ; the Gaia Collaboration also suggests criteria for a higher purity (95% ) subcatalog of 1.9 million quasars."
  - 52%와 95%는 **Gaia DR3 원 후보 표**에 대한 값이며 Quaia 자체의 순도 수치가 아니다 (✔ 원문 맥락).
- ✔ **[인용] 초록**: "reducing the number of contaminants by ∼4×" (PM·색 컷의 효과, Quaia 후보 대비).
- ✔ 정답 표본: SDSS 분광 분류·적색편이 (초록 "training ... on SDSS redshifts"; 본문 "SDSS spectroscopic classifications" 취지 — [요약]).
- ✗ **Quaia 자체의 순도·완전도 수치**: 초록과 검색된 본문에서 찾지 못함 → **찾지 못함**.

**(f) 파일·열**
- ✔ Zenodo 8060755 (Version 0.1.0, 2023-06-29), Zenodo 10403370 (Version 1.0.0, 2023-12-18). 두 기록 모두 `quaia_G20.0.fits`, `quaia_G20.5.fits`, `random_G20.0_10x.fits`, `random_G20.5_10x.fits`, `selection_function_NSIDE64_G20.0.fits`, `selection_function_NSIDE64_G20.5.fits` 포함.
  - 파일 크기 (10403370 기준): `quaia_G20.0.fits` 99.8 MB, `quaia_G20.5.fits` 171.0 MB.
- ✔ 계획서의 Zenodo 번호 8060755 / 10403370은 원문 기록과 일치.
- ✗ **IRSA DOI 10.26131/IRSA640**: 논문 본문에서 DOI를 찾지 못했고 (본문 검색 0건), IRSA 주소는 404. → **? 미확인**.
- ✔ 열 설명: Zenodo 기록에 "Table 2 of the paper" 참조.

---

## 2. Shu et al. 2019, Gaia–unWISE AGN C75 (arXiv:1909.02010, MNRAS 489, 4741)

**(a) 표의 뜻과 문턱**
- ✔ **[인용] 초록**: "The two catalogues, which we designate C75 and R85, are constructed by applying different P_RF threshold cuts to achieve an overall completeness of 75% (≈90% at Gaia G ≤ 20 mag) and reliability of 85% respectively."
- ✔ **[인용] 본문**: "thresholds, which, as will be shown later, yield 75% completeness (P_RF ≥ 0.69) and 85% reliability (P_RF ≥ 0.94)".
- ✔ **[인용] 본문**: "The R85 AGN catalogue can be constructed from the C75 AGN catalogue by applying a probability threshold cut of PROB RF ≥ 0.94."
  - 이 문장은 C75 표에 `PROB_RF`(확률) 열이 있음을 **함축**한다. 열 목록 전체는 PDF 추출본에서 확인하지 않았다 (? 열 존재 여부 직접 확인 필요).
- ✔ 따라서 C75 표 안에 **더 높은 문턱용 열**(PROB_RF)이 있다는 것이 원문 취지다.

**(b) 영역**
- ✔ **[인용] 초록**: "The C75 (R85) catalogue contains 2,734,464 (2,182,193) AGN candidates across the effective 36,000 deg^2 sky".
- ✔ **[인용] 본문**: "The average AGN number densities in the C75 and R85 catalogues are 76 deg^−2 and 61 deg^−2 respectively."
- ✔ 은위 컷: 본문의 |b| > 20° 요구는 **테스트 필드 선정 기준**이다 (LMC·SMC 과밀도 검토 맥락). 카탈로그 전체에 대한 은위 컷은 **찾지 못함**.
- ? 마스크: "mask" 검색 0건. 적위 한계: 확인 못함.
- ✔ 은하면 밀도 감소: "the AGN density drop quickly to zero towards the Galactic plane and the bulge region, primarily because the high extinction in those regions prevents faint AGNs being detected" (취지; 원문 Fig. 주변 문장).

**(c) 등급 한계와 다른 조건**
- ✔ "≈90% at Gaia G ≤ 20 mag" (위 인용).
- ✔ unWISE W1, W2 불완전성: "the brighter incompleteness limits in W1 and W2".
- ? 등급·색 컷 값 전체: 본문 전문을 열지 않아 **미확인**.

**(d) 식별자**
- ✔ **[인용] Table B1 (파일 형식)**: "GAIA SOURCEID Unique Gaia source identifier source_id"; "UNWISE OBJID Unique unWISE source identifier unwise_objid"; RA·DEC: "Right ascension in decimal degrees from Gaia DR2 (J2015.5)".
  - **Gaia DR2**, 좌표 epoch **J2015.5**, unWISE OBJID.
  - 계획서 식별자 질문 (d)의 "DR2인지 DR3인지": **DR2**.

**(e) 순도·완전도**
- ✔ **[인용]**: "overall completeness of 75% (≈90% at Gaia G ≤ 20 mag) and reliability of 85%".
- ? 정답 표본(분모)의 정의: 테스트 집합 기반이라는 문장은 있으나 (본문 "For the test set, the best-trained AGN classifier..."), 정확한 분모 정의는 **본문 전문 미확인**.

**(f) 파일·열**
- ✔ Zenodo 6837642 (Version v1, 2019-09-05), 파일 `Gaia_unWISE_AGNs.fits`, 716.4 MB, md5 `ce373f31c0400f7b916392c0345ea438`. DOI 10.1093/mnras/stz2487.
- ✔ Zenodo 설명: "It contains 2.7 million AGN candidates selected from the Gaia DR2 and unWISE data using a random forest classifier."
  - 단일 파일이다. C75인지 R85인지 **명시하지 않음**. 행 수 2.7 M은 C75 2,734,464와 자릿수가 맞는다 (✔ 근사치 일치; 정확 대조는 ?).
- ✔ 열 설명은 논문 Table B1 (위 (d)).

---

## 3. CatNorth (Fu et al. 2024; arXiv:2310.12704; VizieR J/ApJS/271/54)

**(a) 표의 뜻과 문턱**
- ✔ **[인용] 초록**: "Using a probability threshold of p_QSO_mean > 0.95 in our ensemble classification model and an additional cut on the logarithmic probability density of zero proper motion, we retrieved 1,545,514 reliable quasar candidates from the parent Gaia DR3 quasar candidate catalog."
- ✔ **[인용] 본문**: "We choose a log(f_PM0) ≥ −4 cut that excludes more than 99.9% of both LVAC_PLUS and GDR3_PLUS stars, while retaining more than 99.8% of the quasars."
- ✔ 표 4 열 목록에 `p_qso_mean`, `log_fpm0`, `p_star_mean`, `p_gal_mean`이 있다 → 다른 문턱을 **사용자가 적용할 수 있는 열이 존재**한다 (원문 표 4 열 설명, [인용] 취지).
- ? 이 VizieR 표가 1,545,514행인지, 6.6 M 전체 후보인지: **확인 못함** (VizieR ReadMe 접근 불가, 아래 참조).

**(b) 영역**
- ✔ **[인용] CatGlobe 논문 본문에서 CatNorth 설명**: "more than 1.5 million sources down to the Gaia limiting magnitude in the 3 π sky of PS1 footprint ( δ > −30° )."
  - 출처: arXiv:2503.14141 본문 (CatNorth 서술).
- ✔ **[인용] CatNorth 본문**: "more than 1.5 million sources in the 3π sky built with data from Gaia, Pan-STARRS1, and CatWISE2020" (초록).
- ? 은위·마스크: 명시 문장 미확인. CatNorth 본문에는 저위도 영역 커버리지 언급이 있으나 (✔), 은위 컷 값은 **찾지 못함**.

**(c) 등급 한계와 다른 조건**
- ✔ "down to the Gaia limiting magnitude" (위 (b) 인용, 등급 값 없음). 구체 G 한계: ? 미확인.
- ✔ 분광 적색편이: "For a subset of 89,100 candidates, accurate spectroscopic redshifts are estimated with the Convolutional Neural Network from the Gaia BP/RP spectra." (초록)
- ✔ 필수 조건: Gaia DR3 QSO 후보표에서 시작 (초록 "parent Gaia DR3 quasar candidate catalog").

**(d) 식별자**
- ✔ **[인용] Table 4**: "source_id long … Gaia DR3 unique source identifier"; "ra … Gaia DR3 right ascension (ICRS) at Ep=2016.0"; "dec … at Ep=2016.0".
- ✔ `catwise_id`: "CatWISE2020 source id"; `ps_id`: "PS1 unique object identifier".
- ✔ 좌표 epoch: **Ep = 2016.0** (Gaia DR3).

**(e) 순도·완전도와 정의**
- ✔ **[인용] 본문**: "The CatNorth catalog has a high purity of ∼90% while maintaining high completeness".
- ✔ 학습 정답 표본 구성: "To construct training/validation datasets for the classification, we carefully built two different master stellar samples in addition to the spectroscopic galaxy and quasar samples."
- ? 순도 90%의 정확한 분모·정답 정의: 본문 검증 절 전문 미확인.
- ? 완전도 수치: "high completeness"만 확인, 수치는 **찾지 못함**.

**(f) 파일·열**
- ✔ 표 4 열 목록 (위 (d)·(a) 인용).
- ✗ **VizieR 열 사전과 행 수, 파일 이름**: VizieR 페이지 `cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJS/271/54`는 HTTP 200이나 본문이 비어 있고, `ReadMe`는 404. → **찾지 못함**.
- ✔ 행 수 1,545,514 (위).

---

## 4. CatSouth·CatGlobe (Fu & Wu 2025; arXiv:2503.14141; VizieR J/ApJS/279/54 table3·table4)

**표 번호 대조**
- ✔ **[인용] 본문**: "Table 3: Format of the CatSouth quasar candidate catalog." / "Table 4: Format of the CatGlobe quasar candidate catalog."
  - 따라서 계획서의 "table3 = CatSouth, table4 = CatGlobe"는 **논문 표 번호와 일치**한다.
- ✗ VizieR 쪽 확인: `cdsarc` 페이지는 본문이 비어 있고 `ReadMe`·`table3.dat.gz`·`table4.dat.gz`는 404. → **찾지 못함** (VizieR 파일 자체 확인 불가).

**(a) 표의 뜻과 문턱**
- ✔ **[인용] 초록**: "By merging CatSouth with the previously published CatNorth catalog, we construct the unified all-sky CatGlobe catalog with nearly 1.9 million sources at G < 21, providing a comprehensive and high-purity quasar candidate sample".
- ✔ CatSouth PM 컷: "we apply a probabilistic proper motion cut based on the likelihood that a source has zero proper motion. Following the method described in Y. Fu et al. [43], Y. Fu et al. [45]" (III.2 본문).
- ✔ CatGlobe 선택 확률 문턱 (CatSouth 분류 확률): ? 본문에서 명시 문턱 **미확인**.
- ✔ Milliquas 보조 부분집합 기준 (CatNorth 부분): "p_QSO_mean > 0.95, δ < 16°, |z_ph − z_Gaia|/(1+z_ph) < 0.02" — 이것은 **Milliquas 보완용 부분집합**이며 CatGlobe 표 자체의 정의는 아니다.

**(b) 영역**
- ✔ **[인용] 본문 (CatSouth 밀도 분포)**: "Apart from the Galactic plane and the Magellanic Clouds, regions with δ ≳ 0° show low source density because of the lack of sky coverage of SMSS".
- ✔ **[인용] 본문**: "The low density around LMC and SMC is due to the additional source filtering described in Section III.2."
- ✔ CatSouth 중앙 면밀도: "CatSouth has a median sky density of 41.7 deg^−2, which is lower than that of CatNorth" (취지 인용).
- ✗ 은하면·LMC·SMC 마스크를 **명시적으로 자른다**는 문장은 찾지 못함 (Section III.2의 PM 컷으로 밀도가 낮아진다는 설명만 확인). → 찾지 못함.
- ? CatSouth 적위 상한·하한: "δ ≳ 0°" 저밀도 설명 외에 명시 문턱 **미확인**.

**(c) 등급 한계와 다른 조건**
- ✔ **[인용] 본문 (CatSouth)**: "The CatSouth catalog has limiting magnitudes of approximately G ≲ 21 and i ≲ 21."
- ✔ CatGlobe G<21 (초록 인용).
- ✔ PM 컷 (f_PM0 기반, III.2 위 인용).
- ✔ 적색편이: "ensemble photometric redshift estimation model based on XGBoost, TabNet, and FT-Transformer" (초록); 분광 적색편이 RegNet (초록).

**(d) 식별자**
- ✔ **[인용] Table 3·4**: "source_id long … Gaia DR3 unique source identifier"; "ra … Gaia DR3 right ascension (ICRS) at Ep=2016.0"; "dec … at Ep=2016.0".
- ? SkyMapper·CatWISE·VISTA 식별자 열 이름: Table 3·4 뒷부분 미확인.

**(e) 순도·완전도**
- ✔ "high-purity" (초록, CatGlobe). ✔ CatNorth ~90% (별도).
- ✗ **CatSouth·CatGlobe의 순도·완전도 수치**: 본문에서 수치를 찾지 못함 → **찾지 못함**.
- ✔ 정답 표본 취지: "a unified set of high-confidence stars and spectroscopically confirmed quasars and galaxies" (초록).

**(f) 파일·열·행 수**
- ✔ **행 수**: CatGlobe 1,889,813 unique sources (본문), 초록 "nearly 1.9 million sources at G < 21".
- ✔ 논문 표 번호: Table 3 CatSouth, Table 4 CatGlobe (위).
- ✗ VizieR `J/ApJS/279/54` 페이지 내용과 ReadMe: 접근 불가 → 찾지 못함.

---

## 요약 (사실만)

1. 네 목록의 **행 수는 계획서 값과 모두 원문에서 맞는다** (Quaia 2종, C75, CatNorth, CatGlobe).
2. **식별자 세대가 다르다**: Shu+2019 = Gaia **DR2** (J2015.5), Quaia = Gaia **DR3** source_id + unWISE **DR1** id, CatNorth·CatSouth·CatGlobe = Gaia **DR3** source_id (Ep=2016.0).
3. **문턱 정의**:
   - Quaia: G<20.5 / G<20.0 판 (같은 카탈로그에서 등급 컷으로 구분되는 것으로 읽힘, [요약]).
   - C75: P_RF ≥ 0.69 (R85는 P_RF ≥ 0.94; 원문이 PROB_RF 열로 R85를 만든다고 명시).
   - CatNorth: p_QSO_mean > 0.95 AND log f_PM0 ≥ −4 → 1,545,514.
   - CatGlobe: CatSouth + CatNorth 병합, G<21.
4. **순도·완전도 원문 수치**: C75 75%·85% (✔); CatNorth ~90% 순도 (✔); Gaia DR3 후보 원표 52% (Quaia 본문, ✔ 원 후보표 값); Quaia 자체 순도 수치 **찾지 못함**; CatSouth·CatGlobe 수치 **찾지 못함**.
5. **VizieR 접근 불가**: J/ApJS/271/54, J/ApJS/279/54의 ReadMe와 데이터 파일은 404 또는 빈 페이지. 열 사전과 행 수는 논문 표만으로 확인.
6. **IRSA DOI 10.26131/IRSA640은 미확인** (논문 본문에 없고 IRSA 주소 404).

## 찾지 못한 것

- Quaia 자체의 순도·완전도 수치.
- CatSouth·CatGlobe의 순도·완전도 수치와 선택 확률 문턱.
- VizieR 열 사전, 행 수, 파일 이름 (J/ApJS/271/54, J/ApJS/279/54).
- C75 표 전체 열 목록 (PROB_RF 열 존재를 원문 문장으로만 확인).
- Quaia 카탈로그 좌표 epoch, 은하면·마젤란운 마스크 명시 여부.

## 출처

- Quaia arXiv: https://arxiv.org/abs/2306.17749 (HTML: https://arxiv.org/html/2306.17749)
- Quaia Zenodo v0.1.0: https://zenodo.org/records/8060755
- Quaia Zenodo v1.0.0: https://zenodo.org/records/10403370
- Shu et al. 2019 arXiv: https://arxiv.org/abs/1909.02010
- Shu et al. 2019 Zenodo: https://zenodo.org/records/6837642
- CatNorth arXiv: https://arxiv.org/abs/2310.12704 (HTML: https://arxiv.org/html/2310.12704)
- CatSouth/CatGlobe arXiv: https://arxiv.org/abs/2503.14141 (HTML: https://arxiv.org/html/2503.14141)
- VizieR J/ApJS/271/54 (본문 비어 있음): https://cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJS/271/54
- VizieR J/ApJS/279/54 (본문 비어 있음): https://cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJS/279/54
