# 조사 요청 M — AllWISE 수록 기준·상한 규칙, LS DR10 WISE 단위, Chaussidon 2023 WISE 처리 (C10 사전 등록 확인)

- 날짜: 2026-12-10
- 요청: session_01UbDfvS7vj8Hhsyu6ABnmp3 (급한 것은 1·2, 잠금 전 필요)
- 작성 세션 역할: 자료조사 전용 (코드·기본값·파이프라인 변경 없음)
- 표기: ✔원문 (인용문 확인) / 계산 (원문 수치로 계산) / 해석 (원문 바탕 추론, 원문 아님) / 미확인 / ✗문서 없음

## 0. 요청 1·2에 대한 요약 답

- **1. 수록 기준: "SNR≥5 in one band"는 맞음.** 다만 한 밴드 SNR≥5만으로 끝나지 않고, 같은 검출이 세 조건을 동시에 만족해야 함 (아래 §1).
- **2. 상한 조건: "w?snr < 2 → 95% 신뢰 상한, 그때 w?sigmpro null"은 맞음.** 단 AllWISE Explanatory Supplement 안에 "2σ 상한"이라는 문장이 따로 있어 문서 내부 표기가 불일치함 (아래 §2).

## 1. AllWISE Source Catalog 수록 기준 (요청 1)

출처: AllWISE Explanatory Supplement, II.1.b "Catalog Selection Criteria" (https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_1.html), II.2 (sec2_2.html)

- ✔원문 (II.1.b): "The AllWISE Source Catalog is the subset of entries in the WDB that are single, unique detections for each object, that lie farther than 50 arcsec from a Tile edge, and that satisfy the following reliability criteria in at least one band: The profile-fit flux measurement must have SNR≥5, The entry should not be flagged as spurious detection of an image artifact, and The measurement should have been extracted from a region covered by five or more independent Single-exposure frames. There are some special exceptions to these criteria to compensate for the effect of W1 saturation during the early part of the 3-Band Cryo survey."
- ✔원문 (II.2.a 부근, sec2_2): "The AllWISE Catalog contains flux measurements with SNR<5 in some bands. To be included in the AllWISE Source Catalog, a source extraction was required to have a reliable flux measurement with SNR≥5 in at least one band (see V.4.c). Sources with SNR≥5 in one band frequently have SNR<5 fluxes in other bands."
- ✔계산 (원문 수치): Source Catalog 747,634,026 entries; Reject Table 428,787,253 entries (II.1.c).
- **해석**: 카탈로그 행의 밴드별 w?mpro가 SNR<5일 수 있다. 따라서 "카탈로그에 있으면 모든 밴드가 5σ 검출"이라는 가정은 틀림.
- **미확인**: V.4.c 원문 (특수 예외 목록)은 가져오지 않음. "W1 포화 예외"의 세부 조건은 V.4에 있다고만 확인됨.

## 2. w?mpro 상한 조건 (요청 2)

출처: sec2_1a.html (column description), sec2_1.html (II.2 photometry), sec2_2.html (II.2.c.i)

- ✔원문 (sec2_1a, w1mpro): "W1 magnitude measured with profile-fitting photometry, or the magnitude of the 95% confidence brightness upper limit if the W1 flux measurement has SNR <2. This column is null if the source is nominally detected in W1, but no useful brightness estimate could be made."
- ✔원문 (sec2_1a, w1sigmpro): "This column is null if the W1 profile-fit magnitude is a 95% confidence upper limit or if the source is not measurable."
- ✔원문 (sec2_1, 측광 개요): "Note that for all types of photometry, if the flux measurement has SNR<2; the magnitude quoted is derived from the 95% confidence flux upper limit, and the magnitude uncertainty will be null. The one exception to this is for the small number of sources severely affected by W1 saturation in the early 3-Band Cryo obs[ervations]…"
- ✔원문 (sec2_1a, w1mpro 예외): "A special exception to the upper limit conditions described above applies if the W1 value of ph_qual is 'Z' (e.g. ph_qual LIKE 'Z%'). In these cases, the value of w1mpro corresponds to the actual flux measurement, w1flux, or is null if w1flux is negative. This occurs for 106,140 sources in the AllWISE Catalog and 54,900 sources in the Reject Table…"
- ✔원문 (sec2_2, II.2.c.i): "Care must be taken to not mis-interpret upper limits as detections."

