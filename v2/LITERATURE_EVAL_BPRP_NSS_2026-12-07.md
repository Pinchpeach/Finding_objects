# 평가 세션 문헌 확인 요청 2건: BP/RP 어두운 쪽 DR3→DR4 변화, DR4 NSS 가속 해의 천체측정 위치

작성일: 2026-12-07
요청: 평가 세션 (session_01UbDfvSkB4YcELWFzSuCWo3). 값·코드는 바꾸지 않고 근거만 확인.
범위: 논문 원문(Riello+2021, arXiv:2012.01916 PDF 본문), DR4 문서 원문(cu5pho §5.3.2.3, §5.4.1.3; 데이터 모델; known issues), DR3 문서 14.1.1. 측정 데이터 내려받기 없음.
표기: ✔원문 = 원문 인용으로 확인 / 요약만 = 원문 일부 또는 추론 포함 / ✗문서 없음 = 확인한 범위의 문서에 없음 / 미확인 = 확인하지 못함

---

## 요청 1. Gaia BP−RP의 어두운 쪽 DR3→DR4 변화

측정 쪽 값(평가 세션 보고, 여기서 재검증하지 않음): 같은 source_id SDSS 별에서 (BP−RP)(DR4)−(DR3) 중앙값, G<18 ≈ +0.015, 18–19 ≈ +0.032, 19–20 M형 ≈ +0.25, 20–21 M형 ≈ +0.40.

### (a) DR3 어두운 쪽 BP/RP 플럭스 편향이 문헌에 있는가 → ✔ 있음 (EDR3 측광 논문)

출처: Riello et al. 2021, "Gaia Early Data Release 3: Photometric content and validation", A&A (arXiv:2012.01916), §8 "Known issues with the published photometry", 소절 "Overestimated mean GBP flux for faint red sources".

- ✔ 원문: "However, this minimum flux threshold can cause an overestimated mean BP flux for faint sources, which tend to have a red colour, and therefore have a much lower flux in GBP than GRP."
- ✔ 원인 원문: "the 1 e− s−1 minimum flux threshold adopted for the G–band was also applied to GBP: when progressively fainter red sources are observed, the distribution of their epoch photometry will be progressively more clipped at its faint end leading to an overestimated mean flux."
- ✔ 역사: "This lower limit was introduced for Gaia DR2 (Riello et al. 2018) to prevent problems caused by extreme outliers in the G–band, however the threshold was applied also to the generation of GBP and GRP."
- ✔ 크기 관련(정성): Fig. 26 CMD에서 어두운 주계열 꼬리가 푸른 쪽으로 휘는 현상. 같은 절에서 threshold 없이 재계산한 G*BP와 아카이브 GBP가 GBP≈20.3 이후 "the discrepancy ... grows progressively larger reaching a size of several magnitudes". 다만 이 비교는 EDR3 내부 재계산 대비이며, DR3→DR4 차이가 아닙니다.
- ✗문서 없음: 본문 텍스트에서 색 함수나 mmag 단위의 정량 보정 계수는 찾지 못했습니다. 그림 내용은 텍스트로 확인하지 못했습니다.
- 미확인: "DR3 측광 = EDR3 측광"이라는 문장은 확인하지 못했습니다. DR3 문서 14.1.1은 gaia_source의 소스 집합과 천문 측정이 DR3와 EDR3에서 같다고만 적습니다(✔ 원문). 측광 동일성은 별도 확인이 필요합니다.

### (b) DR4 측광 처리에서 이 부분이 바뀌었다고 문서가 말하는가 → 부분 ✔

- ✔ DR4 문서 cu5pho §5.4.1.3 (Accumulations), 원문: "The formulation below is unchanged from previous cycles. However, a difference with respect to the previous release is that negative fluxes are not filtered out from the calculation (see Figure 26 of Riello et al. 2021)."
  → DR4가 바뀐 것으로 문서가 명시한 항목은 **음수 플럭스를 걸러내지 않는다**는 점이며, 이것이 Riello Fig. 26 문제를 가리킨다고 명시합니다.
