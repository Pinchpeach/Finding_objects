# r 없는 행의 거짓 QSO 라벨: 원인 해부와 변형 선택 (과제 도, 2026-11-30)

보정 표본 = 과제 터 + 고의 4′ 원뿔 240개(팔 A: r 영상이 없는 DR10 브릭 120개, 팔 B: 대조 120개). 독립 천체(`parent_object_id` 없음)만 센다. 사전 등록·예측: `../PREDICTIONS_RLESS_CAUSE_2026-11-30.md`(8bcc4e9), `../PREREG_RLESS_VARIANTS_2026-11-30.md`(fdd6461, 추가문 c486234), 도구 `../dissect_rless_labels.py`. 세 번째 표본의 판정은 `../rless_third/results/README.md`.

## 1. 요약
1. **기본값의 팔 A QSO 라벨 7,837개(4,677 deg⁻²; z < 22.7로 자르면 터 2,971 / 고 4,703)는 100 %가 증거 융합으로 정해진 것이고 증거만(훈련 사전)으로도 QSO가 1위다.** 이 라벨을 보통은 지우는 **두 사전이 r에 달려 있고 r이 없으면 꺼진다**: QSO 등급 사전(등급 사전 = 1이 97.7 %)과 어두운 별·은하 계수 사전(적용 안 됨이 99.1 %; 둘 다 꺼진 라벨 97.1 %, 대조 팔은 11.5 %).
2. **그 결과 LS 형태가 REX(확장)이고 z 22.0–22.7인 천체는 r이 관측되면 98.3 %가 GALAXY인데 r이 없으면 1.9 %만 GALAXY, 61.6 %가 STAR, 14.5 %가 QSO**다. QSO 라벨만 지우는 처방(후보, `hold`)은 이 천체들을 STAR나 UNKNOWN으로 보낼 뿐 GALAXY로 돌리지 못한다.
3. **후보 뒤에도 남는 라벨의 주원인은 코드 결함이다**: `qso_options.r_mag`의 사슬이 Pan-STARRS1의 결측 부호 `rMeanPSFMag = −999`를 등급으로 읽어 그 뒤의 후보(Gaia G, SDSS r, `prior_z`의 z 대용)를 막는다(후보 팔 A 잔여 라벨 1,439개 중 등급 사전이 꺼진 1,030개 가운데 699개); SDSS 열 이름 `sdss_dr18_photoobj__r`은 어느 표에도 없어 SDSS는 한 번도 쓰이지 않는다. 279개는 z가 없는 행(gi·g·i), 52개는 r이 관측된 비검출.
4. **R4b**: 대조 브릭에서 후보가 지운 QSO 라벨 46개(터 14 + 고 32)는 **r이 관측된 천체가 0개**다(`nobs_r = 0`이 45개, 17개 브릭, 브릭 중심에서 3.0′: 가장자리가 아니라 브릭 안의 r 노출 구멍). 기준을 "브릭"이 아니라 "천체의 실제 관측"으로 두는 것이 맞다(대조 팔 LS 행의 r 미관측 0.59 %, 그 라벨 비율은 r 관측 행의 20배 이상).
5. **변형**: `V2_LS_BANDS=prior_zr,rchain_clean`(r 대신 검출된 첫 밴드 z, i, g + 대조 브릭의 r − 밴드 색 오프셋; 등급 사슬 수정)이 보정 표본에서 A1–A3을 두 표본 모두 통과하고 A4를 가장 작게 어겼으며, 사전 등록한 세 번째 표본에서 **R0–R5를 모두 통과**했다(팔 A 218 deg⁻²; 기본 4,408, 후보 683). 단순 처방 `hold`는 R5에서 실패한다. 기본값은 바꾸지 않았다(토큰은 모두 꺼짐; 기본 출력은 바이트 단위로 같다).

