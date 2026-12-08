# Gaia DR4 공개 뒤 공식 문서에서 확인한 것 (2026-12-03, DR4 공개 이틀째)

`LITERATURE_GAIA_DR4_2026-11-25.md`(공개 전 조사)의 후속이다. 전환 준비 문서(`GAIA_DR4_READINESS_2026-11-25.md`)의 **프로토콜 (가)·(나)·(다)**에 쓸 근거다. 근거는 **ESA 공식 문서**(Gaia DR4 Documentation release 1.0, 2026-11-30; 아카이브 4.0 2026-12-02)와 ESA COSMOS 페이지, 아카이브 질의 도움말이다. DR4 논문(A&A 특별호)은 대부분 ESA Sharepoint 또는 A&A 목차 링크로만 있어 **읽지 못했다**(arXiv 번호 없음).

## 0. 읽은 방법과 확인 수준

* 페이지는 이 세션의 컨테이너에서 `curl`로 받았다(HTTP 200; `www.cosmos.esa.int`, `gea.esac.esa.int`). 같은 호스트 요청 사이 3 s 이상. 원문을 텍스트로 바꾼 것 190개 + 통과대역 안내문을 `benchmark/gaia_dr4/docs_2026-12-03.tar.gz`(SHA-256 `1db2b91a…699c`, 목록 `docs_2026-12-03.MANIFEST.sha256`)에 보관했다: **ESA가 알려진 문제 페이지를 고칠 것이므로 문장이 바뀌어도 당시 문장을 대조할 수 있게** 하려는 것이다. 통과대역 곡선 표 자체는 재배포하지 않았다(안내문과 영점 파일만).
* 읽기는 서브에이전트 5개(천체측정, 측광, Apsis, 변광·식별자, 아카이브·XP)에 나눴고, 각자 원문 인용과 URL을 돌려줬다.
* 확인 수준:
  * **✔대조**: 제가 인용 문장을 저장된 원문 텍스트에서 직접 찾았다(20개: 시차 영점 부호, 기준 시기 J2017.5, 오차 팽창 배율 1.05–1.3, 전역 영점 −46 μas, DSC 클래스 수("white dwarf and binary star classes are not included")와 사전확률, GSP-Spec `_calib` 열과 권고 문장, `phot_bp_rp_excess_factor` 부재(DR4 `gaia_source`·`all_source_photometry` 파일에 0건, DR3 파일에는 있음), 통과대역 v3.4→v3.5 보정식, `dr3_neighbourhood`의 60 mas와 −0.25 ≤ ΔG ≤ 0.35, 변광 분류기 `Ovr` 문장과 클래스 이름 목록, 식별자 "formally independent", `gaiadr4` 접두, 익명 대기열 "total pool", XP 연속 표현, `has_xp`, `gaia_source` 선정 기준 문장, RUWE 유지 문장, 아카이브 4.0 익명 권한 문장, 익명 50 000행). 긴 문장은 줄바꿈·수식 글꼴 때문에 짧은 조각으로 다시 찾아야 했다. **열 이름과 행 수·null 수의 나머지는 ✔보고다.**
  * **✔보고**: 서브에이전트가 저장 원문에서 인용해 보고했고, 저는 다시 대조하지 않았다.
  * **요약/추정**: 문서가 말하지 않아 보고자나 제가 한 비교(표시함).
  * **미확인**: 찾지 못했거나 문서가 말하지 않는다.
* 출처 약호: `GDR4` = `https://gea.esac.esa.int/archive/documentation/GDR4/`, `COSMOS` = `https://www.cosmos.esa.int/web/gaia/`, `DM` = `GDR4/Gaia_archive/chap_datamodel/`.

## 1. 아카이브와 접근

