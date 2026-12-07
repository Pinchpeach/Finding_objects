# 조사 J: Gaia DR4 gaia_source.astrometric_params 값 표, 2015·2079의 의미, 기원(astrometry_origin)과의 관계

작성일: 2026-12-07
요청: 연구 방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3), 평가 세션 부탁으로 온 요청 J1–J4 (이전 조사 I의 후속)
범위: 캐시해 둔 DR4 문서 사본(gaia_source 데이터 모델, DR4 known issues, EDR3 논문 arXiv:2012.01533 텍스트) 확인. 새 자료 내려받기 없음.
표기: ✔원문 = 원문 인용으로 확인 / 계산 = 원문 표의 비트 정의로 직접 계산 / 요약만 = 추론이 섞임 / 찾지 못함 = 근거 없음

---

## 먼저 이해한 내용과 정정

- 요청의 필드는 `gaia_source.astrometric_params`(비트 코드)로 이해했습니다. 조사 I에서 확인한 대로입니다.
- 요청문의 "DR3 코드표(3/31/95)에 없는 값"이라는 표현은 정정이 필요합니다. **3/31/95는 DR3가 아니라 EDR3 논문에 이미 정의되어 있습니다.** ✔ EDR3 논문 원문: "astrometric_params_solved field ... which equals 3, 31, and 95, respectively for 2-p, 5-p, and 6-p solutions". 즉 3·31·95의 의미는 EDR3부터 동일합니다.
- 요청문 J2의 "2015 = 가속 해"는 문서 용어로는 **acceleration & jerk(10p) 해**입니다. 이유는 J2 본문에서 씁니다.

---

## J1. DR4 astrometric_params 값 표: 비트별 모수, 3·31·95의 모수 개수

### 비트 정의 (✔ gaia_source 데이터 모델 원문)

> "The bit–wise encoding in astrometric_params indicates which parameters have been estimated in AGIS (primary or secondary solution), or in a non-single star solution, and have been exported for this source. A set bit means the parameter was updated, an unset bit means the parameter was not updated. The least-significant bit corresponds to α = ra."

비트 순서 (원문 표 헤더, 최하위부터):

| 비트 | 모수 | 비트 | 모수 |
|---|---|---|---|
| 0 | α | 6 | C (pseudocolour, 유효 파수) |
| 1 | δ | 7 | μ̇α* (가속) |
| 2 | ϖ (시차) | 8 | μ̇δ (가속) |
| 3 | μα* | 9 | μ̈α* (저크) |
| 4 | μδ | 10 | μ̈δ (저크) |
| 5 | μr (방사 고유운동, 예약됨, 보통 설정 안 됨) | 11 | Orbital (궤도 모형) |
| | | 12 | VIM (변광 유도 이동체) |
| | | 13 | Resolved (분해된 쌍성 모형) |

- ✔ 원문: "The radial proper motion (μr) ... the sixth bit is therefore reserved for it ... in practice it will always be computed from a spectroscopic radial velocity and the estimated parallax, in which case the bit is not set."
- ✔ 원문: "Three more bits are used to indicate that the astrometry has been estimated with a non-single star model: orbital models, Variability-Induced Mover (VIM) models, or resolved-binary models."

### 3·31·95 (✔ 원문 표 행 + 계산)

- **3** = `0000000000000011`: bit 0–1 → α, δ → **2-모수**
- **31** = `0000000000011111`: bit 0–4 → α, δ, ϖ, μα*, μδ → **5-모수**
- **95** = `0000000001011111`: bit 0–4 + bit 6(C) → **6-모수** (5 + pseudocolour)

원문 확인: 데이터 모델 본문 "This flag is only evaluated for sources having 6-parameter solutions (i.e. astrometric_params = 95)"; 2-모수는 "In case of a 2-parameter solution (i.e. astrometric_params = 3)". ✔ 같은 EDR3 논문의 "3, 31, 95 for 2-p, 5-p, 6-p"와 일치.

---

## J2. 2015와 2079의 뜻 (비트 해석 + 원문 대응)

### 비트로 풀기 (계산 — 원문 표의 행과 대조 완료)

- **2015** = `0000011111011111` = bit 0–4, bit 6–10 (bit 5 = μr 미설정)
  → α, δ, ϖ, μα*, μδ, C, μ̇α*, μ̇δ, μ̈α*, μ̈δ — 10개 모수. 원문 표에서 체크 10개.
  → 원문 대응: "acceleration&jerk solutions (10p-solutions)" ✔. 즉 **10-모수 가속+저크 해**. (이 문장에서 9차원 오차 타원은 pseudocolour를 뺀 값이라고 되어 있음 ✔)
- **2079** = `0000100000011111` = bit 0–4, bit 11 (Orbital)
  → 5-모수 + 궤도 모형 비트. 원문 표에서 체크 6개.
  → 원문 대응: 세 개의 NSS 비트 중 하나인 Orbital ✔.

### 원문에 이 값이 직접 나오는지

- 표 행으로는 나오지만 2015·2079의 **이름(해 종류)을 붙인 문장은 원문에 없습니다.** 찾지 못함.
- 대신 known issue 원문이 NSS 원천 중 위치·고유운동 공란인 집단을 이렇게 적고 있습니다 (✔):
  - "all 2,995,624 sources with JerkColour solutions"
  - "the 539,790 sources with OrbitalPoorlyConstrained solutions"
  - "the 1,108 sources with AstroSpectroSB2 solutions"
  - "These parameters can be still be found in the respective 'nss_acceleration_astro' and 'nss_two_body_orbit' tables."
