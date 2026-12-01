# 작업 보고서 2026-12-01 (b): 별의 먼지 보정(SFD 시선 기둥)의 저위도 보호와 거성 변형·먼지의 결합 판정 (과제 모)

계획 세션의 방향(노 보고에 대한 답, 00:38): SFD98이 |b| < 5°에서 신뢰할 수 없다는 것을 원문으로 확인하고, `_dust_fraction`이 97 %에서 1.0인 이유를 코드로 먼저 확인하고, (1) 시차 S/N이 충분한 별은 앞쪽 몫만, (2) 거리를 모르는 별은 저위도에서 쓰지 않으며, (3) 보정색이 별 서열 밖이면 보정을 버리는 안전장치를 두는 것이 문헌에 맞을 것이다; 문턱은 보정 표본에서 고르고 확인 표본에서 한 번; 거성 변형과 먼지의 결합 판정. 결과 `benchmark/dust_guard/results/README.md`, 사전 등록 `benchmark/dust_guard/PREREG_DUST_GUARD_2026-12-01.md`(커밋 50e40ab, 확인 반쪽의 표를 보기 전), 근거 `LITERATURE_DUST_GUARD_2026-12-01.md`, 코드 `Classifier/subclass.py`(`V2_DUST_GUARD`), 시험 `Classifier/tests/test_dust_guard.py`.

## 1. 이해한 요청
(a) 문헌 원문으로 SFD98의 저위도 신뢰 한계와 별이 먼지 안쪽에 있다는 점의 근거를 확인한다. (b) 노 과제에서 별의 97 %가 몫 1.0인 이유를 코드로 확인한다. (c) 시차가 좋은 별은 앞쪽 몫, 거리를 모르는 저위도 별은 쓰지 않음, 서열 밖 보정은 버림의 세 보호를 기본 꺼짐 스위치로 만들고 보정 표본에서 문턱을 골라 확인 표본에서 **한 번** 잰다; 예측 먼저. (d) 거성 변형(`teff_colour_guarded`)과 먼지를 함께 켠 효과를 판정한다. 기본값은 바꾸지 않는다.

## 2. 결과 한눈에
| 질문 | 답 |
|---|---|
| 원문 | SFD98 §8: "the accuracy of the maps at |b| < 10° has yet to be established"(문턱은 5°가 아니라 **10°**). SF11: "In the Galactic plane, the stars used for the reddening measurements may not be behind the entire dust column, and so it is unsurprising that their reddening is less than that predicted by SFD". RJCE(Majewski+2011): SFD로 보정하면 "grossly overcorrected ... extraordinarily blue and obviously incorrect colors" (서열 밖 보정을 버리는 근거). APOGEE 표적 선정은 SFD를 |b| ≥ 16°에서 상한으로만 썼다(Zasowski+2013). **SFD98에 "별이 먼지 안쪽에 있다"는 언급은 없다(외부은하용 지도).** |
| 97 %의 이유 | 코드가 아니라 시차: `_parallax(min_snr=5)`가 S/N < 5이면 None → 몫 1.0. 은하면 영역에서 앞쪽 몫이 1보다 작은 별(시차 S/N ≥ 5이고 먼지 경로 안)은 428개 중 13개뿐. 앞쪽 몫 모형은 시차가 좋은 별에서는 작동한다 |
| 기준 | APOGEE 7,943개 별의 **분광 적색화**(본연의 색을 Teff·log g·[Fe/H]로 예측해 뺌; 먼지 지도·Gaia 거리·GSP-Phot 안 씀; rms 0.039 mag) |
| 사실 1 | SFD 기둥은 원거리 별의 적색화의 약 **1/0.76**배(E_SFD ≲ 1.5)이고 그 위에서 **포화**한다(E_SFD 4.6 → 분광 약 2.0). 거리를 모르는 저위도 별(|b| < 10°)에서 현재 코드의 오차는 84백분위수 **6.8 mag**(확인 반쪽), 별 21 %의 보정색이 서열 밖 |
| 선택(보정 반쪽, 규칙) | **scale 0.78, cap 2.0, 버리기 없음** (거리 없는 층의 84백분위수 2.69 → 0.75 mag) |
| 확인 반쪽(한 번) | 거리 없음 6.80 → **0.73 mag**(0.108배, R1 ✓), 고위도 0.20 → 0.14(R3 ✓), 서열 밖 7.2 % → 1.2 %(R6 ✓), 적색거성 색 Teff 오차 |ΔTeff| 84백분위수 567 → 511 K, 300 K 초과 43 % → 29 %(R4 ✓), RED_GIANT 721 → 724, 왜성 4 → 4(R5 ✓). **R2 ✗: 거리 있는 저위도 별 84백분위수 0.36 → 0.42 mag(1.16배 > 1.10; MAE는 0.27 → 0.22로 좋아짐)** |
| 판정 | 사전 등록 규칙으로 "후보" 조건 불충족(R2); 기각 조건(R1·R4)은 아님. 예측 7 / 10 |
| "버리기"(planner 방향 (2)) | **지표에서 선택 정책보다 3배 나쁘다**(보정 안 한 색은 반대 방향으로 같은 크기로 틀림). 정직 표시의 이점은 지표에 안 넣었다 |
| 거성 변형과 먼지 | 먼지가 들어와도 거성 호명이 보존되고(+3 / 721) 왜성 오염이 늘지 않으며(4 대 4) 색 Teff가 모든 위도에서 좋아진다(5–10°: 중앙값 오차 233 → 90 K). 은하면 영역에서 먼지만 켜면 별 85개가 서열 밖으로 가던 것이 `scale,cap`에서 16개, `scale,cap,sequence`에서 0개(16개는 "보정 안 함"으로 돌아감) |

