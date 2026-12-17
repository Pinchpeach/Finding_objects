# 문헌 조사 R — 2MASS 품질 플래그, VVDS 측광 위치 정확도, WISE AGN 색 기준 오염, gri 고적색편이 식 (2026-12-17)

요청자: 연구 방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3). 우선순위 R1 → R2 → R4 → R3.
표기: ✔원문 = 본문 직접 확인 / ✔초록 = 초록만 / 2차 = 검색 요약·다른 논문 인용 / ✗미확인 = 확인 못 함.
제약: VizieR·IRSA 등 아카이브 데이터 조회 없음. 문서 페이지(2MASS Explanatory Supplement 정적 HTML)와 arXiv 원문만 읽음.

---

## R1. 2MASS PSC `ph_qual` 정의

출처: 2MASS All-Sky Data Release Explanatory Supplement, 정적 HTML `ipac.caltech.edu/2mass/releases/allsky/doc/seca2_3a.html` (PSC 열 설명 페이지; 표지의 Cutri+2003 인용은 이 페이지에서 확인하지 못함 → "Explanatory Supplement (Cutri+2003 계열)"로만 표기, ✗ 저자 표기 미확인).

| 값 | 원문 정의 (요지) | 표시 |
|---|---|---|
| 구성 | 밴드마다 한 글자, [J][H][Ks] 세 글자. 전체 측광 품질 요약 | ✔원문 |
| **U** | "Upper limit on magnitude." 해당 밴드에서 미검출 (rd_flg="0") 이거나, 검출됐지만 세 밴드와 일관되게 분해되지 않음 (rd_flg="6") | ✔원문 |
| U의 주의 | "ph_qual='U'는 반드시 그 위치에 플럭스가 없다는 뜻은 아니다." 검출 여부는 rd_flg로 판단 (rd_flg=0: 플럭스 미검출, rd_flg=6: 3밴드 비일관 분해로 플럭스는 검출) | ✔원문 |
| **X** | 위치에 검출은 있으나 어떤 알고리즘으로도 유효한 밝기 추정 불가 (rd_flg="9", 기본 등급 null) | ✔원문 |
| **Z** | 검출이 영상 아티팩트의 예측 위치와 연관 (cc_flg = C, D, G, P) | ✔원문 |
| **F** | rd_flg="1" 또는 "3"인데 측광 오차 [jhk]_cmsig를 신뢰성 있게 정하지 못함 (해당 열은 >8.0 플래그 값) | ✔원문 |
| **E** | 프로파일 피팅 적합도가 매우 나쁨 (rd_flg="2" and psf_chi>10), 또는 PSF 피팅 미수렴으로 애퍼처 등급 사용 (rd_flg="4"), 또는 프레임 수 부족 (rd_flg="1" or "2") | ✔원문 |
| A | 유효 측정 & [jhk]_snr>10 AND [jhk]_cmsig<0.10857 | ✔원문 |
| B | 유효 측정 & snr>7 AND cmsig<0.15510 | ✔원문 |
| C | 유효 측정 & snr>5 AND cmsig<0.21714 | ✔원문 |
| D | 유효 측정 & snr·cmsig 조건 없음 | ✔원문 |
| 우선순위 | 한 밴드에서 특정 범주에 해당하면 이후 범주는 검사하지 않음 ("precedence of the table") | ✔원문 (표 순서 전체는 이 페이지 텍스트에 모두 나오지 않음 → 정확한 순서는 ✗ 부분 확인) |

**U 상한 등급과 오차 열 (질문의 "95% 상한, 오차 null" 확인)**
- 기본 등급 열 `j_m` (H, Ks 동일 구조): 미검출이면 **"4″ 반경 애퍼처 측정으로부터 얻은 95% 신뢰 상한"** 이다 (✔원문, 페이지의 j_m 설명). 이 열은 "rd_flg[1]=9"인 경우에만 null.
- `j_cmsig`(보정된 측광 불확도): **rd_flg[1]="0" 또는 "6"(=U 상황)이면 null** (✔원문). 따라서 U 등급에는 측광 오차가 없다. 같은 원리로 Ks/H도 U면 cmsig는 null로 보는 것이 원문과 일치 (H·Ks 열은 같은 구조로 기술됨, 표 전체 열 단위 확인은 ✗ 미확인).
- `j_msigcom`(합성 총 불확도): 원문 설명이 있으나 U 일 때의 null 조건은 이 발췌에서 확인하지 못함 (✗ 미확인).
- F 범주의 cmsig는 "null"이 아니라 >8.0 플래그 값 (✔원문). **즉 "오차 있음 여부"를 판단할 때 `cmsig > 8.0`을 실제 오차로 쓰면 안 된다.**

