# 원자료 이관: lowlat_conf (과제 로 세션의 요청 이행; 검토 세션이 `validation-data`로 옮기고 main 병합에서는 뺀다)

저위도 **확인** 140개 원뿔(3′, 명단 `lowlat_qso/fields_lowlat_confirm.csv`)의 블라인드 원자료 `<원뿔>/raw/…`(분광 수집기 없음). 2026-11-27에 수집.

| 파일 | 바이트 | SHA-256 | 내용 |
|---|---|---|---|
| `lowlat_conf_raw.tar.gz` | 43768877 | `5f59bc6da783c44bc5ec1a9d7357a722aa41cd632d125568cb90710c541c3c81` | 원뿔 140개, 파일 2689개 (`tar xzf lowlat_conf_raw.tar.gz -C <작업폴더>/<구역>` 형태: 압축 안의 경로는 `<원뿔>/raw/<파일>`) |

다시 만들기: `tar xzf lowlat_conf_raw.tar.gz -C <작업폴더>` 뒤 `ls_bands_variants.py classify --raw-root <작업폴더> --raw-sub . --regions <명단 csv> ...`(원뿔 이름은 명단의 `name`). 파이프라인 직접: `python v2/pipeline.py --raw-dir <작업폴더>/<원뿔>/raw --ra <RA> --dec <Dec> --radius 3 --work <출력>`.
