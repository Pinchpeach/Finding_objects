# E1·E3 목록 쪽 — 실행한 명령 (저장소 루트에서; 둘 다 깨끗한 트리, V2_* 환경변수 없음)
# 0) L을 만든 코드의 별도 체크아웃 (읽기 전용으로만 쓴다)
git worktree add --detach "$WT" 2aebc29d779514b5d29e32879fa902712b575a3d

# 1) 확률 재유도 (d704c28 이후 트리; 결과 커밋 43c537d)
python v2/benchmark/lowlat_qso/e1_derive_probs.py \
  --pipeline-root "$WT" \
  --truth v2/benchmark/sdss_sky/truth.csv \
  --catalog-root v2/benchmark/sdss_sky/catalog_features \
  --manifest v2/benchmark/sdss_sky/manifest.csv \
  --our-label v2/benchmark/lowlat_qso/results_2026-12-08_m2_label/our_label.csv \
  --prereg-commit 5805c34 \
  --out v2/benchmark/lowlat_qso/results_2026-12-10_e1_e3/e1_derive

# 2) 곡선·맞춘 작동점·고정 문턱·E3 목록 쪽 (43c537d 트리)
python v2/benchmark/lowlat_qso/e1_e3_lists.py \
  --truth v2/benchmark/sdss_sky/truth.csv \
  --manifest v2/benchmark/sdss_sky/manifest.csv \
  --catalog-root v2/benchmark/sdss_sky/catalog_features \
  --our-label v2/benchmark/lowlat_qso/results_2026-12-08_m2_label/our_label.csv \
  --our-prob v2/benchmark/lowlat_qso/results_2026-12-10_e1_e3/e1_derive/our_prob.csv \
  --coverage v2/benchmark/lowlat_qso/results_2026-12-10_m2_scoring_inputs/scoring_inputs/m2_coverage_scoring.json \
  --membership catnorth=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catnorth.csv.gz \
  --membership quaia=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia.csv.gz \
  --membership shu_c75=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_shu_c75.csv.gz \
  --m2-paired v2/benchmark/lowlat_qso/results_2026-12-10_m2_scored/m2_paired.csv \
  --m2-rates v2/benchmark/lowlat_qso/results_2026-12-10_m2_scored/m2_rates.csv \
  --ourside-rates v2/benchmark/lowlat_qso/results_2026-12-08_ourside/values/rates_fusion.csv \
  --prereg-commit 5805c34 \
  --out v2/benchmark/lowlat_qso/results_2026-12-10_e1_e3