| 사실 | 수준 | 출처 |
|---|---|---|
| DR4 스키마 이름은 **`gaiadr4`**. 실제 아카이브에서 `gaiadr4.gaia_source`가 123열이고 DR4 표지 열 `tentative_parallax_bias`가 있다 | ✔대조(문서) + 실측(우리 점검 도구, 2026-12-03) | `DM` 서문; `benchmark/gaia_dr4/schema_check_2026-12-03.txt` |
| **DR3 스키마가 계속 제공되는가**: 명시 문장은 없다. 간접 증거 셋: 아카이브 도움말 예제가 `gaiadr3.gaia_source`와 `gaiadr4.dr3_neighbourhood`를 합치고, 우리 점검이 `gaiadr3.gaia_source`(152열)와 `gaiaedr3.gaia_source`(99열)를 **실제로 질의해 열 목록을 받았다**, 아카이브 문서가 "hosts all data of all data releases" | 실측(우리 점검) ✔보고(문서) | `COSMOS` `data-access`; `gaia-users/archive/writing-queries` |
| 익명 질의 한도: 동기 시간 60 s, 질의당 최대 **50,000행**, 대기열 50개, 활성 100개(**"for the total pool of anonymous users"**: 익명 사용자 전체가 공유). 등록 사용자: 비동기 120분, 활성 5개, 대기열 50개, 행 무제한 | ✔대조(공유 풀 문장) ✔보고(표) | `COSMOS` `gaia-users/archive/collaborate` |
| DR4 개방 첫날 우리 익명 TAP 질의가 **429**("maximum number of jobs allowed per user in the queue (50)")를 계속 받았다 | 실측(2026-12-03 10:00–10:30 UTC) | 같은 대기열 풀 |
| 아카이브 4.0(2026-12-02) "Updated privileges for anonymous users"(옛 값은 문서에 없음) | ✔보고 | `gaia-users/archive/release-notes` |
| **XP는 연속 표현(기저 함수 계수)만 있다**: "the published XP mean spectra are represented as continuous functions rather than sampled flux distributions". DR3의 `xp_sampled_mean_spectrum`과 `has_xp_sampled`는 없다. 평균 스펙트럼은 DataLink(`MEAN_SPECTRUM_XP`, 구조 `DATAMODEL_STANDARD`가 기본), 약 18.2억 천체, 계수 BP 51·RP 55개. 가용 플래그는 `all_source_flags.has_xp`(`gaia_source`에는 없다) | ✔대조(연속) ✔보고(나머지) | `COSMOS` `gaiaxpy`; `DM` `sec_dm_spectroscopy/`, `sec_dm_all--source_catalogues/ssec_dm_all_source_flags.html` |
| **GaiaXPy 3.0.0**(2026-12-02)이 DR3·DR4 둘 다 지원, `release` 인자가 필수 | ✔보고 | `gaia-dpci.github.io/GaiaXPy-website/` |
| `gaiadr4.xp_continuous_mean_spectrum`은 **TAP 표가 아니다**(DataLink 제품). TAP 표는 `xp_summary`(약 18.2억 행) | ✔보고 + 실측(TAP이 "Table not found") | `DM` `sec_dm_spectroscopy/` |
| **VizieR(CDS) DR4 사본**: 카탈로그 번호(I/3xx)는 어느 문서에도 없다. CDS가 서비스하는 범위는 "lots of data served, but not all": **all-source 표, DataLink 표, 시뮬레이션 표는 서비스하지 않고**, 열 이름이 바뀌고, 표별 열 선택이 있고, "The set-up might still change". 컨테이너에서 VizieR/CDS는 404/연결 불가(2026-12-03) | ✔보고(서비스 범위) 미확인(번호) | `COSMOS` `data-access` |
| DataLink 구조 이름 `RAW`→`DATAMODEL_GAIA`, `INDIVIDUAL`→`DATAMODEL_STANDARD`(아카이브 3.15, 2026-10-14) | ✔보고 | `gaia-users/archive/release-notes`, `GDR4/Gaia_archive/chap_archive/` |

## 2. 내용: `gaia_source`는 고품질 부분집합이다

| 사실 | 수준 | 출처 |
|---|---|---|
| 전체 처리 천체 약 **28억**; `gaia_source` 2,000,033,276행("both high-quality astrometry and high-quality photometry from at least one module"); `all_source_astrometry`·`all_source_photometry`·`all_source_flags` 각 2,793,009,568행 | ✔대조(문장) ✔보고(행 수) | `COSMOS` `dr4`; `DM` `ssec_dm_gaia_source.html` |
| `gaia_source` 선정: 천체측정 오차 타원 긴반경 < 100 mas, 수렴, 관측 ≥ 5, spurious·중복 탈락, 측광도 적격. 그 결과 "천체측정은 좋은데 적격 측광이 없는 약 900만 개", "측광은 좋은데 AGIS 천체측정이 없는 약 4,100만 개"가 `gaia_source`에 **없다** | ✔보고(인용) | `GDR4/Catalogue_consolidation/chap_cu9cva/sec_cu9cva_ingestion/ssec_cu9cva_ingestion_filtering.html` |
| 따라서 **원뿔 검색이 천체를 놓치지 않으려면 `all_source_astrometry`(+`all_source_photometry`)를 질의**해야 한다. `all_source_flags.in_gaia_source`가 "gaia_source에 실렸는가". 단 `all_source_astrometry`는 군집장(crowded-field)·SEAPipe 전용 천체를 갖지 않는다(`crowded_field_source` 19,719,087행, `gaia_source_environment` 217,242,690행) | ✔보고 | 위와 `…/sec_cu9cva_coin/ssec_cu9cva_coin_intro.html` |
| `gaia_source`는 모듈 하나의 균질한 결과가 아니라 여러 모듈의 "consolidation of the best results" | ✔보고 | `DM` `ssec_dm_gaia_source.html` |

