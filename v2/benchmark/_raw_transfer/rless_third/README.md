# 원자료 이관: 과제 도 (세 번째 표본, `rless_third`)

검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다(검토·계획 세션 지시, 2026-11-30). 분석 결과는 `v2/benchmark/lowlat_qso/rless_third/`에 있다.

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `rless_third_raw.tar.gz` | 53451762 | `bc66d831f8f8b2732aa29d760e4b5a5102056848b4fb541f3e1e4227d7fe175f` | 블라인드 파이프라인(`V2_SKIP_COLLECTORS=blind`) 4′ 원뿔 120개의 `<구역>/raw/…` (분광 수집기 없음; 수집기 원자료만) |

다시 만들기: `tar xzf rless_third_raw.tar.gz -C <작업폴더>/work` 뒤 `ls_bands_variants.py classify --raw-root <작업폴더> --raw-sub work --regions <구역 표> --variants none ki_pzq pzr_rc hold hold_ls`(구역 이름은 `rless_third/arms.csv`의 `region`).