**내부 불일치 (보고 필요)**
- ✔원문 (sec2_2, II.2.c.i): "If the associated measurement uncertainty in a band is null for any of the different AllWISE Catalog photometry, then the quoted magnitude is computed from the **2σ** flux upper limit."
- 같은 문서의 다른 절(sec2_1, sec2_1a)은 **95% 신뢰** 상한이라고 함. "2σ"와 "95%"는 같은 것이 아니므로 어느 쪽이 실제 처리 값인지 이 문서만으로는 결정 불가.
- **미확인**: AllWISE 데이터 릴리스 자료(또는 Cutri et al. 2013 본문)에서 상한 정의를 직접 확인하지 못함. 해당 정의를 최종 근거로 쓰기 전에 원자료 또는 IRSA 쪽 표 주석 확인 필요.

**해석 (원문에서 도출, 원문 문장 아님)**
- 밴드별 SNR 2–5 구간의 w?mpro는 상한이 아니라 측정값이며 w?sigmpro도 non-null이다 (sec2_1 문장을 SNR<2에만 적용한다는 뜻으로 읽음).
- 즉 "카탈로그 포함 기준 SNR≥5 (1개 밴드)"와 "밴드별 상한 기준 SNR<2"는 서로 다른 임계이며, SNR 2–5 구간은 측정값으로 취급되지만 신뢰도가 낮다.

## 3. LS DR10 flux_w1/w2 vs AllWISE w1mpro: 단위·Vega 변환 (요청 3)

