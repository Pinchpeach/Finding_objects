# E7 값 없는 확인 (연구 방향 세션 요청, 2026-12-08)

만든 도구: `v2/benchmark/e7_value_free_checks.py` (시험 24개: `Preprocess/tests/test_e7_value_free_checks.py`). 이 폴더의 표는 모두 그 도구의 출력이고, `run_info.json`에 커밋(96b54a7, dirty=false)과 입력 해시가 있다.
재현: 세트 A·B의 원자료는 `origin/validation-data` 가지에만 있다(`v2/benchmark/independent_fields/README.md`). 필요한 파일(`objects_blind.csv.gz`, 세트 B는 `objects_blind_evidence.csv.gz`도)을 영역 폴더별로 내려받아
`python v2/benchmark/e7_value_free_checks.py --set-a A_DIR --set-b B_DIR --sdss-sky v2/benchmark/sdss_sky --out v2/benchmark/independent_fields_b_scores/e7_value_free_checks`.

범례: ✔측정(이 표) · ✔코드(코드를 읽음) · ✗미확인 · ✗미측정 · ✗설계 선택(이 도구가 정한 정의, 문헌 근거 없음). 판단은 하지 않는다.

## 0. 먼저 확인: 저장된 세트 B 산출만으로 단계 5를 다시 돌릴 수 있나 → **못 한다**

단계 5(`05_likelihood_vectors.py::run`)는 객체마다 `evidence_json`을 읽어 융합한다(✔코드: `df["evidence_json"]`, 없으면 `"[]"`). 저장된 증거 표(`objects_blind_evidence.csv.gz`)에는 증거가 있는 객체가 아주 적다.

| 항목 | 값 |
|---|---|
| 영역 / 객체 행(성분 행 포함) | 200 / 3,169,405 |
| 저장된 증거 행 | 24,419 (**0.77 %**; 영역별 행 수 최대 1,457 = `oc_ngc6633`(3.3 %), 비율 최대 16.2 % = `oc_ngc2243`(772행), 비율 중앙 0.63 %) |
| 증거 파일이 없는 영역 / 0행인 영역 | 7 / 14 |
| 우리 QSO 라벨(최상위 객체) | 7,767, 그 가운데 증거가 남은 것 262 (3.4 %) |
| 그 가운데 r 없는 QSO 라벨 | 2,724, 증거가 남은 것 **19 (0.7 %)** |
| `bsgp` 7개 영역 합계 | 객체 76,944 · 증거 729 · QSO 라벨 2,435 · r 없는 QSO 라벨 2,399 · 증거가 남은 것 18 |

- **왜 이렇게 적나** ✔코드: `.github/scripts/independent_truth_field.py::compact`는 정답 위치 3″ 안의 객체만 증거 행을 남긴다. 그래서 남은 행은 "정답이 붙는 층"뿐이고, 정답이 없는 어두운 층(밀도를 재는 층)에는 증거가 하나도 없다.
- 증거만 아니라 입력 열도 모자란다 ✔코드(정규식으로 단계 5 코드의 열 이름 30개를 모은 하한 점검): 12개가 저장되지 않았다(`evidence_json` 외에 `host_elliptical_radius`, `pan_starrs1_dr2_meanobject__rMeanPSFMag`, `gaia_dr3__phot_bp_mean_mag`, `gaia_dr3__unreliable_astrometry` 등). `rchain_clean`이 읽는 r 후보 네 개 중 원 PS1 r 열은 없고(저장된 것은 `std_mag__ps1_r`), 단계 4 표(`evidence.csv`)도 세트 B에는 보관되지 않았다(`raw_archive`도 없음).
- 결론: 기본값으로 단계 5를 다시 돌려 저장된 블라인드 라벨과 바이트 단위로 같은지(E7 조건 (i)) 확인할 수 **없다**. pzr_rc 팔도 마찬가지다. 단계 5를 빈 증거로 돌려 보지는 않았다(✗미측정): 입력이 다르므로 같아질 이유가 없어 하지 않았다.

## (a) M2 표본(sdss_sky train 5,848개)에서 LS g·z는 있고 r만 없는 천체

클래스 열은 읽지 않았다(매니페스트 `benchmark_id, split, has_gaia_dr3`; 진실표 `benchmark_id, gal_b`; LS 특징 `flux_ivar_<band>`). 관측된 밴드 = `flux_ivar > 0`(✔코드 `ls_bands.observed`와 같은 규칙), 고위도 = |b| ≥ 20°(M2 주 구간과 같음).

| |b| 구간 | Gaia | train 행 | LS 행 있음 | g·z 있고 r 없음 | g/i/z 중 하나라도 있고 r 없음 |
|---|---|---:|---:|---:|---:|
| < 20° | 없음 | 23 | 20 | 0 | 3 |
| < 20° | 있음 | 286 | 79 | 2 | 9 |
| ≥ 20° | 없음 | 2,040 | 2,004 | 1 | 2 |
| ≥ 20° | 있음 | 3,499 | 3,394 | 12 | 47 |
| 전체 | | 5,848 | 5,497 | **15** (LS 행의 0.27 %) | **61** (1.1 %) |