**AllWISE 쪽 (2MASS 열 상한 표시)**: 이번 조사에서 AllWISE Explanatory Supplement 페이지를 열지 못했다 (✗ 미확인). 따라서 "AllWISE 목록에 딸린 2MASS 열이 상한을 어떻게 표시하는지"는 답하지 않는다. 필요하면 AllWISE 쪽 문서를 다음 요청으로 분리해 읽겠다.

---

## R2. VVDS 측광(CFH12K) 위치 정확도와 권고 매칭 반경

출처 3종 (모두 arXiv 원문 확인):
- Le Fèvre+2004, "VIRMOS deep imaging survey I: overview" (astro-ph/0306252). 
- McCracken+2003, "CFH12K BVRI optical data for the 0226-04 deep field" (astro-ph/0306254).
- 연결: 2004 개요는 "absolute calibration to the USNO reference catalogue (Monet et al 98) accurate to better than 0.3 arcsecond, while the relative position accuracy within the catalogs is better than 0.1 arcsec r.m.s." (✔원문, Le Fèvre+2004 §2 p.7).

| 항목 | 값·원문 | 표시 |
|---|---|---|
| 절대 위치 (USNO 기준) | 개요: 0.3″ 이내 (✔원문, 위 인용) | ✔원문 |
| 상대 위치 (카탈로그 내부) | 개요: 0.1″ rms 이내 (✔원문) | ✔원문 |
| 0226-04 deep 필드 절대 위치 (68%) | 초록: "68% of the catalogue sources have absolute per co-ordinate astrometric uncertainties less than |Δα|∼0.38″ and |Δδ|∼0.32″"; 내부 (filter 간) 0.08″ | ✔초록 (본문 §3에서도 같은 수치 확인 여부는 ✗) |
| USNO-A2.0 참조 표 자체의 정확도 | Deutsch(1999) 인용: 반경 방향 68%에서 약 0.25″ (§3.2) | ✔원문 |
| 외부 카탈로그 rms | "intrinsic accuracy of even the best external catalogues have rms uncertainties of around ∼0.2″ per co-ordinate" (§3.2) | ✔원문 |
| 최종 해 후 USNO 소스 rms | "RMS per-coordinate uncertainties of ∼0.3″ for the USNO sources and ∼0.05″ for overlapping sources" (§3.2, 3회 반복 p=3 후) | ✔원문 |
| USNO 잔차 분포 (Fig. 4) | "The inner and outer circles enclose 68% and 90% … radii of 0.5″ and 1.0″" | ✔원문 (그림 캡션) |
| I–B 간 상대 위치 (Fig. 5) | 68%·90%가 0.11″·0.26″ 안 | ✔원문 (그림 캡션) |
| 권고 매칭 반경 | **두 논문 모두 권고 반경을 명시하지 않음** | ✗미확인 |

**매칭 반경 계산 (내가 한 추정, 가정 명시)**: 0226-04 deep 값(σ_α≈0.38″, σ_δ≈0.32″)을 가우시안 1σ로 보고 평균 σ≈0.35″를 쓰면, 반경 방향 68% ≈ 1.51σ ≈ 0.53″, 90% ≈ 2.15σ ≈ 0.75″. 여기에 목록 쪽 오차(예: 상대 대상 목록의 위치 오차)를 제곱합으로 더해야 한다. 반면 USNO 기준 Fig. 4의 실측 90% 반경은 1.0″로 더 크다. 따라서 "VVDS 측광 단독 기준으로 90%를 덮으려면 최소 약 0.75″, USNO 기준 잔차 포함 시 약 1.0″" 수준이 원문 수치와 맞는다는 정도만 말할 수 있다. 실제 목록 간 매칭 반경은 상대 목록의 오차와 함께 정해야 하며, 이 수치를 그대로 기준으로 쓰면 안 된다 (추정치, 원문 권고 아님).

---

## R4. Richards+2002 및 Fan+1999/2000 의 gri 고적색편이 식

