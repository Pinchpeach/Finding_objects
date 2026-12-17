# 문헌 조사 U — DESI QSO 표적 선택이 SDSS gri 색 선택과 얼마나 독립인가 (2026-12-17)

요청자: 연구방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3). 쓰임: N9 측정에서 desi_fusion 학습 표본을 읽는 방법 결정 (규칙·기본값 변경 아님).
표기: ✔원문 = 본문 직접 확인 (절·그림·표 번호 병기), ✔초록 = 초록만, 2차 = 검색 요약, ✗ = 확인 못 함.
사용 원문: Chaussidon+2023 (arXiv 2208.08511, PDF 본문 확인; ApJ 944, 107은 검색 요약 2차), Yèche+2020 (arXiv 2010.11280, PDF 본문 확인; RNAAS 4, 179는 검색 요약 2차).
제약: 문헌 PDF와 검색 요약만. DESI 데이터·카탈로그 조회 없음.

---

## 1. 서지

| 문헌 | 확인 | 표시 |
|---|---|---|
| Chaussidon+2023, "Target Selection and Validation of DESI Quasars" | arXiv 2208.08511 본문 (제목·저자 ✔원문). 저널 ApJ 944, 107 | ✔원문 (arXiv), 2차 (저널 권호) |
| Yèche+2020, "Preliminary Target Selection for the DESI Quasar (QSO) Sample" | arXiv 2010.11280 본문 확인. RNAAS 4, 179 | ✔원문 (arXiv), 2차 (RNAAS 권호) |
| Alexander+2022/2023, DESI SV 시각 검사 (VI) | 검색 요약: AJ 165, 124 (DOI 10.3847/1538-3881/acacfc). Chaussidon 본문에 "Alexander et al. 2022"로 인용되며 VI 대조 표본의 출처 | 2차 (서지), ✗ (arXiv 번호와 본문 미확인) |
| Busca & Balland 2018 (QuasarNET); Farr+2020 | Chaussidon §6.2에서 QN의 인용으로 나옴 | ✔원문 (인용), ✗ (본문 미확인) |

## 2. 질문 1 — DESI QSO 주 표적 선택의 입력

**밴드·색**
- 이미징: DECaLS/Legacy Surveys DR9 grz + unWISE W1, W2 (✔원문, Chaussidon 초록·§2).
- 주 선택은 **랜덤 포레스트 1개**, 입력 **11개** = 색 10개 (grzW1W2 5개 밴드에서 만든 모든 색) + r 등급 (✔원문, Chaussidon §3.3, p.6). Yèche 2020도 동일하게 grzW1W2 색과 r 등급을 쓴다고 기술 (✔원문, RNAAS 본문).
- **g, r은 공유하지만 i와 u는 입력이 아니다** (✔원문 입력 목록). SDSS gri 규칙의 i 항은 DESI 입력에 없다.
- 색 컷 대안 (Yèche 2020, ✔원문): g−r < 1.3; −0.4 < r−z < 1.1; r > 17.5; grz > 17.0; W1−W2 컷 (별 억제); r−W vs g−z 적외선 과잉 컷. 이 색 컷은 학습 방법이 아니라 비교 대조.

**형태(PSF)**
- DR9 "PSF" 형태만 사용 (✔원문 §3.3). 완화된 형태 기준 (Δχ²/χ² < 0.015)은 목표 밀도를 약 70 deg⁻² 올리지만 저적색편이 faint QSO만 더하고 예산이 20% 늘어 채택하지 않음 (✔원문 §6.3).

**등급 한계**
- 주 선택: 16.5 < r_AB < 23.0 (✔원문 §3.3). 추가로 "W1 < 22.3 and W2 < 22.3" (별 억제, 샤지타리우스 흐름, ✔원문).
- 확률 임계값은 r에 따라 바뀜: p_th(r) = α − β·tanh(r − 20.5), 영역별 (α,β) (북 0.88, 0.04; 남 DES 0.7, 0.05; 남 비DES: 원문 절단, ✗ 나머지 값) (✔원문 §3.3).
- 마스크: MASKBITS 1, 12, 13 (밝은 별·구상성단·큰 은하 근처) 제외 (✔원문).

**RF 학습 표본 (질문 1의 핵심 — 색 편향 여부)**
- 양성 "QSO": 알려진 QSO 332,650개 (DESI 영역), 그 **대부분이 SDSS Stripe 82 변동성 선택** (Palanque-Delabrouille+2011 방법) — "a training sample of QSOs that is not biased by information on QSO color, an essential ingredient for the RF training" (✔원문 §3.3, p.6).
- 음성 "star": Stripe 82에서 분해되지 않고 QSO형 변동이 없는 천체 332,650개, r 계수를 양성에 맞춤 (✔원문 §3.3).
- Yèche 2020 (2020 버전): 양성 23만, 음성 21만, 같은 입력 (✔원문 RNAAS).
- **✗ 미확인**: "vast majority" 나머지 QSO가 어떤 카탈로그에서 왔는지 (SDSS 색 선택 기반 DR14Q/DR16Q 등인지). 본문에 명시 없음.