## 2. 천체별 근거 (`provenance_summary.csv`, `by_observed_bands.csv`; 240개 원뿔 독립 천체)
| | 기본 팔 A | 기본 대조 B | 후보 팔 A | 후보 대조 B |
|---|---|---|---|---|
| QSO 라벨 (deg⁻², 모든 등급) | 7,837 (4,677) | 880 (525) | 1,439 (859) | 834 (498) |
| 증거 융합으로 결정(`basis = evidence`) | 100 % | 100 % | 100 % | 100 % |
| 증거만(훈련 사전)으로도 QSO 1위 | 100 % | 100 % | 99.8 % | 100 % |
| QSO 등급 사전 = 1(꺼짐) | **97.7 %** | 63.6 % | 71.6 % | 61.4 % |
| r이 관측된 천체 | 1.0 % | 88.6 % | 5.4 % | 93.5 % |
| LS 형태 확장(REX·EXP·DEV·SER) / REX | 76 % / 62 % | 29 % / 26 % | 71 % / 51 % | 27 % / 24 % |
| W1−W2 **Vega** 중앙값 / Stern(≥ 0.8)을 넘는 몫(색이 있는 천체 중) | 0.754 / 45 % | 1.039 / 76 % | 0.765 / 47 % | 1.055 / 78 % |
| LS 색 kNN 증거가 있는 몫 / 그 QSO 점수 ≥ 0.5인 몫 | 89 % / 64 % | 69 % / 62 % | 71 % / 51 % | 68 % / 61 % |

관측 밴드 패턴별 기본 QSO 라벨 비율(팔 A, 천체당): `giz` 6.87 % (91,144개), `z` 7.81 %, `gi` 3.54 %, `iz` 2.79 %, `griz` 0.53 %; 대조 `griz` 0.37 %, `giz` 6.27 %(686개).
**후보에서 등급 사전이 꺼진 라벨이 71.6 %로 많은 것은 생존 효과를 포함한다**(사전이 있으면 이미 지워졌다): 후보 팔 A 라벨 1,439개 중 사전 꺼짐 1,030개 = PS1 결측 부호가 z 대용을 막은 것 699 + z 없음 279 + r 관측 비검출 52.

**W1−W2의 등급 체계(검토 세션의 정정, 이 표는 Vega로 다시 만들었다).** `ls_w1_w2_color`는 **AB**(Legacy Surveys unWISE 강제 측광)이고 문헌의 Stern 문턱 0.8은 **Vega**다: Vega = AB + 0.640(`units.WISE_AB` 2.699 − 3.339). 이 도구의 첫 표는 AB 값(중앙값 0.146 / 0.411 등)에 0.8을 견주었고, 그래서 "남는 라벨은 W1−W2가 퀘이사답지 않다"는 서술이 틀렸다: **Vega로 보면 팔 A 기본 라벨 중앙값 0.75, 후보 뒤 남은 라벨 0.77, 대조 1.04이고 Stern을 넘는 몫이 45 % / 47 % / 76 %**다(대조보다 낮을 뿐 절반 가까이가 Stern 색을 넘는다). 지운 라벨 6,402개(기본 QSO, 후보는 아님)의 중앙값은 0.75(Stern 초과 45 %). 형태(REX 많음) 단서는 그대로다. 점검한 곳: `ls_w1_w2_color`를 쓰는 분류 코드는 `coarse_gbm.py`·`color_knn.py`의 학습 특징뿐(학습·적용이 같은 AB, 문헌 문턱과 견주지 않음)이고, Stern 규칙(`WISE-AGN-001`)은 AllWISE Vega `W1mag − W2mag`를 쓴다. 분석 도구 쪽에서 AB 열을 0.8 문턱과 견준 곳: 이 도구의 첫 표(고침)와 **`dissect_ls_cones.py` 331행 `w12_bin`**(과제 어, `ls_w1_w2_color`를 0.3/0.5/0.8 구간으로 나눔 — AB 값을 Vega 문턱 이름으로 읽을 수 있다; 커밋된 어의 `summary_*` 표는 고치지 않았다); `rless_confirm.py`의 `w1_w2_median`과 "> 0.5" 몫은 AB 값끼리의 비교이고 문턱 0.5는 문헌 값이 아니다.

