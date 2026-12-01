# 색·스펙트럼 표시(2.65.0)의 근거: 겉보기 색, 실제 스펙트럼, 원소 선 (2026-12-01)

표시 전용 기능이다: 분류·파이프라인 코드는 읽지도 바꾸지도 않는다(시험으로 고정: `app/tests/test_display.py::test_switching_the_colour_mode_leaves_the_classification_untouched`).
표기: **[원문]** = 보조 에이전트가 원문(논문 PDF, 문서 페이지, 소스 코드)을 읽었거나 이 세션에서 직접 확인함; **[실호출]** = 이 세션 컨테이너에서 실제 요청으로 재현함; **[미확인]** = 읽지 못했거나 확인하지 못함.
에이전트가 준 arXiv 번호·학술지 정보는 초록 페이지에서 제목·저자를 확인한 것만 적었다(과거에 틀린 번호가 있었다).

## 1. 겉보기 색 (A)

### 1.1 방법 한 줄
LS DR10 → PS1 → SDSS → Gaia 순으로, 청색·적색 대역 쌍(g, r; Gaia는 BP, RP)이 S/N ≥ 5인 첫 시스템의 AB 등급 → pivot 파장에서 f_λ → log f_λ를 파장에 대해 PCHIP 보간(양끝은 끝 구간 직선 외삽)으로 380–780 nm(5 nm 간격)에 펴고 → CIE 1931 2° 등색함수로 XYZ → 휘도 고정 Y = 0.40 → 선형 sRGB(D65) → 색역 밖이면 같은 휘도의 회색 쪽으로 채도 깎기 → sRGB 전달 함수. 밝기는 버리고 색만 쓴다.

