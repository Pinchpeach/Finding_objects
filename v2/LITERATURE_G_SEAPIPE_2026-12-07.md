# 조사 G: DR4 SEApipe(gaia_source_environment) 원천의 정의와 품질 열 (2026-12-07)

- 작성: 조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-07
- 요청: 연구 방향 세션 `session_01UbDfvS7vj8Hhsyu6ABnmp3`, 조사 G (G1–G5)
- 범위: DR4 공식 문서(GDR4 documentation 1.0, Chapter 7·25)와 DR4 Known issues 원문. 자료 내려받기 없음. 해석과 권고는 넣지 않음.

## 표기

- ✔ 원문으로 확인 / 요약만 (원문 일부 또는 요약) / 찾지 못함
- **[인용]**: 원문 그대로 (영문 유지). 출처 URL 표시.
- 요청자가 제시한 측정치(RUWE 없는 비율 등)는 **이 조사에서 검증하지 않았다**. 원문 정의와 대조할 수 있는 부분만 적는다.

## 출처 (확인한 페이지)

- DR4 Known issues: https://www.cosmos.esa.int/web/gaia/dr4-known-issues (Published: 2 December 2026)
- GDR4 Chapter 7 SEAPipe 요약: https://gea.esac.esa.int/archive/documentation/GDR4/Data_processing/chap_seapipe/sec_sea_summary/
- GDR4 데이터 모델 25.1.1 gaia_source: https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html
- GDR4 데이터 모델 25.17.1 gaia_source_environment: https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_source_environment/ssec_dm_gaia_source_environment.html
- 문서 생성 표시: "Generated on Mon Nov 30 11:10:53 2026" (SEAPipe 요약 페이지 하단)

---

## G1. SEApipe 원천의 정의와 해당 경로

- ✔ **[인용] Chapter 7.1 (SEApipe 목적)**: "To achieve the full potential of the Gaia mission, it is necessary to find the undetected bound or chance projection companions of the Gaia sources (referred to as primary or parent sources) which are detected on-board the satellite. If these companions remain unaccounted for they may contaminate the measurements of their parent sources. This is the purpose of SEAPipe: to discover undetected companions and if any companion is found to disentangle its measurements from those of the on-board detected primary source."
- ✔ **[인용] Chapter 7.1 (처리 단계)**: "it consists of three main algorithms: image reconstruction, image segregation and image parameter analysis." 그리고 "If the primary source is found to be extended and/or have no companions this is where the SEAPipe processing for this source ends. If, however, the primary source is found to be point-like and has a companion(s) SEAPipe proceeds to the image parameter analysis step."
  - 즉, 원천은 (i) 온보드 검출 원천(primary)이 점원이고 (ii) 동반 원천이 발견된 경우에 파라미터 분석 단계까지 간다.
- ✔ **[인용] gaia_source_environment 표 설명 (25.17.1)**: "This table contains the astrometry, photometry, and related information for sources detected in the surrounding of sources in the main Gaia source catalogue by the SEAPipe processing."
- ✔ **[인용] 25.1.1 gaia_source (기원 정의)**: "This will happen only when the astrometry stems from the SEAPipe or Crowded Field modules, which correspond to astrometry_origin = gaia_source_environment and astrometry_origin = crowded_field_source respectively."
- ✔ **[인용] astrometry_origin 값 목록 (25.1.1)**: "2. gaia_source_environment for single-star astrometric solutions from the source environment analysis module (SEAPipe)" — 단일성 해(single-star)로 명시.
- ✔ **[인용] Known issues (중복 원천)**: "When sources from the respective source environment (SEAPipe) and crowded field (CF) analysis were not matched to any source from the main catalogue (all_source_astrometry), they have been added to gaia_source …"
- ✔ **[인용] 25.1.1**: "When the astrometry is not provided by any of these two modules, winning_source_id_astro will be equal to source_id."
- **요약만**: 분리 각도나 등급 차에 대한 **수치 조건은 찾지 못했다**. SEAPipe 요약에 "separation", "arcsec", "mas"가 없다. 분리 기준은 원문에서 확인되지 않는다 → **찾지 못함**.
- **요약만**: 원문은 SEAPipe 기원 원천을 "companions" (동반 원천)으로 설명하지만, 이것이 "가까운 쌍인지 이차 원천인지"를 명시적으로 정량화한 문장은 찾지 못했다.

## G2. gaia_source에 들어갈 때 비는 열