**선택 방식 요약**: 주 선택은 색 컷이 아니라 RF (색 컷 대비 "≈20% 효율 향상"은 원문에서 BOSS 신경망 인용과 함께 서술; DESI RF가 색 컷보다 좋다는 서술은 Yèche 2020: "performs better than color cuts, particularly at z > 2.1 or at faint magnitudes", ✔원문).

## 3. 질문 2 — z > 3.5 효율·완전도와 고적색편이 전용 선택

**확인된 것 (✔원문)**
- Yèche 2020: z > 3.5 전용 RF를 따로 학습 (15 deg⁻² 배정, 전체 RF 245 deg⁻²). "improves targeting for high-redshift QSOs by ∼50%, with only a small loss of low-redshift QSOs" (RNAAS).
- 기대 밀도 (Yèche 2020, PD16 광도함수 + 완전도 보정 계산, 2차적으로 PD16 기반 예측): RF 195 deg⁻² (z>2.1 60), 색 컷 180 (48).
- Chaussidon 초록: 주 선택 목표 밀도 310 deg⁻², 200+ deg⁻² QSO 선택 (60 deg⁻² at z > 2.1) (✔원문 초록).
- Chaussidon §5 확장 선택 목록 (✔원문, Fig. 6 근처 표):
  - "High-z and Faint QSO Selection, QSO HZ F (∼115 deg⁻²)": 22.7 < r < 23.5, RF 확률 컷을 느슨하게 + 고적색편이 비율을 높이는 추가 색 컷.
  - "z∼5 QSO Selection, QSO Z5 (∼20 deg⁻²)": **g-band 및 r-band dropout**과 r−z/z−W1 색-색도, z_red 4.5–5.5; 하위 집합 z_red ≥ 4.8, 4.3 < z_red < 4.8로 나누어 색 컷을 다르게 적용. unWISE W1−W2로 M 왜성 추가 제거. z 밴드 깊이 21.4 (✔원문).
  - 기타: 확장 RF, 색 컷, WISE 변동성.
- **z > 3.5 효율 수치 ✗**: Chaussidon의 효율·순도 그림(Fig. 10, Fig. 15)은 적색편이 함수로 그렸으나 본문 텍스트에 z > 3.5 구간 수치는 없다. 그림에서 읽는 값은 이 노트에 넣지 않음.

**Chaussidon 효율·순도 수치 (✔원문, 주의: 카탈로그 효율)**
- 주 선택 + RR+MgII+QN 파이프라인: 총 효율 99.2 ± 0.3%, 순도 98.3 ± 0.4% (VI 대조, 3타일, §6.3). **이것은 "선택(표적) 완전도"가 아니라 "분류된 카탈로그에서 VI 대조 QSO가 포함되는 비율"이다** (Fig. 10 캡션 정의: 효율 = 대조 표본 중 카탈로그에 포함된 비율).
- RR 단독: 효율 약 80%, 순도 매우 높음 (§6.2, ✔원문). MgII 추가로 저적색편이 QSO 회수, QN 추가로 RR·MgII가 놓친 faint QSO 회수 (✔원문).
- DR16Q를 대조로 쓴 효율 (Fig. 15, ✔원문): 적색편이별 값은 본문 수치 없음 (✗ 그림 판독 필요).
- 주 선택 vs 시각 검사 순도 증가: "purity increases to 99.1 ± 0.3%" (§6.x, ✔원문 — 맥락은 세부 조건 명시 없음, ✗ 추가 확인 필요).

## 4. 질문 3 — 분광 정답 라벨과 z > 3.5 실패 양상

**라벨 파이프라인 (✔원문, Chaussidon §6.2 흐름도 텍스트)**
1. **Redrock (RR)**: 별·은하·QSO 템플릿 PCA 기저의 χ² 최소 → 클래스와 z (Bailey+2022 인용).
2. **MgII afterburner**: RR 결과를 입력으로 받아, 넓은 Mg II 선이 있으면 QSO로 재분류 (RR 출력 기반의 후처리, 2차적 개선).
3. **QuasarNET (QN)**: CNN 분류·z 추정 (Busca & Balland 2018; Farr+2020). 흐름도상 RR와 QN의 z가 다르면 QN 사전 확률로 RR 재실행.
4. 최종 분류: RR·MgII·QN 조합 (세부 우선순위 표는 흐름도 본문 ✗ 완전 판독 못 함).
5. 정답 (control): 시각 검사 (VI, Alexander+2022) 결과.

