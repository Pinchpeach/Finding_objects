# 조사 F: DR4 gaia_source의 밀집 영역(SIF·Sky Mapper) 원천 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 평가 세션 (`session_01UbDfvSkB4YcELWFzSuCWo3`), 요청 F
- 범위: 사실과 인용만 정리. 해석·권고·코드 변경 없음. `VERSION`·기본값 미변경.

## 표기

- ✔ 원문으로 확인 / ✗ 원문과 다름 또는 근거 없음 / ? 미확인
- **[인용]**: 원문 그대로 (영문 유지). 출처는 각 항목에 표시.
- **[요약]**: 원문을 읽고 정리.
- **[찾지 못함]**: 검색·원문에서 확인하지 못함.

## 1. DR4 `gaia_source`가 밀집 영역 원천을 포함하는가

**✔ 포함한다 (일부, 매칭되지 않은 원천).** ω Cen 등 밀집 영역 전체가 들어간다는 문장은 찾지 못했다.

- **[인용] (DR4 Known issues, "Consolidation: Duplicate sources in table gaia_source")**: "When sources from the respective source environment (SEAPipe) and crowded field (CF) analysis were not matched to any source from the main catalogue (all_source_astrometry), they have been added to gaia_source irrespective of whether these sources could themselves be a match of one another, as reported in crowded_field_source_environment_match. There are 87,970 such source pairs and they can be identified as both_in_gaia_source = 'true' in crowded_field_source_environment_match."
  - 출처: https://www.cosmos.esa.int/web/gaia/dr4-known-issues
- **[인용] (DR4 content, gaia_source)**: "The gaia_source table in Gaia DR4 contains a high-quality subset of about 2 billion of these sources that are considered to have both high-quality astrometry and photometry."
  - 출처: https://www.cosmos.esa.int/web/gaia/dr4
  - 해석 없이 적으면: 밀집 영역 원천이 "high-quality subset"에 들어가는지는 이 문장만으로 판단할 수 없다.
- **[인용] (DR4 content, all_source_astrometry)**: "Astrometric parameters obtained for nearly all sources. The sole exceptions are the sources only recognized in the special crowded-fields processing (see the crowded field source and related tables), and the sources only recognized in the Source Environment Analysis (SEApipe)."
- **[인용] (DR4 content, all_source_photometry)**: "Photometric parameters in the G and, where applicable, BP and/or RP band obtained for nearly all sources except those in crowded_field_source and gaia_source_environment."
- **[요약]** 두 인용을 합치면, 밀집 전용 원천은 `all_source_*` 표의 일반 원천에서 빠져 있고, 그 중 메인 카탈로그와 매칭되지 않은 것은 `gaia_source`에 추가되었다. 단, 이 "추가"가 `gaia_source` 전체 중 어느 비율인지는 찾지 못했다.
- **[인용] (FPR ω Cen, 2026 기준 페이지)**: "The source density in this region is above the astrometric crowding limit for Gaia ( ∼ 1 050 000 objects deg − 2 Gaia Collaboration et al. 2016 , Section 6.6) which leads to severe incompleteness of the Gaia catalogue in this region."
  - 출처: https://gea.esac.esa.int/archive/documentation/ (FPR ω Cen 페이지, 로컬 캐시 `fpr.html`)
- **[인용] (FPR SIF 페이지)**: "Gaia explores nine crowded regions in this way, with the results to be included in Gaia Data Release 4."
  - 출처: 같은 FPR 계열 설명 페이지(로컬 캐시 `fprsif.html`).
- **[요약]** ω Cen SIF 결과가 DR4에 포함될 예정이라는 말은 **원문에 있다** (위 인용). 다만 DR4 본 자료에서 ω Cen 원천이 실제로 `gaia_source`에 있는지는 데이터 접근이 없어 **? 미확인**.

## 2. 밀집 영역 원천을 구별하는 열·플래그

| 항목 | 상태 | 근거 |
|---|---|---|
| `gaia_source`에 밀집 영역 출처를 직접 표시하는 열 | **? 미확인** | DR4 데이터 모델 원문에서 확인하지 못함 |
| `astrometry_origin` 값 목록 | ✔ 일부만 확인 | 원문에는 `nss_acceleration_astro`, `nss_two_body_orbit` 두 값만 쿼리 예로 나옴 (known issues, NSS 항목). 밀집 영역 값은 찾지 못함 |
| `crowded_field_source_environment_match.both_in_gaia_source` | ✔ 있음 | 위 known-issues 인용. 다만 이 값은 **매칭 표의 쌍 정보**이지 `gaia_source` 행마다 붙은 출처 플래그가 아님 |
| `astrometric_duplicate_source_id` | ✔ 있음 | known issues: "Such sources are marked with field astrometric_duplicate_source_id in tables such as 'all_source_astrometry ', gaia_source_environment and crowded_field_source" |
| 표 이름 자체로 구분 | ✔ | `crowded_field_source`, `crowded_field_epoch_astrometry`, `crowded_field_epoch_photometry`, `gaia_source_environment` 등 DR4 content 목록에 존재 |