**결론 먼저**: 우리 규칙 `PS1-QSO-HIZ-001`의 계수 (g−r > 1.0, r−i < 0.08 + 0.42(g−r−0.96), g−r > 2.26)은 **Fan et al. 2000 (SDSS commissioning data II, The Spring Equatorial Stripe; arXiv astro-ph/9909169)의 gri 후보 기준 (c)와 (d)와 정확히 같다** (✔원문 — 해당 PDF의 "gri candidates" 목록 (1)(c), (1)(d)). Richards+2002나 Fan+1999의 계수는 다르다 (아래).

| 출처 | gri 식 | 표시 |
|---|---|---|
| Fan+2000 (astro-ph/9909169), 목록 (1) "gri candidates" | (a) i*<20; (b) u−g>2.0 or u>22.3; **(c) g−r>1.0; (d) r−i < 0.08 + 0.42(g−r−0.96) or g−r > 2.26**; (e) i−z<0.25 | ✔원문 |
| Fan+1999 (astro-ph/9903237), 식 (2) | (a) i*<20; (b) u−g>2.0 or u>22.3; (c) g−r>1.0; **(d) r−i < 0.2 + 0.42(g−r−1.0) or g−r > 2.3 (W. Voges private communication)**; (e) i−z<0.25 | ✔원문 |
| Richards+2002 (astro-ph/0202251) 식 (6), gri 포함 영역 (z≥3.6 목적) | A) σ_i<0.2; B) u−g>1.5 OR u>20.6; **C) g−r>0.7; D) g−r>2.1 OR r−i < 0.44(g−r) − 0.358**; E) −1.0<i−z<0.25 | ✔원문 |
| Richards+2002 식 (1), griz 이상치 (QSO HIZ 대상 조건) | A) g−r<1.0; B) u−g≥0.8; C) i≥19.1 OR u−g<2.5 | ✔원문 (다른 목적의 색 영역 조건; 우리 규칙과 직접 대응 아님) |

**차이 요약**: 우리 규칙은 Fan+2000 계수를 쓰면서 (c)의 g−r>1.0을 포함. Richards+2002는 별도 gri 영역 (C, D)를 쓰며 g−r>0.7과 r−i 경계 기울기 0.44, 절편 −0.358을 쓴다. Fan+1999는 절편 0.2 / 기준 1.0 / 2.3 (Voges 개인 교신 인용).

**주의 (식의 출처만 밝힌 것)**: 이 점은 "계수의 원래 출처"에 대한 답이다. 우리 규칙 본체가 Fan+2000을 근거로 설계되었다는 증거는 아니다. 또한 Fan+2000 식은 i*<20 제한 아래 gri 후보에 쓰인 것이므로, 우리 규칙이 다른 i 한계를 쓴다면 그 차이를 함께 기록해야 한다 (규칙 파일에서 i 한계는 이 조사 범위에서 확인하지 않음).

---

## R3. WISE W1−W2 ≥ 0.8 (WISE-AGN-001) 의 신뢰도·완전도와 은위·별 오염