## 3. 천체측정

| 사실 | 수준 | 출처 |
|---|---|---|
| 기준 시기 **J2017.5** (DR3 J2016.0). `ref_epoch` 열이 행마다 있고 `gaia_source`에서는 항상 같다. `all_source_astrometry`에서는 소수 천체(다른 모듈·옛 DR 짧은 기선 자료)가 다른 값을 갖는다 | ✔대조(2017.5) ✔보고(열) | `DM` `ssec_dm_gaia_source.html`; `COSMOS` `dr4` |
| 기준틀 Gaia-CRF4, ICRS에 맞춤, 시간 TCB | ✔대조(`COSMOS` `dr4` 문장) | `COSMOS` `dr4` |
| **시차 영점**: 천체별 `tentative_parallax_bias`(mas), "The corrected parallax is given by parallax − tentative_parallax_bias (note the minus sign!)". 평균 −0.0389, 범위 −0.0946…+0.0109. **`gaia_source`에서 233,744,249행이 null**(`all_source_astrometry`는 938,043,046): 어떤 해가 null인지 문서에 명시 없음. 함수: 등급 G\*, 유효 파수 ν̃eff, 위치(α, δ). 레시피 논문 "Gaia DR4: A tentative recipe for the parallax bias versus magnitude, colour, and position"(Lindegren et al. 2026, A&A)와 코드 `github.com/esa/gaia-dr4-parallax-bias-correction` | ✔대조(부호) ✔보고(나머지) | `COSMOS` `dr4-parallax-bias-correction`; `GDR4/Data_processing/chap_cu3ast/sec_cu3ast_results/sec_cu3ast_syst.html` |
| 전역 영점(CRF4 퀘이사 시차 중앙값) **−46 μas**(DR3 −20, DR2 −28). 천체별 편향이 DR3보다 평균 20–30 μas 더 음수이고 "Gaia DR4 is worse than the previous releases" 구간이 있다. **전역 상수를 권고하는 문장은 없다**("this global zero point is not the whole story") | ✔대조(−46) ✔보고(나머지) | `…/sec_cu3ast_syst.html` |
| **RUWE**: 같은 이름과 뜻으로 유지("For continuity, ruwe is retained with the same name and nominal meaning as in earlier releases, though more accurately computed"), 정규화는 등급·색(ν̃eff)별로 다시 정의. **권장 문턱은 문서에 없다.** "astrometric_gof_al is probably more useful than ruwe as a general goodness-of-fit measure"; 새 `unreliable_astrometry` 플래그가 "ruwe 또는 astrometric_gof_al에 의한 통상 절단을 대신할 수 있다". `gaia_source`에서 RUWE가 null인 경우: 2변수 해, 천체측정이 SEAPipe·군집장·`nss_*`에서 온 경우(`gaia_source` 240,924,025행) | ✔대조(유지 문장) ✔보고(나머지) | `DM` `ssec_dm_gaia_source.html`; `…/ssec_cu3ast_errormodel.html`; `…/ssec_cu3ast_recomm_quality_astro.html` |
| **형식 오차는 대체로 과소**: "generally underestimated by a moderate factor, usually in the range 1.05 to 1.3"; 일반 처방은 없다. SEAPipe 부성분의 시차·고유운동 형식 오차는 "cannot be trusted" | ✔대조(1.05–1.3) ✔보고(SEAPipe) | `…/sec_cu3ast_form.html`; `COSMOS` `dr4-known-issues` |
| `pmra_pmdec_corr`와 나머지 상관 열이 있다(5–6 매개변수까지). 2변수 해의 공분산은 공개하지 않는다 | ✔보고 | `DM` `ssec_dm_gaia_source.html` |
| **퀘이사 고유운동·시차의 계통**: CRF4 기준 RMS 계통 시차 7.1–8.0 μas, 고유운동 3.2–4.1 μas/yr(DR3 8.0–13.4). **퀘이사의 "형식 오차 대 실제 폭" 비는 문서에 없다**(10σ 결정적 운동 규칙의 근거 수치(DR3 1.05–1.1배)의 DR4 값은 **미확인**). 회전·글라이드 값은 "Gaia-CRF4" 논문(2027 예정)에 있다 | ✔보고(표 4.9) 미확인(비) | `…/sec_cu3ast_syst.html`; `COSMOS` `dr4-papers` |
| **알려진 문제(2026-12-02 게시)**: ① 퀘이사·은하 일부 하위집합(구조에 민감한 통계로 고른 것)이 보정 뒤 시차 평균·중앙값이 "often significantly negative, typically by 100 or more microarcsec"(개별 오차의 10–20 %) ② 쌍성 약 300만 개가 `gaia_source`에 시차·고유운동 없이 올라옴(JerkColour 2,995,624, OrbitalPoorlyConstrained 539,790, AstroSpectroSB2 1,108; 값은 `nss_*` 표에 있다) ③ `gaia_source`에 간격 120 mas 미만 쌍 118,920개 ④ SEAPipe 부성분 오차 과소 ⑤ `gaia_source_environment`에 시차·고유운동이 0인 천체 21,584개 | ✔보고(인용) | `COSMOS` `dr4-known-issues` |
| `unreliable_astrometry`(새): 참 441백만, null 223백만; 6변수 해의 약 24 %가 true. 퀘이사 기준틀 표본에서는 "safe to ignore the flag". `gaia_source`의 `astrometry_origin`이 어느 모듈인지 나타낸다(`all_source_astrometry`, `gaia_source_environment`, `crowded_field_source`, `nss_*`) | ✔보고 | `DM` `ssec_dm_gaia_source.html`; `…/ssec_cu3ast_recomm_quality_astro.html`; `…/ssec_cu9cva_coin_intro.html` |
| `astrometric_excess_noise_sig`는 DR4에 **없다**(`astrometric_gof_al`로 대체). 새 열 `ipd_frac_high_gof` | ✔보고 | `…/ssec_cu3ast_results_overviewData.html` |