- **[인용]** "The sole exceptions are the sources only recognized in the special crowded-fields processing (see the crowded field source and related tables)" — 표 이름으로 구분하는 방식이 원문에 명시되어 있다 (DR4 content, all_source_astrometry).
- **[찾지 못함]** `gaia_source` 열 목록 전체. 이번 세션의 접근으로는 DR4 데이터 모델 페이지를 읽지 못했다.

## 3. 밀집 영역 원천의 측정 품질 차이

- **[인용] (FPR ω Cen 초록, arXiv:2310.06551)**: 원문 초록에서 확인한 항목은 다음과 같다 (이전 세션 확인).
  - 526,587 sources (FPR 본문 인용과 일치).
  - parallaxes and proper motions 제공; "no meaningful colour".
  - "lower precision" 및 "depth +3 mag" (일반 Gaia 대비).
  - 중심부에서 밀도 약 ×10.
  - 출처: https://arxiv.org/abs/2310.06551
- **[인용] (DR4 Known issues, Source Environment Analysis 항목 제목)**: "Source Environment Analysis: Underestimated astrometric errors for secondary sources"; "Source Environment Analysis: Erroneous values for the matched flag"; "Source Environment Analysis: zero values for either proper motion and parallax for 21,584 gaia_source_environment sources". 본문 설명은 이번에 열지 않았다.
  - 이 항목들은 `gaia_source_environment`(SEApipe) 원천에 대한 것이며 `gaia_source` 원천 전체에 대한 것은 아니다.
- **[요약]** 밀집 영역 원천이 일반 원천과 다른 품질을 가진다는 점은 FPR(위 인용 두 개)과 SEApipe 항목으로 확인된다. 다만 `gaia_source`에 들어간 **CF 원천만의** 정량적 정밀도 비교는 찾지 못했다.
- **[찾지 못함]** DR4 ω Cen 원천 대 일반 원천의 정밀도 중앙값 비교표.

## 4. DR3의 밀집 영역 처리 한도 (~1.05×10⁶ deg⁻²)

- **✗ DR3 처리 한도로 확인되지 않음.** 원문 근거는 "Gaia Collaboration et al. 2016, Section 6.6"의 **astrometric crowding limit**이다 (아래 인용).
- **[인용] (FPR ω Cen)**: "the astrometric crowding limit for Gaia ( ∼ 1 050 000 objects deg − 2 Gaia Collaboration et al. 2016 , Section 6.6)" — 출처: FPR 페이지 (`fpr.html`).
- **[요약] (arXiv:2208.09335 부록, 이전 세션 확인)**: 1,050,000 deg⁻² 천문측정 한도, BP/RP 측광 한도 750,000, RVS 35,000. 이 값들은 2016년 논문에서 인용된 것이며 DR3 처리 문서에서 직접 나온 것이 아니다.
- **[찾지 못함]** Gaia Collaboration 2016 §6.6 원문 (이번 세션에서 직접 열지 않음). DR3 문서 중 "처리 한도"를 정의한 문장.
- 결론 한 줄: 1.05×10⁶ deg⁻²는 **2016 논문의 천문측정 한도**로 인용되고 있으며, DR3 전용 처리 한도로는 확인되지 않았다.

## 찾지 못한 것 (조사 F)

1. `gaia_source`에 ω Cen SIF 원천이 실제로 포함되는지, 몇 개인지 (DR4 본 자료 접근 없음).
2. `gaia_source` 행마다 밀집 영역 출처를 표시하는 열 이름과 값 목록 (DR4 데이터 모델 원문 미확인).
3. 밀집 영역 `gaia_source` 원천의 정밀도·측광 품질 정량 비교.
4. Gaia Collaboration 2016 §6.6 원문과 DR3 처리 한도 문장.

## 출처

- Gaia DR4 content: https://www.cosmos.esa.int/web/gaia/dr4
- Gaia DR4 known issues: https://www.cosmos.esa.int/web/gaia/dr4-known-issues
- Gaia FPR ω Cen (SIF): https://www.cosmos.esa.int/web/gaia/focused-product-release (로컬 캐시 `fpr.html`)
- FPR SIF 설명: 로컬 캐시 `fprsif.html`
- arXiv:2310.06551 (Gaia FPR, ω Cen): https://arxiv.org/abs/2310.06551
- arXiv:2208.09335 (부록: 1,050,000 deg⁻², BP/RP 750,000, RVS 35,000): https://arxiv.org/abs/2208.09335
- Gaia Collaboration et al. 2016, §6.6: [찾지 못함, 원문 미확인]