### 1.2 근거
| 항목 | 값·사실 | 출처 |
|---|---|---|
| 등색함수 | 다중 로브 구간 가우스 근사 `α exp(−½[(λ−β)S]²)`, S = γ (λ < β), δ (λ ≥ β). x̄: (0.362; 442.0; .0624, .0374) + (1.056; 599.8; .0264, .0323) + (−0.065; 501.1; .0490, .0382); ȳ: (0.821; 568.8; .0213, .0247) + (0.286; 530.9; .0613, .0322); z̄: (1.217; 437.0; .0845, .0278) + (0.681; 459.0; .0385, .0725). 오차: 최대 제곱오차 x 2.0e-4, y 6.4e-5, z 4.9e-4 | Wyman, Sloan & Shirley 2013, JCGT 2(2), 1–11, 식 4·표 1·표 2 **[원문]** |
| 이 근사의 꼬리 | 정의역을 논문이 적지 않았고(그림 1은 375–725 nm), **650 nm 너머 색도가 틀린다**(740 nm의 색도가 초록으로 나옴: 이 세션에서 확인). 별 색의 가중치가 작은 영역이라 영향이 작고, 무지개 띠는 색도를 400–650 nm에서 가져온다 | 이 세션 계산 |
| sRGB | XYZ(D65) → 선형 sRGB 행렬은 CSS Color 4의 정확한 값 `[3.2409699 −1.5373832 −0.4986108; −0.9692436 1.8759675 0.0415551; 0.0556301 −0.2039770 1.0569715]`(Stokes+1996은 4자리 반올림 3.2410 −1.5374 …). 원색 R(.64,.33) G(.30,.60) B(.15,.06), 백색 D65 (0.3127, 0.3290). 부호화 12.92c (c ≤ 0.0031308), 1.055 c^(1/2.4) − 0.055 | Stokes+1996 v1.10 (w3.org/Graphics/Color/sRGB)와 CSS Color 4 CR 초안 §10.2, 11.3, 19 **[원문]**; IEC 61966-2-1 **[미확인]** |
| AB와 pivot | f_ν = 3631 Jy 10^(−0.4 m) (정확히는 10^(−48.6/2.5) = 3630.78 Jy); 1 nanomaggy = 3.631e-6 Jy. 대역의 f_ν → f_λ 변환에는 pivot 파장 λ_p = √(∫λT dλ / ∫T dλ/λ)를 쓴다(SVO 정의) | Tonry+2012 식 1–2, Fukugita+1996 식 7, LS DR10 설명 **[원문]**; SVO 정의문 **[실호출]** |
| 필터 pivot (Å) | DECam g 4808.5, r 6417.6, i 7814.6, z 9168.9; PS1 g 4849.1, r 6201.2, i 7535.0, z 8674.2, y 9627.8; SDSS u 3556.5, g 4702.5, r 6175.6, i 7490.0, z 8946.7. DECam g r z는 DES DR1 대역 표(대기 포함)에서 에이전트가 따로 계산한 값(4808.5, 6417.6, 9168.9)과도 같다 | SVO Filter Profile Service(svo2.cab.inta-csic.es/theory/fps) **[실호출]**; DES DR1 표 **[원문, 에이전트 계산]** |
| 주의: 유효파장 | SDSS 3551/4686/6166/7480/8932는 Fukugita+1996 표에 **없다**(Gunn 2001 필터 파일 머리말의 "preliminary" 값). Fukugita 표 2a(대기 1.2) λ_eff 3540/4770/6222/7632/9049. 우리는 SVO의 pivot을 쓴다 | Fukugita+1996 AJ 111, 1748 표 2a·2b **[원문]**; Gunn 파일 **[원문]** |
| Gaia | pivot BP 510.97, G 621.79, RP 776.91 nm; AB 영점 25.3540, 25.8010, 25.1040 / Vega 영점 25.3385, 25.6874, 24.7479 → m_AB − m_Vega = +0.0155 (BP), +0.1136 (G), +0.3561 (RP) | Riello+2021, A&A 649, A3 (arXiv 2012.01916), 표 3 **[원문]**(EDR3 값; DR3 광도는 EDR3와 같다는 것은 이 세션에서 확인하지 않음) |
| LS 포화 | MASKBITS 비트 2 SATUR_G, 3 SATUR_R, 4 SATUR_Z, 14 SATUR_I(DR10에서 처음 쓰임) | legacysurvey.org/dr10/bitmasks **[원문]** |
| LS 광도 | AB 자연 DECam 계, m = 22.5 − 2.5 log10(nanomaggy), σ_m = 1.0857 / (f √ivar). 이 저장소의 `std_mag__ls_*`는 소광 보정 **전** 값(원 플럭스와 일치, 이 세션에서 확인) | LS DR10 설명 **[원문]**; `Preprocess/units.py` **[원문]** |
| 겉보기 색의 기준표 | 별 색 표(PHOENIX / TLUSTY × CIE 2006 기반 2° 관측자, 360–830 nm). 표 1이 2300–12,000 K 흑체, 표 5가 M9.5V–O1V 주계열 107행. **이들의 "16진 코드"는 감마 없는 선형 값이고 원색은 (0.67,0.33) (0.21,0.71) (0.15,0.06)(sRGB 아님), 백색 D65 (0.3127, 0.3291), 범위 밖은 −min(rgb)를 더하고 최댓값으로 나눈다** (Spec2Col.py 79–94, 102–106, 137–138행). 그래서 sRGB 감마 부호화 값과 직접 비교할 수 없다 | Harre & Heller 2021, AN 342, 578 (arXiv 2101.06254) 표 1·5, Spec2Col.py **[원문]** |
| 그 기준표와 우리 값 | 흑체 2300–3500 K에서 우리 색도는 Δx ≈ −0.006, Δy ≈ 0. **이유(해석)**: 관측자 함수가 다르다(그들은 CIE 2006 원추 기반 2° 관측자 [원문], 우리는 CIE 1931 2°의 Wyman 근사). 이 크기의 차이를 두 관측자 함수가 실제로 만드는지는 CIE 2006 표를 가져다 계산해 분리하지 **않았다**(미확인); 작은 차이(Δx 0.006 ≈ MacAdam 타원 크기의 몇 배 이하)로 두고 기본 색의 합격 판단(R1)에는 쓰지 않는다. 그들의 방식(선형, HDTV 원색, 최댓값 정규화)으로 바꾸면 채널 차이 ≤ 0.03 | 이 세션 계산(`app/tests/test_display.py`) |
| 지각 한계 | ΔE*ab ≈ 2.3이 한 번 알아챌 수 있는 차이(JND). 이 값은 Mahy+1994의 평균 타원 반경이고 정확한 문턱이 아니다 | Sharma & Trussell 1997, IEEE TIP 6(7), 901 (arXiv cs/0109116)이 Mahy+1994를 인용 **[원문]**; Mahy+1994 본문 **[미확인]**(Wiley 403) |
| CIELAB | L* = 116 f(Y/Yn) − 16, a* = 500[f(X/Xn) − f(Y/Yn)], b* = 200[f(Y/Yn) − f(Z/Zn)]; f(t) = t^(1/3) (t > 216/24389), 아니면 (κt + 16)/116, κ = 24389/27; ΔE*ab는 유클리드 거리. 백색은 sRGB 행렬의 D65 (0.95046, 1, 1.08906) | Lindbloom 페이지 **[원문]** |
| 향상 색 | Lupton+2004 식 2: I = (r+g+b)/3, R = r f(I)/I …, 최댓값이 1을 넘으면 셋을 모두 나눔(색 보존). Legacy Surveys 뷰어의 실제 함수는 `legacypipe/survey.py`의 `sdss_rgb`(492행): 척도 g = (평면 2 = 파랑, 6.0), r = (1 = 초록, 3.4), z = (0 = 빨강, 2.2), m = 0.03, Q = 20, 입력은 nanomaggy, `fI = arcsinh(Q I)/√Q`, 출력은 `clip((img·scale + m)·fI/I, 0, 1)`(Lupton처럼 최댓값으로 나누지 않고 흰색으로 자른다). 뷰어의 `dr2_rgb`(views.py 6389–6390)가 같은 척도를 쓴다. **DR10 4대역 "griz" 층은 다른 혼합(g→B .75, r→G .5/B .25, i→R .25/G .5, z→R .75, 신장 1.5)을 쓴다.** | Lupton+2004 PASP 116, 133 (astro-ph/0312483, arXiv v1) **[원문]**; legacypipe `survey.py`, imagine `views.py` main 가지 **[원문]**(커밋 해시와 배포된 뷰어가 main과 같은지는 **[미확인]**); legacysurvey.org FAQ(숫자 없음) |

