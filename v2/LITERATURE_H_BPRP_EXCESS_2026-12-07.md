# 조사 H: DR4 BP/RP 보정 초과 인자(flux excess)와 겹침·오염 지표 (2026-12-07)

- 작성: 조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-07
- 요청: 연구 방향 세션 `session_01UbDfvS7vj8Hhsyu6ABnmp3`, 조사 H (H1–H5)
- 범위: GDR4 documentation 1.0 (Chapter 5, 19, 25), DR4 Known issues 원문. 자료 내려받기 없음. 해석·권고는 넣지 않음.
- 제외: Riello+2021 원 논문과 DR3 문서는 이번에 열지 않았다. DR3 쪽 비교는 요청문의 DR3 열 이름(`phot_bp_n_blended_transits`, `phot_bp_n_contaminated_transits`)을 DR4 원문과 대조하는 데만 썼다.

## 표기

- ✔ 원문으로 확인 / 요약만 / 찾지 못함
- **[인용]**: 원문 그대로 (영문 유지). 출처 URL 표시.

## 출처

- GDR4 5.3.1 Crowding treatment: https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_cu5pho/sec_cu5pho_specProcessing/ssec_cu5pho_preproc_crowding.html
- GDR4 5.3.2 Background calibration: https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_cu5pho/sec_cu5pho_specProcessing/ssec_cu5pho_preproc_bkdcalib.html
- GDR4 5.3.1 상위 (crowding 항목 포함 페이지): https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_cu5pho/sec_cu5pho_specProcessing/
- GDR4 5.3.6 BP/RP external calibration (ExtCalib): https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_cu5pho/sec_cu5pho_specProcessing/cu5pho_ssec_specExtCalib.html
- GDR4 5.4 Photometric processing: https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_cu5pho/cu5pho_sec_photProc/
- GDR4 19.9.1 all_source_photometry 검증: https://gea.esac.esa.int/archive/documentation/GDR4/Catalogue_consolidation/chap_cu9val/sec_cu9val_phot/ssec_cu9val_asp.html
- GDR4 25.2.4 all_source_photometry 데이터 모델: https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_all--source_catalogues/ssec_dm_all_source_photometry.html
- DR4 Known issues: https://www.cosmos.esa.int/web/gaia/dr4-known-issues (Published: 2 December 2026)

---

## H1. 보정 초과 인자의 정의·보정식·계수

- ✔ **[인용] 19.9.1 all_source_photometry 검증**: "The corrected flux excess, defined as the ratio of the summed BP and RP fluxes to the G flux, is used as an indicator of potential problems for some sources."
  - DR4 문서가 주는 정의는 **BP+RP 합 / G 플럭스의 비**다. 보정식은 함께 적혀 있지 않다.
- ✗ **보정식 (f(BP−RP) 계수, σ(G) 식)**: DR4 문서 (5.x, 19.x, 25.x)에서 찾지 못함 → **찾지 못함**.
- ✗ **"Riello+2021 식 6·18을 DR4에 그대로 쓰라" 또는 "쓰지 말라"는 문장**: 찾지 못함. 캐시된 DR4 문서 어디에도 Riello 인용이 없다 (검색 0건).
- ✔ **[요약] 데이터 모델 열 이름**: 이번에 확인한 DR4 데이터 모델 페이지(`all_source_photometry`, `gaia_source`, 25.2.4 / 25.1.1)에서 **`phot_bp_rp_excess_factor` 필드를 찾지 못했다**. 검증 절은 "corrected flux excess"라는 용어를 쓴다. 이 필드가 DR4에 있는지, 이름이 바뀌었는지는 **? 미확인** (DR4 데이터 모델 전체 열 목록을 열지 않음).

## H2. DR4 BP/RP 측광 처리의 DR3 대비 변화

