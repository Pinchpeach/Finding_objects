# 사후 분해 결과 (2026-12-11): C10 P·주 칸의 최종 분기와 사전 요인, C13 8개

* **사후(post-hoc) 분석이다.** C10·C13 값이 나온 뒤에 만든 표이며, 이 폴더의 어떤 수치도 두 측정의 숫자·판정·문턱을 바꾸지 않는다. 판정·원인 문장이 없다. 이름과 개수만 있다.
* 기준 문서: `../PREREG_POSTHOC_GATES_2026-12-11.md` (3판 `23d1616a`; 값을 열기 전에 고정). 설계 이유와 한계: `v2/WORK_REPORT_2026-12-11_posthoc_gates.md`.
* train 행 5,848개만 쓴다. test 행은 점수를 내지도 열지도 않았다. 새 외부 요청은 0건이다.

## 어떻게 만들었나

1. 네 팔(C10 D, C10 F1, C13 D, C13 U)을 팔 실행 때의 고정 커밋(C10 `efc3bd47…`, C13 `e0ca87a2…`)의 깨끗한 worktree에서 `make_our_label.py` 그대로 다시 돌리고, 05 단계의 출력(fusion)만 scratch로 복사했다. 도구: `../posthoc_regen.py`, `../posthoc_capture_shim.py`. 실행 환경은 `env -i`(PATH, HOME, PYTHONDONTWRITEBYTECODE=1)와 `unshare -n`이다.
2. 다시 만든 라벨의 SHA-256이 저장 라벨과 같은지 먼저 확인했다(`committed/sha_check.json`, `arms/regen_*.json`): 네 팔 모두 같다.
3. 캡처한 05 출력에서 결정 흐름(05 L786–868)을 다시 계산해(`../posthoc_replay.py`) 실제 라벨·상태·분기와 맞는지 모든 행에서 센 뒤(`committed/replay_agreement.csv`), 집합별로 분기·요인을 비교했다(`../posthoc_decompose.py`).

```
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/root PYTHONDONTWRITEBYTECODE=1 unshare -n \
  python3 -B v2/benchmark/lowlat_qso/posthoc_gates/posthoc_regen.py --arm <C10_D|C10_F1|C13_D|C13_U> --worktree <그 팔의 커밋 worktree> --out <폴더>
env -i … unshare -n python3 -B v2/benchmark/lowlat_qso/posthoc_gates/posthoc_decompose.py --preprocess-dir <worktree>/v2/Preprocess \
  --truth v2/benchmark/sdss_sky/truth.csv --manifest v2/benchmark/sdss_sky/manifest.csv --catalog-root v2/benchmark/sdss_sky/catalog_features \
  --arm-dir C10_D=<폴더> --arm-dir C10_F1=<폴더> --arm-dir C13_D=<폴더> --arm-dir C13_U=<폴더> --out <폴더>
```

예측표(캡처한 05 출력)와 객체별 중간 표는 scratch에만 있고 커밋하지 않았다. C13 8개 객체의 id는 이미 커밋돼 있어 `c13_eight.csv`에 객체별 값을 적었다.

## 파일

