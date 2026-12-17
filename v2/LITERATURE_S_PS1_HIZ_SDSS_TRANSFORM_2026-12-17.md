# 문헌 확인 S — PS1 고적색편이 규칙(PS1-QSO-HIZ-001)의 SDSS 기원·색 변환·소광 (2026-12-17)

요청자: 연구 방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3), N9 후속. 원문 근거만, ✔/✗ 표시.
표기: ✔원문 = 본문 직접 확인 / ✗ = 확인 못 함 / 계산 = 원문 계수로 내가 계산한 값(계산 과정 명시).
사용 원문: Richards+2002 (arXiv astro-ph/0202251), Fan+2000 (arXiv astro-ph/9909169, "Commissioning Data II: The Spring Equatorial Stripe"), Tonry+2012 (arXiv 1203.0297, "The Pan-STARRS1 Photometric System"), Bañados+2014 (arXiv 1405.3986), Bañados+2016 (arXiv 1608.03279).
제약: 새 천문 자료 조회 없음 (문헌 PDF만).
저널 권호: Richards+2002 "AJ 123, 2945"는 요청자 기재이며 본문 표지에서 확인하지 않았음 (✗). Fan+2000은 본문 제목만 확인, 저널 권호는 미확인 (✗).

---

## S1. Richards+2002 고적색편이 선택 분기 전체

Richards 본문 구조 (§3.4 색 선택, §3.5 제외·포함 영역) 기준.

| 분기 | 위치 | 대상·등급 한계 | 식 | 표시 |
|---|---|---|---|---|
| 저적색편이 ugri 이상치 (QSO CAP) | §3.4.4 | i* < 19.1 | 항성 궤적에서 4σ 이상 떨어진 이상치 (표 3); 명시 식 없음 | ✔원문 |
| 고적색편이 griz 이상치 (QSO HIZ) | §3.4.5 | i* < 20.2 (griz 대상은 1.1등급 더 어두움 언급) | griz 항성 궤적 이상치 (표 4), 항성으로 분류된 천체만 대상 | ✔원문 |
| griz 저적색편이 오염 조건 | §3.4.5 식 (1) | — | g−r < 1.0 AND u−g ≥ 0.8 AND (i* ≥ 19.1 OR u−g < 2.5). 원문: "empirically defined to remove faint, low-redshift quasars" | ✔원문 (처리 방식: 원문 문장으로 "제외 대상"으로 읽힘 — 해석 표시) |
| 중간 적색편이 mid-z (QSO CAP, 10% 샘플링) | §3.5.2 식 (5) | z ≈ 2.5–3 | 0.6<u−g<1.5; 0.0<g−r<0.2; −0.1<r−i<0.4; −0.1<i−z<0.4; 점원; 항성 궤적 2σ 밖 | ✔원문 |
| 저적색편이 UV 포함 (QSO CAP) | §3.5.2 | z ≤ 2.2 | u−g<0.6, u·g 검출, 오차<0.1 mag (명시 식 본문 문장) | ✔원문 |
| **gri 포함 영역 (z ≥ 3.6 목적)** | §3.5.2 식 (6) | — | A) σ_i<0.2; B) u−g>1.5 OR u>20.6; C) g−r>0.7; D) g−r>2.1 OR r−i<0.44(g−r)−0.358; E) i−z<0.25; F) i−z>−1.0 | ✔원문 |
| riz 포함 영역 (z ≥ 4.5 목적) | §3.5.2 식 (7) | — | σ_i<0.2; u>21.5; g>21.0; r−i>0.6; i−z>−1.0; i−z<0.52(r−i)−0.412 | ✔원문 |
| ugr 포함 영역 (z ≥ 3.0, i* 20.2까지 확장) | §3.5.2 식 (8) | — | u>20.6; u−g>1.5; g−r<1.2; r−i<0.3; i−z>−1.0; g−r<0.44(u−g)−0.56 | ✔원문 |