- ✔ **[인용] 겹침 분리 (5.3.1)**: "In Gaia DR4, the deblending process was executed for the first time (see Section 5.3.1.3), while the decontamination was not treated."
- ✔ **[인용] 겹침 정의 (5.3.1.2)**: "Four cases are distinguished: (i) blend, when the sources are in the same window; (ii) contamination, when the neighbour … (iii) blend and contamination, which is a combination of the previous cases from different sources; and (iv) isolated …"
- ✔ **[인용] 겹침 분리 방법 (5.3.1.3)**: "The module achieves this through a global non-linear least-squares fit over a set of selected transits, constrained by a basis-function representation of each source's spectrum."
- ✔ **[인용] 창 잘림 (5.3.1.4, 요지)**: 우선순위가 높은 전이의 창은 보존되고, 나머지는 잘려 스펙트럼 일부가 빠질 수 있다 (원문: "the window(s) is truncated with the result that part of the spectrum is missing").
- ✔ **[인용] 배경 (5.3.2.2)**: "the straylight maps are not able to reproduce instantaneous features … For this reason it was decided to add an additional correction, using a k-nearest neighbours (KNN) algorithm" (국소 배경 결정).
- ✔ **[인용] 배경 wing 보정 (5.3.2)**: "In Gaia DR4, the wing correction is built empirically by computing the median residual source flux level between faint science windows and the nearest VO …"
- ✔ **[인용] 스펙트럼 기저 (5.3.5, 내부 보정)**: "For Gaia DR3, the bases ψ l were simple polynomials … In Gaia DR4, cubic B-splines were used as bases, with a clamped, non-uniform knot sequence covering the pseudo-wavelength range [0, 59]".
- ✔ **[인용] 외부 보정 LSF 날개 (5.3.6)**: "it proved unable to adequately describe the observed fluxes in the wings of the spectra, which were systematically higher than those predicted by the model. … To account for this wide-angle scattering component, we introduce a diffuse Gaussian halo".
- ✔ **[인용] 적분 플럭스의 입력 (5.4)**: "The input data of the photometric processing are the AstroElementaries from IDU … and the integrated fluxes G BP and G RP from the BP/RP pre-processed epoch spectra."
- ✗ **"초과 인자의 뜻(겹침·확장의 지표)이 바뀌었다"는 원문 문장**: 찾지 못함. DR4 문서의 "corrected flux excess" 문장은 "potential problems for some sources"라고만 쓴다 (위 H1).
- ✗ **개구(aperture) 대비 적분 방식의 DR3 비교 문장**: 찾지 못함.

## H3. 겹침·오염을 나타내는 열과 권장 사용법

- ✔ **[인용] phot_bp_n_blended_transits (all_source_photometry)**: "Number of BP transits affected by blends (i.e. cases where more than one source is present in the observed window). It is possible that some of these epochs have been filtered a priori from the generation of the mean photometry …"
- ✔ **[인용] phot_bp_n_contaminated_transits (all_source_photometry)**: "Number of BP transits that were considered to be contaminated by one or more nearby sources. The contaminating sources may come from the other field of view."
- ✔ **[인용] 같은 표 (주의 문장)**: "Note that • a transit can be both contaminated and blended • not all blended transits have been treated. The selection of cases to be de-blended adopted a set of criteria that were different from the criteria used when flagging all epochs for blends … This led to a small number of inconsistencies between the number of blended and de-blended cases."
- ✔ **[인용] 오염 처리 상태 (5.3.1)**: "the decontamination was not treated." (위 H2)
- ✔ **[인용] 플래그 불일치 (Known issues, "Photometry: Inconsistent flagging of unreliable photometry")**: "Tables 'all_source_photometry' and 'gaia_source' both feature a flag to warn about unreliable G-band photometry (called unreliable_g and 'unreliable_g_photometry' respectively). In the cases where the 'gaia_source' G-band photometry is provided by the PhotPipe processing …" (문장 뒤쪽은 잘려 있음)
- ✔ 검증 절의 점검: "The consistency between the different numbers of observations (number of calibrated observations, outliers, negative fluxes, blended/deblended, contaminated/decontaminated) is also checked." (19.9.1)
- ✗ **새 crowding 지표 또는 권장 사용법(어떤 문턱으로 자를지)**: 찾지 못함.

