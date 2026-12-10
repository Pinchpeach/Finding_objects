# 조사 요청 O — Legacy Surveys WISE 마스크 비트와 AllWISE cc_flags 대응 (C10 인공물 관문용)

- 날짜: 2026-12-10
- 요청: session_01UbDfvS7vj8Hhsyu6ABnmp3 (조사 O, C10 잠금 전 필요)
- 용도: `v2/PREREG_DRAFT_C10_FORCED_WISE_2026-12-10.md` §2.1의 인공물 관문을 LS maskbits로 대응
- 표기: ✔원문 / 해석 (원문 용어 비교, 명시적 대응 아님) / 미확인 / ✗문서 없음

## 0. 요약

- **MASKBITS 8·9 = WISEM1·WISEM2: ✔확인.** DR10 원문 "touches a pixel in a WISEMASK_W1 bright star mask" (bit 8), "… WISEMASK_W2 bright star mask" (bit 9). 평가 세션 기억 (비트 8·9, W1/W2 밝은 별 마스크)과 일치. DR9 문서도 8·9가 같은 문구.
- **WISEMASK_W1/W2 (uint8)의 비트 0–7은 DR9·DR10 동일 ✔.** 이름은 대문자 `WISEMASK_W1`/`WISEMASK_W2` (요청의 소문자 `wisemask_w1`과 동일 열).
- **fracflux_w1/w2 = "Profile-weighted fraction of the flux from other sources divided by the total flux in W1 (typically [0,1])" ✔ (DR10 files 페이지).**
- **AllWISE cc_flags ↔ LS WISEMASK 명시적 대응 문서: ✗없음.** 유일한 문구 일치는 HALO ↔ H/h ("AllWISE-like circular halo"). 나머지는 용어 기반 해석.
- **D/d (spike), O/o (ghost), P/p (persistence/latent)는 용어가 가깝지만 원문 대응 선언은 없음 (해석).** BRIGHT·SATUR에 해당하는 AllWISE cc_flags 코드 없음 (해석).

## 1. MASKBITS (DR10 bitmasks 페이지, https://www.legacysurvey.org/dr10/bitmasks/)