- ✔ **[인용] ruwe (25.1.1)**: "The ruwe is set to null for sources that only have a two-parameter solution ( N = 2 ), as well as sources for which the astrometry is stemming from gaia_source_environment , crowded_field_source , nss_two_body_orbit , nss_vim_fl , nss_multiple_orbits , and for non-Jerk solutions stemming from table nss_acceleration_astro ."
  - 따라서 SEApipe 기원이면 **ruwe는 null이 원칙**이다 (원문).
- ✔ **[인용] 대체 지표 (25.1.1, astrometric_gof_al)**: "Starting with DR4, astrometric_gof_al is probably more useful than ruwe as a general goodness-of-fit measure, because it takes into account the dependence on ν and has a simple statistical interpretation."
- ✔ **[인용] ipd_gof_harmonic_amplitude / ipd_gof_harmonic_phase (25.1.1)**: "Both fields will be NaN when the astrometry originates from any module other than AGIS or the special crowded field analysis."
  - SEApipe 기원은 NaN 대상이다. 즉 "NaN"과 "null"로 표현만 다르다.
- ✔ **[인용] ipd_frac_multi_peak (25.1.1)**: "It is zero when the astrometry originates from any module other than AGIS."
  - **주의**: 이 열은 null이 아니라 **0**으로 들어간다. 원문상 "0"은 "다중 봉우리 없음"을 뜻하지 않고 "해당 모듈이 아님"을 뜻한다(원문은 "zero when ..."만 쓴다).
- ✔ **[인용] astrometric_excess_noise (25.1.1)**: "This is the rescaled source excess noise ϵ R of the source." 그리고 "A value of ϵ R = 0 thus signifies that the source is astrometrically well-behaved … Conversely, a positive ϵ R signifies that the residuals of the fit statistically agree with the assumed observational noise."
  - 원문은 SEApipe 기원에 대한 null 규칙을 쓰지 **않는다** → **? 미확인** (실제 값 확인 필요).
- ✔ **[인용] unreliable_astrometry (25.1.1)**: "For another 223 million sources in this table, the value of unreliable_astrometry is set to null. Among these are the 2-parameter solutions, some 6-parameter solutions, and those without an AGIS solution."
  - "those without an AGIS solution"은 SEApipe 기원을 포함하는지 원문에 명시되지 않음 → 요약만.
- ✔ **[인용] 대체 지표를 쓰라는 원문**: 위 astrometric_gof_al 인용 외에, SEApipe 원천에 대해 "ruwe 대신 무엇을 쓰라"는 **명시적 문장은 찾지 못함**.

## G3. Known issues 본문 (두 항목)

- ✔ **[인용] Source Environment Analysis: Under-estimated astrometric errors for secondary sources**: "The outcome of the source environment analysis distinguishes between so-called 'Primary' and 'Secondary' sources, whereby the former are sources considered to be a match to their parent source ID. These can be recognised as 'matched_to_parent' = 1 or 2. Due to a limitation in the way the source centroiding (i.e. the fitting of the source position within a Gaia window) was performed, the formal errors on the parallax and proper motions of the corresponding astrometric solution have ended up being strongly correlated to those of the Primary sources around the same parent source ID, and effectively underestimated. The astrometric solutions as such are not considered invalid but their formal errors cannot be trusted."
- ✔ **[인용] Source Environment Analysis: Erroneous values for the matched flag**: "The table 'gaia_source_environment' contains a boolean flag 'matched' indicating whether the source environment source ID has been positional matched to a source from the main catalogue, as hosted in 'all_source_astrometry'. This flag is erroneously set to false for 7,965,000 sources where it should have been set to true. These sources can be isolated by using the information in table 'all_source_match', which reflects the effective source pairs effectively matched against each others. The following query will return such source IDs: select distinct(gse.source_id) from gaiadr4.gaia_source_environment as gse inner join gaiadr4.all_source_match as asm on asm.sea_source_id = gse.source_id where gse.matched = 'false'"
- ✔ 같은 known issues의 다른 SEApipe 항목 (제목만): "zero values for either proper motion and parallax for 21,584 gaia_source_environment sources", "942 spurious sources in table gaia_source_environment".

## G4. NSS 기원 원천의 RUWE와 쌍성 권고