## H4. 등급별 초과 인자·C* 산포 수치

- ✔ 검증 절 19.9.1은 초과 인자를 **지표로만** 쓰고 "We compare the calibrated G_BP − G_RP colour with the effective wavelength … If the correlation index between the two quantities is smaller than 0.9, the test is considered failed." (정성적 시험 기준).
- ✗ **초과 인자·C*의 등급별 중앙값·산포 수치 표**: DR4 문서 (5, 19, 25장)에서 **찾지 못함**.
- 참고: 요청자가 보고한 측정치(G 15 중앙값 +0.007, 산포 2.5–3배)는 이 조사에서 검증하지 않았다.

## H5. 계통 오차 바닥(systematic floor) 권고

- ✔ **[인용] Known issues "Photometry: renormalisation needed for the error of the epoch photometry"**: "The error of the epoch photometry needs to be renormalized. The coefficients needed to renormalize the errors are published as auxliary data on this page 'Gaia DR4 coefficients for photometric error renormalization'."
  - 이것은 **에포크 측광의 오차 재정규화 계수**다. 평균 측광에 계통 항을 더하라는 문장이 아니다.
- ✗ **측광 오차에 더할 계통 항(systematic floor)·nσ 절단 권고**: DR4 문서에서 찾지 못함 → **찾지 못함**.
- ✔ **[인용] 외부 보정 잔차 (5.3.6)**: "these systematic photometric residuals depend on source colours." — 계통 잔차가 색에 의존한다는 원문 문장이며, 오차 바닥을 정하는 문장은 아니다.

---

## 요약

1. 보정 초과 인자의 DR4 정의는 "BP+RP 합 / G 플럭스"(✔)이고, 보정식·계수·σ(G) 식은 **찾지 못함**.
2. Riello+2021을 쓰라/쓰지 말라는 DR4 문장은 **찾지 못함**.
3. `phot_bp_rp_excess_factor` 필드명은 이번 확인 범위의 DR4 데이터 모델 페이지에서 **찾지 못함** (? 미확인).
4. DR4 BP/RP 처리 변화: 겹침 분리 최초 실행(✔), 오염 처리 미실행(✔), KNN 국소 배경과 경험적 wing 보정(✔), B-spline 내부 보정 기저(✔), LSF 날개를 위한 확산 가우시안 헤일로(✔).
5. 겹침 열 `phot_bp_n_blended_transits`, `phot_bp_n_contaminated_transits` 존재 ✔, 일부 블렌드만 처리됐다는 주의 ✔, 권장 사용법은 **찾지 못함**.
6. 등급별 산포 수치와 계통 오차 바닥은 **찾지 못함**. 에포크 측광 오차 재정규화 계수만 ✔.

## 찾지 못한 것 (조사 H)

- 초과 인자 보정식·계수·σ(G) 식.
- Riello+2021 식 6·18의 DR4 적용 여부.
- DR4의 `phot_bp_rp_excess_factor` 필드 존재 여부 (전체 열 목록 미확인).
- 초과 인자 또는 C*의 등급별 산포 수치.
- 측광 오차의 계통 항(systematic floor) 권고.
- 겹침 열의 권장 사용 문턱.

---

## 정정 (연구 방향 세션, 2026-12-07)