**z > 3.5 실패 양상**
- 본문에 z > 3.5 전용 실패 모드 기술은 찾지 못함 (✗).
- 확인된 일반 실패: RR가 일부 QSO를 놓침 (Alexander 계열 VI 논문, 2차 요약), 그래서 MgII·QN 추가 (✔원문 Chaussidon §6.2).
- Lyα 숲 고적색편이 QSO는 RR 템플릿 적합이 어렵다는 일반 서술은 있으나 DESI 특정 수치는 ✗.

**라벨과 색의 독립성**: 정답 라벨은 스펙트럼 기반 (RR·MgII·QN·VI)이므로 SDSS gri 색 선택 규칙으로 붙은 라벨이 아니다 (✔원문 방법 기술). 다만 DR16Q를 대조로 쓴 비교(Fig. 15)는 DR16Q 표본의 선택 특성을 따른다.

## 5. 질문 4 — "DESI 분광 QSO 표본은 SDSS gri 색 선택에 대한 순환이 약하다" 문장 가능 여부

**결론: 조건부로 쓸 수 있다.** 근거와 단서는 아래와 같다.

근거 (✔원문):
- DESI 주 표본의 입력 색은 grz+W1W2 + r 등급이고 i·u를 쓰지 않는다 (§2).
- 학습 양성의 대부분은 색 정보에 편향되지 않도록 설계된 변동성 선택 SDSS QSO이다 (§2).
- 정답 라벨은 스펙트럼 기반 (RR·MgII·QN) + 시각 검사이다 (§4).

반드시 붙여야 할 단서:
1. **학습 양성 중 "대부분"이 변동성 선택이다 (✗ 나머지 출처 미확인)**. 나머지가 SDSS 색 선택 카탈로그라면 순환이 살아 있다.
2. **g와 r은 DESI 입력과 SDSS gri 규칙이 공유한다.** 같은 g−r 축을 쓰므로 g−r에 따른 선택 편향은 공유될 수 있다 (정량 ✗). 공유 밴드에 대해 "독립"이라고 쓰면 안 된다.
3. **등급 한계가 다르다**: DESI r 16.5–23.0, 확률 임계값은 r에 따라 바뀜 (✔원문) vs Fan 2000 i* < 20, Richards i* < 19.1/20.2. 표본 중첩이 이 등급 구간에서 달라진다.
4. **확장 선택 HZ F·Z5는 g/r dropout과 색 컷을 쓴다 (✔원문)**. 이 표본을 train에 넣으면 gri 색 선택과 직접 겹친다 — 주 RF 표본과 구분해서 기록해야 한다.
5. **z > 3.5 효율 수치 ✗**: 고적색편이 표본의 완전도에 대해서는 본문 수치로 말할 수 없다.
6. DR16Q를 대조로 쓴 평가는 SDSS 선택 특성을 따른다 (본문 ✔원문; DR16Q의 색 기준 세부는 우리 노트 Lyke+2020 CORE 색 기준으로 연결 가능).

**권장 문장 (단서 포함)**: "DESI 주 표적은 grz+W1W2 입력의 랜덤 포레스트로 선택되며 학습 양성의 대부분은 Stripe 82 변동성으로 선택된 SDSS QSO이므로, SDSS gri 색 컷 표본과의 순환은 약하다. 다만 g·r 색과 r 등급 구간은 공유 또는 상이하며, 확장 선택 (g/r dropout)은 gri 색을 직접 쓰므로 제외해서 읽는다."

## 6. desi_fusion 학습 표본을 읽는 방법 (제안, 규칙·기본값 변경 아님)

- 주 RF 표본과 확장 선택 (HZ F, Z5)을 **열(플래그)로 분리**해서 읽는다 — 원문상 두 집단의 색 선택 기반이 다르다 (§3).
- 학습 양성의 출처 열 (변동성 vs 기타)을 확인하고, 기타 출처가 색 기반이면 gri 규칙 평가에서 제외하거나 별도 집단으로 둔다 (✗ 현재 데이터 열 구조 미확인).
- 등급 구간을 r 16.5–23.0으로 맞추고, 확률 임계값 식 p_th(r)을 기록한다 (✔원문).
- z > 3.5 평가는 VI 대조 (Chaussidon 표)와 DR16Q 대조를 나란히 두고, 두 대조의 선택 기반 차이를 명시한다.

## 7. ✗ 목록 (확인 못 한 것)
- 학습 양성 중 변동성 외 나머지의 카탈로그 출처 (§2).
- Chaussidon 표·그림에서 z > 3.5 효율·완전도 수치 (§3). Fig. 10·15 판독 필요.
- MgII·QN 우선순위 흐름도의 세부 분기 (§4).
- RF 임계값 식에서 남 비DES 영역의 (α,β) 값 (§2, 본문 절단).
- Alexander+2022/2023 VI 논문 본문 (arXiv 번호 포함).
- Busca & Balland 2018, Farr+2020 본문 (인용만 확인).
- DESI 주 RF의 z>3.5 실패 수치 (§4).