| 파일 | 내용 |
|---|---|
| `committed/sha_check.json` | 네 팔의 저장 SHA, 다시 만든 SHA, 같은지 |
| `committed/set_sizes.csv` | 셀 집합 S1·S1a·S1p·S2·S3·S4·S5·S6의 크기와 저장 라벨에서 미리 알려진 크기 |
| `committed/replay_agreement.csv` | 팔별 5,848행에서 재계산 값과 05 출력 열이 같은 행 수 (라벨·상태·분기·신뢰도·마진·P·Q·요인) |
| `committed/factor_activity.csv` | 팔별로 사전 요인이 1에서 벗어나는(또는 값이 있는) 행 수 (값을 연 뒤에 추가한 표) |
| `committed/branch_counts.csv` | (집합, 팔)별 최종 분기 × 최종 클래스의 객체 수 |
| `committed/branch_counts_all_rows.csv` | 팔별 5,848행 전체의 최종 분기 × 최종 클래스, 어떤 행도 택하지 않은 분기는 `n = 0`으로 (값을 연 뒤에 추가한 표) |
| `committed/pair_classes.csv` | (집합, 팔 쌍)별 범주 (i)/(ii)/(iii) × 두 팔의 최종 라벨 같음/다름 |
| `committed/branch_pairs.csv` | 범주 (iii)의 분기 이름 쌍별 객체 수 |
| `committed/differing_factors.csv` | 범주 (i)의 다른 요인 이름 집합별 객체 수 (행 없음) |
| `committed/boundary_ii.csv` | 범주 (ii) 객체의 `p_qso/p_star`, `p_qso/p_galaxy`, `b_star`, `b_galaxy`, 신뢰도, 마진의 개수·최솟값·최댓값 (두 팔 각각) |
| `committed/counterfactual_single.csv` | 요인 하나(또는 묶음)를 1로 둔 재생의 최종 라벨 (표 머리의 "원인 귀속이 아니다" 문장 포함) |
| `committed/counterfactual_cross.csv` | 다른 팔의 요인 값을 넣은 재생 (범주 (i) 객체가 없어 머리줄만 있고 행 없음) |
| `committed/c13_eight.csv` | C13 8개 객체의 팔별 P, 요인, Q, 경계값, 최종 라벨 (16행) |
| `arms/regen_*.json`, `arms/run_info_*.json` | 팔 재생성 기록(SHA, 상태, 캡처 파일 SHA-256, worktree 상태)과 `run_info` |
| `run_info_decompose.json` | 집계 실행의 `run_info` (커밋·dirty 아님·입력 SHA-256) |

## 열을 읽는 법

* 범주: **(iii)** 최종 분기가 두 팔에서 다르다. **(i)** 분기는 같고 사전 요인 중 하나라도 다르다. **(ii)** 분기와 사전 요인이 모두 같다(두 팔 모두 `prior_position`, `prior_qso_magnitude`, F4·F6 표지, `prior_faint_*`가 같고 P만 다르다). `final_label`은 두 팔의 최종 라벨이 같은지(same)·다른지(different)다.
* 요인 열 이름 (`c13_eight.csv`, `factor_activity.csv`): `F2_position`은 GALAXY·QSO에 곱하는 위치 사전, `F3_qmag`는 QSO에 곱하는 등급 사전이다. **`F4_wisecut`과 `F6_xray`는 곱셈 값이 아니라 표지다**: 1.0이면 그 VETO가 걸려 QSO 열에 0.1을 곱하고(`qso_options.VETO`), 0.0이면 걸리지 않는다. `F9_faint_star`·`F9_faint_galaxy`는 흐린 STAR:GALAXY 사전의 두 인자이며 NaN이면 이 사전이 없다. `F2_gaia_density`가 NaN이면 위치 사전은 위도×마젤란 값이다.
* `b_star`, `b_galaxy`: 그 팔 자신의 `P_S:P_G`에서의 유효 경계다(기준 문서 §6.1). `Q_qso/Q_c = (P_qso/P_c)/b_c`. 두 팔의 값을 따로 적는다.
* `*_x`는 쌍의 앞 팔(C10 D, C13 D), `*_y`는 뒤 팔(C10 F1, C13 U)이다.
* 재생 변형 이름: `none`(요인 그대로), `F2_to_1`, `F3_to_1`, `F4_to_1`, `F6_to_1`, `F9_to_1`(두 인자 모두), `F2_F3_F4_F6_to_1`(넷), `all_five_to_1`(F9 포함 다섯). `n_final_qso`는 재생한 최종 라벨이 QSO인 객체 수, `n_label_differs_from_actual`은 실제 라벨과 다른 객체 수다. 이 표는 "그 요인 때문에 막혔다"를 뜻하지 않는다.
* CSV 첫 줄이 `#`로 시작하면 사후 표시(또는 반사실 표의 설명)이며 `pandas.read_csv(..., comment="#")`로 읽는다.