- 요청 배경의 "저장소는 Riello+2021 식 6으로 C*를 만든다"는 DR4 경로에서는 맞지 않다. 평가 세션 확인에 따르면 DR4 경로의 C*는 아카이브 UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(phot_g_mean_flux, phot_bp_mean_flux, phot_rp_mean_flux, bp_rp, 'DR4')` 출력을 그대로 쓴다 (작업 가지 코드, 이 조사에서 열지 않음). 저장소의 산포 σ(G)와 5σ 문턱은 저장소 고유 값이다.
- 이 정정에 따라 H1의 결론(DR4 문서에 계수·식이 없음)은 그대로이며, DR4 계수는 **문서로 확인할 수 없다 (✗ 유지)**.

## H6. 아카이브 UDF 설명·'DR4' 인자·계수 출처 (추가 조사, 2026-12-07)

### H6-1. 아카이브 UDF 설명 (`GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR`)
- ✗ **찾지 못함**. 캐시한 GDR4 문서 전체(5·19·25장, 아카이브 장)에서 `GAIA_PHOT`, `UDF`, `user-defined function`, `EXCESS_FACTOR` 검색 0건.
- GDR4 `Gaia_archive/chap_archive/` 본문은 938자로 함수 설명이 없다 (https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_archive/).
- 웹 검색(standard)도 UDF 도움말을 찾지 못했다.

### H6-2. 'DR4' 인자의 뜻
- ✗ **찾지 못함**. DR4 문서에 해당 인자 설명 없음.

### H6-3. 계수의 출처 (EDR3 공개 계수)
- ✔ **[인용] EDR3 요약 논문 (arXiv:2012.01533, 부록 B)**: "Query that includes a calculation of the correction of the flux excess factor. The condition 'bp_rp > -20' ensures that no correction is attempted in case the (GBP − GRP) colour is not available."
  - 계수가 든 ADQL 식(원문): `phot_bp_rp_excess_factor - (1.162004 + 0.011464*bp_rp + 0.049255*bp_rp^2 - 0.005879*bp_rp^3)` (bp_rp < 0.5 구간); `phot_bp_rp_excess_factor - (1.154360 + 0.033772*bp_rp + 0.032277*bp_rp^2)` (구간 표기는 원문 그대로); `phot_bp_rp_excess_factor - (1.057572 + 0.140537*bp_rp)` (bp_rp ≥ 4.0 구간).
  - 원문 설명: "Python code for calculating the corrected flux excess factor presented in Riello et al. (2021)".
- ✔ **[인용] 같은 부록**: "Figure B.1 shows how to formulate an ADQL query, to be executed in the Gaia EDR3 archive, that contains an on-the-fly calculation of the corrected flux excess factor. This query is somewhat complex and incurs a performance overhead. Hence downloading the requisite Gaia EDR3 fields and calculating the corrections a posteriori may be more efficient."
  - 보정값을 아카이브가 저장하지 않고 사용자가 계산하는 구조라는 취지다 (원문 직접 인용 아님, [요약]).
- ✔ 계수의 원 논문: Riello et al. (2021). 이 조사에서 원문은 열지 않았다.
- ✗ **DR4 계수가 EDR3 계수와 같은지**: 찾지 못함.

### H6-4. 2026 RNAAS 노트 (arXiv:2607.19584, Makarov)
- ✔ **[인용] 초록**: "I report a previously undocumented, large-amplitude systematic dependence of the median Gaia G-band magnitude of CRF3 sources on ra_dec_corr, which reflects the preferred direction of scans, accompanied by a partially correlated trend in the BP/RP flux excess factor. Given the imminent release of Gaia DR4, the purpose of this note is alerting the community to this artifact."
- ✗ 이 노트에 DR4 초과 인자 계수나 보정식은 없다 (본문에서 DR4 언급은 서론 한 곳).

### H6 요약
1. UDF 설명·'DR4' 인자 뜻·DR4 계수 출처: **찾지 못함**.
2. EDR3 공개 계수(Riello+2021 기반 ADQL 식)는 **✔ 원문 확인** (EDR3 요약 논문 부록 B). DR4에 그대로 적용되는지는 **확인하지 못함 (✗)**.
3. "C*의 DR4 계수가 아카이브에만 있다"는 평가 세션 주장은 이 조사의 문서 범위에서 **검증되지 않았다** (문서에 없다는 사실과는 일치, 아카이브 내용은 미확인).

## 추가 출처

- EDR3 요약 논문: https://arxiv.org/abs/2012.01533 (부록 B, Fig. B.1–B.2)
- Riello et al. 2021 (EDR3 포토메트리): 원문 미확인
- Makarov 2026 RNAAS: https://arxiv.org/abs/2607.19584
