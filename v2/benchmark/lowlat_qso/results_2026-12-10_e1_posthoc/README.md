# E1 사후 확인: 점수가 가장 높은 별 셋의 정답 파일 기록 (사후, 서술만)

**이 문서는 사후(post hoc) 확인이다.** E1·M2의 수치와 판정을 바꾸지 않고, 이 결과로 E1·M2에서 천체를 빼지 않는다. 새 조회(요청)는 0건이며 이미 저장소에 있는 파일만 읽었다. 요청: 연구 방향 세션 보고서 §6(평가 세션 조건 12:41Z), "셋 모두 같은 형식으로 본다".

## 어떤 별인가 (값을 본 규칙이 아니라 E1이 쓴 열 그대로)

E1의 점수 열 `post`는 `our_prob.csv`의 `p_qso`다(`e1_e3_lists.py` `SCORES = {"post": "p_qso", …}`). 정답이 STAR인 천체 가운데 E1 칸의 Gaia G 범위에서 `p_qso`가 가장 높은 셋:

| 천체 | E1 칸 | Gaia G | `p_qso` (post) | 곡선에서 확인 |
|---|---|--:|--:|---|
| SKY000187 | T1·T3 (G 20–20.5) | 20.342 | **0.99877** | 별 하나가 이 문턱에서 처음 나타남 |
| SKY002168 | T2 (G 20.5–21) | 20.595 | **0.94977** | `e1_curves.csv` T2·post: t = 0.949768에서 `n_star_hit` = 1 |
| SKY003029 | T2 (G 20.5–21) | 20.747 | **0.53175** | 같은 곡선: t = 0.53175에서 `n_star_hit` = 2 |

* 연구 방향 세션 보고서는 셋째를 0.552로 적었다. **저장된 점수는 0.53175다.** 곡선에서 0.5517은 QSO 점수의 한 점(그 문턱에서 `n_star_hit` = 1)이라 보고서의 수가 그 점을 읽은 것으로 보인다(이 세션의 추정이고, 보고서의 의도를 직접 확인하지 않았다). 첫째 0.9988과 둘째 0.950은 저장값과 같다.
* 셋 모두 우리 기본 라벨 `fusion_class`가 QSO다.

## 정답 파일의 기록 (`sdss_sky/truth.csv`, 셋 모두 같은 열)

(`top3_star_truth_record.csv`에 같은 내용이 있다.)

| 필드 | SKY000187 | SKY002168 | SKY003029 |
|---|---|---|---|
| 분광 판 (survey) | boss | eboss | boss |
| plate – mjd – fiber | 7166 – 56602 – 109 | 9139 – 58038 – 378 | 7144 – 56564 – 839 |
| `class` | STAR | STAR | STAR |
| **분광 하위 분류 (`subclass`)** | **CalciumWD** | A4V (97603) | F3/F5V (30743) |
| z | 0.004153 | −0.000081 | −0.000764 |
| zerr | **−1.0** | 8.2e-05 | 1.1e-04 |
| **적색편이 경고 (`zwarning`)** | 0 | 0 | 0 |
| PSF r | 20.782 | 20.566 | 20.804 |
| 측광 형태 (`photo_type`) | 6 (점원) | 6 | 6 |
| `truth_quality` | ZWARNING_0_SCIENCEPRIMARY | 같음 | 같음 |
| `truth_selection` | SKY_SPREAD | SKY_SPREAD | SKY_SPREAD |

**파일에 없는 것(요청하지 않았다)**: **분광 S/N**과 **SDSS 표적 선택 비트**(`boss_target1`, `eboss_target*` 등)는 `truth.csv`에 열이 없다. `truth_selection`은 이 표본을 뽑은 우리 쪽 층 이름(`SKY_SPREAD`)이지 SDSS의 표적 비트가 아니다. 이 둘을 보려면 SDSS 원본을 새로 조회해야 하고 그것은 요청이다(하지 않았다; 필요하면 연구 방향 세션·사용자의 결정 사안).

## 같은 표본 안에서의 맥락 (train 5,848개; 서술)