## 3. 반사실: 증거 계열을 하나 빼고 5단계를 다시 돌렸을 때 (`ablation_summary.csv`)
5단계 재실행은 저장된 최종 라벨과 QSO 라벨 50개(0.3 %)가 다르다(기본 팔 A +11 / 7,837, 대조 +14 / 880; 5단계 뒤 탐지 품질 문 `UNCONFIRMED`가 일부를 UNKNOWN으로 바꾼다; 다른 라벨 774개). 아래는 5단계 재실행 개수 대 같은 재실행의 기준이다.
| 뺀 계열 | 기본 팔 A (기준 7,848) | 후보 팔 A (기준 1,450) | 기본 대조 B (기준 894) |
|---|---|---|---|
| 색 kNN `LS-CKNN-001` | −50.4 % | −40.3 % | −35.0 % |
| LS 색+형태 특징 전체 `LS-COLOR-001` | −45.1 % | −55.6 % | −12.1 % |
| ├ 형태 특징(`dchisq_rex_rel_log`, `size_sig_log`) | −38.9 % | −45.9 % | −34.1 % |
| └ 색 특징(g−r, r−z, z−W1, W1−W2, zw1_excess) | −12.4 % | −9.9 % | **+34.8 %** |
| AllWISE W1−W2 `WISE-COLOR-001` | −17.4 % | −46.7 % | −19.8 % |
| 형태 규칙 `LS-MORPH-001/002` | +2.9 % | +3.8 % | +1.2 % |
| LS 증거 전부 | −96.6 % | −85.6 % | −78.3 % |
| QSO 등급 사전을 끔 | +15.6 % | **+504 %** | +168 % |
→ 팔 A 라벨의 절반이 색 kNN 한 표에, 45 %가 LS 색·형태 특징에 기대고, 거의 전부(96.6 %)가 LS 증거에 기댄다. 등급 사전은 기본 팔 A에서 이미 꺼져 있어 끄나 마나(+15.6 %)이지만 후보(z 대용)에서는 **켜진 사전이 라벨의 83 %를 막고 있다**(꺼지면 +504 %). 대조 팔에서도 등급 사전이 라벨의 63 %를 막는다.

## 4. GALAXY 쪽 근거가 r 없을 때 꺼지는가 (`../rless_third/results/rex_composition.csv`, `variant_rex_composition.csv`)
LS REX 천체의 라벨 구성(z 22.0–22.7; 터 / 고 / 세 번째 표본의 팔 A r 없음, 대조 r 있음은 98.6 / 98.4 / 98.5 % GALAXY):
| 변형 | GALAXY | STAR | QSO | UNKNOWN |
|---|---|---|---|---|
| 기본 | 2.2 / 1.9 / 2.1 % | 66 / 62 / 62 % | 13 / 14 / 14 % | 19 / 22 / 22 % |
| 후보 | 10.6 / 13.0 / 12.9 % | 85 / 81 / 81 % | 0.6 / 0.7 / 0.8 % | |
| `pz_rc` | 87.2 / 92.9 | 12.1 / 6.5 | | |
| **`pzr_rc`** | **94.3 / 95.9 / 96.4 %** | 5.1 / 3.6 / 3.0 % | | |
| `hold` | 기본과 같음 | 기본과 같음 | 0.1 % | 31–36 % |
이 천체들의 GALAXY 라벨은 어두운 별·은하 계수 사전(r에 달림)이 꺼질 때 사라진다: 5단계에 `prior_z`(두 사전에 z 대용)를 켜면 6개 원뿔 818개 천체에서 GALAXY 3.2 → 95.5 %, `prior_z_sg`(별·은하 사전만) 67 %, `prior_z_qso`(후보) 20 %. **후보를 고를 때(과제 커) `prior_z_sg`를 "별·은하 라벨도 움직이는 부수 효과"라며 뺀 것은 은하 라벨을 되돌리는 쪽을 뺀 셈이었다.** BGS 은하 시험(`bgs_galaxy.py`)은 r이 없어도 z·g로 "밝은" 판정을 하지만 이 천체(z ≈ 22)는 BGS 범위(r < 20.2) 밖이라 이 경로의 문제는 아니다.