**질문 답**:
- Fan+2000의 (1)(c)(d) 계수 (g−r>1.0; r−i < 0.08+0.42(g−r−0.96) 또는 g−r>2.26)를 쓰는 **Richards 분기는 없다**. Richards 본문에서 "0.42", "0.96", "2.26", "0.08" 계수 검색 결과 gri 식에는 해당 계수가 없음 (✔원문 grep). Richards는 Fan 2001a "similar"라고 쓰면서 "somewhat more inclusive"라고 명시 (§3.5.2, ✔원문) — 즉 Richards 식은 Fan 식과 다른 계수를 쓴다.
- **노트 R에서 대조한 식 (6)은 Richards §3.5.2의 gri 포함 영역 (z ≥ 3.6 목적)이다.** 그 식의 계수는 g−r>0.7, r−i<0.44(g−r)−0.358, g−r>2.1, 와 u−g/u 조건 포함.
- Fan+2000 (c)(d)는 Richards와 다른 논문 (Fan 2000)의 gri 후보 식이며, Richards 식 (6)과 계수가 다르다 (비교 계산: Fan r−i 경계 0.08+0.42(g−r−0.96) = 0.42(g−r) − 0.323; Richards 식 (6) = 0.44(g−r) − 0.358 → 기울기 0.42 vs 0.44, 절편 −0.323 vs −0.358; 적색 한계 Fan 2.26 vs Richards 2.1).
- Fan+2000 목록 (2) riz 후보 (원문): (a) i*<20.2; (b) u*>22.3; (c) g*>22.6; (d) r−i>0.8; (e) i−z<0.47(r−i−0.68). 정확한 식이며 우리 규칙과 직접 대응 없음 (✔원문).

**Fan+1999 식 (참고)**: (d) r−i < 0.2 + 0.42(g−r−1.0) 또는 g−r>2.3, "W. Voges private communication" 인용, (a) i*<20, (b) u−g>2.0 또는 u>22.3, (c) g−r>1.0, (e) i−z<0.25 (✔원문, astro-ph/9903237 식 (2)).

---

## S2. 소광 보정 여부와 등급 종류

| 논문 | 소광 보정 | 등급 종류 | 표시 |
|---|---|---|---|
| Richards+2002 | "the magnitudes used by the quasar target selection algorithm have been corrected for Galactic reddening according to Schlegel et al. (1998)". 시스템 오차 약 7% 이하 (SDSS 필터 파장 이동 미반영), 고위도에서 무시 가능 | 선택 알고리즘 모든 등급은 **PSF 등급** ("All magnitudes used within the quasar target selection algorithm … are PSF magnitudes"). 등급은 asinh (Lupton 1999) 사용 (§3.1) | ✔원문 (§3.1, 두 문장 모두 확인) |
| Fan+2000 | 소광 보정은 **AB1450, MB 절대 등급에서만 명시** (Schlegel+1998). 색 기준의 소광 보정 여부는 본문에서 확인 못 함 | asinh (Lupton+1999) 등급으로 보고 ("photometry is expressed in asinh magnitudes"). PSF 대 모델 등급 구분은 본문에서 확인 못 함 | ✔원문 (등급 종류 일부) / ✗ (색 소광·PSF 여부) |

**해석 (우리 규칙과 대조)**: Richards는 PSF·소광 보정이 원문 명시, Fan은 색의 소광 보정·PSF 여부가 원문에서 불명확. 두 기준 모두 asinh 등급을 썼으므로, 우리 규칙이 PS1 평균 PSF 등급 + 소광 보정 없음이면, 원문 기준과 두 가지 차이가 있다: (i) 소광 보정 없음 (Richards는 있음), (ii) PS1 평균 PSF 등급 ≠ SDSS PSF 등급 + 색 변환 없음.

---

## S3. Tonry+2012 SDSS↔PS1 변환식 (Table 6)

**형식**: Eq. (6) y = A0 + A1 x + A2 x² = B0 + B1 x (선형/이차 둘 다 제공). x = (g−r)_SDSS (Table 6의 g, r, i, z 행 모두 같은 x). ✔원문.

**맞춘 천체**: "We used the synthetic magnitudes from the SEDs to fit for conversions" — 합성 항성 SED 라이브러리 (§3.2). "We stress that these are computed for stellar SEDs and use for other SEDs may be less accurate." ✔원문.

**색 범위**: 본문 발췌에서 피팅 x 범위를 명시한 문장을 찾지 못함 (✗). Fig. 5 잔차 RMS: (g−r) 0.09 mag, (i−z) 0.03, (z−y) 0.03, (w−r) 0.01, (z−J) 0.06, (z−H) 0.10 (캡션 ✔원문) — 합성 SED 대 스플라인의 잔차.

**Table 6 발췌 (SDSS → PS1, 원문 그대로)**:

| y | A0 | A1 | A2 | B0 | B1 |
|---|---|---|---|---|---|
| (g_P1 − g_SDSS) | −0.011 | −0.125 | −0.015 | −0.012 | −0.139 |
| (r_P1 − r_SDSS) | 0.001 | −0.006 | −0.002 | 0.000 | −0.007 |
| (i_P1 − i_SDSS) | 0.004 | −0.014 | 0.001 | 0.004 | −0.014 |

(A-열 ± 0.006 (g), 0.002 (r), 0.003 (i); B-열 ± 0.007 (g), 0.002 (r), 0.003 (i) — 원문 표 값)

