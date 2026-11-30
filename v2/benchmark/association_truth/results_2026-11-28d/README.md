# 과제 러: 연관 지표를 앵커와 무관한 읽기로 다시 센 결과 — 고친 `T(O)` 규칙판 (2.62.10 검토 뒤)

정의는 `../METRICS.md`. 예측은 `../PREDICTIONS_RIGHT_OBJECT_2026-11-28.md`(첫 정의와 둘째 정의)와 **`../PREDICTIONS_RECOUNT_FIXED_T_2026-11-30.md`(이 판; 새 요약을 열기 전에 커밋 66b7371)**. 표는 `../right_object_recount.py`(필드별 JSON의 합)와 `../right_object_tables.py`가 만든다.

**이 폴더는 세 번 만들어졌다.** ① 첫 판(b0ec093): `right_object = correct + rightly_alone` — 앵커에 따라 움직여 폐기. ② 둘째 판(fa1d53d): `correct + alone_identified` + `shared`/`displaced`지만 **T(O)의 대체 규칙이 앵커 위치**였다. 검토 세션이 이것이 해상 행이 없는 객체(AllWISE·GALEX·2MASS 행만 있는 객체)에서 구성이 같고 앵커만 달라도 다섯 지표를 움직임을 보였다(합성 시험 `test_an_object_without_a_resolving_row_reads_the_same_whoever_anchors_it`). ③ **이 판**: 고친 `measure_association.py`(대체 위치 = 해상 행 먼저, 그다음 PSF가 좁은 순 2MASS → GALEX → AllWISE, 같으면 detection id 순)로 **같은 1단계 출력 위에서 측정만 다시** 돌렸다. 둘째 판의 값은 `provisional_anchor_T/`에 그대로 두고 이 문서의 숫자 옆에 괄호로 적는다.

## 재현

```
bash v2/benchmark/association_truth/run_right_object_variants.sh FIELDS_ROOT TRUTH_FLUX_DIR OUT
python v2/benchmark/association_truth/right_object_recount.py --root OUT --variants base file position same nearest same_nearest floored --out RES
python v2/benchmark/association_truth/right_object_tables.py --recount RES > tables.md
# 순서 키 / eeMaj 변형(`run_order_key_variants.sh`의 출력): --variants base allwise allwise_order allwise_sigma floored allwise_floored allwise_order_floored
```

입력: 깊은 COSMOS 26개 영역의 원자료(1단계 출력은 변형마다 재사용; 측정 단계만 다시), COSMOS2020 정답. `*.run_info.json`의 `dirty = true`는 측정 도구의 변경이 커밋되기 전이었던 실행에 해당한다.

| 파일 | 내용 |
|---|---|
| `recount_counts.csv`, `recount_delta.csv` | 7개 변형 × 분할(`cal9`, `conf17`, `cal15`, `test11`, `all26`) × 목록: 개수와 기본값 대비 변화, 영역 부트스트랩 95 % |
| `recount_counts_order_key.csv`, `recount_delta_order_key.csv` | 순서 키 / AllWISE `eeMaj` 변형 7개 |
| `right_object_false_missed.csv`, `right_object_structure.csv` | 기존 요약 도구 형식 |
| `tables.md` | 보고서의 표 |
| `provisional_anchor_T/` | 둘째 판(T(O) 대체 위치 = 앵커)의 같은 파일들. **폐기, 비교용** |

분할: **보정 9 / 확인 17**(COSMOS 필드 1–9 / 10–26)은 2.61.8의 분할, **보정 15 / 시험 11**(`fields_split.csv`)은 2.60.9의 분할이다.

## 결과 (전체 26개 영역, 기본값 = 밝기 순서 대비 변화; 괄호는 둘째 판 = 폐기된 앵커 위치 규칙의 값)

