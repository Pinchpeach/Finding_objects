# Pan-STARRS1의 위치 정확도와 `raMeanErr`의 정의: 원문으로 확인한 것과 못 한 것 (과제 저, 2026-11-30)

`V2_OBJECT_POSITION=best`의 PS1 바닥 0.6″와 등급 함수 모형을 정하기 전에 PS1 천체측정 문헌을 읽었다(원문 읽기는 `web-fetch` 보조 에이전트가 했고, 아래에서 **원문 그대로 읽은 것**, **요약으로만 본 것**, **읽지 못한 것**을 가른다).

## 1. 원문으로 확인한 것

| 사실 | 출처 | 읽은 방식 |
|---|---|---|
| `raMeanErr` = "Right ascension **standard deviation from single epoch detections**", 단위 arcsec (`decMeanErr`도 같음) | Pan-STARRS1 데이터베이스 설명 페이지의 ObjectThin 표(https://outerspace.stsci.edu/spaces/PANSTARRS/pages/298812394/PS1+Database+object+and+detection+tables) | **원문 그대로** |
| `raMean` = "Right ascension from single epoch detections (weighted mean) in equinox J2000 at the mean epoch given by epochMean" | 같은 표 | **원문 그대로** |
| AstrometryCorrection 표의 `mdraErr`는 "astrometry corrected replacement for raMeanErr in ObjectThin: Standard deviation in RA from weighted single epoch errors", 단위 milliarcsec(ObjectThin에서 arcsec으로 바뀜) | 같은 페이지 | **원문 그대로** |
| 2022년 6월부터 `raMean`·`decMean`은 Gaia EDR3으로 갱신되었고, `epochMean`이 Gaia DR1 시점(2015.5 = MJD 15023)에 가까운 경우가 있다 | 같은 페이지 | **원문 그대로** |
| "The Pan-STARRS Data Release 2 (DR2) astrometry is tied to the Gaia DR1 release." | Magnier et al. (2020, ApJS 251, 6; arXiv:1612.05242v3) 초록 | **원문 그대로** |
| "The astrometric calibration compensates for similar systematic effects so that positions, proper motions, and parallaxes are reliable as well." | 같은 초록 | **원문 그대로** |

**의미**: `raMeanErr`는 평균 위치의 오차가 아니라 단일 에포크 측정들의 **흩어짐**이다. `benchmark/position_errors/UNITS.md`는 같은 정의를 "STScI ObjectThin 정의를 검색으로 찾은 요약"으로만 적었는데(25행), 이번에 표의 원문으로 확인했다. 평균 위치의 오차는 흩어짐을 측정 횟수의 제곱근으로 나눈 것인데 표는 그것을 주지 않는다(주어진 것 중에는 없다). PS1 위치가 Gaia DR1에 묶여 있으므로 밝은 쪽 PS1은 Gaia와 같은 틀 위에 있다(고유운동이 큰 별은 시점 차이가 남는다).

## 2. 요약으로만 본 것 (원문 문장을 직접 확인하지 못했다; 인용할 때는 "요약에 따르면"으로만)

* Magnier et al. §VII.1.3: 단일 측정 위치의 표준편차 중앙값이 하늘에서 (σα, σδ) = (22, 23) mas(15 < i < 17의 별), "이전 분석의 ~17 mas보다 나쁘고" 원인을 "astrometric flat-field의 잡음"으로 돌렸으며 DR2의 개별 측정 자료에서는 고쳐졌다고 한다.
* §VII.3: PS1 − Gaia 평균 위치의 차의 표준편차 중앙값이 (4, 3) mas(14 < i < 19, 측정 10회 이상).
* §VII.2: 평균 위치의 ICRF 전파 퀘이사에 대한 계통 오차 진폭(PV2)이 약 60 mas.

## 3. 읽지 못한 것, 그리고 이것이 이번 과제에 주는 한계

* **등급별 위치 정확도의 숫자**(i ~ 15, 20, 22에서 몇 mas인가)는 읽은 범위에서 찾지 못했다. 표나 문장이 있는지도 확인하지 못했다(Fig. 9, 11은 그림). **그래서 등급 함수의 매개변수를 문헌에서 가져오지 못한다**. 아래 시험의 "등급 함수"는 문헌의 값이 아니라 **한 가지 매개변수를 Gaia와의 차에서 보정 표본으로 맞추는** 모형이다.
* i > 22인 천체의 위치에 대한 문장은 읽은 범위에 없다. 그것이 `best` 규칙에서 PS1이 문제가 되는 어두운 쪽이다.
* ApJS 251, 6의 학술지판(arXiv v1·v2와 PDF는 읽지 못했고 v3 HTML만 읽었다). 학술지판과 v3의 차이는 확인하지 않았다.
* Flewelling et al. (2020, ApJS 251, 7)의 본문은 읽지 않았다.

## 4. 시험 설계에 주는 것

1. Gaia 행이 있는 천체는 G < 21인 밝은 천체라 PS1 i < 21 근처다. **어두운 쪽(i > 22)의 PS1 위치는 이 시험으로 알 수 없다.** 0.6″ 바닥이 어두운 쪽의 위치 오차를 맞게 막는지는 Gaia로 판정하지 못하고, 이전의 COSMOS2020 대조(0.5″ 밖 17.1 % 대 1.9 %)가 유일한 어두운 쪽 근거로 남는다(그 값은 같은 자료로 바닥을 고른 것이라 검증이 아니다).
2. PS1이 Gaia DR1에 묶여 있고 Gaia DR3와 같은 틀이면, 고유운동 보정을 한 PS1 − Gaia 차는 밝은 쪽에서 작을 것이다. 차가 크게 남으면 그것은 PS1이 아니라 천체 쪽(고유운동, 블렌드, 은하의 중심 정의)이다.
