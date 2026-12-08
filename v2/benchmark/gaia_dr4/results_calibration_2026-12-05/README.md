# `ruwe_cal` 36개 원뿔의 보정 결과 (2026-12-05) — RUWE 문턱과 σ_C* 재맞춤

이 폴더는 **사전 등록 ADDENDUM 2b**(`../PREREG_DR4_PAIRED_2026-12-03.md`)가 쓰는 수치를 담는다. 이 폴더는 보정 단계의 수치만 담는다. 짝 비교 측정·(다) 판정표·예측 채점·한계는 `../results_paired_2026-12-05/README.md`와 작업 보고서 `v2/WORK_REPORT_2026-12-05_gaia_dr4_paired.md`에 있다. `cstar_scatter/cstar_scatter_bins.csv`는 후속(C* 복구)의 출발 자료로 그대로 둔다.

## 자료
- 수집: `v2_gaia_dr4_pair` 실행 47499250288(`list=ruwe_cal`, `--base-only`, 36/36), `validation-data` 커밋 9005bbb7, `raw_archive/gaia_dr4_pair/47499250288/`.
  원뿔 36개는 `../regions_ruwe_cal.csv`(잠금 SHA-256 `7ca3571d…`). 수집기는 커밋 6d37d34(밀집 원뿔을 G 띠로 나눠 묻는 경로 포함, A1.13).
- 도구: `../decide_dr4_gaia.py ruwe` / `cstar-scatter`, **푸시된 깨끗한 커밋 6d37d34**에서 한 번씩 실행(각 하위 폴더의 `run_info.json`, dirty=false).

## 내용
| 경로 | 무엇 |
|---|---|
| `ruwe/ruwe_candidates.csv`, `ruwe/ruwe_choice.json` | RUWE 후보 (a)–(d)의 표시 비율·재현율과 규칙 적용 결과(선택 **(b)**, 문턱 1.158488) |
| `cstar_scatter/cstar_scatter_bins.csv`, `cstar_scatter/cstar_scatter.json` | σ_C*(G) 구간별 산포와 맞춤 결과(**기각**: 가중 rms 0.734 > 0.25, DR4 C*는 꺼진 채) |
| `collection_summary.csv` | 원뿔별 행 수·시간·시도 수(DR3, DR4, NSS, C* UDF) |
| `explore_ruwe_robustness.py`, `robustness.txt` | 탐색(결정에 안 쓰임): 같은 규칙을 원뿔 부트스트랩·한 원뿔 빼기에 다시 적용 |

## 한 줄 결과
- RUWE: 양성(NSS 궤도해, G ≤ 18) 454개 중 83.9 %가 RUWE null → 재현율은 RUWE가 있는 73개로 잰다. (a) 1.4 → 9.6 %, **(b) 1.158488 → 17.8 %**, (c) 21.9 %(표시 비율이 DR3 + 2 %p를 넘어 자격 없음), (d) 0 %.
  원뿔 부트스트랩에서 (b)가 95.1 %, 한 원뿔 빼기 36개 모두 (b). 문턱은 보정된 것이지 검증된 것이 아니다(재현율 17.8 %).
- σ_C*: 구간별 산포가 DR3 식 18보다 G 11.5–18에서 0.24–0.31배, G 20.25에서 1.11배라서 지수 고정 `a + b·G^7.618399` 모양이 맞지 않아 규칙이 맞춤을 기각했다. 사후에 모양을 바꾸지 않았다.