| 목록 | 변형 | Δcorrect | Δalone_identified | **Δright_object** (%p; 95 %) | Δshared | Δdisplaced | Δunidentified | Δmissed | Δ우연 연결률 %p |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| AllWISE | `same_nearest` | +66 (+67) | −52 (−68) | **+14** (+0.121; 0.018 – 0.235) (−1) | **−44** (−58) | −14 (+1) | −14 (+1) | −69 | 0 |
| AllWISE | `nearest` / `same` | +64 / +3 | −48 / +3 | +16 / +6 | −41 / +5 | −16 / −6 | −16 / −6 | −67 / −3 | 0 |
| AllWISE | `file` (2.60.x 순서) | −3 (−2) | −47 (−29) | **−50** (−0.431; −0.654 – −0.199) (−31) | **+391** (+409) | +50 (+31) | +45 (+26) | +50 | 0 |
| AllWISE | `position` | −5 | −47 | −52 (−0.449) (−30) | +396 (+418) | +52 | +45 | +50 | 0 |
| AllWISE | `floored` | +2,236 (+2,233) | −2,362 (−2,412) | **−126** (−1.087; −1.500 – −0.633) (−179) | +75 (+31) | **+126** (+173) | **+202** (+256) | −147 | **−2.07** |
| AllWISE | `allwise`(eeMaj, σ와 순서) | +379 (+378) | −408 (−399) | **−29** (−0.250; −0.400 – −0.094) (−21) | −21 (−12) | +29 (+20) | +40 (+32) | −51 | **+0.63** |
| GALEX | `same_nearest` | +47 (+50) | −18 | **+29** (+0.967; 0.642 – 1.277) (+32) | +18 (+21) | −29 (−32) | −28 (−30) | −61 | +0.09 |
| GALEX | `nearest` / `same` | +18 / +53 | −8 / −17 | +10 / +36 (+10 / +43) | −1 / +36 | −10 / −36 | −10 / −37 | −27 / −63 | +0.03 / +0.06 |
| GALEX | `file` | −24 (−23) | +5 | −19 (−0.634; −1.041 – −0.261) (−18) | +41 (+42) | +19 | +21 | +42 | 0 |
| GALEX | `floored` | +51 (+38) | −7 | **+44** (+1.468; 0.861 – 2.052) (+31) | +13 (0) | −44 (−31) | −34 (−19) | −26 | −0.15 |
| 2MASS | `same_nearest` / `floored` | +4 / −1 | −4 / +1 | 0 / 0 | −7 / +5 | 0 / 0 | 0 / 0 | −5 / +1 | 0 / −1.05 |

확인 17개 영역만: `same_nearest` AllWISE Δcorrect +45, Δalone_identified −32, **Δright_object +13**(+0.174 %p; 0.027 – 0.348), Δshared −25, Δmissed −46(옛 판: Δright_object 0); GALEX +29 / −15 / **+14**(+0.791 %p; 0.381 – 1.117), Δdisplaced −14. 보정 15 / 시험 11로 보면 `floored` AllWISE `right_object`는 −69 / −57(두 구간 모두 0 밖), GALEX +23 / +21(구간 모두 0 밖); `same_nearest` AllWISE +3 / +11, GALEX +19 / +10.

기본값의 절대값(전체 26): AllWISE `right_object` 9,970 / 11,590 (86.0 %) (10,023), `wrong_object` 245, `unidentified` 1,375 (11.9 %) (1,321), `shared` 389 (432), `displaced` 1,377 (1,331); GALEX 1,799 / 2,998 (60.0 %) (1,812), `unidentified` 1,083 (36.1 %); 2MASS 1,055 / 1,079 (97.8 %).

**변하지 않은 것(고친 규칙의 확인)**: 우연 연결률 `shifted_any_pct`와 `missed`의 모든 변화량은 둘째 판과 **정확히 같다**(최대 차이 0.0; 이 둘은 `T`를 쓰지 않는다). 부호는 하나도 뒤집히지 않았다.

## 읽는 법: 무엇이 앵커 인공물이었고 무엇이 아니었나