### 1.3 채택·기각 (이유)
* **보간: PCHIP 채택, 구간 선형은 선택지로 남김.** 지시서 초안은 "log f_λ 구간 선형 보간". 실제 스펙트럼을 보기 전에 합성 SED 12개(흑체 3000–30000 K 8개, 멱법칙 f_λ ∝ λ^−1, λ^−2, λ^−3, 4000 Å 단절 은하형 1개)로 폐쇄 시험(대역의 pivot 파장에서만 합성한 측광 → 색, 대 SED의 직접 CIE 색): ΔE*ab 중앙값 선형 **4.6**, 로그 λ 선형 3.7, **PCHIP 3.2**; 최댓값 9.0 / 6.0 / **5.5**(3000 K 흑체가 선형의 최댓값). 로그 λ 선형은 멱법칙에는 정확하지만(ΔE 0) 흑체에서 선형·PCHIP보다 나쁜 구간이 있다. 이 시험은 필터 폭·실제 SED의 선·관측 효과를 뺀 것이다. 실제 스펙트럼 측정에서 두 보간 모두 보고한다(사전 등록 기본 = PCHIP). 코드 `object_colour.INTERPOLATION`.
  * **PCHIP의 출처**: 단조 조건은 Fritsch & Carlson 1980, SIAM J. Numer. Anal. 17(2), 238–246 (DOI 10.1137/0717021); 이웃 기울기의 가중 조화평균과 끝 기울기 공식은 Fritsch & Butland 1984, SIAM J. Sci. Stat. Comput. 5(2), 300–304 (DOI 10.1137/0905021)이고 scipy `PchipInterpolator`가 이를 쓴다(scipy 문서의 참고문헌 [원문]). **서지는 Crossref로 확인했고 두 논문의 원문은 유료라 읽지 못했다**(공식은 scipy 문서와 구현을 따른다: `_pchip_slopes`가 `PchipInterpolator`와 같다는 것은 시험으로 확인했다). 단조(overshoot 없음)가 이 용도에 중요한 이유: f_λ의 로그가 노드 사이에서 튀면 청색 끝 외삽과 색도가 흔들린다.
  * **사전 등록 M0(공식 측정; 합성 SED 17개 = 흑체 12 + 멱법칙 4 + 단절 은하형 1, 이 컨테이너, 커밋 2712b20, dirty=false)**: ΔE*ab 중앙값 PCHIP **2.94**(p90 5.07, 최댓값 5.46), 구간 선형 4.50(p90 7.61, 최댓값 8.97); 5 nm 대 1 nm 적분 간격의 색 차이 최댓값 0.54. 위의 3.2 / 4.6은 구현 중 쓴 12개 개발 세트의 값이다(세트가 달라 수치가 다르다). **폐쇄 ΔE 중앙값은 두 세트 모두 JND 2.3을 넘는다**: 측광 4점에서 색을 재구성하는 방법의 하한 오차가 한 번 알아챌 수 있는 차이보다 크다. 그래서 "색이 정확하다"가 아니라 "겉보기 색의 근사다"로 쓴다(사전 등록 R1의 5는 JND 주장이 아니라 지시서가 제안한 합격선).