## 5. 변형 선택 (보정 표본; `variant_selection*.csv`, `variant_selection_fallback_rule.csv`, `variant_rex_composition.csv`)
팔 A의 QSO 라벨 밀도(z < 22.7, deg⁻²; 터 / 고)와 A1–A4(사전 등록):
| 변형 | 토큰 | 터 / 고 | A1 | A2 | A3 | A4 | A4 최대 위반 |
|---|---|---|---|---|---|---|---|
| 기본 | – | 2,971 / 4,703 | ✗ | ✓ | ✓ | ✗ | |
| 후보 | `knn_imaged,prior_z_qso` | 495 / 803 | ✗ | ✓ | ✓ | ✗ | 0.780 |
| `pz` | `prior_z` | 565 / 816 | ✗ | ✓ | ✓ | ✗ | 0.141 |
| `rc` | `rchain_clean` | 2,855 / 4,647 | ✗ | ✓ | ✓ | ✗ | 0.864 |
| `pz_rc` | `prior_z,rchain_clean` | 235 / 326 | ✓ | ✓ | ✓ | ✗ | 0.118 |
| `hold`, `hold_ls` | `hold_rless`, `hold_rless_ls` | 245 / 165 | ✓ | ✓ | ✓ | ✗ | 0.864 |
| `ki_pz_rc` / `kr_pz_rc` / `cand_rc` | 3 토큰 | 203 / 321, 112 / 81, 203 / 321 | ✓ | ✓ | ✓ | ✗ | 0.118 / 0.136 / 0.778 |
| **`pzr_rc`** | `prior_zr,rchain_clean` | **192 / 224** | ✓ | ✓ | ✓ | ✗ (터 아래 구간) | **0.027** |
| `ki_pzr_rc` / `kr_pzr_rc` | 3 토큰 | 171 / 222, 101 / 64 | ✓ | ✓ | ✓ | ✗ | 0.029 / 0.039 |
`pzr_rc`의 A4는 고에서 통과하고 터에서 아래 z 구간(21.5–22.0)만 GALAXY −11.5 %p, STAR 12.7 %로 어긴다. 어느 변형도 A4를 두 표본에서 통과하지 못해 사전 등록한 대체 규칙(A1–A3을 만족하는 변형 중 A4를 가장 작게 어긴 것)으로 `pzr_rc`를 골랐다(`../rless_third/selected_variant.txt`). **에뮬레이션**: 5단계 토큰은 5단계만 다시 돌려 쟀다; `knn_imaged`는 후보 표와 413,158개 천체에서 100 % 같고, 실제 파이프라인과는 원뿔 2개에서 QSO 라벨이 모두 같고(대조 원뿔은 `UNCONFIRMED` 문이 LS 단독 GALAXY 3개를 UNKNOWN으로 바꾼다) 세 번째 표본의 판정은 실제 파이프라인으로 했다.

