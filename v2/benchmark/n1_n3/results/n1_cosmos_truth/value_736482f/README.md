# N1 COSMOS 정답 짝 측정: 값 (2026-12-21)

정의: 연구 방향 세션의 `PREREG_DRAFT_N1_COSMOS_TRUTH_PAIRS_2026-12-21.md` 2판(`8454e70`) + 부록 A(`981a582`), blob `1a4dbfab…`. 도구와 정의를 읽는 방식: `../../../OPERATIONAL_DEFINITIONS_N1_COSMOS.md`. 값 전 점검: `../tool_736482f/`.

**이 폴더의 표는 측정값이며 판정이 아니다.** 정의 §6의 읽는 규칙, 예측 P1–P5의 채점, 표본 하한·모름 상한의 적용은 도구가 하지 않았고 이 작업 세션도 하지 않았다(연구 방향·평가 세션의 몫). 영역은 `deep_cosmos_1`…`9`(분할 (A))뿐이고 `10`…`26`은 읽지 않았다.

## 어떻게 만들었나

```
cd v2/benchmark/n1_n3
unshare -n python n1_cosmos_truth.py run    --raw-root RAW --flux-root FLUX --out OUT --scratch SCR \
    --flux-manifest flux_manifest.txt --artifact-manifest artifact_manifest.txt --jobs 4
python n1_cosmos_truth.py report --out OUT --n1-report results/n1_chance/value_5c9dc51/rless_third/report
```

- 깨끗한 트리(`dirty` 거짓)에서 커밋 `e09d041`로 돌렸다. 이 커밋의 도구 파일은 `736482f`의 것과 같다(사이 커밋은 값 없는 결과 파일만 더했다; 도구 SHA-256은 `run_info.json`의 `extra.tool_sha256`).
- 단계 1만, 오프라인: `sent_total` 0, 요청 기록 9개(= 영역 수, cap 1), `any_stopped` 거짓(`offline_proof.json`).
- 실행 시간(✔측정): `run` 실제 18.13초(`--jobs 4`, 영역별 단계 1 합 42.5초), `report` 1.0초(`logs/`).
- 입력(플럭스 표 9개의 SHA-256, raw 폴더 묶음, 산출물 id)은 `run_info.json`에 있고 원본은 이 폴더에 없다: 플럭스 표는 워크플로 실행 46556110303의 산출물(만료 2026-12-31), raw는 `validation-data` 가지.

## 파일

- `report/`: 정의 §4의 표(`counts_by_field`, `summary_pooled`, `x1_value`, `wrong_content`, `wrong_content_5fields`, `strata_*`, `n1_contrast`, `n1_contrast_5fields`), `report_header.txt`, `run_info.json`.
- `fields.csv`: 영역별 입력 확인(플럭스 SHA-256, 매니페스트 일치, 전제 열 5개, 앵커 수, 단계 1 시간).
- `offline_proof.json`, `run_info.json`, `COSMOS_NOTE.txt`, `selection_header.txt`, `logs/`.
- 올리지 않은 것: 단계 1 짝·앵커 단위 표(`pairs.csv.gz`, `anchors.csv.gz`; 앞의 N1 사후 측정의 범위 규칙과 같음).
