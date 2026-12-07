# 조사 I: Gaia DR4 2-모수(2-parameter) 해, 스퓨리어스 신호, 면밀도 계산 시 포함 여부

작성일: 2026-12-07
요청: 연구 방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3), 요청 I1–I5
범위: 문서·데이터 모델·논문 원문 확인만 수행. 자료 내려받기 없음.
표기: ✔원문 = 원문 인용으로 확인 / 요약만 = 원문 일부 또는 요약으로 확인 / 찾지 못함 = 조사했으나 근거를 찾지 못함

---

## 먼저 이해한 내용과 용어 정정

- 요청의 필드명 `astrometric_params_solved`는 DR4 `gaia_source` 데이터 모델에 없는 이름입니다. 실제 필드는 **`astrometric_params`**이며, 비트 코드 값으로 해의 모수 개수를 나타냅니다. 이 노트는 이 필드를 기준으로 씁니다. (✔ gaia_source 데이터 모델 확인)
- 값 3 = 2-모수 해(2-parameter solution)로 확인했습니다. 즉 위치만 있고 시차·고유운동이 없는 해입니다. (✔ 데이터 모델의 비트 정의)
- 요청에 있던 "원천 수나 면밀도" 계산은 `gaia_source` 행 수를 기준으로 한다는 전제로 이해했습니다. 아래 I4에서 이 전제를 다시 확인합니다.

---

## I1. DR4에서 2-모수 해의 정의와 어떤 원천이 2-모수로 남는지

### 확인된 것

- ✔ `astrometric_params`: 해의 모수 비트 코드, 값 3이 2-모수입니다. (gaia_source 데이터 모델)
- ✔ gaia_source 소개문: "This table has an entry for each source observed by Gaia which is considered to have both high-quality astrometry and high-quality photometry from at least one module ..." 세부 기준은 Chapter 18에 있다고 명시되어 있습니다. 즉 2-모수 해가 이 표에 들어가는지 여부는 Chapter 18 기준에 따릅니다.
- ✔ 알려진 문제(Known issue, Astrometry): "Missing proper motion and parallax for nearly 3 million binary sources in table gaia_source". 쌍성 소스 약 300만 개가 gaia_source 안에 있지만 고유운동·시차가 비어 있다는 뜻입니다.
- ✔ `astrometric_sigma5d_max`는 AGIS, SIFCF, 가속도 해를 제외하면 NULL로 기록됩니다. 2-모수 해에서 5-모수 기준 불확도 열이 비어 있는 것과 맞물립니다.
- ✔ `unreliable_astrometry`는 2-모수 해를 포함해 약 2억 2,300만 개에서 NULL로 남아 있습니다. 즉 이 플래그만으로 2-모수 해를 걸러낼 수 없습니다.
- 요약만 — AGIS-04.8.1 표 18.2 수치: 2-모수 열 합계 **865,078,646**, 전체 **2,793,009,568**의 약 **31.0%**. 같은 표에서 "at least two parameters"는 **2,720,045,168**(97.4%)로 기록되어 있고, 나머지는 72,963,283 + 1,117로 합이 전체와 맞습니다(합 검산 완료).
  - 주의: 이 표가 최종 `gaia_source` 행 기준인지, 처리 대상 전체 기준인지는 아직 확인하지 못했습니다. 숫자는 문서 그대로 옮겼고 해석은 유보합니다.

### 찾지 못한 것

- 찾지 못함 — 2-모수로 남는 원천의 **전체 목록**(어떤 origin 값·어떤 처리 경로가 2-모수를 내는지)을 한 문서에서 확인하지 못했습니다. `astrometry_origin` 값 목록(all_source_astrometry, gaia_source_environment, crowded_field_source, nss_* 등)은 이미 G·F 노트에 있으나, 각 값과 2-모수의 대응은 명시되어 있지 않았습니다.

---

## I2. 스퓨리어스 신호(spurious signal)와 2-모수 해의 관계

- ✔ `spurious_signal`: 스캔 각도에 따른 측광 스퓨리어스 신호를 표시하는 플래그입니다. 2-모수 해 문제와는 다른 열입니다. (데이터 모델)
- ✔ SEApipe 알려진 문제: "942 spurious SEA sources within 75 mas" — 75 mas 안에 있는 스퓨리어스 SEA 소스 942개이며, 이를 구별하는 판별자는 문서에 없다고 적혀 있습니다.
- ✔ 중복 쌍 문제: 120 mas 미만 중복 쌍 118,920개 중 87,970개는 SEA/CF 미매칭 쌍이며 `both_in_gaia_source='true'`입니다. (F 노트와 동일)
- 찾지 못함 — 2-모수 해와 스퓨리어스 소스의 **직접적 상관**(예: 2-모수 소스 중 스퓨리어스 비율)을 말한 문서를 찾지 못했습니다.

요약: 스퓨리어스 관련 플래그는 측광 스캔각 신호(`spurious_signal`)와 SEA 근접 스퓨리어스(942개)로 나뉘며, 둘 다 2-모수 해를 직접 지목하지 않습니다.

---

## I3. 면밀도 등 셀 계산 시 2-모수 원천을 어떻게 다루는가 (공식 권고)