## 3. 왜 이렇게 짰나 (설계 이유)
**기준으로 분광 적색화를 만든 이유.** 노 과제에서 쓴 GSP-Phot은 정답이 아니다(문헌: 소광–Teff 퇴화, 은하면에서 Teff 과대, Bayestar19보다 소광이 큼): 그것과의 비를 최적화하면 순환이 된다. APOGEE 별은 분광 Teff·log g·[Fe/H]가 있어 "그 별이 먼지 없이 가졌을 색"을 예측할 수 있고 관측색과의 차이가 곧 적색화다. 본연의 색 관계는 먼지가 거의 없는 고위도 별 1,217개로만 적합해 적색화 정보가 들어가지 않게 했다. 대안(APOGEE `AK_TARG`, RJCE)은 이 표본에 열이 없고 DR17 산출 식을 확인하지 못했다.
**토큰 넷과 정책 족(scale, cap, nodist_lowb, sequence).** 계획 세션의 세 안을 그대로 토큰으로 만들었고(`nodist_lowb`, `sequence`; 앞쪽 몫은 이미 있음), 원거리 별의 비와 포화라는 측정 사실이 `scale`과 `cap`을 요구해 두 토큰을 더했다. 토큰이 따로라서 각각의 기여를 `scale만`, `cap만`, `버리기`로 분리해 잴 수 있다. `sequence` 토큰의 기본 동작이 `not dereddened`라는 같은 문자열을 되돌리게 한 것은 `axes/physical.teff_from_colour`의 거성 가드가 그 문자열로 판단하기 때문이다.
**선택 규칙을 코드(`select()`)로 고정한 이유.** 상수를 사람이 고르면 확인 반쪽을 본 뒤의 취향이 들어간다. S1(원거리 별의 비 중앙값에 가장 가까운 격자값), S2(거리 없는 층의 84백분위수 최소), S3(버리기는 0.9배 이하일 때만)를 도구가 계산하고 `selected.json`을 커밋했고, 시험 `test_the_constants_are_the_ones_chosen_on_the_calibration_half`가 코드의 상수와 같음을 지킨다. 확인 반쪽은 `--confirm selected.json`으로만 열리고(`--sets conf`는 거부) 정책을 하나만 받는다.
**위치별 분할로 은경 띠(20°)를 쓴 이유.** 같은 하늘 조각이 두 반쪽에 나뉘면 공간 상관으로 확인이 부풀려진다. 단점은 인구가 한쪽으로 치우치는 것(`l` 180–240°에서 보정 184 대 확인 690)이고 한계에 적었다.
**버리기를 기본 후보에서 뺀 이유.** 그 정책은 계획 세션이 문헌에 맞을 것이라고 쓴 안이다. 측정이 반대를 보였다: 거리 없는 저위도 별의 실제 적색화는 평균 1 mag이 넘어서(분광 기준) 보정을 버린 색이 반대 방향으로 같은 크기로 틀린다. `not dereddened` 표시가 틀림을 드러내는 이점은 있지만 이 지표는 그것을 세지 않는다. 토큰은 비교를 위해 남겼다.