1. **`floored`가 AllWISE에서 연관을 나쁘게 한다는 결론은 남는다. 크기만 약 30 % 줄었다.** `right_object` −179 → −126(−1.09 %p, 보정 15 −69 / 시험 11 −57 모두 0 밖), `displaced` +173 → +126, `unidentified` +256 → +202. 즉 옛 변화의 약 3할이 "앵커가 AllWISE → GALEX로 바뀌어 `T(O)`를 찾는 위치가 AllWISE의 것에서 GALEX의 것으로 바뀐" 인공물이었고(기본값의 AllWISE `right_object`가 10,023 → 9,970으로 내렸고 `floored`의 절대값은 그대로 9,844), 나머지 약 7할은 **구성의 변화**(AllWISE 행이 해상 행이 정답에 안 닿는 광학 객체에 붙어 객체의 정답 id가 사라짐)다. GALEX는 +31 → **+44**로 오히려 커졌다. "`floored`를 후보에서 내린다"는 결정은 이 재측정 뒤로 미뤄져 있었다(검토 세션). 재측정 뒤의 판단 재료: AllWISE `right_object` −1.09 %p(유의), GALEX +1.47 %p(유의), 우연 연결률 AllWISE −2.07 %p(좋아짐), 위치 잔차 0.5″ 밖 4.51 → 3.27 %. 위치는 과제 버(`V2_OBJECT_POSITION`)가 연관을 건드리지 않고 얻으므로 `floored`를 올릴 이유는 우연 연결률과 GALEX뿐이고, 같은 변형이 AllWISE 연관을 나쁘게 한다. 결정은 검토 세션 몫이다.
2. **`same,nearest`의 AllWISE 이득은 조각 합침이 주성분이고, 작은 진짜 이득이 더해진다.** 둘째 판은 `right_object` −1(재라벨 100 %)이었으나 고친 규칙으로는 **+14(+0.12 %p, 95 % 0.02–0.24)**: `correct` +66 중 52(79 %)가 재라벨이고 14가 진짜로 정답 객체 안에 새로 들어온 행이다. 조각은 `shared` −44(−58)로 합쳐진다. GALEX는 +29(+0.97 %p)로 같은 방향이다(+32).
3. **2.61.0의 순서 변경(`file` → 기본값)은 실제 이득이고 둘째 판보다 크다**: 기본값 대 `file`로 `right_object` **+50**(+0.43 %p; −31이었다), `shared` 780 → 389(−391, −50 %), `displaced` −50. `correct`는 +3이라 못 본다. 기제: 광학 행의 순서가 바뀌어 한 정답 원천의 두 객체가 하나가 된다.
4. **AllWISE `eeMaj`**: `right_object` −29(−0.25 %p, 95 % −0.40 – −0.09; −21이었다), `displaced` +29, 우연 연결률 +0.63 %p. `allwise_sigma`(eeMaj를 σ에만)는 모든 지표 0 — 효과는 전부 순서에서 온다.
5. **`correct`의 이득이 재라벨이라는 결론은 그대로다**: `floored` `correct` +2,236 중 `alone_identified` −2,362(106 %), `same_nearest` 79 %, `eeMaj` `correct` +379 대 `right_object` −29.

## 예측 판정 (`PREDICTIONS_RECOUNT_FIXED_T_2026-11-30.md`, 기제에서 끌어낸 것)

| # | 예측 | 결과 |
|---|---|---|
| M1 | `floored` AllWISE: \|Δunidentified\| ≤ 60, \|Δdisplaced\| ≤ 60, Δright_object ∈ [−80, +80] (앵커 인공물이 주성분) | **틀림**: +202 / +126 / −126. 인공물은 약 30 %뿐 |
| M2 | `floored` Δcorrect, Δalone_identified 거의 그대로(±10 %) | 맞음 (+2,233 → +2,236, −2,412 → −2,362) |
| M3 | `file`/`position`: Δshared ≥ +300, Δright_object −31 ± 25 | 맞음 (+391 / +396; −50 / −52) |
| M4 | `same_nearest` AllWISE Δright_object −1 ± 6, Δshared −58 ± 15; GALEX +32 ± 10, Δdisplaced −32 ± 10 | AllWISE `right_object` **+14로 틀림**(확인 17: +13, 예측 0 ± 4), Δshared −44 맞음(경계), GALEX +29 / −29 맞음 |
| M5 | eeMaj Δright_object ∈ −21 ± 20, 우연 연결률 +0.63 그대로 | 맞음 (−29; +0.63) |
| M6 | 우연 연결률(`shifted_any_pct`)이 모든 변형에서 둘째 판과 같다 | **맞음, 정확히 같음**(`missed`도) |
| M7 | 기본값의 절대값: AllWISE `unidentified` +30 ~ +600, `right_object` −600 ~ −30; GALEX ±100 | 맞음 (+54, −53; +15, −13) |
| M8 | 살아남는 결론: `same,nearest` AllWISE 조각 합침(shared −58 ± 15, right_object 0 ± 6), 2.61.0 shared +300 이상 | 절반 맞음: shared −44, +391은 맞고 `right_object` 0 ± 6은 +14로 틀림 |
| M9 | `floored`의 AllWISE `right_object` −179는 인공물이라 0에 가깝다(> −100 은 아님) | **틀림**: −126 |

공통 원인: 나는 앵커 → `T(O)`의 인공물이 옛 변화의 대부분이라고 보았는데 약 3할이었다. 반면 `T`를 안 쓰는 지표(M6)와 부호는 정확히 예측했다.