- 찾지 못함 — DR4 공식 문서(Gaia DR4 data model, Known issues, 처리 문서 Chapter 18·19)에서 "면밀도 계산 시 2-모수 해를 넣을지 뺄지" 권고를 찾지 못했습니다.
- 요약만 — GaiaUnlimited 발표 자료(SPACIOUS, 2025-12-10, 제목 "Statistical model of parent selection function for Gaia DR4" 등)를 원문 텍스트로 확인했습니다.
  - ✔ 슬라이드 원문: "Selection function for subsets ▶ 5-parameter astrometry, full photometry, radial velocity, RUWE < x, ..." — 부분집합 선택함수의 예시 조건으로 **5-모수 해**가 별도 조건으로 쓰입니다. 즉 2-모수 소스를 빼는 방식이 예시로 제시되어 있습니다.
  - ✔ 슬라이드 원문: "Binaries selected on the basis of RUWE — Sky-dependent RUWE threshold for selecting candidate binary stars" — 쌍성은 RUWE 기준으로 고른다는 예시입니다.
  - ✔ DR4 할 일 목록: "Filter out extended galaxies and QSO/AGN or limit selection function to G ≤ 21" — 확장 천체와 QSO/AGN을 거르거나 G ≤ 21로 제한하는 방안입니다.
  - ✔ 통계 모델: 검출을 유효 검출 확률 θ(ℓ, b, G)의 동전 던지기로 보는 모델(Boubert & Everall 2020 인용).
  - 해석: 이 슬라이드는 2-모수 소스를 **명시적으로 포함하거나 제외하라고 권고하지 않습니다**. 부분집합을 정의할 때 5-모수 조건을 쓰는 예시만 보입니다. 따라서 "빼는 것이 공식 권고"라고 쓸 근거는 없습니다.
- 확인 불가 — 같은 발표 자료 텍스트에서 `2-parameter`, `2p`라는 단어는 0회 등장했습니다(텍스트 검색 결과).

---

## I4. 원천 수·면밀도 셀 때 2-모수 포함/제외 권고 (GaiaUnlimited 등)

- 찾지 못함 — GaiaUnlimited 문서 페이지(`gaiaunlimited.readthedocs.io`)는 인덱스 페이지 HTML(약 28 KB)만 받았고, 선택함수 세부 페이지는 아직 열어 보지 않았습니다. 따라서 DR4 판의 2-모수 처리 조항은 **확인하지 못했습니다**.
- 이전 웹 검색 결과 중 "제3자 HVS 논문이 2-모수 소스를 가정했다"는 요약은 검증하지 못했으므로 근거로 쓰지 않습니다.

요약: 이 조사에서는 "포함/제외" 공식 권고를 찾지 못했습니다. 권고가 필요하면 GaiaUnlimited 선택함수 문서의 해당 페이지 원문을 따로 확인해야 합니다.

---

## I5. gaia_source에 2-모수 해가 들어가는지 (멤버십)

- ✔ gaia_source 소개문: 고품질 천문측정과 고품질 측광을 가진 소스가 들어간다는 기준(세부 기준은 Chapter 18).
- ✔ 알려진 문제: 쌍성 소스 약 300만 개가 gaia_source에 있으나 고유운동·시차가 없습니다. 이는 **위치 정보만 있는 항목이 gaia_source에 들어 있다**는 뜻으로 읽힙니다. 다만 "2-모수 해 전체가 gaia_source에 들어 있다"는 문장은 원문에서 찾지 못했습니다.
- 찾지 못함 — DR4에서 gaia_source 안의 2-모수 소스 비율. DR3 비율도 이 조사에서 문서 수치로 찾지 못했습니다.
- 찾지 못함 — DR4 fidelity(충실도) 지표 또는 Rybizki 류 분석의 DR4 대응 결과.

---

## 요약표

| 항목 | 결과 | 핵심 |
|---|---|---|
| I1 2-모수 정의·원천 | 부분 ✔ / 요약만 | `astrometric_params` = 3이 2-모수. 전체 원천 목록은 찾지 못함 |
| I2 스퓨리어스와의 관계 | 부분 ✔ | `spurious_signal`은 스캔각 측광 신호. 2-모수와 직접 연결은 찾지 못함 |
| I3 면밀도 공식 권고 | 찾지 못함 | GaiaUnlimited 슬라이드에 5-모수 조건 예시만 있음 |
| I4 포함/제외 권고 | 찾지 못함 | GaiaUnlimited 선택함수 세부 페이지 미확인 |
| I5 gaia_source 멤버십 | 부분 ✔ | 쌍성 약 300만 개가 위치만 있는 상태로 gaia_source에 있음 |

## 이 조사에서 남긴 미확인 항목

1. AGIS-04.8.1 표 18.2의 행 기준(최종 gaia_source인지, 처리 전체인지).
2. GaiaUnlimited DR4 선택함수 문서의 2-모수 처리 조항(세부 페이지 원문 필요).
3. DR4 gaia_source 내 2-모수 비율(문서 수치 없음).

## 설계상 판단(연구 결과 해석 기준)

- 2-모수 소스를 면밀도에서 포함할지 뺄지는 문서로 정해지지 않았습니다. 따라서 이 노트는 권고를 만들지 않고, 빼는 쪽이 예시로 보인다는 점과 그 근거가 슬라이드 예시 수준이라는 점만 적습니다.
- 선택 기준을 정하는 쪽은 프로젝트가 결정할 사항입니다. 근거가 필요하면 2번 항목부터 확인하면 됩니다.