## 6. 코드에서 본 것 (고치지 않은 것, 계획 세션이 결정)
* **`qso_options.r_mag`**: (a) PS1 `rMeanPSFMag = −999`가 "유한한 등급"이라 뒤 후보를 막는다. 근거: Flewelling et al. 2020, §VII.8 "The PSPS uses -999 to denote NULL values"(DR1 데이터베이스 논문; DR2 표 쪽 문서는 기본값 열에 −999). (b) SDSS 열 이름이 어느 표에도 없다. 팔 A 기본 라벨 중 사슬이 고쳐지면 r이 생기는 것은 159개(2 %), 후보의 z 대용이 막힌 것은 699개(49 %). `rchain_clean`이 두 가지를 모두 고친다.
* **`ls_r_mag`는 S/N ≥ 3인 r에서만 정의된다**(`03_extract_features.ls_mag`). r이 S/N < 3으로 잡힌 천체(등급 24–25)는 r 등급이 있어도 QSO 등급 사전을 못 받는다. 정상 하늘(대조 팔 기본)에서 QSO 라벨 880개 중 369개(42 %)가 이 경우다. 탐색(변형 아님, `rsn_explore.py`, `rsn_explore_summary.csv`): 사슬에 `std_mag__ls_r`(S/N 제한 없음)를 더하면 대조 팔 QSO 라벨이 894 → 525(모든 등급 −41 %; z < 22.7은 445 → 416, −6.5 %), 바뀐 라벨 707개는 QSO → GALAXY 347·STAR 15·UNKNOWN 7이고 다른 방향 변화는 0개. 이것이 기본값 변경 후보인지는 계획 세션 몫이다.
* **위치 키 합류 오류(과제 터·고의 도구)**: 변형 라벨을 `ra.round(6), dec.round(6)` 키로 붙여 같은 반올림 위치의 독립 천체를 섞었다(터 13개, 고 18개; 분광 천체 0개, 고의 QSO 관련 0개). 터 후보 팔 A QSO 라벨 584 → 583, 터 `label_changes_total`의 객체 수 85,289 → 85,334(키 중복을 버린 것)와 기본 QSO 3,051 → 3,054, 고 `changed_vs_default` 9,753 → 9,738(A)·59 → 56(B). **고의 R0–R4 판정(통과 못함)과 터의 분광 확인 판정은 그대로다.** 표: `key_join_correction.csv`, `verdict_go_id_matched.csv`. 커밋된 `objects_slim.csv.gz`는 고치지 않았다(병합된 결과; 이 표가 바른 값을 가진다: `objects_all_slim.csv.gz`).

## 7. 예측 채점
`PREDICTIONS_RLESS_CAUSE` C1–C11 (**C7의 근거 "W1−W2 중앙값 0.1, 퀘이사 색이 아니다"는 AB/Vega 혼동이었다**, 위 정정): 맞음 7 (C1 C2 C4 C6 C8 C9 C10), 틀림 4: **C3**(후보의 등급 사전 꺼짐 ≤ 15 % → 71.6 %: 생존 효과와 PS1 결측 부호), **C5**(후보에서 색 kNN을 빼면 ≥ 50 % → −40.3 %), **C7**(후보에서 W1−W2를 빼면 < 20 % → −46.7 %), **C11**(후보가 대조에서 지운 46개 중 W1−W2 ≥ 0.8 0–3개 → AllWISE 행이 있는 13개 중 4개; **LS unWISE + 0.640으로 색이 있는 46개 중 22개(48 %)**: 지운 라벨의 절반은 IR 퀘이사 색이라 "거짓이었다"고 말할 수 없다). C9는 방향은 맞고 크기를 크게 과소평가했다(≥ 15 %p → 96 %p).
`PREREG_RLESS_VARIANTS` V1–V12: 맞음 8 (V3 V5 V6 V7 V9 V10 V11 V12), 틀림 4: **V1**(`pz`가 A1·A4 통과 → 816, A4 실패), **V2**(`pz_rc`와 `pz`의 밀도 차이 ≤ 25 % → 60 %: 사슬 수정이 열쇠), **V4**(`hold`가 팔 A 밀도 ≤ 60 → 245 / 165: 팔 A 천체의 상당수가 PS1·SDSS·Gaia에서 r 등급을 얻는다는 것을 놓쳤다), **V8**(모든 변형에서 r 관측 천체의 바뀐 라벨 0 → `rchain_clean` 계열은 2개 = 0.002 %).
추가문 W1–W6: 맞음 5, 틀림 1(**W2** `pzr_rc`의 A4 통과 → 터에서 실패). 세 번째 표본 T1–T9: **모두 맞음**.

