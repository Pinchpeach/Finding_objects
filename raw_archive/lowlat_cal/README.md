# 원자료 이관: lowlat_cal (과제 로 세션의 요청 이행; 검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다)

저위도 **보정** 169개 원뿔(3′, 명단 `lowlat_qso/fields_lowlat.csv`)의 블라인드 원자료 `<원뿔>/raw/…`(수집기 20여 개의 CSV, `collection_summary_*.csv`, `search.json`; 분광 수집기 없음). 2026-11-27에 수집. 과제 라·커·바·도에서 분류한 입력이다.

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `lowlat_cal_raw.tar.gz` | 56330392 | `fc2db01f2981a76318a95bf4ca7ef2705abb2d7d71dbb79fa19bd546376bed6c` | 원뿔 169개, 파일 3259개 (`tar xzf lowlat_cal_raw.tar.gz -C <작업폴더>/<구역>` 형태: 압축 안의 경로는 `<원뿔>/raw/<파일>`) |

다시 만들기: `tar xzf lowlat_cal_raw.tar.gz -C <작업폴더>` 뒤 `ls_bands_variants.py classify --raw-root <작업폴더> --raw-sub . --regions <명단 csv> ...`(원뿔 이름은 명단의 `name`). 파이프라인 직접: `python v2/pipeline.py --raw-dir <작업폴더>/<원뿔>/raw --ra <RA> --dec <Dec> --radius 3 --work <출력>`.