- ✗문서 없음: 같은 절에서 **1 e−/s 하한(BP·G 공통)을 유지하는지 제거하는지**는 말하지 않습니다. 음수 플럭스 미필터링이 하한 제거와 같은지도 문서가 말하지 않습니다. 따라서 "DR4에서 하한이 사라졌다"는 주장은 문서로 뒷받침되지 않습니다.
- ✔ DR4 문서 cu5pho §5.3.2.3 (Wing correction, 번역 없이 원문): "science windows for faint sources are used alongside VO windows ... under the assumption that the first and last macro-samples of the window (the spectral wings) carry no flux from the target source. However, this assumption has been shown to be incorrect: the wings still contain residual target-source flux, causing an overestimate of the background." 그리고 "In Gaia DR4, the wing correction is built empirically ... and it is then applied to all background measurements contributing to the straylight maps and the local background determination" (Busso et al. 2026 인용).
  → DR4 BP/RP 배경 처리에서 어두운 창(faint window)의 날개 플럭스 보정이 새로 들어갔습니다. 이는 어두운 쪽 BP 플럭스에 영향을 줄 수 있는 변화입니다.
- ✗문서 없음: 이 보정이 BP 플럭스를 **어느 방향으로, 얼마나** 바꾸는지 정량 설명은 찾지 못했습니다.
- 추정(요약만): 위 두 DR4 변화(날개 배경 보정, 음수 플럭스 유지)와 DR3의 하한 편향은 방향이 서로 다를 수 있습니다. 측정된 (BP−RP)(DR4)−(DR3)의 부호를 문서만으로 특정 원인에 배정할 수는 없습니다. 이 점은 추정이며 문서 원문이 아닙니다.

### (c) 붉고 어두운 별에서 이 크기의 색 이동이 예상되는가 → ✗문서 없음 (정량 예상치)

- Riello 원문이 말하는 범위: 어두운 붉은 별에서 BP 플럭스가 과대평가되어 관측 색이 푸른 쪽으로 치우친다는 정성 설명과, EDR3 내부 재계산 비교에서 GBP≈20.3 이후 "several magnitudes" 차이(✔).
- DR3→DR4 색 차이의 예상 크기를 주는 문서는 찾지 못했습니다(✗문서 없음).
- 평가 세션의 측정값 +0.25 / +0.40(M형, G 19–21)은 DR3 편향의 "방향" 설명과는 양립 가능하지만, 문서로 크기를 확인하지는 못했습니다. 부호는 (b)의 추정처럼 상반된 두 효과가 있어 단정하지 않습니다.

---

## 요청 2. DR4 NSS 가속 해의 천체측정 위치

측정 쪽 값(평가 세션 보고): D1·D2·D3 표에서 astrometry_origin = nss_acceleration_astro인 행은 gaia_source의 parallax·pmra·pmdec이 100% 결측(12/12, 403/403, 1,089/1,089). nss_two_body_orbit은 13.4%만 결측.

### (a) DR4에서 이 해의 시차·고유운동이 NSS 표에 있다고 문서가 말하는가 → ✔ 있음

출처: DR4 Known issues (ESA Gaia 웹, published 2 December 2026), "Astrometry: Missing proper motion and parallax for nearly 3 million binary sources in table gaia_source".

- ✔ 원문: "about 3 million sources having their astrometry selected from the non-single-star pipeline appear in 'gaia_source' with no parallax nor proper motion ... These parameters can be still be found in the respective 'nss_acceleration_astro' and 'nss_two_body_orbit' tables."
- ✔ 대상 수 원문: "all 2,995,624 sources with JerkColour solutions", "the 539,790 sources with OrbitalPoorlyConstrained solutions", "the 1,108 sources with AstroSpectroSB2 solutions" (합 3,536,522. 헤드라인 "nearly 3 million"과 합계가 다른 점은 조사 I에서 이미 기록).
- ✔ 복구 질의 원문: join 쿼리가 `gs.source_id, accel.parallax, ...`를 `nss_acceleration_astro`와 조인해 parallax를 읽도록 적혀 있습니다.
- ✔ 식별 질의 원문: `where astrometry_origin in ('nss_acceleration_astro','nss_two_body_orbit') and parallax is null`.
- 해석: 평가 세션의 100% 결측은 JerkColour(2,995,624)에 해당하는 것으로 보입니다(추정, 원문에 "nss_acceleration_astro 전체가 결측"이라는 문장은 없음). nss_two_body_orbit의 13.4%는 OrbitalPoorlyConstrained·AstroSpectroSB2 두 유형에 해당하는 것으로 보입니다(추정).
- 미확인: nss_acceleration_astro 테이블의 필드 정의 페이지는 확인하지 못했습니다. 위 복구 질의가 그 테이블에 parallax 열이 있음을 전제합니다.