* STAR 정답 3,333개 전부(train 1,989개 포함)가 `zwarning` = 0, `truth_quality`·`truth_selection` 값이 하나뿐이라 **이 세 열은 별 사이를 가르지 못한다.** 가르는 것은 `subclass`와 `zerr`뿐이다.
* **`CalciumWD`**(칼슘이 지배하는 백색왜성, DZ형)는 train STAR 1,989개 가운데 **2개**다(백색왜성 계열 전체: WD 19, WDhotter 19, WDcooler 14, WDmagnetic 4, CalciumWD 2, CarbonWD 1; CV 17). SKY000187이 그중 하나다.
* **`zerr` = −1.0**은 train 전체에서 7개 천체뿐이다(QSO 6, STAR 1, GALAXY 0). **STAR의 1개가 SKY000187**이다. 이 값이 무엇을 뜻하는지(오차를 구하지 않았다는 표지인지 등)는 이 파일만으로 확인하지 못했다.
* SKY002168 `A4V`는 train STAR 18개, SKY003029 `F3/F5V`는 151개에 있는 흔한 하위 분류다. 둘 다 PSF r ≈ 20.6–20.8, 점원 형태, `zwarning` = 0, z ≈ 0이다.

## 읽기 (서술이고 판정이 아니다)

* 파일의 기록만으로는 **정답이 틀렸다는 증거가 없다**: 셋 모두 `zwarning` = 0, 과학 주 스펙트럼(`SCIENCEPRIMARY`), z ≈ 0, 점원이다. 반대로 틀리지 않았다는 증거도 아니다(분광 S/N과 표적 비트가 없고, 하위 분류는 분광 파이프라인의 템플릿 이름이다).
* 첫째는 **하위 분류가 드문 쪽(CalciumWD)**이고 `zerr`가 −1인 유일한 별이다. 연속 스펙트럼이 거의 특징 없는 푸른 천체는 QSO와 색이 겹친다는 보고서의 두 가능성("정답 분류 오류" 또는 "정말로 QSO를 닮은 별") 가운데 **파일에서는 가릴 수 없다**. 둘째·셋째는 흔한 A·F형 하위 분류다.
* 장부에 올릴 정답 오류 후보는 **없다**(오류로 보이는 기록이 없으므로). 앞으로의 정답 정제 규칙은 값 전 규칙으로만 반영하라는 조건에 따라 이 기록은 규칙을 제안하지 않는다.

## 재현 (요청 0건; 읽는 파일만)

입력 SHA-256: `sdss_sky/truth.csv` `3952755fce3e70c6e9bf1ccf6e86f0b2e0dbcc726206e5b8c8dd8a0faea4a6f1`, `results_2026-12-10_e1_e3/e1_derive/our_prob.csv` `69cd19e945d1760064e511b28191e0fc51a4d446538d8fc7d0be519aeda5c82b`(E1 README와 같음).

```python
import pandas as pd
t = pd.read_csv("v2/benchmark/sdss_sky/truth.csv", dtype={"benchmark_id": str, "specobjid": str})
p = pd.read_csv("v2/benchmark/lowlat_qso/results_2026-12-10_e1_e3/e1_derive/our_prob.csv", dtype={"benchmark_id": str})
# E1 cells: STAR truths with Gaia G in [20, 20.5) and [20.5, 21): top p_qso, then the same truth.csv fields for the ids
```

Gaia G는 `sdss_sky/catalog_features/gaia_dr3_trd.csv.gz`의 `phot_g_mean_mag`다. 칸 안의 별 수는 이 선택(139 / 150, 커버리지 필터 전)이 E1의 134 / 149와 다르다(E1은 목록 커버리지 마스크를 쓴다). 세 별은 모두 E1 곡선의 해당 칸에 점으로 나타난다. 별도 도구를 만들지 않은 이유: 파일 세 줄을 읽는 확인이고, 새 `--out` 도구는 `run_info` 연결을 요구하기 때문이다(문서에 입력 해시와 규칙을 적어 재현할 수 있게 했다).
