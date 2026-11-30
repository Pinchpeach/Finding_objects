# 원자료 이관: 과제 터 (분광 확인, `rless_confirm`)

검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다(검토·계획 세션 지시, 2026-11-30). 분석 결과는 `v2/benchmark/lowlat_qso/rless_confirm/`에 있다.

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `rless_confirm_raw.tar.gz` | 61,800,180 | `69ba1c56d0f4c8d38af624f6ba1fc300f5ea118868a404800a8db31e11caab2e` | 블라인드 파이프라인(`V2_SKIP_COLLECTORS=blind`) 4′ 원뿔 120개의 `<구역>/raw/…` (수집기 원자료만; 단계 표·분류 출력 없음) |
| `rless_confirm_spectra.tar.gz` | 282,211 | `2b8bdae3689ac531c3bce3392f3ed1027188a4782f0abc214057917a2d1d50c7` | 같은 원뿔의 분광 수집 결과(SDSS·DESI·LAMOST; 정답 판정용, 블라인드 수집과 분리) |

다시 만들기: `tar xzf rless_confirm_raw.tar.gz -C <작업폴더>` 뒤 `Classifier/ls_bands_variants.py classify --raw-root <작업폴더> --raw-sub raw …`(과제 터 README 참조).