* **파란 끝은 외삽.** SDSS u가 있으면 청색 끝 노드로 쓰고(S/N ≥ 5), 없으면 g–r 기울기를 380 nm까지 이어 `blue_extrapolated`로 표시한다. 대안(블랙바디 적합, 스펙트럼 템플릿)은 천체 종류를 가정해야 해서 기각.
* **휘도 고정 Y = 0.40.** 지시서: 밝기는 버리고 어두운 천체도 보이게. Y = 0.30은 칙칙하고(흑체 견본을 눈으로 비교) 0.55는 너무 연하다. 0.40에서 M형(3000 K)은 주황, 태양형은 거의 중성, 뜨거운 별은 연한 파랑으로 읽힌다. 색역 밖 색은 같은 휘도의 회색 쪽으로 채도를 깎는다(색조 보존).
* **소광·적색이동 보정은 기본 꺼짐.** 기본은 눈이 보는 색. 은하 소광 보정은 LS `MW_TRANSMISSION`이 있는 천체만(`m + 2.5 log10 T`), 체크박스, 기본 꺼짐. PS1·SDSS·Gaia 측광은 이 열이 없어 보정하지 않는다(상세 패널에 "observed").
* **포화한 밝은 별.** LS g 또는 r이 포화(SATUR_G/R)면 PS1·SDSS도 같은 밝기에서 포화하므로 LS·PS1·SDSS를 건너뛰고 Gaia BP/RP로 간다. 포화가 i·z에만 있으면 그 대역만 뺀다. PS1 포화 플래그는 결과표에 없다.
* **향상 모드는 뷰어의 grz 합성(`sdss_rgb`)을 따르되 색만 쓴다.** 셋째 대역(z)이 없는 천체(Gaia만)는 색이 없다. 뷰어는 최댓값으로 나누지 않고 흰색으로 자르지만, 점 하나의 색에는 밝기가 없으므로 최댓값 정규화를 쓴다. 범례에 "과장됨"을 표시한다. DR10 4대역 층의 혼합은 따르지 않는다(grz 층과 다르다는 점은 사용자에게 알림이 필요하면 후속).
* **기각:** Harre & Heller의 16진 코드를 그대로 쓰기(감마 없음·HDTV 원색: 화면에 그대로 쓰면 어둡고 색이 틀림); 지각 균등 색공간에서 보간; 천체 종류별 템플릿.

## 2. 클릭하면 실제 스펙트럼 (C): 서비스

한 번의 선택 = 서비스당 요청 한 번(DESI만 find + retrieve 두 번), 서비스별 연속 요청 사이 3초 이상, 시간 제한 30초, 캐시 `$V2_CACHE_DIR/spectra/<서비스>/<키>.npz`(`V2_CACHE=0` 존중), 검색 실행 중에는 아무것도 받지 않는다. 스펙트럼 탭이 보일 때만 요청한다.