| 항목 | 원문 | 표시 |
|---|---|---|
| Stern+2012 (arXiv 1205.0811) 기준 | W1−W2 ≥ 0.8, W2 ∼ 15.0 (10σ). COSMOS 2 deg², 61.9±5.4 deg⁻² (초록) | ✔초록 |
| Stern+2012 신뢰도·완전도 | IRAC(Stern+2005) 기준 AGN 123개 중 W1−W2 선택이 **95% 신뢰도, 78% 완전도**. IRAC 기준은 100% 신뢰로 가정한 값 | ✔원문 (본문 IRAC 비교 절) |
| Stern+2012 신뢰도 하한 | zCOSMOS 확인에서 "95% reliability rate … is actually a lower limit" | ✔원문 |
| **Stern+2012 은위 범위 제한** | "**In a high Galactic latitude survey, neither cool brown dwarfs nor dust-reddened stars will be significant contaminants at the flux limit of WISE.**" | ✔원문 |
| 별 오염 자체 | "only the coolest brown dwarfs and the most heavily dust-reddened stars will exhibit such red WISE colors"; Kirkpatrick+2011: 별 T1보다 늦은 것은 W1−W2 ≥ 0.8 | ✔원문 |
| Stern+2012 IRAC 쪽 Galactic 오염 | "Potential Galactic contaminants are brown dwarfs (cooler than spectral class T3) and AGB stars, … not expected to be a significant …" (IRAC 기준 절) | ✔원문 |
| **Assef+2013 (arXiv 1209.6055), Boötes 깊이 의존** | 같은 색 기준: COSMOS 깊이 (W2<15.05)에서 78% 완전도·94% 신뢰도; Boötes 전체 깊이에서 70%·70% (IRAC 기준 대조). "reliability from 95% to 70% … simply due to the modest increase in field depth" | ✔원문 |
| Assef+2013 오염원 | 깊어질수록 **z∼1–1.5 L* 은하**가 W1 한계에 들어와 급증 (IRAC의 [5.8]−[8.0]이 없어 WISE만으로는 제어 불가). 주된 오염: 저적색편이 항성 형성 은하 (약하고) 및 고적색편이 수동 은하 (WISE 대역에서 밝은). 갈락틱 별 언급 없음 | ✔원문 |
| Assef+2013 희귀 별 | "other populations such as some ULIRGs and brown dwarfs … too rare in comparison to AGN to be a significant source of contamination" | ✔원문 |
| Assef+2013 은하 보호 | 깊은 영역 신뢰도 회복을 위해 등급 의존 색 기준 (R90/R75)을 제안; 이 기준은 â>0.5 (AGN 우세) 제한을 씀 | ✔원문 |
| **AllWISE 카탈로그 (Assef+2018, arXiv 1706.09901) 은위 필터** | 공간 필터: **은경 30° 이내, 은위 10° 이내 제거** (Eisenhardt+2012 방식 인용). 이유: YSO, AGB 별, H II 영역 등 항성 오염 및 은면·은중심 집중 아티팩트 | ✔원문 (§3.1.1) |
| AllWISE 추가 필터 | H II 영역 (Anderson+2014), LDN·LBN 성운, 근거리 은하 (LVG, 2MASS XSC) 제거 | ✔원문 (§3.1.2–3.1.4) |
| YSO 색 선택 (Koenig+2012 계열) 잔여 오염 | 은하 잔여 약 10 deg⁻² 추정 (YSO 선택 한정) | 2차 (Gum 31 연구 인용; Koenig 2012 본문 미확인) |
| Koenig+2012 본문 AGN 신뢰도 | 검색에서 찾지 못함 | ✗미확인 |
| Taurus 등 근·중적외선 색 선택 | 은하와 AGB 별로부터 오염이 많아 보조 자료 필요 | 2차 (검색 요약) |

**N5 (WISE-AGN-001에 은하면 보호 조건 없음) 근거 정리**:
- 원문상 WISE 단일 색 기준의 주된 오염은 (1) 깊은 영역의 z∼1–1.5 은하와 (2) 수동·저광도 은하이다 (Assef+2013 ✔원문). 즉 깊이가 커질수록 신뢰도가 떨어진다 (95%→70%).
- 은면 보호는 Stern+2012가 "고은위 조사에서 별 오염은 무시할 만하다"고 한정한 것과, AllWISE(Assef+2018)가 은위 10° 이내를 별도로 자르는 것으로 뒷받침된다. 따라서 **은위·깊이 조건 없이 W1−W2 ≥ 0.8만 쓰는 규칙은 원문 전제 (고은위·얕은 깊이)를 벗어난다** (✔원문 근거).
- 은하 보호 조건의 구체 설계 (예: 등급 의존 또는 SED 기반) 는 Assef+2013 §3.2 방식이 원문상 대안이다.

---

## 요약 (R1–R4)

| 요청 | 결과 | 핵심 |
|---|---|---|
| R1 ph_qual | ✔원문 대부분 확보 | U=상한 (rd 0 또는 6), 95% 상한 (4″ 애퍼처) 은 j_m, cmsig null; F는 >8.0 플래그; X·E·F·Z·A–D 뜻 확보. AllWISE 쪽 미확인 |
| R2 VVDS 위치 | ✔원문 대부분 확보 | 절대 0.3″ (USNO), 상대 0.1″ rms, deep 68% 0.38″/0.32″; 권고 매칭 반경은 원문에 없음 (내 추정 0.75″/1.0″ 참고) |
| R4 gri 식 | ✔원문 확보 | 우리 PS1-QSO-HIZ-001 계수 = Fan+2000 (astro-ph/9909169) 목록 (1)(c)(d) 와 일치; Fan+1999·Richards+2002는 다름 |
| R3 WISE 오염 | ✔원문 대부분 확보 | Stern 95%/78% (IRAC 기준 대비), 고은위 한정 원문, Assef 깊이 의존 95→70%, AllWISE 은위 10° 필터; YSO·AGB의 AGN 색 기준 정량 오염은 미확인 |