## 8. 재현
```
python dissect_rless_labels.py objects  --cones rless_confirm=SCR/rless rless_density=SCR/density --arms rless_confirm=rless_confirm/arms.csv rless_density=rless_density/arms.csv --out DIR
python dissect_rless_labels.py ablate   --jobs 4 <같은 인자>     # 반사실, 약 2시간(4코어)
python dissect_rless_labels.py tables   --out DIR
python dissect_rless_labels.py r4b      <같은 인자>
python dissect_rless_labels.py variants --jobs 4 <같은 인자>     # 11개 변형, --only pzr_rc ki_pzr_rc kr_pzr_rc 추가분
python dissect_rless_labels.py vtables  --out DIR --slim rless_confirm=rless_confirm/results rless_density=rless_density/results --extra-labels DIR/variant_labels_added.csv.gz
python stand_in_offsets.py --cones … --arms … --out DIR
```
`SCR/<task>/var/{none,ki_pzq}/<구역>/classified_objects.csv`와 `SCR/<task>/work/<구역>/raw`는 `v2/benchmark/_raw_transfer/`의 원자료에서 `ls_bands_variants.py classify`로 다시 만든다.

## 9. `surveys2`와의 겹침 (계획 세션 요청: 2.64.0 기본값 묶음에 `surveys2 + lit_keep`가 들어가므로)
`surveys2`(QSO 라벨은 서로 다른 탐사 둘 이상의 측정이 필요; 저위도 |b| < 20°에서만 작동)는 이 과제의 보정·확인 표본(|b| > 20°)에는 작동하지 않는다. 작동하는 곳에서 겹침을 재려고 과제 어의 저위도 LS 원뿔 14개(3′, 0.11 deg², |b| 10–20°; 원자료는 `eo/work`에 남아 있었다)를 **현재 코드(2.62.30 기본값: `surveys2` 꺼짐)**의 실제 파이프라인으로 여섯 번 분류했다(`lowlat_surveys2_overlap.csv`):
| 변형 | QSO 라벨 | LS 행인데 r 없음 | 그 밖 | deg⁻² |
|---|---|---|---|---|
| 기본 | 113 | 83 | 30 | 1,028 |
| 기본 + `surveys2` | 60 | 40 | 20 | 546 |
| `pzr_rc` | 41 | 11 | 30 | 373 |
| **`pzr_rc` + `surveys2`** | **31** | 11 | 20 | **282** |
| `hold` / `hold + surveys2` | 40 / 35 | 15 / 15 | 25 / 20 | 364 / 318 |
기본 QSO 라벨 113개 중 `surveys2`가 지우는 것 53개(전부 UNKNOWN), `pzr_rc`가 지우는 것 72개(GALAXY 61, UNKNOWN 6, STAR 5), **둘 다 지우는 것 43개**(`pzr_rc`가 지우는 72개의 60 %), 둘 중 하나만: `surveys2`만 10, `pzr_rc`만 29. 즉 겹치지만 대체 관계는 아니고 `pzr_rc`는 `surveys2`가 못 잡는 "탐사 둘이 있는데 r이 없는" 행을 GALAXY로 돌린다. 둘을 함께 쓴 뒤에도 31개(282 deg⁻²)가 남는다(r이 있는 행의 라벨 등). **2.64.0이 병합되면 그 기본값 위에서 `rchain_clean`·`prior_zr`·`hold_rless`를 한 번 더 재야 한다**: 이 표는 원뿔 14개·0.11 deg²의 좁은 표본이라 방향만 본 것이다.