| 서비스 | 경로·형식 | 확인 |
|---|---|---|
| SDSS | `https://data.sdss.org/sas/dr17/sdss/spectro/redux/{RUN2D}/spectra/lite/{PLATE:04d}/spec-{PLATE:04d}-{MJD}-{FIBER:04d}.fits` (172,800 B 또는 218,880 B). RUN2D는 SDSS-I/II = `26`, BOSS/eBOSS = `v5_13_2`; specobjid의 10–23비트(`(id >> 10) & 0x3FFF`; 병합 검토 때 "12–23"을 고침)가 run2d를 담는다(SDSS-I/II 26 [실호출 9,999개 전부]; BOSS 예 1302 = v5_13_2 [실호출: 4222-55444-275가 첫 시도로 받아짐]). HDU1 COADD: flux, loglam, ivar, and_mask(…); HDU2 SPALL/SPECOBJ에 Z. 파장 = 10^loglam, 진공·태양중심; 헤더 BUNIT '1E-17 erg/cm^2/s/Ang', VACUUM = T | **[원문]** sdss4.org spectro_basics, SDSS 데이터 모델; **[실호출]** 2건 |
| DESI DR1 | SPARCL REST(클라이언트 없이): `POST https://astrosparcl.datalab.noirlab.edu/api/find/?limit=50` JSON `{"outfields":["sparcl_id","specid"],"search":[["specid",TargetID],["data_release","DESI-DR1"]]}` → `[meta, 레코드…]`; `POST /api/spectras/?include=…&format=json&dataset_list=DESI-DR1&units=False`, 본문 = sparcl_id 목록 → `[상태, 레코드…]`. 레코드: wavelength, flux, ivar, mask(0 = 좋음), redshift, survey, program, healpix, spectype, specprimary. B/R/Z가 이어진 7,781픽셀(3600–9824 Å, 0.8 Å), 478 kB. **TargetID는 survey·program마다 유일하지 않아** 행의 survey/program/healpix와 같은 레코드를 고르고 없으면 specprimary. 기본 형식 `pkl`은 파이썬 피클이라 **절대 풀지 않는다**; `format=json`은 문서에 없지만 동작한다 | **[원문]** SPARCL 문서·Juneau+2024(arXiv 2401.05576); **[실호출]**; `format=json` 문서 없음 **[미확인]**; 수치 상한(요청 제한) **[미확인]**, 2025-07부터 HTTP 429로 제한한다고 문서에 있음 |
| LAMOST | `https://dr5.lamost.org/spectrum/fits/{ObsID}` → gzip FITS, 기본 HDU 하나 `(5, N)` = flux, 역분산, 파장, and_mask, or_mask(N = 3909, 3700–9099 Å); 헤더 Z, VACUUM = T, HELIO = T. **플럭스 단위는 FITS와 DR5 문서에 없고 GAVO는 "count", DR6는 ssa_fluxcalib = RELATIVE라서 "상대 플럭스"로 그린다** | **[원문]** DR5 문서; **[실호출]** (4.6 s); 플럭스 단위 **[미확인]** |
| Gaia XP | ESA 아카이브는 2026-12-01에 "DR4 준비로 일시 중단"(HTTP 200 + HTML)이라 **ESA 경로(`astroquery.gaia.Gaia.load_data(retrieval_type='XP_SAMPLED')`, 5,000 원천 제한)는 시험하지 못했다.** 대신 ARI 하이델베르크 TAP(Gaia 자료센터 미러)에 `SELECT … FROM gaiadr3.xp_sampled_mean_spectrum JOIN gaiadr3.gaia_source USING(source_id) WHERE source_id = <정확한 id>`. 343점, 파장 336 + 2i nm, 플럭스 W m⁻² nm⁻¹(= 1e19 × 1e-17 erg s⁻¹ cm⁻² Å⁻¹로 환산). 표본 스펙트럼은 G < 15인 원천만 있다 | **[원문]** De Angeli+2023 (arXiv 2206.06143), Montegriffo+2023 (2206.06205); **[실호출]** ARI(1.2–1.3 s); ESA **[미확인]** |