- ✔ **[인용] ruwe null 목록 (25.1.1)**: "nss_two_body_orbit , nss_vim_fl , nss_multiple_orbits , and for non-Jerk solutions stemming from table nss_acceleration_astro" (위 G2 인용). 따라서 **Jerk 해(JerkColour)는 이 규칙에 들지 않는다** (원문 문장의 반대 읽기, [요약]).
- ✔ **[인용] NSS 기원 정의 (25.1.1)**: "Non-single star astrometric solutions • nss_acceleration_astro for binary solutions with acceleration and jerk terms • nss_two_body_orbit for binary solutions from orbital models and combinations thereof, e.g. with spectroscopic binaries or variability-induced movers (VIM) • nss_vim_fl for binary solutions with VIM models • nss_multiple_orbits for binary solutions with multiple orbits models"
- ✔ **[인용] 25.1.1 (해석 주의)**: "In some cases, these solutions correspond to non-single stars, or more sophisticated star models, for which complementary information is given in other tables from the data release. These tables can be found directly in the flags listed above."
- ✔ **[인용] RUWE 없음의 이유 (25.1.1)**: 원문은 "RUWE가 없는 까닭"을 설명하지 않는다. 위 ruwe null 문장이 **적용 범위만** 준다.
- **찾지 못함**: NSS 기원 원천을 쌍성으로 다루라는 **명시 권고**. 위의 "binary solutions" 정의와 "non-single stars" 문장이 가장 가까운 원문이다.

## G5. RUWE가 없는 원천의 쌍성·다중성 판별에 대한 원문 권고

- ✔ **[인용] 대체 지표 (25.1.1 astrometric_gof_al)**: 위 G2 인용 (RUWE보다 astrometric_gof_al 권고, 취지).
- ✔ **[인용] astrometric_excess_noise 해석 (25.1.1)**: "This may happen for sources that deviate from the standard six-parameter astrometric model (e.g. unresolved binaries, exoplanets …)" — 원문 문장의 일부이며, 전문은 "(e.g. unresolved binaries, exopl…)"까지만 확보.
- ✔ **[인용] ipd_frac_multi_peak 해석 (25.1.1)**: "Such a binary will normally have negligible ipd_frac_multi_peak (less than a few per cent)." 그리고 "Such a binary will normally have a large ipd_frac_multi_peak." 
  - 단, 이 열은 위 G2 인용대로 AGIS 기원이 아니면 0이다. 원문에 SEApipe 기원에 대한 해석 권고는 **없다**.
- ✔ **[인용] 다중 봉우리 주의 (25.1.1)**: "Some transits with more than one peak are produced by superposition of unrelated sources from the other field of view."
- ✔ **[인용] 쌍 표지 (25.17.1)**: "matched_to_parent : Field used to indicate if SCON considers this component to represent the AGIS parent source (byte) … • 0 = No • 1 = Yes, • 2 = Yes, one of several …"
- ✔ **[인용] 25.17.1 "flag" 값**: "The only defined values are • 1 = the data are consistent with multiple sources; • 3 = the primary source is extended, and additional sources are found in its surrounding."
- ✔ **[인용] 쌍성 판별에 대한 DR4 권고 목록**: DR4 papers 목록 페이지에 "The Gaia Data Release 4 paper will also discuss the limitations of the Gaia DR4 data and provides recommendations for responsible use." (일반 문장, 세부 권고는 원 논문 미확인).
- **찾지 못함**: "RUWE가 없는 원천의 쌍성·다중성 판별" 권고를 명시한 문장. 위 인용은 각각 다른 열의 해석이며 SEApipe 원천을 묶어 다룬 권고는 아니다.

---

## 요청자 측정치와의 대조 (검증 아님)

- 요청자 측정: 원뿔 72개, G ≤ 18, RUWE 없음 10.1%, 그중 gaia_source_environment 기원 8.1%, DR3 1.2%.
- 원문 대조 가능한 부분: ruwe가 SEApipe 기원에서 null이라는 규칙(25.1.1)은 측정 결과와 **방향이 일치한다**. 비율 자체는 확인하지 않았다.

## 찾지 못한 것 (조사 G)

1. SEApipe 원천의 분리 각도·등급 차 기준 (수치 조건).
2. SEApipe 기원에서 `astrometric_excess_noise`의 null 여부.
3. SEApipe 기원 원천을 쌍성으로 다루라는 명시 권고.
4. RUWE 없는 원천의 쌍성·다중성 판별 권고 (SEApipe 묶음).
5. 25.1.1의 "which SEAPipe data are available in gaia_source" 전체 목록 (SEAPipe 요약의 Section 18.3 참조, 이번에 열지 않음).
