# 교차검증 기준선 세 번 (2026-11-28 ~ 30)과 2.62.19의 근거

`v2_scientific_cross_validation.yml`을 고정 정답 목록(`Classifier/truth/fixed`, SHA-256 `15899d4e842f…`)으로 세 번 돌린 기록이다. 2.62.19의 세 가지 변경이 이 기록에서 나왔다.

- 예측 정렬
- 객체 단위 비교(CHANGED)
- push 실행에서 PULSAR·SN 제외

## 1. 세 실행

| | 기준선 1 | 기준선 2 | 기준선 3 |
|---|---|---|---|
| 실행 | 46113335477 | 46353212002 | 46370393886 |
| 코드 | 51b7de5 (2.62.9 병합) | c0f921f (2.62.11) | 1afaf87 (2.62.12) |
| 계기 | push(main) | workflow_dispatch(main) | push(main) |
| 시작 (UTC) | 2026-11-28 05:42 | 2026-11-30 04:25 | 2026-11-30 07:00 |
| 상태 | OK | OK | OK |
| 행 | 2,203 | 2,203 | 2,203 |
| 수집 오류 행 | 0 | 0 | 0 |
| 커밋된 예측 | ce49a38 | 10a128f | 8a9a4d9 |
| 전체 시간 | 60:13 | 57:00 | 54:03 |

세 예측은 **객체 단위로 같다**: 2.62.19의 `compare_predictions`(예측 클래스·상태·classified·match·family_match·raw_score·sep_arcsec)로 1→2, 2→3, 1→3 모두 바뀐 객체가 0개다. 정렬하면 `collectors` 열(질의마다 걸린 초)을 뺀 파일이 바이트 단위로 같다. 정렬하지 않은 파일은 행 순서가 달라 셋이 모두 다른 파일이었다. 샤드와 작업자가 끝나는 순서대로 쓰였기 때문이다.

그 사이 Gaia 경로가 바뀌지 않았으므로(ESA 보관소 정비 중, VizieR I/355 사본), 이 세 실행은 "같은 코드 계열·같은 Gaia 사본"의 기준선이다. ESA 복귀(12-02) 뒤의 실행은 Gaia 출처가 다르다. 그래서 그 실행이 CHANGED여도 분류기 변화로 읽지 않는다. 그 비교는 2026-12-03 03:20 UTC 예약 작업이 한다.

## 2. 작업별 시간 (분:초)

| 작업 | 기준선 1 | 기준선 2 | 기준선 3 |
|---|---:|---:|---:|
| prepare | 0:52 | 0:45 | 0:45 |
| physical-rgb | 6:01 | 6:39 | 6:41 |
| physical-agb | 20:12 | 30:29 | 19:54 |
| variability-rr | 14:20 | 13:17 | 13:55 |
| variability-cepheid | 13:49 | 13:15 | 14:29 |
| variability-mira | 13:17 | 14:27 | 13:34 |
| variability-lpv | 15:24 | 15:13 | 15:04 |
| **compact-pulsar** | **54:49** | **51:50** | **48:48** |
| phenomenon-pn | 6:23 | 6:19 | 6:42 |
| phenomenon-sn | 12:46 | 12:29 | 12:40 |
| aggregate | 4:24 | 4:18 | 4:23 |

PULSAR 샤드가 전체 시간의 대부분이다. 다른 샤드가 끝난 뒤에도 25–35분을 혼자 돈다. 그것을 빼면 가장 긴 샤드는 AGB(20–30분)다. PULSAR·SN을 뺀 push 실행은 prepare + AGB + aggregate로 **약 25–36분**이다(지금은 54–60분).

## 3. 수집기 시간 (기준선 3, `independent_truth/collector_times.csv`)

객체마다 수집기 하나가 걸린 초다. 한 샤드는 작업자 6개가 동시에 돌므로 샤드의 벽시계 시간은 대략 합 ÷ 6이다.