* **Gaia XP: G < 15 는 필요조건일 뿐이다 (M3, 2026-12-01).** 사전 등록 M3에서 G < 15인 별 20개 중 2개가 XP 샘플 스펙트럼을 못 받았다. 한 건씩 ARI TAP에서 `gaia_source`를 조회한 사후 진단(요청 1건, 측정 아님)에서 두 천체(Gaia DR3 4050346677743390080, G = 14.95; 4309253289244635648, G = 12.69)는 `has_xp_sampled = 0`이고 `has_xp_continuous = 0`이었다: Gaia가 그 천체의 XP 스펙트럼을 발행하지 않았다. 세 번째 실패(4564460241668270464, G = 12.38)는 `has_xp_sampled = 1`인데 컨테이너 프록시 오류(`ProxyError`)로 받지 못한 일시적 접속 실패다. 그래서 앱 메시지를 "(G < 15에서만 존재하며 그보다 밝아도 모든 천체에 있지는 않다)"로 고쳤다. `has_xp_sampled`를 미리 조회해 이유를 구분하는 것은 하지 않았다(요청 형식을 바꾸는 일이라 후속).
* **Gaia XP 재시험의 근거 (ADDENDUM 2, 2026-12-01)**: 클릭할 때 `gaia_source`의 `has_xp_sampled`를 함께 조회한다(LEFT OUTER JOIN, 요청 한 번). 열의 존재와 동작은 **ARI 아카이브 질의로 확인했고 Gaia DR3 데이터 모델의 정의 문서 원문은 읽지 않았다**(미확인). 이 아카이브의 ADQL 해석기는 `has_xp_sampled = 1`을 "boolean = integer" 오류로, `= TRUE`를 문법 오류로 거절하므로 플래그는 열로 받아 로컬에서 거른다. `random_index`는 Gaia DR3 `gaia_source`의 재현 가능한 부분집합용 열이다(질의에 쓰이며 ARI에서 동작을 확인했다). 앞 200개 중 `has_xp_sampled = 1`이 179개(89.5 %)였다.
* **다시 그리기 시간의 기준 (평가 세션 결정 5, 2026-12-01)**: 사용자가 지연을 느끼지 않는 한계를 0.1 s로 본다(Nielsen 1993, *Usability Engineering*, 5장). **서지만 평가 세션의 지시로 인용했고 원문은 읽지 못했다**(미확인). 이 앱의 측정은 컨테이너의 소프트웨어 렌더링 값이라 사용자 PC의 값이 아니다.


### 2.1 기각한 경로 (이유)
* **sparclclient**: 휠 127,631 B지만 의존성이 specutils, spectres, numpy < 2.4, pyjwt 등 31개 패키지(깨끗한 환경 pip dry-run). REST + JSON이 같은 일을 한다. 앱 번들 크기·`constraints.txt` 부담을 피한다.
* **`astroquery.sdss.SDSS.get_spectra`**: 전체 파일(1.27 MB)을 받고 SkyServer에 run2d를 따로 묻는다(2.6 s). SAS 직접 URL이 요청 1회·0.17 MB다.
* **DESI를 HTTP Range로 healpix 파일에서 직접 읽기**: 31개 요청·0.62 MB로 가능하지만(에이전트 시제품), 한 선택에 요청 1회 규칙에 어긋나고 survey·program을 RA/Dec에서 알 수 없다. SPARCL이 대안.
* **SDSS "optical spectrum" 웹 서비스**: 스크립트 접근 403이었다 **[실호출]**.
* **SDSS-V(DR18/19) 스펙트럼**: catalogid 기준 경로가 다르다(`spectro/boss/redux/v6_1_3/…`). 이번에는 지원하지 않는다(DR18 분광 표에 SDSS-V 행이 있으면 "no spectrum"으로 끝난다).

