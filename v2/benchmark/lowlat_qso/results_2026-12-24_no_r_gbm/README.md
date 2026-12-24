# r 없이 학습한 LS 부스팅 모델의 시험 (목표 G3, 탐색, 2026-12-24)

정의와 예측은 `../PLAN_GBM_NO_R_2026-12-24.md`(값을 보기 전에 적음). **진행 중**: r을 가린 짝 브릭(N4)과 세 번째 표본(N5)의 결과는 아직 없다. 분류기 코드는 바꾸지 않았다. 변경안은 `ls_gbm_no_r.patch`에만 있다.

- `training/`: 모델과 따로 떼어 둔 10 %의 성적(`train_no_r.py`)
- `mask_cosmos/`: r을 가린 COSMOS 1–9(`mask_r_cosmos.py`에 패치를 적용해 채점)
- `real_rless_spectra/`, `real_rless_density/`: 실제 r 없는 브릭과 짝 브릭(`no_r_runs.py`, `no_r_score.py`)