- 저위도(|b| < 20°) train 행은 309개인데 LS 행이 있는 것은 99개뿐이다.
- 이 표본에는 r 없는 천체가 거의 없다(✔측정). 표본이 SDSS 분광 하늘이라는 점과 r 없는 하늘이 남쪽 DECam 영역이라는 점의 관계는 이 도구로 재지 않았다(✗미측정).

## (b) 세트 B 영역은 어떻게 골라졌나 (✔코드 `select_fields_b.py`, ✔측정 영역 이름)

- **정답 천체 둘레가 아니다.** 영역 중심에 정답 천체 좌표를 쓰지 않는다. 두 종류다.
  1. **특수 영역 50개**(`special`): 세트 A에 없는 구상성단 12·산개성단 12·별 형성 영역 13·스타버스트 5·LMC/SMC 외곽 6·마젤란 다리 2 등을 이름 있는 천체 둘레에 고정(반지름 6′ 또는 12′).
  2. **탐사 영역 150개**: 40,000점 Fibonacci 격자를 고정된 의사 난수 순서로 훑어, 세트 A에서 정답 탐사가 촘촘한 하늘 상자(2dFGRS/2QZ SGP 띠, NGP 띠, Stripe 82, 남쪽 6dFGS/RAVE, LAMOST 영역)에 들어오고 세트 A와 서로 3.5° 이상 떨어진 점을 차례로 뽑는다. 정답이 촘촘한 하늘을 고른 것이지 정답 위치에 맞춘 것이 아니다.
- 풀(pool)별 개수(✔측정, 영역 이름 접두): `sgp` 30 · `ngp` 15 · `s82` 9 · `sth` 15 · `lam` 81 · `special` 50. 코드의 목표(sgp 40, s82 15)보다 sgp·s82가 적고 `lam`이 나머지를 채운다. 코드 주석은 "띠를 먼저, 3.5° 간격이 허락하는 만큼" 채운다고 적어 두었으니 모자란 만큼은 간격 때문일 것이다(✗추정: 어느 점이 왜 빠졌는지는 다시 돌려 보지 않았다).
- 영역 반지름은 12′ 173개, 6′ 27개(`qso_field_density/field_qso_density.csv`)이므로 면밀도 해석에서 영역당 면적은 0.126 또는 0.031 deg²다.

## (c) 세트 A·B의 영역별 LS 행 비율과 r 유한 비율

`set_a_ls_bands.csv`, `set_b_ls_bands.csv`: 최상위 객체만, `parent_object_id`와 `std_mag__ls_*` 열만 읽음(라벨·정답 열 안 읽음). `rless_frac_of_ls` = LS 광학 등급이 하나라도 있는 객체 가운데 g/i/z는 있고 r가 없는 몫.

- 두 세트 모두 LS 광학 등급이 전혀 없는 영역이 43개씩 있다.
- 세트 A: `r_frac_of_ls` 중앙 0.997. `rless_frac_of_ls` > 0.5 인 영역 **7개** — `sgp_325m35`, `sgp_329m25`, `sgp_337m25`, `sgp_340m30`, `sgp_349m25`(모두 1.000), `lmc_west`(1.000), `sfr_onc`(1.000이지만 LS 행이 28개뿐). 0.1–0.5: `sgp_350m30` 0.451, `lmc_north` 0.369, `sgp_346m36` 0.135, `lmc_30dor` 0.125, `sb_m83` 0.108, `sb_ngc253` 0.100.
  → 세트 A의 `sgp_*` 31개 중 **완전히 r 없는 영역은 5개**, 부분적으로 없는 영역이 2개(`sgp_350m30`, `sgp_346m36`).
- 세트 B: `rless_frac_of_ls` > 0.5 인 영역 **19개**(풀별: `sgp` 7, `lam` 3, `sth` 2, `s82` 2, `special` 5). 0.1–0.5 인 영역은 3개(`bs82_059m01` 0.156, `sb_ngc2146` 0.138, `bsgp_350m34` 0.101).
  - 영역 중심 |b| ≥ 20° 인 완전 r 없는 영역 11개: `bsgp` 7개(−72°…−54°), `bsth_302m32`(−29°), `bsth_300m27`(−26°), `blam_263p09`(+22°), `gc_m10`(+23°). |b| < 20° 인 8개: `blam_326p28`(−19°, 0.85), `blam_329p31`, `bs82_304m01`, `gc_ngc6362`, `bs82_300p01`, `sfr_chaii`, `gc_ngc2808`, `oc_m48`.
  - **r가 없다고 QSO 라벨이 폭증하는 것은 아니다**(✔측정, E5 표의 `n_qso_density`, 최상위 QSO 라벨 전체 / deg²): 완전 r 없는 고위도 영역 중 `bsgp` 7개는 1,337–3,501, 그러나 `bsth_300m27` 47.7, `blam_263p09` 55.7, `bsth_302m32` 222.8. 저위도 `blam_326p28`은 660.5. `bsgp`에서만 폭증하는 이유는 이 표로 알 수 없다(✗미측정).
  - 연구 세션 메시지의 "저위도의 r 없는 10개 영역"과 이 표의 저위도 8개가 같은 목록인지는 확인하지 못했다(✗미확인: 그 목록의 출처·정의를 모른다).