출처: Legacy Surveys DR10 description (https://www.legacysurvey.org/dr10/description/), AllWISE/All-Sky Explanatory Supplement 변환표

- ✔원문 (LS DR10): "DR10 also includes WISE fluxes from all imaging through year 7 of NEOWISE-Reactivation force-photometered in the unWISE maps at the locations of Legacy Surveys optical sources."
- ✔원문 (LS DR10): "The brightnesses of objects are all stored as linear fluxes in units of nanomaggies. The conversion from linear fluxes to magnitudes is m = 22.5 − 2.5 log10(flux)."
- ✔원문 (LS DR10): "The WISE Level 1 images and the unWISE image stacks are on a Vega system. Where WISE fluxes are reported as being on the AB system for Legacy Surveys files and catalogs, we have converted from a Vega to an AB system using the recommended conversions by the WISE team. Namely, Flux_AB = Flux_Vega × 10^(−Δm/2.5) where Δm = 2.699, 3.339, 5.174, and 6.620 mag in the W1, W2, W3 and W4 [bands]."
- ✔계산: 따라서 LS 카탈로그의 WISE 플럭스는 **AB 나노마그니튜드** 기준이고, Vega 값으로 되돌리려면 m_Vega = (22.5 − 2.5 log10 flux_w) − Δm (W1 2.699, W2 3.339).
- ✔원문 (AllWISE 측 Vega): AllWISE 측 Vega 기준은 sec2_3a에서 "expressed in Vega magnitudes" 표현으로만 간접 확인. AllWISE 카탈로그 측광이 Vega라는 명시 문장은 II·sec2 페이지에서 찾지 못함 → **검색 요약 수준, 원문 미확인**.
- 검색 요약 (원문 미확인): WISE 문서의 변환표 "mAB = mVega + Δm", Δm W1 2.699 / W2 3.339 (Jarrett et al. 2011 인용). LS 값과 일치하지만 Jarrett 2011 원문과 WISE 변환표 원문은 이번에 열어보지 못함.
- **미확인**: LS DR10 forced 플럭스와 AllWISE w1mpro의 계통 차이 (수치, 중앙값·산포) — 직접 비교한 문헌 미발견.
- **해석**: 두 값은 파이프라인이 다르다. AllWISE는 Atlas 스택에 대한 프로파일 피트 측광이고, LS DR10은 unWISE 맵에서 광학 위치에 강제 측광한 값이다 (Chaussidon 2023도 unWISE 쪽이 AllWISE Atlas 스택보다 입력 프레임이 약 4배 많다고 기술; §4). 따라서 단위만 맞춘다고 "같은 양"이 되지는 않는다.

**권장 (해석)**: LS 플럭스를 AllWISE와 비교할 때는 먼저 AB→Vega 환산(Δm 빼기)을 적용하고, 계통차이는 자체 데이터로 측정한다. 환산 자체는 원문 근거가 있고, 계통차이 수치는 미확인으로 남긴다.

## 4. Chaussidon et al. 2023 (ApJ 944, 107) — 음수·저 S/N WISE 플럭스 처리 (요청 4)

출처: 본문 PDF (https://discovery.ucl.ac.uk/id/eprint/10166608/1/Chaussidon_2023_ApJ_944_107.pdf), 17쪽, 로컬 텍스트 추출 후 확인

- ✗문서 없음: 본문에서 "negative" (음수) 키워드 0건. 음수 플럭스 처리, 저 S/N 처리에 관한 문장을 찾지 못함.
- 부록: 추출된 PDF에서 부록 섹션 확인 안 됨 → **미확인** (부록 존재 여부 자체 확인 필요).
- desitarget 저장소 문서: 이번에 열어보지 않음 → **미확인**.
- ✔원문 (본문 Sec. 3.2): "ﬂux(W) = 0.75 × ﬂux(W1) + 0.25 × ﬂux(W2)" — W는 선형 플럭스의 가중 평균으로 정의. 로그 변환 전에 평균하므로 음수 플럭스가 그대로 들어감 (해석: 음수 처리 규칙이 명시되지 않았으므로 어떻게 다뤘는지는 알 수 없음).
- ✔원문 (본문 Sec. 3.3): "to reject stars, we apply a cut on the (WISE) magnitudes (W1 < 22.3 and W2 < 22.3)."
- ✔원문 (본문 Sec. 3.3, RF 입력): "We train the RF selection with 11 input parameters: the 10 possible colors using the five optical and NIR bands grzW1W2, and the r-band magnitude."
- ✔원문 (본문 Sec. 4.2.1): "PSF depth [1/nanomaggies²] in r, g, z, W1, W2: the 5σ point-source magnitude depth." — W1/W2 깊이는 체계 효과 변수로 쓰임.
- ✔원문 (본문 Sec. 3.3, unWISE 설명): "Our unWISE coadds (Meisner et al. 2017) preserve the native WISE resolution and typically incorporate ∼4× more input frames than those of the AllWISE Atlas stacks (Cutri et al.)."

**요청 4 결론**: Chaussidon 2023 본문에는 음수 WISE 플럭스·저 S/N 처리 규칙이 없다. L 노트에서 미확인으로 남겼던 항목은 **본문 기준으로는 여전히 미발견**. 부록과 desitarget 코드는 다음 단계로 확인 필요.

## 5. 강제 측광 WISE로 AllWISE 한계보다 어두운 쪽 QSO 선정 시 오염률 (요청 5, 부분)

- ✔원문 (본문): "consists of 71% quasars, 16% galaxies, 6% stars, and 7% inconclusive spectra" — 관련 샘플의 분광 분류 비율 (r 기준 전체 구간 평균; 등급 구간별 값 아님).
- ✔원문 (본문 Sec. 3.3): "almost 10-fold contamination by galaxies" — PSF 형태 cut 없을 때의 은하 오염 배수 (등급 구간별 아님).
- **미확인**: 등급 구간(예: W1 AllWISE 한계 전후 0.5 mag 간격)별 별·은하 오염률. 본 문헌에서는 찾지 못함. 등급별 오염률은 자체 검증 데이터(validation-data 브랜치 원자료)에서 측정하는 것이 맞음.

## 6. 미확인 목록 (요약)

1. AllWISE V.4.c 원문 (SNR≥5 in one band 예외 세부).
2. "95% 신뢰 상한" vs "2σ 상한" 불일치의 정의 근거 (AllWISE 데이터 릴리스 또는 Cutri et al. 2013 원문).
3. AllWISE 측광 Vega 기준의 명시 원문 (검색 요약만 있음); WISE 변환표 원문과 Jarrett et al. 2011 원문.
4. LS DR10 forced 플럭스 vs AllWISE w1mpro 계통차이 수치.
5. Chaussidon 2023 부록 및 desitarget 음수·저 S/N 처리.
6. 등급 구간별 별·은하 오염률 (강제 측광 WISE 기반).

## 7. 출처

- AllWISE Explanatory Supplement, II.1.b — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_1.html
- AllWISE Explanatory Supplement, II.2 — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_2.html
- AllWISE Explanatory Supplement, column description (sec2_1a) — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_1a.html
- AllWISE sensitivities (sec2_3a) — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_3a.html
- Legacy Surveys DR10 description — https://www.legacysurvey.org/dr10/description/
- Chaussidon et al. 2023, ApJ 944, 107 (arXiv:2208.08511), 본문 PDF — https://discovery.ucl.ac.uk/id/eprint/10166608/1/Chaussidon_2023_ApJ_944_107.pdf
- Jarrett et al. 2011 — 검색 요약만 (원문 미확인)