### (b) gaia_source 쪽을 비우는 것이 문서화된 설계인가 → ✗ 설계가 아니라 버그로 문서화됨

- ✔ 같은 known issue 첫 문장: "Due to a bug in the generation of the Gaia Data Release 4 table 'gaia_source', about 3 million sources having their astrometry selected from the non-single-star pipeline appear in 'gaia_source' with no parallax nor proper motion."
- ✔ 같은 known issue: "Consequently, the value taken by the 'astrometric_params' field is representative of the expected number of resolved parameters rather than those effectively tabulated in 'gaia_source'." (조사 J에서 확인한 내용과 일치)
- 따라서 gaia_source에서 NSS 가속 해 시차·고유운동을 비우는 것은 **문서화된 설계가 아니며, 공식 known issue로 등록된 버그**입니다.

### 쓰임과의 연결 (판단은 평가 세션 몫)

- 문서가 뒷받침하는 사실: (1) 결측 시차를 가진 NSS 원천은 known issue 질의로 식별되는 대상이고, (2) 정식 복구 경로는 source_id로 NSS 테이블과 조인하는 것입니다.
- 문서 범위 밖: `sparse_priors.py:79`의 해석을 고쳐야 하는지, 어떻게 고칠지에 대한 권고는 이 문헌 조사에서 다루지 않았습니다. 코드 판단은 평가 세션에서 하시면 됩니다.
- 참고: known issue는 결측이 "전체 해가 아니다"라는 뜻이 아니라, 값이 NSS 테이블에 있다는 뜻으로 읽습니다. 이 점은 문서 원문 그대로입니다.

---

## 요약표

| 항목 | 결과 | 출처 |
|---|---|---|
| 1(a) DR3 어두운 쪽 BP 편향 문헌 | ✔ 있음 (정성) | Riello+2021 §8, 1 e−/s 하한이 GBP에도 적용 |
| 1(a) 정량 계수 | ✗문서 없음 | Riello 본문 텍스트 |
| 1(b) DR4 변화 | 부분 ✔ | DR4 cu5pho §5.4.1.3 음수 플럭스 미필터링; §5.3.2.3 날개 배경 보정 |
| 1(b) 하한 유지·제거 | ✗문서 없음 | DR4 cu5pho §5.4.1.3 |
| 1(c) 붉고 어두운 별 색 이동 예상치 | ✗문서 없음 (정량) | — |
| 2(a) NSS 해 시차·PM이 NSS 표에 있음 | ✔ | DR4 known issues (Astrometry) |
| 2(b) gaia_source 비우기가 설계인가 | ✗ 버그로 문서화 | DR4 known issues 첫 문장 |

## 미확인 항목

1. "DR3 측광 = EDR3 측광"이라는 원문 (DR3 문서 14.1.1은 소스 집합·천문만 확인).
2. DR4 cu5pho §5.4 등 측광 처리의 1 e−/s 하한이 DR4에서 BP에 남았는지 (문서 확인 범위 밖).
3. Busso et al. 2026(날개 보정 상세)의 BP 플럭스 영향 방향·크기.
4. nss_acceleration_astro 테이블 필드 정의 페이지.

## 설계상 판단

- 문헌이 "편향이 있다"와 "DR4가 음수 플럭스를 남긴다"까지만 말하므로, 두 결과를 측정된 색 차이의 크기나 부호로 바로 연결하지 않았습니다.
- NSS 결측은 known issue의 버그 등록을 그대로 옮겨, 설계 근거처럼 쓰지 않았습니다.
