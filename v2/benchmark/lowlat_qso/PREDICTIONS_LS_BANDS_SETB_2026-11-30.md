# 예측: 세트 B A/B, `V2_LS_BANDS=knn_imaged,prior_z_qso` (실행 전에 커밋, 2026-11-30)

## 왜

- 2.62.22의 후보 `knn_imaged,prior_z_qso`는 METRICS 규칙 10을 아직 채우지 못했다. 사후에 더한 토큰과 사후 타이브레이크로 골랐기 때문이다(`WORK_REPORT_2026-11-30e.md`).
- 검토 세션이 정답이 있는 독립 확인으로 세트 B A/B를 요청했다.
- 세트 B는 개발 세트다. 그러나 이 후보를 고르는 데는 쓰이지 않았다. r이 없는 위치는 DR10 남쪽 안의 12 %다(`results_2026-11-30_ls_bands/samples/samples_by_pattern.csv`).

## 설정 (실행 전에 정함)

- **실행**: 워크플로 `experiment-ab-fields.yml`, `fieldset=b`(78개 영역, 영역마다 한 번 수집), `variants="base lsbki_pzq"`, `experiment=ls_bands_setb`.
  - `base`: 기본값.
  - `lsbki_pzq`: `V2_LS_BANDS=knn_imaged,prior_z_qso`.
- **채점**:
  - `compare_ab_fields.py`: 두 변형에서 모두 대응된 정답 천체, 블라인드 실행.
  - `benchmark/lowlat_qso/ls_bands_ab_split.py`: 대응된 천체의 Legacy Surveys 행으로 나눈다.
- **집단**:
  - `r_observed`: LS 행에 r 영상이 있다(`flux_ivar_r > 0`).
  - `no_r_imaging`: LS 행은 있으나 r 영상이 없다(`flux_ivar_r = 0`). 그 안에서 `z_only`는 z만 있고 g, r, i가 없는 행이다.
  - `no_ls_row`: LS 행이 없다.
- **지표**: 정확도, QSO 정밀도, QSO 재현율, QSO 라벨 수, base와 다른 라벨 수, 정답 여부의 짝 McNemar 검정.

## 예측

1. **P1 (구조)**: `r_observed`의 라벨 변화는 0이다.
   - `knn_imaged`는 g, r, i 영상이 하나도 없는 행만 건드린다.
   - `prior_z_qso`는 LS r이 관측되지 않았고 어느 탐사에도 r 등급이 없는 행만 건드린다.
   - 0이 아니면 어떤 천체가 왜 바뀌었는지 보고한다(영역 단위 효과 등).
2. **P2 (구조)**: `no_ls_row`의 라벨 변화는 0이다. 두 토큰 모두 LS 행이 있어야 작동한다.
3. **P3**: `no_r_imaging`에서 QSO 라벨 수는 줄거나 같다. 새로 생기는 QSO 라벨은 1개 이하다.
4. **P4**: 정확도가 나빠지지 않는다.
   - 전체: McNemar p ≥ 0.05이거나 변형이 더 맞고, 정확도 차이는 −0.2 %p 이상이다.
   - `no_r_imaging`: 정확도가 base 이상이다.
5. **P5**: `no_r_imaging`에서 QSO 정밀도는 base 이상이다. 잃는 참 QSO(base가 맞고 변형이 틀린 QSO)는 1개 이하, 또는 이 집단 참 QSO의 10 % 이하다.

## 판정 (실행 전에 정함)

- **독립 확인 통과**: P1, P2, P4, P5를 모두 지키면 통과다. P3은 방향 확인용이다.
- **검정력이 낮을 때**: `no_r_imaging`에 대응된 정답 천체가 30개 미만이면 결론을 보류한다. 그 사실과 숫자만 보고한다.
- **세트 A**: 원자료가 `validation-data`에 없다(분류 결과만 있음). 그래서 이 A/B는 세트 B만 한다. 세트 A를 하려면 200개 영역을 새로 수집해야 한다.
