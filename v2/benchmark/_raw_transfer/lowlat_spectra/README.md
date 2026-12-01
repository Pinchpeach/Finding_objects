# 원자료 이관: lowlat_spectra (과제 로 세션의 요청 이행; 검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다)

과제 바의 분광 수집 원자료: 보정 150(`lq0_`–`lq3_`) + 확인 140(`lqc1_`–`lqc3_`) = **290개 원뿔**의 `sdss_spectroscopy_*`, `lamost_spectroscopy_*`, `desi_spectroscopy_*` CSV만(616개 파일, 0.2 MB). 분광이 없는 보정 `lc_` 19개 원뿔은 없다. 블라인드 원자료(`lowlat_cal`, `lowlat_conf`)에 이 파일을 더하면 과제 바의 `spec_merged/<원뿔>/raw/`와 같다(공통 파일 5,580개를 바이트 단위로 비교해 차이 0개).

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `lowlat_spectra_raw.tar.gz` | 158369 | `9480c55af11f76269c5d13d862ef489d028687c191e5ba09e6e4e217ec36ee5d` | 원뿔 290개, 파일 616개 (`tar xzf lowlat_spectra_raw.tar.gz -C <작업폴더>/<구역>` 형태: 압축 안의 경로는 `<원뿔>/raw/<파일>`) |

다시 만들기: `tar xzf lowlat_spectra_raw.tar.gz -C <작업폴더>` 뒤 `ls_bands_variants.py classify --raw-root <작업폴더> --raw-sub . --regions <명단 csv> ...`(원뿔 이름은 명단의 `name`). 파이프라인 직접: `python v2/pipeline.py --raw-dir <작업폴더>/<원뿔>/raw --ra <RA> --dec <Dec> --radius 3 --work <출력>`.