- 이 세 집단이 2015(10p 가속+저크)와 2079(5p+궤도) 중 어디에 대응하는지는 **요약만(추정)**: JerkColour ↔ 2015, OrbitalPoorlyConstrained·AstroSpectroSB2 ↔ 2079. 원문에 코드 번호와 짝지은 표는 없습니다.

### 7·9 등 다른 행 (참고)

- 479 = `0000000111011111` (bit 0–4, 6–8: C와 μ̇α*, μ̇δ 포함). 표에 행은 있으나 이름을 붙인 원문은 찾지 못함.

### 요약 (J2)

- 2015: 10모수 가속+저크 해 (계산 ✔ + 원문 "10p-solutions" ✔). 해 종류 이름 대응은 추정.
- 2079: 5모수 + 궤도 모형 (계산 ✔). 해 종류 이름 대응은 추정.

---

## J3. crowded_field_source / gaia_source_environment 원천이 갖는 astrometric_params 값

- ✔ astrometric_params 정의 원문은 "estimated in AGIS (primary or secondary solution), or in a non-single star solution"이라고만 씁니다. **SEApipe(gaia_source_environment)나 CF(crowded_field_source)를 명시하지 않습니다.**
- ✔ 캐시한 gaia_source_environment 데이터 모델 페이지(dm_gse) 텍스트에서 `astrometric_params` 필드명을 찾지 못했습니다. 이 페이지에 필드 정의가 없다는 뜻입니다. 확인 범위는 캐시본에 한정됩니다.
- 미확인 — crowded_field_source 데이터 모델 페이지는 캐시하지 않아 확인하지 못했습니다.
- 찾지 못함 — "SEApipe 기원 원천의 값은 X, CF 기원은 Y"라고 적은 문서는 찾지 못했습니다.

요약: 원천별 값 표는 없습니다. gaia_source 자체 문서만 AGIS와 NSS를 언급합니다.

---

## J4. astrometric_params와 astrometry_origin의 관계를 설명하는 문장

관련 원문은 다음과 같습니다.

1. ✔ known issue (핵심): "Consequently, the value taken by the 'astrometric_params' field is representative of the expected number of resolved parameters rather than those effectively tabulated in 'gaia_source'."
   → NSS 원천 중 위치·고유운동이 빠진 소스에서는 astrometric_params가 "실제 적재된 모수 수"가 아니라 "기대되는 분해 모수 수"라는 뜻입니다.
2. ✔ known issue가 소스 찾는 법으로 쓰는 질의: `astrometry_origin in ('nss_acceleration_astro','nss_two_body_orbit') and parallax is null`.
3. ✔ astrometry_origin 값 목록: all_source_astrometry(AGIS 단일별), gaia_source_environment(SEApipe), crowded_field_source(CF), nss_acceleration_astro, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits.
4. ✔ "This field, astrometry_origin, should not be confused with astro_pipeline in table all_source_astrometry" (원문).
5. ✔ winning_source_id_astro: "Used in combination with the astrometry_origin flag, it allows to access the full set of parameters derived for the winning source".

찾지 못함: astrometric_params 값(3·31·95)과 astrometry_origin 값(AGIS·SEApipe·CF)을 짝지어 설명한 문장.

---

## 요약표

| 항목 | 결과 | 근거 |
|---|---|---|
| J1 비트 정의와 3·31·95 | ✔ | gaia_source 데이터 모델 표 원문 + EDR3 논문 "3, 31, 95 for 2-p, 5-p, 6-p" |
| J1 정정 | ✔ | 3/31/95는 DR3가 아니라 EDR3 논문에 이미 정의 |
| J2 2015 = 10p 가속+저크 | 계산 ✔ / 원문 "10p" ✔ | 비트 해석 + 데이터 모델 "acceleration&jerk (10p)" |
| J2 2079 = 5p + 궤도 | 계산 ✔ | 비트 해석 + Orbital 비트 원문 |
| J2 해 종류 이름 대응 | 요약만(추정) | known issue의 JerkColour·OrbitalPoorlyConstrained 집단 수치와 비트 해석을 맞춘 것 |
| J3 원천별 값 | 찾지 못함 | gaia_source_environment 페이지에 필드 없음(캐시본), CF 페이지 미확인 |
| J4 관계 설명 | ✔(부분) | known issue "representative of expected number ... rather than tabulated" |

## 미확인 항목

1. crowded_field_source 데이터 모델 페이지의 astrometric_params 정의(캐시 없음).
2. 479 행의 해 종류 이름.
3. 2015·2079가 known issue의 어떤 집단과 1:1인지에 대한 원문 표(추정 상태).

## 설계상 판단

- 2015·2079를 "가속 해"·"궤도 해"로 바로 옮기지 않고, 비트 계산 결과(10모수, 5모수+궤도)를 먼저 적고 이름 대응은 추정으로 분리했습니다. 이유는 원문에 이름 대응이 없어서 그대로 쓰면 근거가 없는 설명이 되기 때문입니다.
- 특히 분석에서 `astrometric_params` 값을 "실제 적재된 모수 수"로 읽으면 안 됩니다. known issue가 그 값을 기대치라고 명시했기 때문입니다.