## 4. 오류와 정정
* **P4, P5, P9가 틀렸다.** P4: cap만이 84백분위수 0.727로 선택(0.734)보다 근소하게 낫다(다른 지표는 선택이 낫다). **P5/R2: 거리 있는 저위도 별 1.16배.** P9: 선택에서 서열 밖이 0이 아니라 0.5–1.4 %.
* **정책 족을 고를 때 확인 반쪽의 정보가 일부 들어갔다**(사전 등록 §0): 분할을 정하기 전에 전체 표본의 기술 통계(분광 대 SFD의 비, 포화)를 봤다. 선택된 상수와 판정은 보정 반쪽의 규칙으로 정했다.
* 노 과제의 "GSP-Phot의 1.5배를 넘는 별 51 %"는 GSP-Phot을 기준으로 삼은 것이었고 그 한계가 문헌(Andrae+2023)에서 확인됐다: 이번 측정은 그것을 기준으로 쓰지 않았다.

## 5. 코드에서 본 것
* **SFD의 0.78**: SF11은 0.86(표 6의 B, V 계수로는 0.884)이고 우리 값 0.78은 거기에 소광 계수 차이(약 0.9)가 겹친 값일 수 있으나 그 부분은 이번에 확인하지 못했다. 코드의 `E_BPRP_PER_EBV = 1.339`와 `A_G_PER_EBV = 2.74`는 이번에 건드리지 않았다.
* **`DUST_DISC_EDGE_PC = 15,000`**은 Drimmel & Spergel 2001의 모형에 없는 우리 근사다(그 논문은 경계에 둔감하다고 적음). 고치지 않았다.
* **시차 S/N ≥ 5 문턱은 Bailer-Jones+2021에도 없는 프로젝트 선택**이다. 이번에 바꾸지 않았다.
* 이 토큰은 별 경로(`_sfd_ebv_in_front`)만 건드린다. 외부은하 경로(`_ebv` 직접: NUV−r, u−r)는 시선 전체 기둥이 옳은 곳이라 안 바꿨다.

## 6. 하지 않은 것과 모르는 것
* 기본값 변경, 3차원 지도(Bayestar19: Dec > −30°, GB), RJCE 독립 확인, 은하면의 어두운 별(G 18–20)에서의 검증(정답 없음).
* 확인 반쪽을 이미 썼다: "scale 없이 cap만"(확인 반쪽의 사후 관찰로 R1–R3, R6을 모두 만족) 같은 변형은 **새 사전 등록과 독립 확인이 필요하다**(이 표본에 독립 반쪽이 더 없다).
* 시차 S/N < 5이면서 거리 분포가 APOGEE와 다른 어두운 별: 보호 정책의 정확도는 이 측정이 보장하지 않는다.

## 7. 재현·시험
`python v2/benchmark/dust_guard/build_spec_reddening.py --giants v2/benchmark/giants/calibration --out apogee_spec_reddening.csv.gz`, `evaluate_policies.py --table ... --out OUT --sets cal`(탐색·선택), `--confirm results/cal/selected.json --out OUT`(확인 한 번), `evaluate_teff_colour.py --table ... --halves cal|conf --policies "" "scale,cap" ...`. 분류기: `V2_DUST_GUARD=scale,cap,sequence`. 시험 `cd v2 && python -m pytest -q Preprocess/tests Classifier/tests app/tests`.

## 8. 계획 세션에 묻는 것
1. **R2 미달(1.16배)을 어떻게 볼까**: (a) 이대로 두고 기본 꺼짐 스위치만 남김, (b) "cap만"(사후 관찰: 거리 있음 1.0배, 거리 없음 0.107배)을 새로 사전 등록해 독립 표본으로 확인(독립 표본이 필요: RJCE 열이 있는 APOGEE 전체, LAMOST 등), (c) scale을 거리 없는 별에만 적용하는 변형. 나는 (b)를 권하지만 독립 표본이 없다.
2. 노의 `V2_DUST=irsa`를 은하면에서 쓰려면 `V2_DUST_GUARD=scale,cap,sequence`를 함께 켜야 한다고 문서에 적어도 되는가(노 문서의 저위도 주의에 이 보호를 가리키는 링크를 넣는 것).
3. 이 PATCH(2.63.2, 기본 꺼짐)가 2.64.0 앞에 들어가도 되는가.