**계산 (Tonry Eq. 6, 계산 표시)**: (g−r)_P1 − (g−r)_SDSS = Δg(x) − Δr(x), x = (g−r)_SDSS.
- 이차식: Δ(g−r)(x) = −0.012 − 0.119x − 0.013x²
- 선형식: Δ(g−r)(x) = −0.012 − 0.132x

| (g−r)_SDSS | Δ 이차 | Δ 선형 | (g−r)_P1 (이차) | (g−r)_P1 (선형) |
|---|---|---|---|---|
| 1.0 | −0.144 | −0.144 | 0.856 | 0.856 |
| 1.5 | −0.220 | −0.210 | 1.280 | 1.290 |
| 2.26 | −0.347 | −0.310 | 1.913 | 1.950 |

**역산 (계산)**: PS1 g−r = 1.0 은 SDSS g−r ≈ 1.17 (이차식, 선형은 1.17) → 규칙의 g−r>1.0 (PS1)은 SDSS 기준 약 1.17과 같다. PS1 2.26은 SDSS 약 2.62 (선형) – 2.69 (이차). 즉 원문 Fan 경계 2.26 (SDSS)은 PS1 1.91 (이차)에 해당.

**r−i 경계의 이동 (계산)**: Δ(r−i) = Δr − Δi = (−0.003 + 0.008x − 0.003x²) (이차). x=1.0–2.26에서 |Δ(r−i)| ≤ 0.003 mag. 따라서 r−i 경계 0.08+0.42(g−r−0.96)의 위치 이동은 작고, g−r 이동이 주된 차이.

**추가 주의**: Tonry Table 6 정의: 이 식은 항성용이며 QSO SED에 대해서는 덜 정확할 수 있다고 원문이 명시 (✔원문).

---

## S4. z>3.5 QSO의 Lyα 숲과 PS1–SDSS g 대역 차이 문헌

| 문헌 | 발견 | 표시 |
|---|---|---|
| Tonry+2012 | 변환식은 항성 SED로 계산 — 다른 SED에 쓰면 덜 정확 (✔원문). Paschen 흡수가 있는 적색 천체에서 z−y 편차 (항성용 한정) | ✔원문 |
| Bañados+2014 (1405.3986) | z∼6 i-dropout: 고적색편이 QSO는 Lyα 숲 때문에 i 대역 비검출 (z∼6 한정, g 대역 아님) | ✔원문 |
| Bañados+2016 (1608.03279) | 초기 PS1 색 기준은 **소광 보정된 등급** 기반이었다고 2014 대비 변경 명시, i−z 기준 2.2 → 2.0 완화 (z∼6 i-dropout) | ✔원문 |
| Bañados+2016 식 (기준 포함) | z∼6–7 i-dropout / z-dropout 색 기준 (g 대역 기준 아님). g 대역 특정 기준 없음 | ✔원문 (확인) |
| z≈3.5 QSO의 g 대역 PS1–SDSS 차이를 다룬 문헌 | 이번 조사에서 찾지 못함 | ✗ (없음으로 판정은 못 함 — 검색 범위 한계) |

**답**: "z>3.5 QSO의 Lyα 숲으로 g가 깎인 SED에 대해 PS1–SDSS g 차이를 다룬 문헌: 이번 조사에서는 찾지 못함 (없음 판정은 아님)." 원문상 확인된 것은 Tonry가 항성 SED 한정이라고 밝힌 점과, Bañados 계열이 z∼6 i-dropout에서 소광 보정 PS1 색을 쓴다는 점이다.

---

## 요약 (우리 규칙 대조)

1. 규칙의 gri 계수 (g−r>1.0; 0.08+0.42(g−r−0.96); g−r>2.26)는 **Fan+2000 목록 (1)(c)(d)**. Richards 분기 중 같은 계수 없음.
2. 규칙의 "r−i > 0.44(g−r) −0.358" 계열 (R 노트 식 (6))은 **Richards §3.5.2 식 (6)** 이다 — 규칙과 다른 식.
3. 원문 기준은 SDSS 등급을 **소광 보정 (Schlegel 1998)** 한 색 (Richards 명시; Fan은 AB1450/MB에만 명시). 규칙이 PS1 색을 **소광 보정 없이** 쓰면 원문과 다르다.
4. PS1↔SDSS 색 변환 (Tonry Table 6, 항성용): g−r 경계는 약 0.14 (x=1.0) – 0.35 (x=2.26) mag 이동. 규칙의 g−r 경계 1.0 (PS1) ≈ SDSS 1.17; 2.26 (PS1) ≈ SDSS 2.6–2.7 (역산 계산).
5. Lyα 숲 QSO 의 PS1 g 차이 문헌은 이번에 찾지 못함 (✗).
