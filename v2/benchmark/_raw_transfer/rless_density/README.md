# 원자료 이관: 과제 고 (밀도 확인, `rless_density`)

검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다(검토·계획 세션 지시, 2026-11-30). 분석 결과는 `v2/benchmark/lowlat_qso/rless_density/`에 있다.

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `rless_density_raw.tar.gz` | 54,815,722 | `db940b176e0691b6a15b8f62e5fe2d26c2b65adb80058217dff68ecd553b10b2` | 블라인드 파이프라인(`V2_SKIP_COLLECTORS=blind`) 4′ 원뿔 120개의 `<구역>/raw/…` (분광 수집기 없음; 수집기 원자료만) |

다시 만들기는 과제 터와 같다(`ls_bands_variants.py classify`).