## 4. 측광

| 사실 | 수준 | 출처 |
|---|---|---|
| **`phot_bp_rp_excess_factor`는 DR4 어느 표에도 없다**(`gaia_source` 123열, `all_source_photometry` 110열, `all_source_flags`; DR3 `gaia_source`에는 있었다). **대체 열 이름도 문서에 없다.** C\*(Riello+2021)나 그 DR4 계수를 말하는 문장도 측광 장·데이터 모델에 없다. 측광 논문(Evans et al., "Photometric calibrations and catalogue")은 "Expected 2027" | ✔대조(부재) ✔보고(나머지) | `DM`; `COSMOS` `dr4-papers` |
| **ADQL UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(phot_g_mean_flux, phot_bp_mean_flux, phot_rp_mean_flux, bp_rp, data_release)`**가 아카이브에 있다(2025-12-02, 아카이브 3.10에서 추가). 설명은 "C\* in Riello et al. 2021 (Section 6) **for Gaia DR3**"이고 `data_release`가 받는 값으로 `'3'`, `'DR3'`, `'Gaia DR3'`만 적혀 있다. **그러나 같은 도움말의 DR4 예제 질의가 `'DR4'`를 넣어 호출한다.** DR4 계수가 DR3와 같은지, DR4를 받는지, 어떤 보정을 쓰는지는 문서에 없다 → **미확인**(점검: 같은 입력에 `'DR3'`와 `'DR4'` 호출 비교; TAP 대기열이 풀린 뒤) | ✔대조(문장, 예제) 미확인(계수) | `COSMOS` `gaia-users/archive/writing-queries` §3.2.4, 예제 1.x |
| **통과대역 개정, 영점 변경**: G·BP·RP 통과대역은 릴리스마다 새로 유도하고 "any comparison of passbands derived for different releases is meaningless". VEGAMAG 영점(v3.5) G 25.6273, BP 25.3373, RP 24.7747; AB 25.7188, 25.3228, 25.1275. Vega 기준이 CALSPEC로 갱신. (DR3 영점 G 25.6874, BP 25.3385, RP 24.7479은 `object_colour.py`에 이미 있다; DR4 문서에는 DR3 값이 없다) | ✔보고 | `COSMOS` `dr4-passbands`; `GDR4/Data_processing/chap_cu5pho/cu5pho_sec_photProc/cu5pho_sssec_extPhotCal.html`, 안내 zip의 `zeropt_v3.5.txt` |
| **아카이브의 G·BP·RP 등급은 공식 v3.5 체계가 아니라 중간 통과대역 v3.4로 만든 것**이다: "Gtrue = Garchive + 0.0036", "GBP,true = GBP,archive + 0.0060", "GRP,true = GRP,archive". 데이터 모델 열 설명은 이 보정을 말하지 않는다 | ✔대조(보정식) | `COSMOS` `dr4-passbands`; `…/cu5pho_sssec_extPhotCal.html` |
| DR3와 DR4 측광의 천체별 비교는 권하지 않는다("Users are discouraged from doing per-source comparisons between individual data release catalogues"). DR3–DR4 중복 천체의 G 차이 분포는 비대칭이고 중심이 약 0.02 mag(부호는 그림에만) | ✔보고 | `GDR4/Data_processing/chap_cu5pho/sec_cu5pho_intro/`; `GDR4/Catalogue_consolidation/chap_cu9dr3xm/sec_cu9dr3xm_quick_inspection/` |
| `gaia_source`에서 **빠진** DR3 측광 열: `phot_bp_rp_excess_factor`, `bp_g`, `g_rp`(→ `all_source_photometry`로 이동), `phot_{bp,rp}_n_{contaminated,blended}_transits`(→ `all_source_photometry`), `phot_proc_mode`(→ 비트 필드 `phot_proc_flag`로 대체로 보이나 문서는 이름 바꿈이라 하지 않는다: 요약/추정). 새 열: `g_photometry_origin`, `colour_origin`, `unreliable_g_photometry`, `phot_variable_score`, `phot_variable_best_class`; `all_source_photometry`에 `unreliable_{g,bp,rp}`, `nu_eff`, `correlation_metric_r`, `*_n_deblended_transits`, 에포크 통계 | ✔보고(열 목록) | `DM` `ssec_dm_all_source_photometry.html`, `ssec_dm_gaia_source.html` |
| **BP/RP는 모든 천체에 있지 않다**: `all_source_photometry`의 `bp_rp` 존재 70.3 %, `gaia_source` 85.1 %(null 수로 계산: 요약/추정). G 측광이 없는 약 4,300만 천체는 `raw_g_mean_mag`만 있다 | ✔보고(null 수) | `GDR4/Catalogue_consolidation/chap_cu9gat/sec_cu9gat_intro/ssec_cu9gat_phot_stats.html`, `…_gs_stats.html` |
| 알려진 문제: 약 900만 천체에서 `unreliable_g_photometry`가 `gaia_source`는 true, `all_source_photometry`는 false; 약 3.3만 천체는 G를 `all_source_astrometry.raw_g_mean_mag`로 대신했어야 함; 에포크 측광 오차 재정규화 필요 | ✔보고 | `COSMOS` `dr4-known-issues` |

## 5. Apsis (천체물리 매개변수)와 DSC

| 사실 | 수준 | 출처 |
|---|---|---|
| **DSC는 3개 클래스**(quasar, galaxy, star): "The white dwarf and binary star classes are not included in Gaia DR4." 열 `classprob_dsc_{combmod,specmod,allosmod,combmodalpha,specmodsupp,combmodsupp}_{quasar,galaxy,star}` 18개와 `classlabel_dsc_joint`, `flags_dsc`(`ap_class`, 31열). DR3의 `classlabel_dsc`는 없다. **`gaia_source`에는 Combmod의 세 열만**(`classprob_dsc_combmod_{quasar,galaxy,star}`; BP/RP 관측 ≥ 6인 천체). 모델은 신경망(MLP; DR3는 Extra-Trees와 GMM) | ✔대조(클래스) ✔보고(열) | `GDR4/Data_analysis/chap_cu8par/sec_cu8par_apsis/ssec_cu8par_apsis_dsc.html`; `DM` `sec_dm_astrophysical_parameters/ssec_dm_ap_class.html` |
| **전역 사전확률은 DR3와 같다**: quasar 0.000989, galaxy 0.000198, star 0.998813(1/1000 : 1/5000 : 1). 모든 확률은 이 사전확률이 들어간 사후확률이다. 사전확률 교체 방법이 문서에 있다(식 16.14: 옛 사전확률로 나누고 새 것을 곱해 정규화) | ✔대조 | 위 DSC 장 |
| 입력 조건: "DSC processing requires valid BP and RP spectra". `ap_class` 1,791,382,242행, `ap_class_ir`(CatWISE2020의 W1·W2 사용) 533,490,385행. 순도는 "affected by stellar contaminants, especially in regions close to the galactic plane and at very faint magnitudes"; 학습 집합은 SDSS DR17 분광(퀘이사 270,436, 은하 44,894)+무작위 Gaia 별(857,977). "not calibrated"라는 문장은 없다 | ✔보고 | 위 DSC 장; `…/sec_cu9val_class/ssec_cu9val_train_dsc.html` |
| **`ap_xp`**: `teff_gspphot`, `logg_gspphot`, `mh_gspphot`, `distance_gspphot`, `azero_gspphot`, `ag_gspphot`, `ebpminrp_gspphot`, `libname_gspphot`, FLAME(`mass_flame`, `age_flame`, `evolstage_flame`, `flags_flame`), ESP-UCD(`teff_espucd`, `flags_espucd`)가 **같은 이름으로** 있다. **`flags_gspphot`은 없다**(대신 `logposterior_gspphot` 등). 의미 변화: `azero_gspphot`은 Gordon et al. (2023) 소광 곡선, `feh_gspphot`이 새로 생김, GSP-Phot 불확도 "systematically too small and not trustworthy", FLAME `flags_flame`이 새 4자리 형식. `ap_xp_supp`는 세 라이브러리(MARCS, A, OB) 결과 | ✔보고 | `DM` `ssec_dm_ap_xp.html`, `ssec_dm_ap_xp_supp.html`; `…/ssec_cu8par_apsis_gspphot.html` |
| **`ap_rvs`는 보정된 값을 직접 준다**(`teff_gspspec_calib`, `logg_gspspec_calib`, `mh_gspspec_calib`, `alphafe_gspspec_calib`): "Once corrected, the calibrated parameters are stored in the corresponding columns with the suffix _calib"; "we recommend to use calibrated values rather than the not-calibrated ones". → DR3처럼 코드가 생산자 보정식을 또 적용하면 **이중 보정** | ✔대조 | `DM` `ssec_dm_ap_rvs.html`; `…/ssec_cu8par_apsis_gspspec.html` |
| ESP-ELS: `classlabel_espels`는 같은 이름, **`classlabel_espels_flag`는 `flags_espels_classlabel`**로 이름이 다르다(Δp ≥ 0.8이면 0, … < 0.2이면 4; 낮을수록 좋음). ESP-ELS는 G < 18.25만. DR3 스펙트럼형 태그 'CSTAR'는 'AGBC'로 이름 변경 | ✔보고 | `DM` `ssec_dm_ap_emission.html`; `…/ssec_cu8par_apsis_espels.html` |
| 알려진 문제: `gaia_source`의 천체물리 매개변수가 71,213 천체에서 틀림(GSP-Phot 대신 ESP-HS가 뽑힘); ESP-ELS 결과 77,437개 누락(별도 표); `ap_chem`의 보정 값이 원시 값 NaN인데 존재 | ✔보고 | `COSMOS` `dr4-known-issues` |

## 6. 변광

| 사실 | 수준 | 출처 |
|---|---|---|
| **`vari_classifier_result`는 (천체, 분류기)당 한 행**이다(315,099,329행; 최대 천체당 4행). 열: `classifier_name`, `classifier_best_class_name`, `classifier_best_class_prob`, `used_in_training`, `prob_*` 48개. 분류기: `Ovr`(모든 천체), `OvrCv`·`MulticlassCv`(훈련 천체만), `Multiclass`(예비, 6개 클래스). "Users desiring a single score per source can choose either the Ovr classifier for all sources, or … OvrCv". **DR3의 천체당 한 행 `best_class_name`·`best_class_score`는 없다.** 본문 한 곳이 `…_score`라고 쓰나 데이터 모델 이름은 `…_prob` | ✔대조(Ovr 문장) ✔보고(나머지) | `DM` `sec_dm_variability/ssec_dm_vari_classifier_result.html`; `GDR4/Data_analysis/chap_cu7var/sec_cu7var_cls/` |
| 클래스 이름 36개: 'ACV', 'ACYG', 'AGN', 'BCEP', 'BE\|GCAS', 'BLAP', 'BLAZAR', 'CEP', 'CP', 'CV', 'DSCT\|SXPHE', 'ECL', 'ELL', 'EP', 'GALAXY', 'GDOR', 'HB', 'L', 'LPV', 'MICROLENSING', 'N', 'RCB', 'RR', 'RS', 'S', 'SDB', 'SDOR', 'SN', 'SOLARLIKE', 'SPB', 'SXARI', 'SYST', 'WD', 'WR', 'YSO', 'ZZLEP'. **RR Lyrae는 'RR'**이다. `COMPACT_COMPANION`은 분류기 클래스가 **아니고** 별도 표 `vari_compact_companion`(6,224행; 'ELL'이 입력). 클래스별 최소 확률은 표 15.5(AGN 0.99, BLAZAR 0.96, ECL 0.5, LPV 0.5, MICROLENSING 0.999, RR 0.8, SN 0.5, CEP 0.95, YSO 0.8) | ✔보고 | 같은 장 |
| `vari_summary`의 `in_vari_*` 플래그 17개(DR3 9개): `in_vari_classification_result` → **`in_vari_classifier_result`**; 우리가 쓰는 나머지 8개(`agn`, `compact_companion`, `eclipsing_binary`, `long_period_variable`, `rrlyrae`, `cepheid`, `microlensing`, `rotation_modulation`)는 그대로. 새로 `classifier_feature`, `gvd_classifier_feature`, `unsupervised`, `planetary_transit`, `short_timescale`, `flaring_star`, `pms_oscillator`, `yso`. "DR3 SOS 상위 주계열 진동체 표는 DR4에 없다" | ✔보고 | `DM` `ssec_dm_vari_summary.html` |
| `vari_agn` 표(1,966,371행)에는 클래스·확률 열이 없다(구조 함수 등 통계만). AGN 클래스는 `vari_classifier_result`의 `prob_agn`·`prob_blazar`·`prob_galaxy` | ✔보고 | `DM` `ssec_dm_vari_agn.html` |
| 알려진 문제: 일부 `vari_*` 열이 늘 null이거나 오차가 0; `vari_summary`의 `stetson_mag_X_Y` 버그; 변광 천체의 16.2 %(4,090만)는 주사 법칙·주사각 의존 신호의 초과분(`spurious_signal` 표로 거를 것). 분류 점수 자체에 대한 알려진 문제 항목은 없다 | ✔보고 | `COSMOS` `dr4-known-issues` |

## 7. 식별자와 DR3–DR4 대응

| 사실 | 수준 | 출처 |
|---|---|---|
| **`source_id`는 릴리스 사이에 독립이다**: "Gaia DR4 and former data release catalogues … are formally independent. This means that a direct one-to-one correspondence between the source identifiers … is not guaranteed." 같은 번호가 같은 천체라는 보장도 없다. DR3 천체 1,811,709,771개 중 probable 대응 1,789,319,199(98.76 %); 그중 같은 `source_id` 95.75 %, **다른 `source_id` 3.02 %** | ✔대조(독립성 문장) ✔보고(수치) | `GDR4/Catalogue_consolidation/chap_cu9dr3xm/`; `COSMOS` `dr4` |
| **`dr3_neighbourhood`**(`gaiadr4`, 2,448,832,159행): 열 `source_id`(DR4), `dr3_source_id`, `angular_distance`(mas; DR4 고유운동으로 보정한 위치), `magnitude_difference`(DR4 − DR3, G), `proper_motion_propagation`, `probable_match`. **`probable_match` = 거리 < 60 mas 그리고 −0.25 ≤ ΔG ≤ 0.35**(G 통과대역·영점 변화 때문에 비대칭). 한 DR4 천체에 후보가 0개·1개·여러 개일 수 있고 "unique best neighbour pairs have not been determined". 알려진 문제: ο2 Eri B 같은 고유운동 큰 쌍성 약 20개가 대응이 안 됨; Gaia-CRF4 표의 `source_id_dr3` 10,119개가 틀림 | ✔대조(기준) ✔보고(나머지) | `DM` `sec_dm_cross_match/ssec_dm_dr3_neighbourhood.html` |
| 이름: "Gaia DR4 yyy....yy"(`Gaia DR4 ` + `source_id`; 모든 릴리스에서 유일) | ✔보고 | `COSMOS` `dr4`; `DM` `ssec_dm_gaia_source.html` |

## 8. DR3 → DR4 열 대응 요약 (우리 수집기·분류 코드가 쓰는 것)

점검 도구가 실제 `gaiadr4` 메타데이터로 확인한 것은 `benchmark/gaia_dr4/schema_check_2026-12-03.txt`에 있다. 여기는 요약이다.

| DR3 열 | DR4 |
|---|---|
| `ra`, `dec`, `parallax`(+오차), `pmra`, `pmdec`(+오차), `pmra_pmdec_corr`, `ruwe`, `phot_{g,bp,rp}_mean_{flux,flux_error,mag}`, `bp_rp`, `radial_velocity`(+오차), `rv_nb_transits`, `designation`, `source_id` | `gaia_source`와 `all_source_*`에 같은 이름 (`ruwe`는 일부 null) |
| `bp_g`, `g_rp` | `all_source_photometry`로 이동 |
| **`phot_bp_rp_excess_factor`** | **없음**(대체 열 미확인; UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR`는 `gaia_source`의 플럭스·`bp_rp`로 C\*를 주지만 DR4 동작은 미확인) |
| `classprob_dsc_combmod_{galaxy,quasar,star}` | `gaia_source`, `ap_class`에 같은 이름 |
| `classprob_dsc_combmod_{whitedwarf,binarystar}`, `classlabel_dsc` | **없음**(클래스 3개; `classlabel_dsc_joint`) |
| `teff_gspphot` … `ebpminrp_gspphot`, FLAME, `teff_espucd`, `flags_espucd` | `ap_xp`에 같은 이름 (`flags_gspphot` 없음) |
| `teff/logg/mh_gspspec`, `flags_gspspec` | `ap_rvs`에 같은 이름 **+ `*_calib` 직접 제공** |
| `classlabel_espels`, `classlabel_espels_flag` | `ap_emission`: 같은 이름, `flags_espels_classlabel` |
| `best_class_name`, `best_class_score`(천체당 한 행) | `vari_classifier_result`: `classifier_best_class_name`, `classifier_best_class_prob`(분류기당 한 행; `Ovr`를 고름) |
| `in_vari_classification_result` | `in_vari_classifier_result` (`vari_summary`) |
| `xp_sampled_mean_spectrum`, `has_xp_sampled` | **없음**(연속 표현만; `all_source_flags.has_xp`, DataLink `MEAN_SPECTRUM_XP`) |
| `gaiadr3.gaia_source`의 `ref_epoch` 2016.0 | `ref_epoch` 2017.5 |