| 클래스 | 수집기 | 객체 | 합(초) | 중앙값 | p90 | 최대 |
|---|---|---:|---:|---:|---:|---:|
| PULSAR | gaia_dr3 | 250 | 6,519 | **24.9** | 28.4 | 57.3 |
| PULSAR | first / nvss / tgss / chandra / xmm | 250 | 1,978–2,093 | 8.2–8.4 | 9.4–9.5 | 10.2–10.3 |
| SN | asas_sn_supernova | 250 | 4,303 | **17.1** | 18.7 | 23.7 |
| AGB | agb_suh2021 | 250 | 2,098 | 8.4 | 9.5 | 10.3 |
| AGB | gaia_dr3_physical_vizier / allwise / twomass | 250 | 1,324–1,538 | 5.3–6.1 | 6.1–7.1 | 6.7–11.0 |
| CEPHEID · LPV · MIRA · RR_LYRAE | ztf_periodic | 250 | 1,738–2,007 | 7.9–8.3 | 9.4–9.5 | 10.2–10.4 |
| CEPHEID · LPV · MIRA · RR_LYRAE | gaia_dr3_variability(_sos)_vizier | 250 | 1,099–1,391 | 4.3–4.8 | 5.1–8.8 | 9.1–14.1 |
| PN | hash_pn | 250 | 1,229 | 4.6 | 7.3 | 11.5 |
| RGB | gaia_dr3_physical_vizier | 203 | 1,398 | 6.5 | 7.7 | 42.6 |

PULSAR가 느린 이유는 두 가지다.

- 객체마다 수집기가 여섯 개다. 다른 클래스는 하나에서 넷이다.
- 그중 `gaia_dr3`(전체 Gaia 원뿔, 중앙값 24.9초)가 다른 VizieR 수집기(약 8초)보다 세 배 느리다.

SN은 `asas_sn_supernova` 하나가 17초다. 대부분의 시간은 VizieR 미러 사이의 3–5초 쉼과 응답 대기다. 이 쉼은 정중한 사용 규칙이라 줄이지 않는다.

## 4. 2.62.19에서 바꾼 것과 이유

1. **예측 정렬** (`validate_independent_truth_sets.sort_predictions`): (axis, class, truth id) 순서로 쓴다. 같은 결과의 두 실행은 수집기 초만 다르다. git 차이는 결과가 바뀐 행과 시간 열에만 생긴다.
2. **객체 단위 비교** (`compare_predictions`, `aggregate_independent_truth.py --previous`): 커밋된 예측과 객체마다 비교한다.
   - 2.61.9의 OK/DEGRADED만으로는 "분류가 바뀌었는가"가 보이지 않았다. coverage 기준선은 5 %p 넘는 감소만 잡는다.
   - 수집 오류가 없는데 객체가 다르면 상태는 둘 중 하나다. 무엇을 기준으로 가르는가: 예측을 만드는 코드의 해시(`code_sha256`)다. Get_data·Preprocess·Classifier의 코드·규칙·모델 파일과 v2 최상위 `.py`이고, 2.62.18 위에서 148개 파일이다.
     - 빼는 것: 시험, 문서, 이 검증의 산출물(`validation/`), 그리고 예측 경로가 읽지 않는 다른 검증의 산출물·자료(`star_diverse_validation/`, `wd_hr_gates_gaia*/`, `wd_subtype_xp_data/`)와 학습용 정답 목록(`star_truth.csv`, `lamost_star_external_truth.csv`, `wd_subtype_truth.csv`; 그것으로 학습한 모델은 해시에 있다).
     - 이유: 이 가운데 여럿은 워크플로가 검토 없이 커밋한다(정답 빌더, `validate-star-diverse.yml`, WD HR-gates 재수집). 봇 커밋이 해시를 바꾸면, 같은 주의 보관소 변화가 CHANGED로 지나가 커밋된다.
     - 시험(`test_no_file_a_workflow_commits_is_in_the_code_hash_but_the_frozen_truth_list`): 모든 워크플로의 `git add` 경로(작업·단계 `env`의 변수를 풀어서)가 해시의 파일을 담지 않는다. 예외는 이 검증의 동결 정답 목록(`Classifier/truth/fixed`)이다. 새 목록은 새 객체 집합이므로 다음 실행이 기준으로 삼아야 한다.
     - **CHANGED**: 코드가 비교한 실행 이후 바뀌었다(또는 그 실행의 해시를 모른다). 커밋해서 새 기준으로 삼는다.
     - **DRIFTED**: 코드 해시가 같다. 같은 코드가 다른 답을 냈으니 보관소의 답이 바뀐 것이다. 커밋하지 않고 아티팩트와 경고만 남긴다(DEGRADED와 같은 취급).
     - 검토 세션의 조건이다: 기준이 서비스 상태를 따라 조용히 움직이면 안 된다(2.62.0 이전의 `models.json` 문제).
   - 바뀐 객체는 `changed_objects.csv`, 커밋 메시지(개수), 실행 요약(표)에 남는다. 상태 JSON에는 두 실행의 코드 해시와 비교 결과(`code_compared`: same / different / unknown)가 있다.
   - DEGRADED가 우선한다. 수집 오류가 있으면 바뀐 객체 수를 적되 상태는 DEGRADED다.
   - 2.62.19를 처음 돌릴 때는 비교할 실행에 코드 해시가 없다(unknown). 그래서 바뀐 것이 있으면 CHANGED다.
   - ESA 복귀(12-02) 뒤 Gaia 출처가 바뀐 실행은 코드가 같으므로, 객체가 바뀌면 DRIFTED로 나온다. 그것이 의도한 동작이다.