### 2.2 이 저장소에서 알게 된 사실: 앱이 64비트 식별자를 float64로 읽던 오류 (이번에 고침)
* **처음 판단이 틀렸다(정정).** 저장된 `classified_objects.csv`의 Gaia `source_id`가 모두 128의 배수인 것을 보고 "결과 파일에서 이미 float64로 반올림됐다"고 적었으나, **128의 배수는 Gaia DR3 source_id의 원래 성질**이다(프록시마 5853498713190525696, 바너드 별 4472832130942575872, DR3 첫 행 4295806720도 모두 128의 배수). 계획 세션이 committed 결과 176개 파일의 2^53 이상 Gaia id 2,612개 중 1,886개가 float64로 표현할 수 없는 값임을 보여 **CSV 글자는 정확함**을 확인했다. 파이프라인 단계는 `Preprocess/table_io.read_table`(2.23.0)로 ID를 글자로 읽는다.
* **실제 원인과 결함**: 앱의 `qt_app.load_results`가 `pd.read_csv(path, low_memory=False)`를 dtype 없이 썼다. 결측이 있는 64비트 정수 열은 float64가 되어 끝자리가 틀어진다(Gaia 3902903753300361600 → 3.9029037533003617e+18; DESI 39628010558588344 → 3.9628010558588344e+16; SDSS specobjid 1388316819500066816 → 1.3883168195000668e+18). 그래서 **앱의 Export(CSV)가 깨진 ID를 썼다**(표시 열에도 영향). CHANGELOG 2.23.0의 `table_io`는 "2–5단계와 분류기"만 다뤘고 앱의 결과 읽기는 빠졌다. git 이력이 2.38.0(2026-10-25) 스쿼시에서 시작해 그 줄의 도입 시점은 알 수 없고, 그 줄은 그때부터 바뀐 적이 없다.
* **고침**: `qt_app.read_results`가 `table_io.read_table`(같은 ID 열 목록)로 ID를 글자로 읽고, 앱에서만 LAMOST `ObsID`도 글자로 읽는다(파이프라인의 `ID_NAMES`는 건드리지 않았다: 그러면 출력 바이트가 바뀔 수 있다). 시험: 불러오기 → 내보내기 왕복에서 Gaia / DESI / SDSS / LAMOST id가 글자 그대로. 앱의 다른 `read_csv`는 `source_association.csv`(`catalog_object_id`를 이미 글자로 읽음)뿐이고 북마크·coverage는 JSON이다. Gaia XP는 이제 정확한 id 하나로 묻는다.
* source_id로 표를 합치는 측정 도구는 `table_io` 또는 `int_keys` 가드를 거친다(계획 세션 확인; 이번에 다시 점검하지 않았다).

## 3. 원소 선 (C)

`app/line_list.csv`: 진공 파장(Å), 원소, 이온, 종류, 적용 클래스, 강한 선 여부, 카탈로그 적합 열 키, 출처, 확인 수준. 위치 = 진공 파장 × (1 + z), z는 **그 스펙트럼 자체**의 적색이동(그 서베이의 z).

### 3.1 파장 출처와 변환
* 출처: NIST 원자 스펙트럼 데이터베이스(진공/공기 모두 질의), SDSS spZline 데이터 모델·classic linestable, fastspecfit `emlines.ecsv`, Buton+2013 표 1, Pavlenko+2020 표 2, Thomas+2013, Sarzi+2006, Lépine+2007 **[원문]**. 공기 → 진공: SDSS DR9+는 Ciddor(1996) 기반 `AIR = VAC / (1 + 5.792105e-2/(238.0185 − s²) + 1.67917e-3/(57.362 − s²))`, s = 1e4/VAC(Å) (sdss.org/dr19/tutorials/conversions **[원문]**); NIST는 Peck & Reeder 1972(표준 공기) **[원문, ASD 도움말]**. 18개 NIST 공기/진공 쌍(2796–8664 Å)에서 공식들이 0.005 Å 안에서 일치한다. Hα 공기 6562.80 → 진공 6564.61. Ciddor·Morton·Peck–Reeder 원 논문은 **[미확인]**.
* **내가 처음에 에이전트에게 준 값 중 틀렸던 것(공기 값)**: Mg b 5167.32 / 5172.68 / 5183.62는 공기 값이다(진공 5168.76 / 5174.13 / 5185.05); Balmer 한계 3646은 공기(진공 3647.00, NIST 준위에서 계산); He I 6678은 공기(진공 6679.995), 4472는 어느 쪽도 아니었다(진공 4472.73). TiO "7600–7700"은 대역 머리가 아니라 O2 A 띠와 겹친다. 시험이 이 값들을 고정한다(`test_the_line_list_is_in_vacuum_and_has_what_the_display_needs`).
* 서로 다른 출처가 0.05 Å 넘게 어긋나는 곳: SDSS classic linestable의 Lyα 1215.24(NIST 1215.67), Na 5895.6(D선 진공 평균 5894.57), Mg 5176.7(b 삼중선 평균 5175.98)는 선 뭉치의 중심값이고 성분 파장이 아니다. N V, Si IV, C IV, Al III, Mg II도 뭉치 중심. spZline에도 공기 값 [O I] 6363.776이 섞여 있다. Thomas+2013 표 1(공기)은 NIST보다 0.07–0.14 Å 낮다. **이 목록은 NIST 성분 파장을 쓴다.**
* G 띠: SDSS 4305.61(공기 4304.40), Lick G4300 지수 대역 4281.4–4316.4(공기, 중심 4298.9 공기 = 4300.08 진공; Kurucz 라이브러리 논문 astro-ph/0404010이 그 표를 싣는다). Worthey 1994 본문은 **[미확인]**.
* TiO 머리: Pavlenko+2020 표 2(공기 6192.5, 7054, 7589 → 진공 6194.2, 7055.9, 7591.1; 7591은 O2 A 띠 안). ε 머리 8432는 매질을 적지 않아 **목록에 넣지 않았다.**
* 지구 대기 흡수: O2 B 6862.1–6964.6, O2 A 7585.8–7703.0(Buton+2013 표 1; 공기/진공 **[미확인]**, 마스크로는 진공 환산에 약 2 Å 더함). 이 띠의 폭은 "해석하지 말 것" 음영의 가장자리로만 쓴다.

