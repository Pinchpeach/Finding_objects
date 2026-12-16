#!/bin/bash
# E1 별 분광 확인: 조회(요청 3건)와 측정(요청 0건). 2026-12-12, 컨테이너, 저장소 루트에서 실행했다.
# FITS 두 개는 저장소에 넣지 않았다(평가 세션: 사용자 답 전에는 커밋하지 않는다). --out은 저장소 밖 폴더였다.
OUT=<저장소 밖 폴더>   # 실제: /tmp/claude-0/-home-user-Finding-objects/a3b74528-95f4-577f-90ca-1b556d79befc/scratchpad/e1_spectra_run
# 04:22:57Z  요청 1만 (--max-new 1; 종료 코드 5 = 거기서 멈춤, 정상 신호)
python v2/benchmark/lowlat_qso/e1_star_spectra/fetch_spectra.py --out "$OUT" --max-new 1
# 04:23:10Z  같은 --out으로 이어서 요청 2·3 (종료 코드 0)
python v2/benchmark/lowlat_qso/e1_star_spectra/fetch_spectra.py --out "$OUT"
# 04:23:19Z  측정 (요청 0건, 외부망 차단 `unshare -n`)
unshare -n python v2/benchmark/lowlat_qso/e1_star_spectra/measure_spectra.py \
  --truth v2/benchmark/sdss_sky/truth.csv \
  --object SKY000187="$OUT"/spec-7166-56602-0109.fits \
  --object SKY002168="$OUT"/spec-9139-58038-0378.fits \
  --sql-csv "$OUT"/specobjall_boxes.csv \
  --out <측정 출력 폴더>