3. **push 실행에서 PULSAR·SN 제외**: main에 병합할 때마다 54–60분이 들고, 그 대부분은 바뀌지 않는 두 클래스의 느린 수집이다.
   - push 실행은 두 샤드를 돌리지 않는다. 두 클래스의 행은 커밋된 실행에서 그대로 가져온다(`carried_over`: 몇 행인지, 그 행을 실제로 계산한 실행의 커밋).
   - 가져온 행은 비교하지 않는다. 비교하면 "바뀌지 않음"으로 세어지기 때문이다. 비교한 행(`compared_rows`)과 가져온 행의 수는 따로 적는다.
   - 가져온 행을 계산한 코드의 해시도 남긴다(`carried_over.code_sha256`, 두 번 가져와도 그대로). 다음 실행은 그 클래스의 변화를 그 해시와 비교한다(`code_compared_carried`, 바뀐 객체마다 `code_compared`).
     - 이유(Codex 검토): 코드를 바꾼 push 실행이 PULSAR를 가져오며 새 해시만 적으면, 다음 주간 실행(같은 새 코드)은 새 코드가 만든 PULSAR 변화를 "같은 코드"로 읽어 DRIFTED로 막는다.
     - 같은 코드에서 바뀐 객체가 하나라도 있으면(`drifted_objects`) DRIFTED다. 모든 변화가 다른 코드(또는 모르는 코드)에서 왔을 때만 CHANGED다.
   - 보고서와 요약에 "PULSAR·SN 빠짐"이라고 적는다.
   - 릴리스 전 실행(workflow_dispatch)과 매주 월요일 04:41 UTC 예약 실행은 모든 클래스를 돌린다.
   - 대가: PULSAR·SN만 건드리는 분류기 변경은 다음 주간 실행이나 릴리스 전 실행까지 잡히지 않는다. 그런 변경의 PR에서는 dispatch 실행을 한 번 돌린다.

## 5. DRIFTED를 새 기준으로 받아들이는 절차

DRIFTED는 커밋되지 않는다. 그러니 보관소 쪽 변화가 영구적이면(예: ESA Gaia 복귀로 Gaia 출처가 VizieR I/355에서 ESA TAP으로 바뀜), 그 뒤 실행은 계속 옛 기준과 비교되어 매번 DRIFTED가 된다. 그 변화를 받아들일지는 사람이 한 번 정한다(검토 세션 제안, 2026-11-30).

1. **바뀐 객체가 그 변화로 설명되는지 본다.**
   - DRIFTED 실행의 아티팩트 `degraded-validation-products`에서 `changed_objects.csv`를 받는다.
   - 바뀐 객체가 바뀐 보관소의 입력을 쓰는 객체와 겹치는지 확인한다.
   - Gaia 출처 전환이면: 바뀐 객체의 `collectors` 기록에서 Gaia 수집기의 행 수·상태가 두 실행 사이에 달라졌는가. 바뀐 열(`changed_columns`)이 그 입력으로 설명되는가.
   - 설명되지 않는 객체가 있으면 그 원인부터 본다.
2. **받아들일 변화인지 본다.**
   - 분류가 나빠졌다면(정확도·coverage 감소, 특정 클래스에 몰린 변화) 받아들이지 않는다. 원인(수집기 열 이름, 단위, 사본 차이)을 먼저 고친다.
3. **받아들인다면 한 번 명시적으로 커밋한다.**
   - `v2 scientific cross validation`을 main에서 `commit_degraded=true`로 디스패치한다. 이 입력은 DRIFTED도 커밋한다.
   - 그 실행의 결과가 새 기준이 된다.
   - 그 실행 번호, 바뀐 객체 수, 설명(무엇이 바뀌었고 왜 받아들였는지)을 이 보고서의 새 절과 CHANGELOG의 새 행에 적는다.
4. 다음 실행부터는 새 기준과 비교되어 OK로 돌아온다. 코드 해시는 그대로다.