- ✔ 8 WISEM1: "touches a pixel in a WISEMASK_W1 bright star mask"
- ✔ 9 WISEM2: "touches a pixel in a WISEMASK_W2 bright star mask"
- ✔ DR9 페이지 (https://www.legacysurvey.org/dr9/bitmasks/): 8 WISEM1, 9 WISEM2, 같은 문구. 8·9는 DR9와 DR10에서 동일.
- ✔ legacypipe `py/legacypipe/bits.py` (main 브랜치, https://raw.githubusercontent.com/legacysurvey/legacypipe/main/py/legacypipe/bits.py): `WISEM1 = 0x100 # WISE masked`, `WISEM2 = 0x200` — 비트 8·9와 일치. 배포 릴리스 고정 아님 (main).
- **미확인 (버전)**: legacypipe bits.py에는 `WISE_GAIA = 0x80000` (bit 19, "In a high-density brick; WISE forced photometry on Gaia sources only") 및 RESOLVED (bit 17), MCLOUDS (bit 18)가 있으나 DR10 bitmasks 페이지 MASKBITS 표는 bit 16 (SUB_BLOB)에서 끝남. 페이지와 main 코드가 다른 릴리스 기준일 가능성 (해석). WISE_GAIA가 DR10 강제 측광 파일에 실제로 있는지 미확인.
- DR10 전용 추가 (페이지 ✔): 14 SATUR_I, 15 ALLMASK_I ("always zero prior to DR10"), 16 SUB_BLOB. DR9 표는 bit 11까지만 확인 — 12 이상은 미비교.

## 2. WISEMASK_W1 / WISEMASK_W2 (DR10 bitmasks 페이지, WISE 절)

비트 정의 (DR10과 DR9 동일 ✔):

| bit | 이름 | 설명 (원문) |
|---|---|---|
| 0 | BRIGHT | Bright star core and wings |
| 1 | SPIKE | PSF-based diffraction spike |
| 2 | GHOST | Optical ghost |
| 3 | LATENT | First latent |
| 4 | LATENT2 | Second latent image |
| 5 | HALO | AllWISE-like circular halo |
| 6 | SATUR | Bright star saturation |
| 7 | SPIKE2 | Geometric diffraction spike |

- ✔ "WISEMASK_W1 applies to masking in the W1 band and WISEMASK_W2 to masking in the W2 band."
- ✔ "Aaron Meisner's unWISE documentation details how these masks were derived." (unWISE 문서는 열지 않음 — 미확인)
- ✔ DR10 files 페이지: `WISEMASK_W1 uint8 Bitwise mask for WISE W1 data in the coadd/*/*/*maskbits* maps` (열 위치 설명).

## 3. 기타 WISE 품질 지표 (DR10 files 페이지, https://www.legacysurvey.org/dr10/files/)

- ✔ `FRACFLUX_W1`, `FRACFLUX_W2`: "Profile-weighted fraction of the flux from other sources divided by the total flux in W1 (typically [0,1])" (W2 동일 구조). 광학 FRACFLUX_G/R/I/Z도 같은 정의.
- ✔ `FLUX_W1`, `FLUX_W2`: "WISE model flux in W1 (AB system)", nanomaggy 단위. `FLUX_IVAR_W1` 역분산 ✔.
- ✔ `WISE_NOBS` (wise_nobs int16[4], "Number of images that contributed to WISE calculations in each filter (not profile-weighted)"), `PSFDEPTH_W1`/`PSFDEPTH_W2` (5σ PSF depth, AB), `MW_TRANSMISSION_W1`.
- **미확인**: FRACMASKED의 WISE 버전 (FRACMASKED_G/R/I/Z만 확인). 따라서 "마스크로 가려진 픽셀 비율"을 WISE에 대해 직접 쓰는 열이 있는지 확인 안 됨.
- ✗ `wisemask_w1/w2` 소문자 열 이름은 페이지에 없음 — 실제 열은 `WISEMASK_W1/W2`.

## 4. AllWISE cc_flags (AllWISE Explanatory Supplement)

출처: sec2_1a (column table), sec2_2 (II.2.c)

- ✔ 4글자 문자열, 밴드당 한 글자 (W1/W2/W3/W4). 코드:
  - D/d: diffraction spike — D는 스퓨리어스 검출 가능, d는 측광 오염 (스파이크 근처)
  - P/p: persistence — 짧은 잔상 (latent image)
  - H/h: halo — 밝은 별 주변 산란광 halo
  - O/o: optical ghost — 광학 고스트
  - 0: 알려진 인공물 영향 없음
  - 대문자 = 검출 자체가 인공물일 수 있음; 소문자 = 검출은 실제이나 측광이 오염.
- ✔ 여러 인공물이 겹치면 우선순위: `D, P, H, O, d, p, h, o, 0`.
- ✔ 카탈로그 선택: "Select sources that are not flagged as spurious detections of image artifacts in any band" (sec2_2) 및 "select sources where cc_flags = '0000'" (sec2_2) — 엄격 제외 기준.
- ✔ 다른 밴드 인공물 플래그가 있어도 한 밴드에서 플래그 없이 SNR≥5이면 카탈로그에 남음 (sec2_1a, sec2_2).

## 5. 대응 (LS WISEMASK ↔ AllWISE cc_flags)

| LS WISEMASK 비트 | AllWISE cc_flags 코드 | 근거 | 판정 |
|---|---|---|---|
| 5 HALO "AllWISE-like circular halo" | H/h (halo) | ✔ 문구 일치 ("AllWISE-like") | **명시적 대응** (LS가 AllWISE를 직접 언급) |
| 2 GHOST "Optical ghost" | O/o "optical ghost" | ✔ 용어 일치, 대응 선언은 없음 | 해석: 대응 |
| 1 SPIKE "PSF-based diffraction spike" | D/d "diffraction spike" | ✔ 용어 일치, 대응 선언은 없음 | 해석: 대응 (PSF 기반 스파이크 ↔ AllWISE 스파이크 인공물) |
| 7 SPIKE2 "Geometric diffraction spike" | — (AllWISE 대응 코드 없음) | ✔ 두 문서에서 해당 구분 없음 | 해석: 미대응 |
| 3 LATENT, 4 LATENT2 | P/p "persistence … short-term latent image" | ✔ "latent" 용어 공통 | 해석: 부분 대응 (LS는 "First/Second latent", AllWISE는 persistence) |
| 0 BRIGHT "core and wings" | — (cc_flags에 없음) | ✔ AllWISE cc_flags에 밝은 별 코어 코드 없음 | 해석: 미대응. AllWISE는 포화 지표 `w?sat` (sec2_1 목록 ✔)로 따로 다룸 |
| 6 SATUR "Bright star saturation" | — (cc_flags 아님, `w?sat` 열) | ✔ `Saturation indicators (w?sat)` (sec2_1) | 해석: `w?sat`와 대응 가능, 원문 대응 선언 없음 |

- **명시적으로 원문에 대응이 적힌 것은 HALO 하나뿐 (✔).** 나머지는 용어 기반 해석.
- 관문 설계 힌트 (해석): LS HALO/GHOST/SPIKE 세 비트는 AllWISE H/O/D 계열과 대응시킬 수 있지만, BRIGHT·SATUR·SPIKE2·LATENT2는 AllWISE 측 코드가 없어 별도 처리 (예: `w?sat`, 밝은 별 근접 거리 cut) 필요.
- **미확인**: LS `wisemask` 비트를 어떤 값으로 관문에 쓰는지 (예: 어떤 비트 조합이면 제외)는 원문에 없음 — 설계 선택 사항.

## 6. 확인하지 못한 것 (요약)

1. legacypipe bits.py (main)과 DR10 페이지의 비트 목록 차이 (bit 17–19), 해당 비트의 DR10 실제 존재 여부.
2. DR9 MASKBITS 표 12 이상 비트 전체 비교 (8·9만 확인).
3. FRACMASKED 및 기타 WISE 품질 열의 정의 (WISE 쪽).
4. unWISE 마스크 생성 문서 (Meisner) 원문.
5. AllWISE cc_flags와 LS WISEMASK의 명시적 대응 문서 — 찾지 못함 (✗).
6. `w?sat`의 정의 세부 (sec2_1a 열 설명 원문 미인용).
7. LS 파이프라인이 WISEMASK를 강제 측광 단계에서 제외하는지 여부 — 코드 미확인 (조사 범위 밖).

## 7. 출처

- LS DR10 bitmasks — https://www.legacysurvey.org/dr10/bitmasks/
- LS DR9 bitmasks — https://www.legacysurvey.org/dr9/bitmasks/
- LS DR10 files/columns — https://www.legacysurvey.org/dr10/files/
- legacypipe bits.py (main) — https://raw.githubusercontent.com/legacysurvey/legacypipe/main/py/legacypipe/bits.py
- AllWISE Explanatory Supplement, sec2_1a (column table, cc_flags) — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_1a.html
- AllWISE Explanatory Supplement, sec2_2 (II.2.c, cc_flags selection) — https://wise2.ipac.caltech.edu/docs/release/allwise/expsup/sec2_2.html