## 9. 우리 코드와 프로토콜에 미치는 영향 (제안; 문서의 사실이 아니다)

1. **수집 질의의 표 선택**: `gaia_source`는 전체 약 28억 가운데 약 20억 개뿐이다. 빠진 약 8억 개 중 약 5,000만 개(천체측정은 좋은데 적격 측광이 없는 약 900만 + 측광은 좋은데 AGIS 천체측정이 없는 약 4,100만)는 한쪽 측정은 좋은 천체이고 나머지는 품질 필터에 걸린 것이다. DR3의 `gaia_source`는 "전부"에 가까웠으므로 DR4에서 같은 완전성을 지키려면 `all_source_astrometry`·`all_source_photometry` 결합이 필요할 수 있다(그러나 그 결합은 `gaia_source`가 갖는 consolidation 결과와 다르다; 어느 쪽이 나은지는 (나)의 측정으로 정한다).
2. **시차 영점**(`gaia_assumptions`): 상수 +0.017 mas가 아니라 **천체별 `tentative_parallax_bias`를 뺀다**. null일 때의 처리(영점 없음, 또는 전역 −0.046 mas)는 **문서가 정하지 않았으므로** 규칙을 직접 정해 사전 등록해야 한다.
3. **C\***: DR4 열이 없다. (a) UDF 동작을 점검해 쓸 수 있으면 사용, (b) 없으면 C\* 의존 규칙(AST 규칙 태그, 호스트 묶기, 별 가지의 호스트 확인, 뜨거운 준왜성)을 DR4에서 어떻게 할지 명시(끄기 또는 근사 지표).
4. **RUWE 문턱**: DR4 문서에 권장값이 없다. `RUWE_BINARY = 1.4`를 DR4에 그대로 쓰는 것은 근거 없음 → DR4 표는 **미확인 값**으로 표시하고 `astrometric_gof_al`·`unreliable_astrometry`를 검토.
5. **DSC**: 클래스 3개(WD·쌍성 확률 없음), 사전확률은 DR3와 같다. DSC-001 융합 가중치(DR3 확률로 학습)는 그대로 쓰지 않는다((다)의 결과로).
6. **변광**: 분류기당 한 행 → `Ovr` 한 행을 고르는 규칙; 클래스 이름 대응(RR, ECL, LPV, AGN, MICROLENSING, SN).
7. **GSP-Spec 이중 보정 방지**: DR4에서는 `*_calib` 열을 그대로 읽고 보정식을 적용하지 않는다.
8. **`fidelity_v2`**(`source_id` 키): DR4 `source_id`에는 맞지 않으므로 DR4에서는 입력이 빈다(그대로).
9. **앱의 Gaia XP 표시**: `has_xp_sampled`·샘플된 표가 DR4에 없다 → DR4에서는 연속 계수를 DataLink로 받아 GaiaXPy 3.0.0으로 샘플한다(또는 DR3 경로 유지).
10. **측정 때의 통과대역 보정**: 아카이브 G·BP는 v3.4이므로 등급 비교(색, 절단)에는 +0.0036·+0.0060 mag를 고려할지 정해야 한다. 우리 색 코드(`object_colour`의 `GAIA_AB_OFFSET`)는 DR3 영점이다.
11. **익명 TAP**: 질의당 50,000행, 익명 전체 공유 대기열(개방 첫날 429): 검증 워크플로는 등록 계정(없음) 또는 재시도·간격이 필요하다.

## 10. 미확인 목록 (이 노트가 말하지 못하는 것)

* DR4 `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(…, 'DR4')`의 계수와 동작; DR4에서 C\*의 의미가 DR3와 같은지.
* `tentative_parallax_bias`가 null인 천체의 처리 권고.
* RUWE의 DR4 권장 문턱; 퀘이사 시차·고유운동의 형식 오차 대 실제 폭 비.
* VizieR의 DR4 카탈로그 번호와 DR3 `I/355`의 유지(컨테이너에서 CDS가 닿지 않아 점검 못 함).
* 아카이브가 DR3 스키마를 계속 제공하는지의 **명시 문장**(간접 증거만).
* DR4 논문 전부(Sharepoint·A&A 목차 링크로 읽을 수 없었다).
* DR3 `fidelity_v2`와 같은 분류기의 DR4 대체물.