### 3.2 "측정됨"의 정직성 규칙
선이 **있다**고 표시(실선, 굵게, S/N 숫자)하는 것은 그 서베이의 카탈로그 적합이 flux / flux_err ≥ 3일 때만이다. 나머지는 **예상 위치**(옅은 점선)다. 이 앱은 선을 검출하거나 등가폭을 재지 않는다.
* 적합이 있는 선: Hα, Hβ, [N II] 6585, [O III] 5008(SDSS·DESI), [O II] 3727/3730(DESI만; 이중선 합 적합이라 두 성분을 함께 표시). 결과표의 열 이름: SDSS `sdss_dr18_spectroscopy__line_{ha,hb,nii6584,oiii5007}_flux(_err)`, DESI `desi_dr1_fastspecfit__line_{ha,hb,nii6584,oii3727,oiii5007}_flux(_err)`(이 세션에서 committed reference 결과로 확인).
* 흡수선은 카탈로그 적합이 없어 항상 "예상 위치".
* **S/N 정의의 한계**: SDSS Portsmouth 문서(DR17 galaxy_portsmouth, Thomas+2013)는 AoN(진폭/잡음) > 2만 정의하고 flux / flux_err를 S/N이라 적지 않는다(Sarzi+2006 GANDALF는 적합 잔차의 biweight 산포 대비 진폭). fastspecfit 데이터 모델에도 선 S/N 열이 없고 `FLUX * sqrt(FLUX_IVAR)`는 에이전트의 유도다. 그래서 "S/N 3"은 flux/flux_err ≥ 3이라는 이 앱의 정의이고 각 서베이의 공식 정의가 아니다. 상세 패널·툴팁에 그렇게 적는다.
* 다음 후보: 자체 선 검출·등가폭(Portsmouth / FastSpecFit 대비 검증이 먼저 필요), [Fe/H](LAMOST LASP)·[M/H](Gaia GSP-Spec, 플래그 통과분)는 카탈로그 값을 텍스트로만 보이는 것은 이번 범위 밖.

## 4. 읽지 못한 것 (한 곳에)
IEC 61966-2-1; Mahy+1994 본문; CIE 15 / CIE 1931 원표(D65 값은 Lindbloom); PASP 조판본 Lupton+2004; legacypipe 커밋 해시·배포된 뷰어가 main과 같은지·LS DECam 필터 곡선 파일; Doi+2010; Dey+2019; Schlafly+2012; Gaia DR3 문서(서버 점검 중); Mokrzycki & Tatol 2011; Wyman 부록 코드; Ciddor 1996, Morton 1991·2000, Peck & Reeder 1972, Worthey 1994, Reid+95, Hawley+96; vanden Berk 2001(fastspecfit 머리말을 통해서만); Hinkle Kitt Peak 아틀라스; LAMOST DR 문서 중 플럭스 단위·다운로드 정책·요청 제한; SPARCL 수치 제한·진공 명시·`format=json` 문서; SDSS SPPIXMASK 비트 의미; ESA DataLink 동작과 압축 파일 이름·단위 문구; Gaia 진공/공기; DESI 요청 제한과 선 S/N 규칙(데이터 모델 너머).
