# v2 변경 이력 (패치 버전별)

작성 규칙 (CLAUDE.md 작업 규칙 7)
- main에 병합될 때마다 버전을 하나 올린다.
- 버전 번호는 `MAJOR.MINOR.PATCH`로 쓴다.
  - 분류 결과나 사용 기능이 늘면 MINOR를 올린다.
  - 결과가 같은 수정·정리이면 PATCH를 올린다.
- 각 항목은 **무엇을 바꿨나 → 왜 바꿨나 → 측정 결과**를 함께 적는다.
- 자세한 설계 이유와 오류 분석은 작업 보고서(`WORK_REPORT_*.md`)에 둔다.
- 현재 버전은 `v2/VERSION`에 기록되고, 앱 제목 표시줄에 보인다.

| 버전 | 날짜 | PR | 요약 |
|---|---|---|---|
| 2.64.4 | 2026-12-01 | #132 | **QSO 등급 사전의 r > 22 칸을 나눈 표: 스위치 `V2_PI_QSO`(표 `cos`, `lit`; 기본 꺼짐)**(PATCH: 비어 있으면 기존 단일 칸 0.0011이고 기본 출력이 같다. **번호**: 작업 가지에서는 2.63.3으로 적었으나 2.64.0–2.64.3 뒤에 병합해 2.64.4가 되었다. 2.64.x 기본값에서 스위치가 비면 출력이 같음을 병합 때 다시 확인했다(실사용 세 영역, 표 바이트 비교). 시험 932개 중 928개 실행 통과(새 시험 5개: 표 장치, `cos`·`lit`의 근거 고정, r 22 이하 불변 2개 표). 보고서 `WORK_REPORT_2026-12-01c.md`, 결과 `benchmark/qso_prior_bins/results/README.md`, 사전 등록 `benchmark/qso_prior_bins/PREREG_QSO_PRIOR_BINS_2026-12-01.md`, 근거 `LITERATURE_QSO_PRIOR_BINS_2026-12-01.md`). ① **무엇·왜**: `PI_QSO`의 r > 22 단일 칸 0.0011은 24–25 구간의 1형 몫이라 22–24에서 문헌·COSMOS 몫보다 3–7배 낮다(2.59.0 점검). 칸을 22–23, 23–24, 24 이상으로 나눈 표 둘을 스위치 뒤에 두고 사전 등록한 규칙으로 가렸다: `cos`는 보정 영역 9개의 Chandra 1형 몫(0.00683, 0.00287, 0.00117, 25 이상 0.00031; X선 하한), `lit`는 Palanque-Delabrouille+2016 표 7 밀도(142.3, 230.6 deg^-2)를 같은 분류기가 검출한 천체 밀도(17,395, 41,054)로 나눈 값(0.00818, 0.00562; 24 이상은 문헌 값이 없어 0.0011 유지). r 22 이하는 기본과 같다. ② **측정**(깊은 COSMOS 26개: 보정 9 / 확인 17, 예측 먼저, 확인 반쪽 한 번; Chandra 1형·COSMOS2020 정답): 22–24의 정답 1형 QSO 라벨 재현율 0.237 → 0.382(`lit`) / 0.329(`cos`)이지만 QSO 라벨 순도 0.900 → 0.617 / 0.676이고 p_qso의 Brier가 나빠진다(`lit` +0.00018, 영역 부트스트랩 16–84백분위수 +0.00009 ~ +0.00027; `cos` +0.00004, -0.00003 ~ +0.00010), 로그 손실도 늘어(+0.00054 / +0.00007) **사전 등록 규칙 A2 실패로 둘 다 기각**. 정확도는 중립(고침 11 / 깨뜨림 13, p 0.84; 7 / 7): 2.59.0의 고침 0 / 깨뜨림 7–8은 재현되지 않았다. 정상 하늘 대조 팔(60개 원뿔)에서 `rsn_post`와 합친 `lit_post` / `cos_post`의 22–24 후보 표시는 29 → 7 / 4(`rsn_post`만 2)라 A6도 실패. 로의 24 이상 결과(사전을 끈 쪽 QSO 라벨 156개 중 정답 1형 1개)는 두 표 위에서도 유지(확인 반쪽 고침 106 / 0, `cos` 107 / 0). 2.64.0 기본값에서 26개 영역과 60개 원뿔을 처음부터 다시 분류해도 같은 수치. 사후 관찰(판정에 안 씀): 확인 반쪽에서 22–23은 Brier가 좋아지고 23–24는 나빠지나 보정 반쪽에서 재현되지 않는다; 1형 수가 COSMOS 중심에서 멀수록 준다(24–25 Spearman -0.64, p 0.0005; Chandra 노출 깊이로 의심하나 미확인); 영역 사이 분산/평균 0.56, 1.40, 1.40, 1.82(군집 기대 1.04–1.07, 문헌 원문). 예측 8개 중 5개 맞음. 한계: 정답 1형은 Chandra X선 선택(하한), 세트 B는 Stage 5 입력이 없어 직접 재지 못함(r 22 이하는 구조상 불변이고 세트 B의 LS r 22 초과는 9,946개 중 32개). 기본값 결정은 계획 세션·사용자의 것. **판정 읽는 법(병합 검토)**: 두 표는 **현재 정답 기준에서 기각(정답 완전성 미확인)**이다. 정답 1형은 Chandra COSMOS Legacy에 기대고, 그 유효 노출은 중앙 1.5 deg²에서 약 160 ks, 나머지에서 약 80 ks다(Civano et al. 2016, ApJ 819, 62 초록). 보정 영역(중심에서 평균 0.28°)과 확인 영역(0.66°)이 이 깊이와 얽혀 있을 수 있다(1형 몫의 위치 경향과 같은 방향; 노출 지도는 읽지 않음). 로 병합 때 고친 `rsn_flux`·`rsn_limit`의 채우기는 이 과제의 변형(`rsn_post` 기반)과 무관하다. 병합 검토(Codex)의 지적 하나는 고치지 않고 한계로 적었다: 센서스의 분자(1형을 모든 행에 짝지음)와 분모(가장자리 안 독립 천체)의 집단이 다르다. 2.59.0 몫 표와 같은 셈법이고, 고치면 `cos`가 기본값 쪽으로 내려가 기각은 그대로다. 보2(노출 깊이를 맞춘 재측정)에서 2.59.0 몫 도구와 함께 고친다(그 표를 쓰는 `V2_FAINT_QSO_SHARE`는 기본 `off`).) |
| 2.64.3 | 2026-12-01 | #131 | **별의 먼지 보정(SFD 시선 기둥)의 저위도 보호: 스위치 `V2_DUST_GUARD`의 토큰 `scale`, `cap`, `sequence`, `nodist_lowb`(기본 꺼짐)**(PATCH: 토큰이 비어 있으면 기본 출력이 같다. **번호**: 작업 가지에서는 2.63.2로 적었으나 2.64.0–2.64.2 뒤에 병합해 2.64.3이 되었다. 측정은 2.64.0 이전 기본값에서 했고, 2.64.x 기본값에서도 토큰이 비면 출력이 같음을 병합 때 다시 확인했다(실사용 세 영역, 표 바이트 비교). **병합 때 함께 넣은 문구**(작업 가지 180cfef, 과제 보 커밋에 있던 모의 설명): 노의 "저위도 주의"(ALGORITHM, `Get_data/README.md`, `Preprocess/dust.py` 설명문)가 `V2_DUST_GUARD=scale,cap,sequence`를 가리키되 R2 미달(1.16배 > 1.10배)이라 권장이 아니라고 적는다("다음 과제 모" 표현 대신). 사전 등록 §0 고백의 영향 평가를 보고서 9절로 덧붙였다. 시험 919개 중 914개 실행 통과(새 시험 5개). 보고서 `WORK_REPORT_2026-12-01b.md`, 결과 `benchmark/dust_guard/results/README.md`, 사전 등록 `benchmark/dust_guard/PREREG_DUST_GUARD_2026-12-01.md`, 근거 `LITERATURE_DUST_GUARD_2026-12-01.md`). ① **결함**: 별의 색 보정은 SFD98 시선 기둥에 먼지 앞쪽 몫을 곱하는데 몫은 시차 S/N ≥ 5일 때만 구해져 은하면 영역의 별 97 %가 전체 기둥을 받는다. SFD98은 |b| < 10°의 정확도를 "yet to be established"라 적고(§8) SF11은 은하면의 별이 기둥 전체의 뒤에 있지 않아 SFD가 과대라 적는다. ② **측정**(기준 = APOGEE 7,943개 별의 분광 적색화; 경도 20° 띠 짝수 = 보정 / 홀수 = 확인; 사전 등록; 확인 반쪽은 한 번): 현재 코드는 거리 없는 저위도 별(|b| < 10°, 시차 S/N < 5)에서 E(BP−RP) 오차 84백분위수 6.80 mag, 보정색의 21 %가 별 서열 밖. 보정 반쪽에서 규칙으로 고른 `scale` 0.78 + `cap` 2.0: 0.73 mag(0.108배), 고위도 0.20 → 0.14, 서열 밖 7.2 → 1.2 %; 적색거성 색 Teff 오차 |ΔTeff| 84백분위수 567 → 511 K, 300 K 초과 43 → 29 %; 거성 호명 721 → 724, 대조 왜성 4 대 4. 보정을 버리는 안(`nodist_lowb`)은 반대로 같은 크기로 틀려 3배 나빴다. ③ **미달**: 사전 등록 규칙 R2(거리 있는 저위도 별 84백분위수 ≤ 현재의 1.10배)가 1.16배(MAE는 −18 %)라 "후보" 조건을 못 채웠다(기각 조건은 아님); 예측 7 / 10. "scale 없이 cap만"은 확인 반쪽의 사후 관찰로 R1–R3, R6을 만족하지만 새 사전 등록과 독립 확인이 필요하다. 한계: 기준은 APOGEE Teff에 기댄 추정이고 거리 없는 별의 표본은 밝은 원거리 거성이다. 기본값 결정은 계획 세션·사용자의 것.) **병합 검토(Codex)에서 고친 것**: `sequence`가 색 보정을 버린 별에도 `_ag`가 SFD 소광을 빼서 `cmd_position`이 보정 안 된 색과 보정된 절대등급을 짝지을 수 있었다(거짓 거성). 한 판정을 색과 등급이 함께 쓰게 고쳤다(새 시험 1개). 확인 반쪽 거성 Teff 평가를 다시 돌린 결과는 바이트 단위로 같고, 로컬 은하면 원자료의 다섯 구성도 천체 719개 모두 같다. |
| 2.64.2 | 2026-12-01 | #130 | **r S/N < 3 천체의 QSO 등급 사전: 스위치 `V2_LS_BANDS`의 토큰 `rsn_flux`, `rsn_limit`, `rsn_post`(기본 꺼짐)**(PATCH: 세 토큰 모두 꺼져 있으면 기본 출력이 바이트 단위로 같다. **번호**: 작업 가지에서는 2.63.1로 적었으나 2.64.0·2.64.1 뒤에 병합해 2.64.2가 되었다. 측정은 2.64.0 이전 기본값에서 했고, 2.64.x 기본값에서도 토큰이 꺼져 있으면 출력이 같음을 병합 때 다시 확인했다(실사용 COSMOS 2′·NGC 4522·은하면 원자료, 표 바이트 비교). 시험 914개 중 910개 실행 통과(새 시험 8개). 보고서 `WORK_REPORT_2026-12-01.md`, 결과 `benchmark/rsn_prior/results/README.md`, 사전 등록 `benchmark/rsn_prior/PREREG_RSN_PRIOR_2026-12-01.md`, 근거 `LITERATURE_RSN_PRIOR_2026-12-01.md`). ① **결함**: `ls_r_mag`가 S/N ≥ 3에서만 정의되어(`03_extract_features.ls_mag`) r이 관측됐으나 S/N < 3이고 다른 조사에도 r이 없는 천체가 QSO 등급 사전(`qso_options.magnitude_prior`)을 못 받는다(인자 1); 같은 천체를 어두운 별:은하 사전은 읽는다. 정상 하늘 대조 팔 3개 표본에서 기본 QSO 라벨의 39–56 %가 이 천체다. ② **변형**: `rsn_flux`(S/N 제한 없는 평범한 등급), `rsn_limit`(3σ 상한 등급), `rsn_post`(flux 가능도 사후에서 `PI_QSO` 평균, flux ≤ 0도 덮음); 사슬의 빈 곳만 채워 다른 천체는 건드리지 않는다. 근거: Hogg & Turner 1998, Lupton+1999, Bovy+2011·2012, Benítez 2000(원문 읽음; S/N < 3 사전 조회의 사례는 문헌에 없어 구현은 확장). ③ **측정**(깊은 COSMOS 26개 영역, 보정 9 / 확인 17, 사전 등록; 결함의 천체는 거기서 r ≳ 26이라 정답이 102개·1형 1개뿐이라 **정답이 있는 곳에서는 사전을 끈 쪽과 켠 쪽을 r ≥ 24 천체 20,300개에서 비교**했다): 건드린 천체 밖의 차이 0개; 사전을 끈 쪽의 QSO 라벨 156개 중 정답 1형 1개, 켠 쪽 0개; 확인 17개에서 87개 모두 1형이 아니고 정확도 고침 106 / 깨뜨림 0; 정답 1형 48개의 이 구간 QSO 라벨 재현율은 사전과 상관없이 2 %; 22–24 재현율 보정 0.429 / 확인 0.526 모든 변형에서 같음. 정상 하늘 `rless_third` 대조 팔 QSO 라벨 342 → 208(−39 %, 건드린 천체의 134 → 0, GALAXY 94.8 %). ④ **비용·한계**: 얕은 시야의 22–24 mag 천체의 후보 표시가 거의 사라진다(29 → 2; 그 천체의 순도는 측정된 적이 없음); 사전을 받으면 기권하던 천체가 정해진다(COSMOS 건드린 천체의 UNKNOWN 170개 중 162개). 예측 9개 중 7개 맞음. 측정 뒤에 찾은 `rsn_post`의 수치 오류(flux ≤ −8σ에서 `1 − cdf` 언더플로)를 고쳤고 라벨 변화 0이었다. 기본값 결정은 계획 세션·사용자의 것. ⑤ **병합 검토(Codex)에서 고친 것**: `rsn_flux`·`rsn_limit`가 기본 사슬에 남는 PS1 결측 부호 −999 때문에 일부 S/N < 3 천체를 채우지 못했다(사슬 값이 `5 < r < 30` 밖이면 채우게 고침; 두 토큰의 측정표는 고치기 전 값이고, 깊은 COSMOS에서 차이는 많아야 1개). `T3_L1_rule_A2.csv`의 TYPE2 제외 행은 TYPE2를 틀림으로 세던 것을 빼도록 고쳐 커밋된 객체 파일에서 다시 만들었다(정확도 0.926 / 0.918 → 0.940 / 0.932, 고침 172 / 깨뜨림 1 같음, A2 판정 불변). 새 시험 2개.) |
| 2.64.1 | 2026-12-01 | #129 | **2.64.0의 잠긴 세트 C 점수(사전 등록 기준 모두 통과)와 앱 v2.64.1의 문서·릴리스 노트**(PATCH: 기록·문서·릴리스 노트 도구만, 분류 코드 변화 없음. 기본 출력은 2.64.0과 바이트 단위로 같다. 보고서 `WORK_REPORT_2026-12-01_release.md`). ① **세트 C**(run 46567746438, 커밋 c29b68c, 집계만): 3,170개, 정확도 **99.65 %**(99.40–99.85), 균형 94.25 %(82.24–99.69), 재현율 STAR / GALAXY / QSO 99.80 / 97.22 / 85.71 %, 오류 11(별 6·은하 4·QSO 1; 2.61.0은 5·5·1). 사전 등록(`benchmark/LOCKED_TEST_SET_C_PREREG_2.64.0.md`)의 네 기준(관문, 정확도 ≥ 99.40, 균형 ≥ 81.87, 재현율 ≥ 99.61 / 92.13 / 48.69)을 모두 통과했고 오류 수는 예측 11 ± 3 그대로다. 풀(판정에 안 씀): clam 99.61 %, cpln 99.89 %, csth 99.08 %로 2.61.0과 같다. 조각이 붙은 정답 742 → 714(최상위 245 → 237)는 `same,nearest`가 조각을 합친 예상된 변화다. 수집 조건: Gaia는 60곳 모두 VizieR 사본, LS는 TAP 41·0행 14·뷰어 5, 핵심 수집기 실패 0. 블라인드 입력이라 `V2_SPEC_Z`·NED는 보이지 않고 cpln의 정답은 별뿐이라 저위도 보류도 보이지 않는다. 이 점수는 연관 변화가 밝은 분광 천체를 해치지 않았다는 확인이다. ② **문서**(`NEXT_RELEASE_DOCS.md`의 모든 항목을 처리하거나 인용처 없음을 다시 확인, 각 행 끝): README·개요 PDF(`document/OVERVIEW_v2.64.1.pdf`, 11쪽)·덱(`document/PIPELINE_STACK_v2.64.1.*`, 12쪽)을 프로그램 2.64.1로 고쳤다. 1절에 "Defaults changed in 2.64.0" 표(바뀌는 것, 측정, 되돌리는 값)를 넣었고, 2·5절에 저위도 QSO 보류, 7절에 세트 C 2.64.0 행과 세트 B 묶음 A/B 행(99.067 → 99.008 %, p = 0.625)을 넣었다. 8절에는 한계 둘(저위도 퀘이사 재현율 57 %, 광학 밴드 없는 LS 행의 거짓 QSO 4,704 deg⁻²·DR10 남쪽 11.4 %, |b| > 45°에서 5.1 %)을, 9절에는 사전 등록과 함께 켠 측정을 적었다. 10절에는 VizieR 요청 −31 %(종단 시간은 2.60.2 뒤 다시 재지 않음), LS 두 번째 경로(20′, DR9 North는 실패 뒤에만), NED 옛 API의 2026년 1월 동결을 넣었다. 정정한 것: 768칸 → "768칸 격자 중 355칸", 142 → 84 플레이트, LS-GBM 132,207행·보류 14,447행 96.0 %, 세트 C 정답 있는 영역 59, COSMOS 2.52.0 보고(28,195개, 94.30 %), "전파·X선 기여 0" → 제거 시험에서 라벨 변화 0이지만 학습된 가중치가 있음(전파 위치 오차 수정으로 366,964개 중 27개). 열 수는 2.61.4의 측정값(1,587 / 2,457)으로 바꿨다. 2.60.2 개요·덱은 이전 판으로 남겼다. ③ **릴리스 노트**: `.github/scripts/release_notes.py`가 `v2/document/release_notes/v<판>.md`가 있으면 그것을 쓰고, 없으면 예전처럼 CHANGELOG 행을 쓴다. `v2.64.1.md`(영어)에는 다섯 기본값, 세트 C 점수, NED 옛 API 동결과 이전, 측광 적색이동을 분광으로 읽던 것의 수정, 앱 v2.60.2의 `models.json` 보정이 다른 날의 표본이라는 것, 알려진 한계(광학 밴드 없는 LS 행, 고위도 DR10 남쪽의 약 5 %)를 적었다. 새 시험 3개. ④ **측정**: 전체 시험 913개 통과(로컬). README `--check` 일치. 개요 PDF와 덱 PPTX는 다시 만들어도 같은 바이트다. 2.64.0 행의 "시험 909 통과"는 Codex 수정 전의 수다. 병합한 판(c29b68c)의 전체 시험은 910개이고 모두 통과한다(병합된 행은 고치지 않는다). ⑤ **번호**: 이 기록이 2.64.1이 되어 대기 중인 과제 로·모는 2.64.2·2.64.3이 된다. |
| 2.64.0 | 2026-12-01 | #128 | **사용자가 승인한 묶음: 기본값 다섯 가지를 바꾼다**(MINOR: 결과가 바뀐다. 보고서 `WORK_REPORT_2026-12-01_bundle.md`). ① **무엇**: `V2_POSERR_UNITS=fixed`(VizieR 열 메타데이터가 NVSS s·VLASS deg 확인), `V2_ASSOC_AMBIG=same,nearest`, `V2_LOWLAT_QSO=surveys2,lit_keep`(결정표 10행), `V2_SPEC_Z=ned,warnings`(NED 기법 S·품질 확실, SDSS `zwarning==0`, DESI `ZWARN==0`; `simbad`는 품질 미확인이라 제외), astroquery 상한 `<0.4.13`(NED N36.1). ② **되돌리기**: 변수가 없으면 새 기본값, 예전 동작은 `legacy`·`none`·`off`·`legacy`(여러 낱말 스위치는 빈 값도 예전 동작: 빈 값으로 "끔"을 넘기는 기존 도구의 결과를 지키기 위해). 네 변수를 예전 값으로 주면(`benchmark/run_info.py` `PRE_2_64`) 저장된 원자료 두 곳에서 2.63.0과 출력이 바이트 단위로 같다. ③ **측정 도구**: `faint_cost.py`는 모든 변형 밑에 `PRE_2_64`를 깔고 `bundle_2_64`·`bundle_2_64_alllat` 변형을 더했다. 세트 B A/B에 `pre264` 변형. ④ **미리 본 변화**(COSMOS 2′·NGC 4522, |b| > 20°): 1차 라벨 2 / 0, 객체 1,146→1,137 / 673→665(`same,nearest`의 조각 합침), 출력에 `lowlat_qso_hold`·`ambiguity_resolution` 열. ⑤ **함께 켠 측정(작업 #79, 같은 원자료로 팔을 짝지음; 보고서 §5)**: 개별 측정과 어긋나는 상호작용 없음. 실사용 3곳: cosmos 1차 라벨 49개(NED 새 답 60·same,nearest 10이 설명), 상호작용 0. 깊은 COSMOS 26: 위도 한계 해제 시 1차 라벨 199/252,780(결정표 세 스위치 행과 같음), 1형 AGN 잃음 0/123, AllWISE `right_object` +14·GALEX +29(우연 연결 +0.01/+0.12 %p), `exists_both_near` 시험 깨뜨림 1/고침 0. 저위도(결정표 원자료): base가 결정표 base와, 묶음이 "fixed + same,nearest + surveys2" 행과 같음(확인 95→96/143, 159→74 deg⁻²; 보정 86→89/150, 144→79 deg⁻²), 분광 QSO 막힘 0/32. 세트 B A/B: 99.067→99.008 %(고침 1/깨뜨림 3, McNemar p = 0.625). 측정 중 두 비교 도구를 고쳤다(같은 위치 천체의 짝짓기, 분광 QSO의 id 짝짓기). 세트 C(#80)는 이 행에 덧붙인다. 시험 909 통과. |
| 2.63.0 | 2026-12-01 | #127 | **Legacy Surveys DR9 North에서 Data Lab TAP이 실패하면 viewer 카탈로그를 대체 경로로 쓴다(작업 #74)**(MINOR: TAP이 답하면 출력은 같고, 장애 때 "북쪽 LS 없음"이 "viewer 행"이 된다. 보고서 `WORK_REPORT_2026-12-01_lsnorth.md`, 측정 `benchmark/ls_viewer_check/north_fallback_2026-12-01/`). ① **왜**: 남쪽 hedge(2.57.0)만 있어서, 북쪽(Dec ≥ 32.375°, b > 0)은 TAP 장애 때 LS가 통째로 빠졌다(2026-11-30 필드 검증 RA 245/Dec 43 실패). ② **무엇**: `viewer_fallback_usable` 원뿔에서는 viewer를 hedge와 같은 때 시작하되, TAP 시도가 실패한 뒤에만 그 행을 쓴다(느리지만 답하는 TAP이 이김). 대체 행은 `legacy_query_status=viewer_fallback_dr9north`(하루 캐시)로 표시하고, DR9 North 행의 i 밴드는 NaN으로 둔다(BASS/MzLS에 i 없음, Dey+2019). 북쪽 큰 원뿔의 재시도 예산은 hedge와 같다. ③ **측정**: 진단 실행 46538264594에서 북쪽 5곳·남쪽 hedge 4곳 모두 TAP 행과 viewer 행으로 분류한 결과가 모든 열에서 같았다(1차 라벨·연관 상대 변화 0, 위치 차이 ≤ 2.8e-10″, ra/dec float64, ra_ivar/dec_ivar float32 반올림뿐). 남쪽 hedge의 반올림 가설(검토 세션)도 기각했고 기본 동작의 결함은 없다. 첫 실행 46525109889의 `n_150p50` 1차 라벨 5개 변화는, 장애 뒤 TAP만으로 다시 받은 응답 쪽에서 왔다(진단 실행의 같은 원뿔은 변화 0이고 출력된 열 차이는 같음 → 가장 유력한 원인은 위치 오차 열이 빠진 응답, 소거법 추론). 이제 워크플로가 한쪽에만 있는 열을 출력한다. 시험: 대체 경로 7개 추가, 북쪽 큰 원뿔 예산 단언 갱신. ④ **Codex 검토(f39ad4b)에서 고친 것**(보고서 §6): (a) 대체 행으로 끝난 검색을 `catalog_coverage.ALTERNATIVE`에 축소된 대체 원천으로 등록했다(잃는 것: DR9 North 행의 i 밴드, Data Lab의 fracflux). 전에는 `complete`로 보고되어 `--retry-failed all`로도 Data Lab에 다시 물을 수 없었다. (b) 실패한 시도가 viewer를 시도 예산(80초)만큼 기다리던 것을 없앴다. 재시도 예산 90초 안에서 다시 살아난 TAP이 버려질 수 있었다. 다음 시도는 2초 뒤 시작하고, 그 시도 중 온 viewer 답은 시도가 `hedge_delay_s` 동안 답하지 않았을 때만 쓴다. 새 시험 3개(고치기 전 코드에서 실패). 저장된 원자료 2곳의 기본 출력은 바이트 단위로 같다. |
| 2.62.32 | 2026-12-01 | #126 | **먼지 값 수집기 `irsa_dust`: 원뿔당 IRSA DUST 요청 1회로 얻은 원뿔 중심의 SFD98 E(B−V)를 `std_ebv`의 마지막 출처로 쓰는 새 스위치 `V2_DUST=irsa`(기본 꺼짐)**(PATCH: 스위치가 꺼져 있으면 아무것도 요청하지 않고 열도 더하지 않아 기본 출력은 바이트 단위로 같다. 실사용 세 영역(NGC 4522 2′ 603개, COSMOS 2′ 3,570개, 은하면 1′ 597개)의 다섯 표 15개 파일이 같고 시험 895개가 모두 통과한다(새 시험 8개; 시험 실행 891개 통과, 나머지 4개는 CI 목록 표기). 보고서 `WORK_REPORT_2026-11-30k.md`, 측정 `benchmark/giants/results_2026-11-30_dust/README.md`). ① **무엇**: `Get_data/irsa_dust.py`(요청 1회, `throttle` 3–5초, `archive_cache`, 실패는 두 번 시도 뒤 예외 → 컨트롤러가 기억, 값 없음), `Preprocess/dust.py`(스위치 읽기, 원뿔 값), `controller.OPTIONAL`(기본 `COLLECTORS` 목록에는 넣지 않음; `V2_SKIP_COLLECTORS=blind`가 끄지 않음), 1단계가 `irsa_dust_*.csv`를 건너뜀, 2단계가 모든 천체에 `irsa_dust__ebv_sfd`를 붙임, `units.harmonize`가 `std_ebv`를 LS `mw_transmission_g` → GALEX E(B−V) → IRSA 원뿔 중심 순으로 채우고 열 `std_ebv_source`에 출처를 적음(스위치가 켜졌을 때만). ② **왜**: 거성 색 경로의 |b| ≥ 10° 가드와 별 색 보정은 LS·GALEX 행이 없는 천체(고위도 보정 원뿔에서 팔 A 18.9 %, 팔 B 12.1 %; COSMOS 74 %)에서 `std_ebv`가 비어 있다. 저장소 안 지도(12.6 MB, 해상도 손실) 대신 서비스를 원뿔당 한 번 부른다. IRSA `refPixelValueSFD`는 LS `ebv`와 같은 양(40개 위치 비 중앙값 1.0007, 최대 편차 3.8 %); SF11(`refPixelValueSandF`, 약 0.86배)은 쓰지 않는다. ③ **측정**: 켰을 때 NGC 4522·COSMOS는 1차·하위 분류 변화 0(`std_ebv` 빈 천체 184 / 2,654개를 채움), **은하면(E(B−V) 2.12)은 1차 변화 0, 별 428개 중 130개의 하위 분류가 바뀐다**: 별의 97 %에 SFD98 전체 기둥이 적용되고, 규칙이 바뀐 83개의 (BP−RP)0는 전부 −0.27 이하이며, GSP-Phot 소광이 있는 68개 중 51 %에서 SFD 값이 GSP-Phot의 1.5배를 넘는다(과보정 단서; 정답은 없음). `V2_GIANT_EVIDENCE=teff_colour_guarded`와 함께 켜면 은하면에서 붉은 거성 판정이 하나 늘고(OBJ000006) 나머지는 0. 수집기 3.9–4.9초, 요청 +1회/원뿔, 캐시 적중 0.0초, 은하면 `collect` 단계 기본 106.2초 대 켬 108.8초(변동 안). 저위도 보호(|b| 문턱·시차 없는 별 제외)는 정하지 않았다: 계획 세션·사용자 결정.) **병합 전 검토**: 분류에 들어가는 것은 기준 화소의 점 값(`refPixelValueSFD`)뿐이다. `regSize` 2° 상자의 평균·표준편차는 원자료의 정보 열로만 남는다(`dust.cone_value`는 `ebv_sfd`만 읽음). 스위치 설명·Get_data README·ALGORITHM에 저위도(|b| < 10°) 과보정 주의를 적었다. 기본 출력은 바이트 동일(원뿔 2개 재확인), 시험 891 통과. **Codex 검토**: 원뿔 중심의 먼지 값을 캐시된 더 큰 원뿔이 중심이 다른 원뿔에 주던 것(10′ 캐시가 8′ 떨어진 1′ 원뿔에 답함: 지도 분해능 6.1′ 밖) → 수집기 속성 `CACHE_SAME_CENTRE`로 같은 중심의 캐시만 쓰고 다른 중심은 다시 묻는다(다른 수집기는 그대로). |
| 2.62.31 | 2026-12-01 | #125 | **r 없는 LS DR10 행의 거짓 QSO 라벨: 원인은 r에 달린 두 사전이 꺼지는 것과 `r_mag` 사슬의 PS1 결측 부호 결함이고, 새 스위치 `V2_LS_BANDS=prior_zr,rchain_clean`이 사전 등록한 세 번째 표본에서 R0–R5를 모두 통과했다**(PATCH: 새 토큰 `rchain_clean`, `prior_zr`, `hold_rless`, `hold_rless_ls`는 모두 꺼짐이고 기본 출력은 바이트 단위로 같다(원뿔 2개 확인, 시험 883개 통과). 보고서 `WORK_REPORT_2026-11-30j.md`, 해부와 보정 `benchmark/lowlat_qso/results_2026-11-30_rless_cause/README.md`, 세 번째 표본 `benchmark/lowlat_qso/rless_third/results/README.md`, 사전 등록 `PREREG_RLESS_VARIANTS`·`PREREG_RLESS_THIRD`). ① **해부(터+고 240개 원뿔)**: 팔 A 기본 QSO 라벨 7,837개는 100 %가 증거 융합의 결정이고 증거만으로도 QSO가 1위이며, 라벨을 지우는 **QSO 등급 사전과 어두운 별·은하 계수 사전이 둘 다 r에 달려 있어 r이 없으면 꺼진다(97.1 %)**. LS REX·z 22.0–22.7 천체는 r이 있으면 98 %가 GALAXY, 없으면 2 %(STAR 62 %, QSO 14 %). 후보 `knn_imaged,prior_z_qso`는 QSO 사전만 켜 이 천체들을 STAR로 보냈다. **코드 결함**: `qso_options.r_mag` 사슬이 PS1 `rMeanPSFMag = −999`(Flewelling+2020 §VII.8)를 등급으로 읽어 뒤 후보(Gaia G, z 대용)를 막고(후보 잔여 라벨 1,439개 중 699개), SDSS 열 이름 `sdss_dr18_photoobj__r`은 어느 표에도 없다. R4b: 대조 브릭에서 후보가 지운 46개는 r이 관측된 천체 0개(브릭 안 r 노출 구멍), W1−W2는 Vega로 보면 절반(22개)이 Stern 초과(AB/Vega 혼동 정정). ② **변형**: `rchain_clean`(사슬을 문서대로), `prior_zr`(r 대신 z·i·g + 대조 브릭 r − 밴드 색 오프셋), 단순 처방 `hold_rless`(`_ls`)(r 측정이 없으면 QSO 라벨 보류; 분광·NED/SIMBAD 예외). 보정 14변형: A1–A3은 `pzr_rc`, `ki_pzr_rc`, `kr_pzr_rc`, `pz_rc` 등 9개가 통과, A4(은하 구성)는 어느 것도 두 표본에서 못 지켜 사전 등록한 대체 규칙으로 `pzr_rc`를 골랐다. **세 번째 표본(새 브릭 60 + 60, 시드 20261130; 사전 등록 4b3286e, 선택 2ad4ea7): `pzr_rc` 팔 A 218 deg⁻²(기본 4,408, 후보 683), r 관측 천체 116,433개 변화 0, 같은 하늘 REX의 GALAXY 92 / 96 %(r 있는 쪽 97 / 98 %): R0–R5 통과; 후보는 R2·R3·R5, `hold`·`hold_ls`는 R5 실패.** 대조 팔 QSO 라벨 340개 중 56개(16.5 %)를 잃고(r 없는 LS 행; `hold`는 LS 행 없는 27개 더) 지워진 팔 A 라벨 4,205개 중 4,125개가 GALAXY로 간다. 예측 채점: 해부 7/11, 변형 8/12, 추가문 5/6, 세 번째 표본 9/9. ③ **정정·발견**: 변형 라벨을 (ra, dec) 반올림 키로 맞춘 도구 오류(터 13개, 고 18개; 판정 불변; 검토 세션이 같은 시기 `variant_labels`로 고침), W1−W2 AB/Vega 혼동(이 도구의 첫 표와 `dissect_ls_cones.py`의 `w12_bin`), **`ls_r_mag`는 S/N ≥ 3 r에서만 정의돼 정상 하늘의 QSO 라벨 42 %(369/880)가 등급 사전을 못 받는다**(탐색: 적용하면 대조 QSO 라벨 −41 %, 변형 아님). `surveys2`와는 저위도 14개 원뿔에서 서로 보완(`pzr_rc`가 지우는 72개 중 43개를 `surveys2`도 지운다). ④ **한계**: 정답이 없다(밀도 상한과 같은 하늘 집단의 일관성); 보정 표본이 선택에 두 번 쓰였다(적응적); `pzr_rc`가 지운 라벨 중 진짜 퀘이사 수는 모른다; z 없는 행은 밀도 문턱에 세어지지 않는다. 기본값은 바꾸지 않았다(채택은 계획 세션과 사용자). 원자료 별도 커밋 `a5db0cf`(터·고 `ce30103`). **병합 전 검토(Codex)**: ① `prior_zr`의 r 대체값(소광 보정 등급)을 관측 등급으로 만든 어두운 별·은하 계수 사전에 그대로 넣던 것 → A_r을 다시 더함(QSO 사전은 보정 등급 그대로). ② 목록 없이 매기는 결정이 분광·문헌 면제(`hold_rless`, `V2_LOWLAT_QSO=spectro_keep/lit_keep`) 뒤의 보류 마스크를 써서 목록에 기댄 QSO가 INFERRED로 보이던 것 → 면제 전 보류를 씀. 둘 다 기본 출력 그대로(원뿔 2개 바이트 동일), 시험 883 통과. `pzr_rc`의 세 번째 표본 판정은 ①이전 코드로 잰 것이라 기본값으로 올리기 전에 다시 잰다. |
| 2.62.30 | 2026-11-30 | #124 | **분광 적색이동 판정을 한 곳으로 모으고(`Preprocess/spec_z.py`) 스위치 `V2_SPEC_Z` 뒤에 고침 세 가지를 둔다. 기본값은 그대로**(PATCH: 스위치가 비면 옛 코드가 돌아 출력이 바이트 단위로 같다. 보고서 `WORK_REPORT_2026-11-30_specz.md`, 표 `benchmark/ned_pin_compare/spec_z_*.csv`). ① **결함**(2.62.29 확인): units `std_z_spec`, subclass `spectroscopic_z`, host_groups는 NED 표시에 PHOT/PZ 글자가 없으면 분광으로 읽었다. NED 표시는 "technique (1 character) and method (2 characters) ... quality (1 character)"(About NED)라 PUN(측광)도 분광이 됐다. COSMOS에서 NED 출처 `std_z_spec` 1,082개 중 740개가 P였다. ② **전수 조사**: host_groups가 NED 측광 z와 SIMBAD z(방법 모름)로 1500 km/s 구성원 시험과 숙주 z를 정했다. SDSS `zwarning`/DESI `ZWARN` 경고 붙은 z가 확인 없이 분광 z로 들어갔다. 숙주 상속은 z만 복사하고 경고 열을 빠뜨렸다. ③ **고침**(쉼표로 고름): `ned` = NED 기법 S이고 품질 `?` 아님. `warnings` = SDSS ZWARNING = 0, DESI ZWARN = 0. DESI 원문: EDR "Most analyses should require ZWARN==0 ... which implicitly include the requirement that DELTACHI2 > 9". 종류별 기준(BGS Δχ²>40, LRG >15, ELG [OII] 식, QSO QuasarNET/MgII)은 표적 비트·[OII] S/N이 수집 열에 없어 적용할 수 없으므로 하나의 Δχ² 문턱은 두지 않았다. `simbad` = host_groups에서 SIMBAD z 제외. `secure` = 셋 다. run_info에 실제 판정이 남는다. ④ **측정**(실사용 3개 영역, 1,956개): 결함 수정만(`ned`)이면 1차 라벨 0, 하위 분류 330(328개는 측광 z로 붙던 "Spectroscopic z"가 빠짐; 출처 표시 P 472·U 8), COSMOS `std_z_spec` 1,118 → 353. `ned,warnings`·`secure`는 하위 분류 331(DESI 경고 z 3개 추가). 수정 뒤 N36.1 내용 차이: 1차 라벨 5·출처 4 그대로, 하위 분류 131 → 44–45. 세트 C 블라인드에는 보이지 않는다(분광·문헌 목록 제외). ⑤ SIMBAD `rvz_nature`/`rvz_qual` 확인은 CDS 404·Harvard 504로 못 했다(탐침 `v2_simbad_rvz_probe.yml`). 2.64.0 기본값 제안은 `ned,warnings`. 시험: 로컬 879 통과(새 9) |
| 2.62.29 | 2026-11-30 | #123 | **의존성 상한을 한 파일로 모으고(`v2/constraints.txt` + `PIP_CONSTRAINT`) 주간 최신 판 카나리아를 둔다. NED 고정 해제 전 측정과 NED 적색이동 표시 코드 원문**(PATCH: 지금 깔리는 판은 모두 상한 안이라 결과가 같고, NED 비교는 측정뿐이다. 절차 `DEPENDENCIES.md`, 보고서 `WORK_REPORT_2026-11-30_deps.md`, 표 `benchmark/ned_pin_compare/`). ① **상한**: 패키지 10개(astroquery `<0.4.12` 유지, 나머지는 2026-11-30 CI 확인 판 바로 위 minor, requests는 `<3`)를 `v2/constraints.txt` 한 곳에 둔다. 워크플로 79개가 워크플로 수준 `PIP_CONSTRAINT`로 읽고, `app/requirements.txt`는 `-c ../constraints.txt`로 읽는다. 줄 안의 astroquery 고정 13곳은 지웠다. 왜: 0.4.12가 나온 날 시험 4개가 깨졌고, 고정이 14곳에 흩어져 있었으며, 다른 패키지에는 상한이 없었다. 잠금 파일은 워크플로마다 설치 묶음이 달라 버렸다(2.62.28 비용 표). ② **카나리아** `dependency-canary.yml`: 수요일 05:37 UTC(월요일 교차 검증·스모크와 겹치지 않음). 상한 없이 최신 판을 깔고 다음을 한다: 상한을 넘은 판 나열, CLAUDE.md 단위 시험(건너뜀 = 실패), NED·AllWISE NGC 4522 원뿔. 깨지면 그 판을 상한에 넣는 PATCH → 코드 수정 → 상한 상향(PATCH, 결과가 바뀌면 MINOR). ③ **강제 시험** `test_dependency_constraints.py`(11개): pip로 까는 작업 107개마다 `PIP_CONSTRAINT`와 루트 checkout이 먼저 있는지, 줄 안에 상한이 없는지(`==` 핀은 상한 안), 예외 5개와 그 이유. ④ **NED 고정 해제 전 측정**(`v2_ned_pin_compare.yml`): 같은 원자료(연습 영역 3곳)에서 NED 파일만 N36.1 답으로 바꿔 분류했다. 1,956개 전부 1:1로 짝지었고 바뀐 천체는 188개다. 주 라벨 5개(STAR → GALAXY; 분광 z 3.90, 2.30인 2개는 개선, 3개는 NED 유형과 측광 z뿐), 출처 4개, 하위 분류 131개, 꼬리표 174개, 조각 수 26개가 바뀌었다. "Spectroscopic z" 값이 바뀐 108개 중 양쪽 모두 분광(S)인 것은 7개뿐이다. **세트 C 블라인드 채점은 `ned_*`를 빼고 분류하므로 NED 변화가 세트 C에 보이지 않는다.** ⑤ **표시 코드 원문**(About NED): 첫 글자가 기법이다(S SPEC, **P PHOT "a photometric redshift estimate"**, M MOD, L MULT, I INFD, U UNK). PUN·PSE는 측광, UUN은 불명이다. 그런데 `units.std_z_spec`과 `subclass.spectroscopic_z`는 `PHOT`/`PZ` 글자만 걸러서, cosmos에서 NED 출처 `std_z_spec` 1,082개 중 740개(68 %)가 측광 z다. 수정은 작업 세션에 넘긴다. 제안 순서는 결함 수정 → 비교 재실행 → 고정 해제 MINOR다. 측정: 로컬 전체 시험 870 통과, CI 목록 874개 모두 실행; 파일이 바뀐 워크플로 27개를 상한 아래에서 실행(PR에 결과). |
| 2.62.28 | 2026-11-30 | #122 | **NED N36.1 API 대응 준비(astroquery 0.4.12에서도 NED 수집기가 옳게 돈다)와 원자료를 `validation-data`로 옮기는 워크플로**(PATCH: astroquery `<0.4.12` 고정은 그대로라 분류 결과가 같다. 보고서 `WORK_REPORT_2026-11-30_ned.md`). ① **NED 원문**(탐침이 Actions에서 읽은 NED History 페이지): "Legacy NED URLs (e.g., /cgi-bin/objsearch) used as "web APIs" are now deprecated, and as of January 2026 the database contents they access is no longer being updated". → 지금 파이프라인과 배포 앱 v2.60.2의 NED 근거는 1월에 멈춘 자료다(0.4.11이 `cgi-bin/objsearch`를 부름). ② **0.4.12 대응**(`Get_data/ned.py`): 고정 소수점 보정을 `LON`/`LAT`(단위 글자 `h`/`d`)에도 쓴다. 0.4.12도 Dec 0을 `4.8e-07d`로 보내는데 실제 요청에 `0.00000048d`가 들어간 것을 확인했다. N36.1 열(`Dec`, `Phys Type`, `Redshift (z)`, `cz`, `z flag`, 개수 열 `Redshift` 등)을 옛 이름으로 바꾼다(1회차는 모든 원뿔에서 `KeyError('DEC')`). 옛 `Type`의 띠별 검출(IrS, VisS, UvS, XrayS, RadioS, SmmS)을 빈 `Phys Type`과 `EM Region`에서 다시 만들고, N36.1의 원래 값은 `Phys Type`에 남긴다(3회차 교차표, 6개 원뿔에서 이름으로 맞춘 2,519개). ③ **탐침** `v2_ned_api_probe.yml`(0.4.11 대 0.4.12, 같은 원뿔 6개, 커밋 없음): 행 205/206, 1,635/1,713, 95/95, 266/266, 192/192, 140/140, 원뿔 밖 0. 적색이동 표시는 같은 체계다. 1월 이후 내용 갱신(옛 VisS·IrS 약 210개가 이제 G, COSMOS 새 천체 88개) 때문에 고정 해제는 결과를 바꾼다 → 실사용 영역 비교 뒤 MINOR로 낸다. ④ **`transfer-raw-to-validation-data.yml`**(검토 세션 결정): workflow_dispatch 전용. 입력은 40자 SHA와 과제 이름뿐이고, `v2/benchmark/_raw_transfer/<과제>/`만 꺼낸다. 모든 파일을 README·SHA256SUMS의 SHA-256과 상대 경로 그대로 대조해 다르거나 없거나 100 MB 이상이면 멈추고, 다시 옮기면 과제 폴더를 통째로 바꾼다(Codex 검토). `validation-data:raw_archive/<과제>/`에 `push_with_retry.sh`로 커밋한다. ⑤ **검토 거리**: 잠금 파일은 제약 파일 하나와 주간 최신 판 실행을 권한다(보고서 5절). NED 적색이동 표시를 "PHOT/PZ가 없으면 분광"으로 읽는 것은 실제 표시(PUN 등)와 맞지 않을 수 있다. 문서 확인 전이라 고치지 않았다(보고서 6절). 시험: NED 중심, 단위 글자, N36.1 열, 띠 유형, VizieR 파서가 0.4.11과 0.4.12에서 모두 통과한다. |
| 2.62.27 | 2026-11-30 | #121 | **r이 없는 LS DR10 브릭의 QSO 라벨 밀도 확인(사전 등록 수집 전 커밋 c7807dd): 기본의 거짓 라벨은 문헌의 15배로 강하게 지지되지만 후보 `knn_imaged,prior_z_qso`는 문턱을 통과하지 못했다**(PATCH: 측정 도구와 결과뿐, 분류 코드·기본값 그대로. 보고서 `WORK_REPORT_2026-11-30i.md`, 결과 `benchmark/lowlat_qso/rless_density/results/README.md`, 사전 등록 `PREREG_RLESS_DENSITY_2026-11-30.md`). ① **무엇**: 터와 겹치지 않는 새 r 없는 브릭 60개(시드 7271828)와 가장 가까운 r 있는 짝 60개, 4′ 블라인드 원뿔을 한 번 수집·분류(기본, 후보)해 디레디드 LS z < 22.7(r < 23에 해당)인 QSO 라벨의 면밀도를 문헌 304 deg⁻²(Palanque-Delabrouille+2016 §6)와 대조 팔에 견줬다. ② **결과**: 기본 팔 A 4,704 deg⁻²(문헌의 15배, 대조 277의 17배) → 후보 803(문헌의 2.6배, 대조의 2.9배); 대조에서 후보가 바꾼 독립 천체 59개(0.046 %), QSO 라벨 32개(7.1 %) 손실. R0·R1·R4a 통과, **R2·R3·R4b 실패**. 후보 밀도가 터 표본(487)과 이번(803)에서 안정적이지 않다. PS1이 없는 Dec < −30° 브릭 6개에서는 5,348 → 370. 남는 라벨은 확장 천체(REX 53 %)다. W1−W2는 검토 때 정정했다: AB 0.11은 Vega 0.75이고 대조 1.02보다 낮지만 45 %가 Stern ≥ 0.8을 넘는다. 예측 8개 중 3개 맞음. ③ **한계**: 밀도 상한은 통계; 문헌 값은 모형 예측이고 r − z 0.3은 분류기의 라벨 색; 대조 짝 간격 중앙값 2.0°; 수집 중 디스크 가득 참으로 105/120에서 중단 후 같은 규칙으로 재개. 기본값은 바꾸지 않았다. ⑥ **검토(Codex P2)**: 도구 `rless_confirm.py`를 고쳤다. 규칙은 반올림 전 밀도로 판정하고, 기본과 변형의 천체는 `object_id`로 맞춘다(같은 위치의 두 천체 42쌍이 라벨을 나눠 갖던 것). 이 판정에 준 영향: R4b 0, R4a 4개. 판정은 그대로다. W1−W2의 AB와 Vega를 결과 README의 정정 절에 적었다. |
| 2.62.26 | 2026-11-30 | #120 | **거성 변형 `teff_colour_guarded`의 순도와 먼지 지도: 변형은 G < 16에서만 작동하고 순도 약 92 %, E(B−V)가 있으면 가드가 필요 없다(정답 목록 97.4 %, 탐색 수치); 권장 먼지 출처는 IRSA 원뿔당 1회**(PATCH: 측정 도구(`purity_populations.py`)와 결과·문헌뿐이고 분류 코드·기본값은 그대로다. **예측을 측정 전에 커밋하지 못했고 정답 목록을 이 변형으로 두 번째 썼다. 그래서 순도 약 92 %와 정답 목록 97.4 %는 탐색 수치이고, METRICS 4절 규칙 10의 확인이 아니다**(검토 세션 요청). 보고서 `WORK_REPORT_2026-11-30h.md`, 결과 `benchmark/giants/results_2026-11-30/README_heo.md`). ① **순도**: Gaia 대응이 있는 29,447개(고위도 24, r 없는 브릭 120, 저위도 LS 34, COSMOS 9개 원뿔)에서 변형이 새로 부른 거성 51개 모두 G < 16(기본 253개의 약 20 % 추가), G ≥ 16은 0개(Teff 없는 별이 많지만 시차가 나빠 광도 계급 III가 안 나옴). Teff를 지우고 색으로 다시 부르게 한 시험에서 색 단계가 측정 Teff와 96.1 %(222/231) 일치하고 어긋난 9개는 모두 Teff 5,502–5,630 K; 광도 계급 III 정밀도 95.9 %와 곱해 순도 ≈ 92 %(독립 가정, 정답 아님). ② **가드 해제**: |b| < 10° 보정 표본 RG 1,896개에서 가드는 이득을 전부 포기하고, E(B−V)가 있으면 +255개(13 %p)에 왜성 오염 +1개. 정답 목록 두 번째 사용(E(B−V) 453개를 IRSA에서 받아 넣음): `RED_GIANT` 92.1 % → 97.4 %(RGB 99.0, AGB 96.0), 잃은 천체 0, `RGB`/`AGB` 라벨 0, 기본 라벨 변화 0. ③ **먼지 지도**: `std_ebv`는 LS `ebv`와 같은 SFD98 E(B−V)(IRSA 값과 같은 정의). 지도 구조 함수(같은 시야 별 쌍): 3–7′ 분리 상대 차이 중앙값 3–5 %, rms 8–12 %. Edenhofer 2023 3차원 지도 `mean_and_std_healpix.fits` 3.25 GB(저장소 안 불가). HEALPix NSIDE 512 12.6 MB는 선택지이나 만들지 않았다. ④ **한계**: 순도는 정답이 아니라 측정 Teff 일치 × 기존 정밀도; 집단에 |b| < 10° 별 없음; 3차원 지도 효과와 SFD98 불확도는 확인 못 함; 기본값은 바꾸지 않았다(채택은 계획 세션과 사용자). |
| 2.62.25 | 2026-11-30 | #119 | **r이 없는 LS DR10 브릭의 분광 정답으로 후보 `knn_imaged,prior_z_qso` 확인(사전 등록 수집 전 커밋 6474a51): 후보는 분광 천체 1,007개 중 하나도 바꾸지 않아 확인도 반증도 못 한다**(PATCH: 측정 도구(`rless_confirm.py`)와 결과뿐이고 분류 코드·기본값은 그대로다. 보고서 `WORK_REPORT_2026-11-30g.md`, 사전 등록 `benchmark/lowlat_qso/PREREG_RLESS_CONFIRM_2026-11-30.md`, 결과 `benchmark/lowlat_qso/rless_confirm/results/README.md`). ① **무엇**: |b| > 20°에서 r이 없는 DR10 브릭 60개(DESI DR1 타일 안; 패턴 giz 32, z 14, gz 7, iz 7)와 가장 가까운 r 있는 짝 60개, 브릭 중심 4′ 원뿔 120개를 블라인드로 한 번 수집(분광 수집기 끔)하고 DESI/SDSS/LAMOST 분광을 정답으로만 써서 기본과 후보를 쌍으로 채점했다(클래스당 상한 60, 팔 B는 팔 A와 같은 수, 시드 20261130). ② **결과**: 연결된 분광 천체 1,007개(팔 A 256, 팔 B 751)에서 후보가 바꾼 1차 라벨 0개: 정확도 0.927(A)·0.960(B)가 기본과 같고 McNemar b = c = 0. 팔 A의 분광 QSO는 10개(사전 등록 최소 30)라 "결론 못 냄"; 채택 기준 (ii) 정밀도 상승 ✗(3/3), (iv) 대조 팔에서 바뀐 천체 ≤ 1 ✗(모든 독립 천체 42개, 정답 표본 0). 후보가 닿는 분광 QSO는 1개(세트 B 검정력 규칙 < 30 → 확인 불가). 예측 T1, T3, T4, T7 틀림. 팔 A 분광 QSO 10개 중 기본·후보 모두 3개만 QSO로 부름(팔 B는 8개). ③ **탐색(사전 등록 아님)**: 후보는 분광이 없는 어두운 천체에서 작동한다: 팔 A 85,289개 독립 천체 중 6,093개가 바뀌고 QSO 라벨 3,051 → 582(짝지은 천체); 대조 팔 428 → 414. 면밀도는 짝짓지 않은 모든 독립 천체(85,334개, QSO 라벨 3,054 → 584)로 3,645 → 697 deg⁻², 대조 팔 511 → 494 deg⁻²(두 셈의 차이는 검토 때 결과 README 3절에 적음). 기본 QSO 라벨의 76 %가 z > 21.5인데 분광 천체는 256개 중 16개만 그만큼 어둡다. DESI QSO 표적은 r을 요구하므로(Chaussidon+2023) r이 없는 행의 분광 정답은 구조적으로 적다(추정; DR1 표적 문서로 확인 안 함). 후보 뒤에도 z 20–21.5의 QSO 라벨 비율은 대조 팔의 2–3배. 참고 변형: `knn_optical`은 r이 있는 팔 B에서도 167개를 바꾸고 QSO 74개를 잃는다. ④ **한계**: 분광 QSO 10개, 분광이 밝음, 119/120 원뿔이 Gaia DR3 VizieR 복사본으로 돌았다(두 팔 같음). 기본값은 바꾸지 않았다(채택은 계획 세션 결정). ⑤ **검토 세션 정정 반영**: `ls_bands_variants.py tables`가 성분 행도 천체로 센 것을 고쳐 2.62.22 결과의 모든 표(보정·확인·마스크·고위도·COSMOS 1–9번)를 같은 분류 출력에서 다시 셌다 — 분모만 줄었고(보정 15,719 → 15,186, 확인 21,159 → 20,161, 마스크 5,813 → 5,643, 고위도 28,558 → 27,911, COSMOS 86,143 → 83,782), 보정·확인·마스크의 QSO 라벨 수와 바뀐 천체 수는 그대로(46 → 17, 51 → 15, 57 → 10), 고위도 171 → 170·113 → 112와 COSMOS 89 → 88에서 라벨이 하나씩 줄었다(`results_2026-11-30_ls_bands/README.md` 4.8절, `recount_old_vs_new.csv`). ⑥ **CI·앱 의존성(검토 때, 이 PR의 CI에서 드러남)**: astroquery 0.4.12(2026-11-30 배포)가 NED를 새 DBR 서비스로 옮기고(다른 주소·매개변수 `LON`/`LAT`, 답의 열은 확인 안 함) VizieR 파서를 클라이언트 메서드로 옮겨 `test_request_format.py`의 NED 중심 시험 3개와 `test_vizier_mirrors.py` 1개가 실패했다(로컬에서 0.4.12로 재현, 0.4.11에서는 853 통과). 수집기가 검증된 0.4.11에 머물도록 워크플로 62개의 `pip install`(76줄)과 `v2/app/requirements.txt`를 `astroquery<0.4.12`로 고정했다. NED 수집기를 0.4.12에서 네트워크로 확인한 뒤 고정을 푼다(다음 과제). 고정 커밋으로 돈 `v2_field_validation.yml`이 10-20 이후 빠진 scipy로 실패해 설치 줄에 더했다. |
| 2.62.24 | 2026-11-30 | #118 | **세트 B A/B(`V2_LS_BANDS=knn_imaged,prior_z_qso`, 예측 먼저 커밋): 사전 규칙으로 통과, 그러나 확인된 것은 "해 없음"뿐. 스모크 두 개 수리, 워크플로 83개 전수 점검, 열 개에 월요일 예약, 탐침 둘 처리**(PATCH: 기본 경로 코드는 그대로이고 분류 결과가 같다. 검토 세션 요청. 보고서 `WORK_REPORT_2026-11-30_setb_audit.md`). ① **세트 B A/B**(`benchmark/lowlat_qso/results_2026-11-30_ls_bands_setb/README.md`, 실행 46463114170, 78개 영역): 예측과 판정 규칙을 실행 전에 커밋했다(b9d4a855, `PREDICTIONS_LS_BANDS_SETB_2026-11-30.md`). 대응된 정답 3,428개에서 바뀐 라벨 0, 정확도 99.096 = 99.096 %, McNemar p = 1.0. `no_r_imaging` 268개: 정확도 98.134 %, QSO 정밀도 80.00 %로 그대로이고 잃은 참 QSO 0. P1, P2, P4, P5가 모두 맞아 사전 규칙의 판정은 '독립 확인 통과'다. 그러나 스위치가 닿은 정답 천체는 `knn_imaged` 47개(모두 `oc_m48`의 G 9–14 별, base에서 이미 맞음, 확률 이동 ≤ 4.1×10⁻⁵)뿐이고, `prior_z_qso`는 0개다(r 등급이 없는 26개 중 24개는 Gaia G가 있고 2개는 z도 없다). 그래서 확인된 것은 '해 없음'이고 이득(저위도 가짜 QSO 감소)은 확인되지 않았다. 기본값 후보로 올리지 않을 것을 권한다. 검정력 규칙이 집단 크기만 세고 닿는 천체를 세지 않은 설계의 잘못을 적었다. 사후 열 `probs_changed`, `qso_prior_changed`를 `ls_bands_ab_split.py`에 더했다. A/B 변형 `lsbki_pzq`(`experiment-ab-fields.yml`)를 더했고, `compare_ab_fields.py`의 `truth_probs`에 LS `flux_ivar_g/r/i/z`를 더했다. 속도: 단계 시간 합 6,291.5 → 6,293.3초(+0.03 %). ② **스모크 수리**: `v2_classifier_physical_smoke`(11-10부터 실패, numpy 설치 없음 → `pip install numpy pandas`), `v2_agb_catalog_smoke`(11-24부터 실패, Strasbourg 404 → `throttle.install()`로 미러 순환). 가지 실행 46474108623, 46474113696 성공. ③ **전수 점검**(`Classifier/validation/reproducibility/WORKFLOW_AUDIT_2026-11-30.md`): 83개 워크플로의 main 마지막 실행. main에서 실패한 것은 위 둘이다. 다시 돌려 실패한 것은 탐침 둘, 다시 돌려 성공한 것은 `evaluate-radio-xray-model`이다. 나머지 오래된 것은 수동 수집 도구다. ④ **월요일 예약**(검토 세션 결정): 경로 필터 스모크 일곱과 외부 요청 없는 셋(`evaluate-wd-hr-gates` 기본 경로, `test-classifier-routing`, `test-preprocess`). 교차검증(04:41 UTC) 뒤 04:47–05:23에 6분 간격으로 두어 같은 보관소에 한꺼번에 묻지 않게 했다. ⑤ **탐침**: `v2_sga_probe`는 `throttle.install()`로 고쳤다(46475408794 성공). `v2_desi_truth_probe`는 checkout이 없어 한 줄로 못 고치므로 폐기로 표시했다(이름·주석, push 트리거 뺌, 수동만, 예약 없음). 시험 849개 통과, CI 목록 853 = 853. |
| 2.62.23 | 2026-11-30 | #117 | **거성(RGB/AGB)이 `STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`로 남는 이유의 진단과 스위치 `V2_GIANT_EVIDENCE=teff_colour_guarded`(기본 꺼짐)**(PATCH: 기본 출력 불변 — 비어 있으면 2.62.22와 같은 동작(단위 시험, 거친 벤치마크 Gaia 행 8,782개 변화 0). 보고서 `WORK_REPORT_2026-11-30f.md`, 결과 `benchmark/giants/results_2026-11-30/`, 예측 `benchmark/giants/PREDICTIONS_GIANTS_2026-11-30.md`(진단은 측정 전, 변형 6dd3e13, 가림 보정 61f83b8), 문헌 `benchmark/giants/LITERATURE_GIANTS_2026-11-30.md`). ① **무엇**: `Classifier/axes/physical.py`의 토큰 `teff_colour`(가림 보정 없음)와 `teff_colour_guarded`(가림 보정된 색 또는 |b| ≥ 10°에서만): 광도 계급이 III인데 Teff가 없는 별의 Teff를 가림 보정된 (BP−RP)₀로 Mucciarelli+2021 식 1·표 1(거성 색 0.33–1.81, σ 83 K)에서 구해 같은 `Teff < 5500 K` 검사를 한다. 측정된 Teff는 바꾸지 않는다. 모르는 토큰은 오류. ② **진단**: 기준 `RED_GIANT` 212/453 = 46.8 %는 UNKNOWN 241개 중 229개(95 %)가 `NO_INPUT`: 검증 도구가 RGB·AGB 정답 천체에 시차·측광을 주지 않는다(검증 도구의 근거 범위). 같은 천체에 생산에 가까운 근거를 주면 358/453 = 79.0 %이고 남는 UNKNOWN 95개 중 82개(86 %)가 "CMD로 III인데 Teff 없음"(GSP-Phot이 정답 목록의 약 절반에만 있다). ③ **측정**(정답 목록과 겹치지 않는 보정 표본 APOGEE 7,943 + Suh 8,876, SHA-256 잠금): RG `RED_GIANT` 74.6 % → 87.3 %(가림 보정 없음, 오염: 색·밝기 맞춘 왜성 0.51 % → 1.54 %), 가드 있는 변형 81.6 %(오염 0.64 %), SFD E(B−V)를 붙이면 74.5 % → 86.7 %(오염 0.77 %); HOT_GIANT 0/27. 정답 목록 한 번(생산에 가까운 근거, 가드 있는 변형): `RED_GIANT` 79.0 % → 92.1 %(RGB 94.1, AGB 90.4), 잃은 천체 0, `RGB`/`AGB` 라벨 0. 예측 채점: 진단 D1, D2, D5, D6 틀림; 변형 V1, V2, V5, V7 틀림(V5는 좋은 쪽 오류). ④ **RGB/AGB는 가르지 않는다**: M_Ks의 AUC 0.665(조기 AGB 후보 정답의 약 24 %가 RGB), Gaia 측광·WISE로 가르는 문헌 없음 → `RED_GIANT` 유지. ⑤ **한계**: 가림 보정이 없는 |b| < 10° 거성(정답 목록의 5.3 %)은 이 길을 못 쓴다(먼지 수집기 필요); 보정은 밝은 APOGEE 거성; 위치 없는 누수 시험은 가드 변형에서 vacuous. 기본값은 바꾸지 않았다(채택은 계획 세션 결정). |
| 2.62.22 | 2026-11-30 | #116 | **광학 밴드가 빠진 Legacy Surveys 행: 스위치 `V2_LS_BANDS`(모두 기본 꺼짐)와 하늘 범위 지도·플럭스 0 전수·변형 측정**(PATCH: 기본 출력 불변 — 실사용 3개 영역(NGC 4522·COSMOS·은면, 2026-11-28 원자료)에서 main(2.62.21)과 새 코드의 1단계부터 분류까지 모든 출력이 바이트 단위로 같다(`pipeline_summary.csv`의 단계 초만 다름). 검토에서 고친 것: z-only 보류 행의 `unknown_reason` 새 문구가 스위치와 상관없이 기본 출력에 들어가 COSMOS 56개 천체의 글이 바뀌었으므로, 새 문구는 `zonly_independent`가 켜졌을 때만 쓴다. 기본 라벨 수는 보정 14개·마스크 5개에서 어의 값과 같고, 거친 벤치마크 1,991개는 변화 0이다. 작업 세션 가지의 과제 처(거성, `V2_GIANT_EVIDENCE`, `benchmark/giants/`) 파일은 이 판에 넣지 않았다(측정 전, 2.62.23 후보). Codex 검토로 고친 것 넷: 표본 패턴 표의 `other`(`none`을 두 번 뺌, 다시 만듦), 변형 표 도구가 부모에 묶인 성분도 세던 것(최상위만 세게 고침, **커밋된 변형 표는 고치기 전의 수**라 작업 세션이 다시 셀 것), `prior_z`·`prior_z_sg`의 다른 탐사 보호(후보 `prior_z_qso`는 해당 없음), 거친 벤치마크 도구의 예측 파일 이름. 보고서 `WORK_REPORT_2026-11-30e.md`, 결과 `benchmark/lowlat_qso/results_2026-11-30_ls_bands/`, 예측 `PREDICTIONS_LS_BANDS_2026-11-30.md`(측정 전 커밋 91f433d), 문헌 `LITERATURE_LS_BANDS_2026-11-30.md`). ① **무엇**: `Preprocess/ls_bands.py`의 토큰 7개 — `knn_optical`, `knn_imaged`, `knn_robserved`(색 kNN), `prior_z`, `prior_z_qso`, `prior_z_sg`(r이 관측되지 않았을 때 z 등급으로 등급 사전), `zonly_independent`(z만 LS 행을 독립 검출로 세지 않음). 모르는 토큰은 오류. ② **발견**: DR10 브릭 표로 읽은 하늘 지도(문서의 밴드별 면적과 일치): r이 없는 패턴은 DR10 남쪽 면적의 11.4 %이고 |b| > 45°에서도 5.1 %, z만은 1.0 %(|b| > 45° 0.013 %). 플럭스 0(`ivar` 0)을 측정값으로 쓰는 곳은 18곳 중 없고(파생 열은 NaN), 보호 장치가 중립으로 돌아가는 틈 네 개가 있다. 결함은 z-only만이 아니라 **r이 없는 행 전체**: 고위도 24개 원뿔에서 g i z 행(5.7 %)이 천체 1,000개당 QSO 라벨 44.5개, g r i z 행은 2.5개. 문헌에는 z−W1·W1−W2 두 색만으로 고른 퀘이사의 순도도, z/W1 등급 수 밀도 사전도 없다(읽은 범위). ③ **측정**(사전 규칙으로 보정 14개에서 고르고 확인 20개에서 한 번 확인): 단독 변형은 규칙을 통과하지 못하고, 통과한 쌍 4개 중 바뀐 천체가 가장 적은 **`knn_imaged,prior_z_qso`**(post hoc 타이브레이크)가 후보: 짝 마스크 `surveys2` 57 → 10, 보정 46 → 17, 확인 51 → 15, 표본 퀘이사 잃음 0/14와 1/21, 바뀐 천체 215 / 15,719와 295 / 21,159; 깊은 COSMOS 1–9번 86,143개와 거친 벤치마크 1,991개에서 0. `knn_optical`은 밴드가 다 있는 행도 바꿔 탈락. 예측 10개 중 L2, L3, L6 틀림. ④ **한계**: 고위도에는 정답이 없고, COSMOS 1–9번만, Chandra 재현율 미재측정, 보정 LS 원뿔 14개, `prior_z_qso`·`knn_robserved`는 post hoc 토큰, g i 행·W1 등급 사전은 못 다룸. 기본값은 바꾸지 않았다(채택은 계획 세션 결정). |
| 2.62.21 | 2026-11-30 | #115 | **64비트 정수 키는 실수를 거치지 않는다: 공용 검사 `benchmark/int_keys.py`를 WD 교차 매칭과 정답 표의 읽기·쓰기 경계에 건다**(PATCH: 커밋된 표 9개가 통과하고 WD HR-gates 평가 27개 행이 같다. 출력 불변. 검토 세션 제안. 보고서 `WORK_REPORT_2026-11-30_intkeys.md`). ① **무엇**: `int_keys.problems/check`. 키 이름(`source_id`, VizieR `Source`, `specobjid`, `bestobjid`, `objid`, `targetid`, `desi_targetid` 등, 대소문자 무시)의 열마다 다음을 본다. 정수형은 통과한다. 실수형은 모든 값이 2**53 이하의 정수일 때만 통과한다. 글자형은 `-?[0-9]+`만 통과한다. 그 밖은 거부한다. 어긋나면 `InexactKeyError`(ValueError 하위)를 내고, 어디서 읽었는지와 열을 알린다. 거는 곳: `collect_star_gaia`(VizieR 묶음 답, CDS XMatch 답, 묶음 캐시 블록, 정답 목록 읽기, 표 쓰기 직전), `wd_hr_gates_gaia.check`, `evaluate_wd_hr_gates`, `collect_catalog_truth.from_vizier_batch`, `frozen_split.key_strings`(2.62.15 규칙을 공용 규칙으로). `InexactKeyError`는 묶음을 반으로 나누는 '읽지 못한 답'에서 뺐다(크기는 원인이 아니다). ② **왜**: 배정밀도 실수의 가수는 53비트다. Gaia `source_id`(HEALPix 12단계 × 2**35 + …), SDSS `specobjid`(plate·fiber·MJD·run2d를 채운 값), DESI `TARGETID`는 2**53보다 큰 64비트 정수다. 그래서 실수를 거치면 다른 키가 된다. 2.62.15(DESI targetid 4,199/4,795)와 2.62.20(다중 위치 plain 답의 `source_id` 2679476512239443328 → 2.6794765122394435e+18) 두 번 일어났다. 검토 세션이 WD 교차 매칭과 정답 표에 공용 검사를 제안했다. 경계마다 거는 이유: 쓰기 직전에만 보면 깨진 블록이 캐시와 병합을 거친 뒤 엉뚱한 곳에서 멈춘다. ③ **측정**: 커밋된 정답·교차 매칭 표 9개가 모두 정수형 키로 통과한다. WD 기본 경로 `check` OK, 평가가 커밋된 `wd_hr_gates.json`과 같다(27행). 시험: `test_int_keys.py` 11개, `test_collect_star_gaia.py` 2개(실수 `Source`는 요청 하나에서 멈추고 나누지 않는다, 고치기 전 코드에서 실패). 전체 828 통과. ④ **덧붙임**: 2.62.20 보고서 6절에 조건 1 결과를 적었다. main push 46443808770은 바뀐 객체 0/1,703, 23.0분. 빈 원뿔이 많은 수집기(agb_suh2021, ztf_periodic)의 객체당 중앙값은 7.6–8.6 → 4.3–4.4초, 수집기 초 합계는 −18.5%다. |
| 2.62.20 | 2026-11-30 | #114 | **VizieR 빈 원뿔 하나에 요청 하나: 원뿔 요청은 mini 형식 없이 묻는다(`V2_VIZIER_FORM=plain`, 기본값)**(PATCH: 출력이 같다. 실사용 세 필드 264/264, real samples 9/9, 다중 위치 요청은 2.62.19와 같은 요청. 검토 세션 결정 (a). 보고서 `WORK_REPORT_2026-11-30_vizier_form.md`). ① **무엇**: `throttle.py`의 `V2_VIZIER_FORM=plain|mini`(기본 plain, mini는 2.62.19의 요청). plain이면 첫 요청에서 astroquery의 `-out.form=mini`만 뺀다. 표가 있는 답은 바로 받고, 행이 없는 `<TABLE>`은 본문에서 잘라 낸다(`_drop_empty_tables`). 단, `<STREAM>`으로 행을 싣는 표와 다른 표가 `ref`로 가리키는 표는 남긴다. 그래서 아래쪽은 mini 때와 같은 TableList를 본다. 표가 하나도 없는 plain 답은 확인 요청 없이 2.60.2의 존재 탐침으로 간다. **다중 위치 목록 요청은 mini 그대로다**(`_has_target_list`). 요청 기록 줄에 ` plain`과 ` empty N`을 적는다. 탐침 `Get_data/probe_vizier_form.py`와 `v2_vizier_form_probe.yml`: 실사용 필드(`--field`), `validate_real_samples.py`(`--real-samples`), 다중 위치 Gaia 묶음(`--batch N`), 원시 답 구조(`--batch-raw`). 실행마다 빈 astropy 캐시를 쓴다. ② **왜**: 실사용 탐침 46104914883(NGC 4522, Strasbourg 404)에서 VizieR 수집기 25개 중 11개가 `200 tableless ×1, confirm 200 empty table ×1`이었다. Strasbourg가 아닌 미러의 빈 원뿔은 요청 둘, 쉼 둘(약 8초)이 든다. 확인을 그냥 빼면 2.47.0/2.54.0 사고가 되살아난다. plain 형식의 첫 답이 이미 빈 원뿔(빈 표)과 없는 카탈로그(표 없음)를 가른다. 다중 위치 요청을 뺀 이유: plain 형식의 다중 위치 답은 목표마다 표 하나다(첫 표만 FIELD, 나머지는 `ref`). astroquery가 그것을 다시 합치며 정수 열이 실수가 되었다(Gaia `source_id` 2679476512239443328 → 2.6794765122394435e+18). 빈 첫 표를 자르면 나머지 표의 행이 사라졌다(옮긴 위치 4, 2, 1행 → 0행). 경로 탐침 46427442037과 원시 답 46432148990(IDIA, CfA 같음)이 검토 세션 조건 3으로 병합 전에 잡았다. ③ **측정**: 실사용 세 필드 × 2라운드 ABBA, 두 번(46410892969, 46421066584): (필드, 라운드, 수집기) **264개 중 264개가 행과 내용이 같다**. 요청 255→177(−30.6%), 249→171(−31.3%)이고, 준 수는 두 번 모두 확인 요청 78개와 같다. 빈 원뿔 66개의 요청 144→74, 142→73(−48.6%), 수집기 초 −47%. 필드 전체 시간 NGC 4522 47.7→33.7초, COSMOS 45.4→33.9초, 은면 47.2→32.0초(두 번째 실행). `validate_real_samples.py`: 9/9 같음(두 번), 확인 4→0. 다중 위치 Gaia 묶음(고친 뒤, 46437744940): 6개 부분 모두 같음(행 191·4·183·2·166·1), 두 형식 모두 같은 17개 요청. ④ **한계**: CfA에서만 쟀다(Strasbourg 404). Strasbourg가 돌아오면 이득이 거의 없다. 존재 탐침 경로는 시험으로만 확인했다. PULSAR·SN 조각은 12-03 전체 실행에서 처음 plain으로 돈다(예약 작업에 Gaia 쪽과 다른 쪽 변화를 갈라 보고하도록 더함). 병합 뒤 첫 main push 교차검증에서 바뀐 객체가 0이 아니면 그 커밋을 기준으로 받아들이지 않고 원인을 먼저 보고한다(조건 1). ⑤ **덧붙임**: 2.62.19 보고서 4절에 병합 뒤 첫 push 실행(46410468702)을 적었다. 25.6분(직전 전체 실행 55.5분), 7개 샤드, OK, 1,703행 비교, 바뀐 객체 0, PULSAR·SN 500행은 1afaf87에서 가져왔다. 직전 2.62.18 실행의 DEGRADED는 PULSAR 샤드의 ESA Gaia 점검 답(326번)이었다. 시험: `test_vizier_mirrors.py`(plain 시험, 2.54.0 확인 시험은 mini 고정, 기억 시험 두 형식, 다중 위치는 mini, `ref` 표), `test_probe_vizier_form.py`. 전체 815개 통과. |
| 2.62.19 | 2026-11-30 | #113 | **교차검증이 예측을 객체 단위로 비교한다(CHANGED / DRIFTED), 예측을 정렬해 쓰고, push 실행은 PULSAR·SN을 빼고 그 행을 가져온다**(PATCH: 분류 코드·예측 불변, 검증 워크플로와 도구만. 보고서 `WORK_REPORT_2026-11-30_crossval.md`, 자료와 절차 `Classifier/validation/reproducibility/BASELINE_RUNS_2026-11-30.md`). ① **무엇**: `validate_independent_truth_sets.py`가 예측을 (axis, class, truth id)로 정렬해 쓰고(`sort_predictions`), 커밋된 실행과 객체마다 비교한다(`compare_predictions`: 예측 클래스·상태·classified·match·family_match·raw_score·sep_arcsec, `changed_objects.csv`). `aggregate_independent_truth.py --previous`: 수집 오류 없이 객체가 바뀌면, 예측을 만드는 코드의 내용 해시(`code_sha256`, Get_data·Preprocess·Classifier의 코드·규칙·모델·보정과 v2 최상위 `.py`, 148개 파일)가 비교한 실행과 다를 때(또는 모를 때) **CHANGED**(커밋, 새 기준), 같을 때 **DRIFTED**(같은 코드가 다른 답 = 보관소 변화: 커밋하지 않고 아티팩트와 경고, DEGRADED와 같은 취급). DEGRADED가 우선한다. 상태 JSON에 두 실행의 코드 해시와 `code_compared`(same / different / unknown)를 적는다. 해시는 워크플로가 검토 없이 커밋하는 것(다른 검증의 산출물, 학습용 정답 목록)을 뺀다. 모든 워크플로의 `git add`가 해시의 파일을 담지 않는지 시험한다(예외: 이 검증의 동결 정답 목록). push 실행은 PULSAR·SN 샤드를 돌리지 않고 그 500행을 커밋된 실행에서 가져온다(`carried_over`: 행 수, 그 행을 실제로 계산한 실행의 커밋). 가져온 행은 비교하지 않고 따로 센다. 보고서와 요약에 "PULSAR·SN 빠짐". 가져온 행을 계산한 코드의 해시도 남기고(`carried_over.code_sha256`), 다음 실행은 그 클래스의 변화를 그 해시와 비교한다. 그렇지 않으면 코드를 바꾼 push 뒤 주간 실행이 새 코드의 PULSAR·SN 변화를 DRIFTED로 막는다(Codex 검토). 같은 코드에서 바뀐 객체가 하나라도 있으면 DRIFTED다. dispatch와 새 주간 예약 실행(월 04:41 UTC)은 모든 클래스를 돈다. DRIFTED를 새 기준으로 받아들이는 절차는 `commit_degraded=true` 디스패치 한 번이고, 이유는 기준선 보고서와 CHANGELOG에 남긴다(기준선 보고서 5절). ② **왜**: 세 기준선 실행(46113335477 / 46353212002 / 46370393886)은 객체 단위로 같았는데, 행 순서가 달라 세 파일이 서로 달랐다. OK / DEGRADED만으로는 분류가 바뀌었는지 보이지 않았다. 수집 오류 없는 변화를 모두 커밋하면 보관소의 답(예: 12-02 ESA Gaia 복귀)을 따라 기준이 조용히 움직인다(검토 세션 조건). PULSAR 샤드가 54–60분 가운데 49–55분이었다(`gaia_dr3` 원뿔 중앙값 24.9초 × 6개 수집기). ③ **측정**: 커밋된 예측(2,203행)을 샤드로 나눠 섞은 로컬 확인. push 실행 OK(비교 1,703행, 바뀐 객체 0, 가져온 500행), 같은 코드의 두 번째 push 실행 OK(가져온 행의 출처 유지), 한 객체를 바꾸면 DRIFTED 1개, 이어진 dispatch 실행 OK(2,203행 비교). push 실행과 dispatch 실행의 정렬된 출력은 수집기 초를 빼면 바이트 단위로 같다. 세 기준선 사이의 비교는 모두 0개 객체다. push 실행 시간은 약 25–36분으로 예상하며, 병합 뒤 첫 push 실행에서 잰다. 시험 `test_cross_validation_changes.py` 15개. 2.62.18 보고서에 병합 뒤 확인 절을 덧붙였다(커밋된 표의 기본 경로, PR·main 실행 26·27초, 평가 같음). |
| 2.62.18 | 2026-11-30 | #112 | **WD HR-gates 정답 목록 세 개의 Gaia DR3 교차 매칭을 커밋하고, 워크플로는 기본으로 그 표를 읽는다**(PATCH: 게이트 평가 27개 행이 마지막 외부 질의 실행과 같다, 분류 코드 불변. 보고서 `WORK_REPORT_2026-11-30_wd_gaia.md`, 표와 다시 만드는 규칙 `Classifier/wd_hr_gates_gaia/README.md`). ① **무엇**: `Classifier/wd_hr_gates_gaia/`에 `sdss_star`(974행)·`lamost_star`(977)·`sdss_mixed`(8,736) `.csv.gz`(합 889,683 바이트)와 표마다 provenance(Gaia 사본, 행마다 답한 서비스·미러의 수, 매칭 반경 2″·VizieR 질의 반경 12″, 수집기 SHA-256·판·커밋, 수집 시각, 정답 목록 SHA-256, 표 SHA-256·열 목록)를 넣었다. 열은 게이트가 읽는 16개(`collect_star_gaia.EVAL_INPUTS`)와 식별자·안정 키(글자)·`source_id`·거리·`gaia_service`뿐이다. `truth_tables_manifest.json`에 15번째 표 `wd_hr_gates_gaia`로 넣었다. `evaluate-wd-hr-gates.yml` 기본 경로(`evaluate`, 20분)는 매니페스트와 `wd_hr_gates_gaia.py check`(표 = provenance의 표, 정답 목록 SHA-256 일치, 평가 열)로 확인한 뒤 이 표를 읽는다. `recollect=true`만 외부를 묻는다(`recollect`, 230분): 고정 500개 블록 단위 묶음 캐시(`actions/cache`, 열쇠 = 블록의 (id, ra, dec)·표·반경·시점 여유·캐시 판의 SHA-256)로 취소·시간 초과된 진행을 잇고, 세 목록이 다 모이면 옆 폴더 `wd_hr_gates_gaia_regenerated/<run>/`에 한 번 커밋하며 커밋된 표와의 게이트별 비교를 남긴다. 재수집의 동시성 묶음은 가지와 무관하게 하나다. `collect_star_gaia.py`는 안정 키(`specobjid`·`desi_targetid`·`external_id`)를 글자로 넘긴다(2.62.15 검토 후속). 행마다 `gaia_service`를 적는다(질의 직전 `throttle.forget_last_host()`, astroquery 자기 캐시는 `astroquery cache`). gzip은 파일 이름·시각 없이 써서 같은 행은 같은 바이트다. ② **왜**: 목록과 Gaia DR3가 고정이므로 답도 고정이다. 그런데 2.62.17까지는 실행마다 11,999개 위치를 다시 물었다. CDS XMatch·Strasbourg가 답하지 않는 날에는 2–4시간이 걸렸고, 실행 셋이 90·150분 한도에서 취소되었다. 검토 세션 결정(11-30)은 동결 정답 목록(2.62.9)·참조 목록(2.62.11)과 같은 방식이다. 다시 만드는 때는 Gaia DR4 전환과 정답 목록 변경뿐이다. ESA 보관소 복귀(12-02)는 아니다: VizieR I/355는 DR3 `gaia_source`의 사본이라 같은 `source_id`면 값이 같다(검토 세션 09:03). ③ **측정**: 수집 실행 46386851026(`recollect=true`, 121분). XMatch가 두 번 다 연결 시간 초과였다. 그래서 24개 블록 모두 IDIA 미러가 답했다(500개 위치 요청 하나에 104–473초, 중앙값 285초, 1.7 위치/s). 평가는 마지막 성공 실행 43582951066(11-14, main 2f322f8)과 **27개 (목록, 게이트) 행이 모두 같다**: 대응 행 974 / 977 / 8,736, 기본 게이트 `plx4_or_pm10_p75` SDSS STAR P 0.9951 R 0.8282, LAMOST P 1.0 R 0.9937, 혼합 P 0.8141 R 0.8819. 커밋된 표의 평가는 1.8초다(로컬). 시험: `test_wd_hr_gates_gaia.py` 14개(줄인 표 = 전체 표의 평가, 모든 게이트; 안정 키 2⁵³ 초과 글자; 같은 바이트; provenance; 블록 캐시 재사용과 쓰다 만 블록; 블록 열쇠; 혼합 목록; `check`; 실행 기록의 입력). 수집 뒤에 고친 것: 다음 수집부터 `run_info.json`의 `inputs`에 읽은 정답 목록을 적는다(이번 실행 기록은 비어 있고 그대로 둔다). 한계: XMatch 경로의 행이 없다(같은 경로 두 번의 비교), 미러 하나에 기댄 수집이다. |
| 2.62.17 | 2026-11-30 | #111 | **`V2_OBJECT_POSITION=best`의 독립 검증(Gaia를 후보에서 빼고): 현재의 PS1 바닥 0.6″는 Gaia로 검증되지 않고 해롭다**(PATCH: 측정·시험·내부 문서만, 파이프라인 출력 불변, 기본값 `anchor` 그대로. 보고서 `WORK_REPORT_2026-11-30d.md`, 결과 `benchmark/object_position/results_2026-11-30_gaia_check/`, 예측 `PREDICTIONS_GAIA_CHECK_2026-11-30.md`(측정 전 커밋 fa20230), 문헌 `LITERATURE_PS1_ASTROMETRY_2026-11-30.md`). ① **무엇**: Gaia DR3 행이 하나인 객체에서 Gaia를 후보에서 빼고 `anchor`와 `best`가 고른 위치를 Gaia 위치(구성원의 시점으로 고유운동만큼 옮김)와 비교했다. 저위도 보정 169(62,321개)·확인 140(44,934개)·깊은 COSMOS 26(3,165개; 1단계 표 335개는 다시 모았고 SHA-256은 `stage1_manifest.csv`). ② **발견**: 잔차 > 0.3″인 비율이 앵커 1.10 / 0.93 %에 `best`(바닥 0.6″)는 6.76 / 6.25 %다. PS1의 Gaia 대비 중앙값 잔차는 0.011″인데 바닥 0.6″가 PS1을 2MASS(0.42″)보다 못한 후보로 만들어 19,149개가 2MASS로 옮겨 간다. 바닥 0.3″(보정 169에서 사전 규칙으로 선택, 0.6″와의 차 −5.65 %p [−6.12, −5.20])는 앵커와 같다(1.11 / 0.96 %). ③ **어두운 쪽**: Gaia는 i < 21만 판정한다. COSMOS2020(독립이 아님)에서는 바닥이 없으면 0.5″ 밖이 앵커 4.51 → 3.16 %, 바닥 0.6″는 1.35 %. 사전 등록한 등급 모형은 밝은 쪽은 맞고(1.11 / 0.95 %) 어두운 쪽은 덜하다(1.72 %). 결과를 본 뒤의 단계 규칙(PS1 i < 21은 바닥 없음, 그보다 어두우면 0.6″)은 Gaia M 1.10 / 0.94 %, COSMOS2020 1.44 %이나 확인이 아니다. ④ **문헌**: `raMeanErr`는 단일 에포크 위치의 표준편차(ObjectThin 원문, arcsec), PS1 DR2는 Gaia DR1에 묶임(Magnier 초록 원문). 등급별 위치 정확도의 숫자는 못 읽었다. ⑤ **불변성(실제 스위치)**: `V2_OBJECT_POSITION=best`의 `source_association.csv`가 끈 것과 바이트 동일(`test_object_position.py`), METRICS.md 규칙 9: 출력 좌표가 다른 두 실행은 `pick`·`exists`로 비교하지 않는다. 표시 거리 열은 안 A/B/C 비용 비교(원뿔 반지름 안팎이 갈리는 객체 0개/293,144). 예측 10개 중 맞음 3. 시험 +8(`test_position_gaia_check.py`; 전체 751, CI 목록 751) 그리고 `test_object_position.py`에 실제 스위치의 1단계 표 바이트 동일 검사. 구현 오류 하나(변형이 PS1의 측정 오차를 묶지 않아 동점을 이김)를 찾아 숫자를 다시 냈고 첫 실행의 사후 변형은 폐기. ⑥ **병합 전 검토와 2.62.13의 정정**: 2.62.13이 적은 "깨끗한 객체 0.5″ 밖 4.51 → 1.35 %"는 PS1 바닥을 고른 같은 자료(깊은 COSMOS, COSMOS2020)에서만의 값이다. Gaia 검증의 밝은 쪽은 앵커 1.10 % 대 6.76 %(약 6배)다. 2.62.13 행은 그대로 두고, 정정 절을 `WORK_REPORT_2026-11-28g.md`·`object_position/results_2026-11-28/README.md`·`lowlat_qso/results_2026-11-30/README.md`(11번째 행)에 붙였고 `ALGORITHM.md`·`NEXT_RELEASE_DOCS.md` 19번을 고쳤다. 검토 세션 결정: **`best`는 기본값이 되지 않고 묶음 MINOR 후보에서 빠진다**. 다음 바닥 규칙은 낮은 우선순위 과제다. METRICS.md 4절 규칙 10: 출력에 영향을 주는 문턱은 사전 등록된 확인 표본(고르기 전에 커밋한 표본과 판정 규칙, 고른 자료와 독립인 정답) 없이 기본값 후보로 올리지 않는다. main 위 전체 763 통과, CI 목록 767. |
| 2.62.16 | 2026-11-30 | #110 | **저위도 LS 원뿔에서 `surveys2` 뒤에도 남는 QSO 라벨의 해부: 원인은 Legacy Surveys DR10 행의 광학 밴드 부재**(PATCH: 측정만, 변형 없음, 분류 결과 불변. 보고서 `WORK_REPORT_2026-11-30c.md`, 결과 `benchmark/lowlat_qso/results_2026-11-30_ls_residual/`, 예측 `PREDICTIONS_LS_RESIDUAL_2026-11-30.md`(측정 전 커밋 1798464)). ① **무엇**: 보정 영역의 LS 원뿔 14개(남은 라벨 46개 = 366 deg⁻², 확인 세트의 335 deg⁻²는 열지 않음)를 다시 모아 천체별로 해부했다. 표본 퀘이사가 아닌 QSO 라벨 수는 14개 영역 모두 커밋된 값과 같다(base 99, `surveys2` 46). ② **발견**: 남은 46개 중 31개(67 %)는 z 밴드와 WISE 강제측광만 가진 LS 행(g·r·i 플럭스 0, DR10 `release` 10000)이고 이런 행은 이 원뿔들의 LS 행 11,667개 중 2,989개(26 %)다. 같은 위도·같은 천체에서 이 행의 라벨률은 1000행당 10.4로 g·r·z 행의 2.4의 4.3배이며, 밴드가 다 있는 행은 같은 r 구간의 고위도 COSMOS보다 라벨률이 낮다(비 0.13–0.58). 위도 |b| > 45°의 무작위 24개 원뿔 LS 행 25,363개에는 z-only가 0개다. ③ **인과 시험**: 밴드가 다 있는 원뿔 5개(5,813개 천체)에서 g·r·i 열만 0으로 만들면 `surveys2` 라벨이 10 → 57개(1.7 → 9.8 / 1000 천체), base가 15 → 165개로 늘고 57개 중 55개는 등급 사전이 없다(r 등급이 없으면 `qso_options.magnitude_prior`가 1.0). 색 kNN `LS-CKNN-001`이 46개 중 45개에 표를 던지고 30개는 이것뿐(색 2개 이상이면 있는 색만으로 판정). ④ **모르는 것**: 진짜 퀘이사인지(46개 중 분광이 있는 것 0개). 예측 8개 중 맞음 3(Q5, Q6 앞부분, Q7 별형), 기제의 틀(위도냐 깊이냐)이 틀렸다. 내부 문서 `LOWLAT_QSO.md`에 정정 절, `ALGORITHM.md` 한 문장. 시험 +12(`test_ls_cone_dissection.py`). 병합 전 검토: 31/46 z-only, 짝 시험 10 → 57 / 15 → 165, 재현을 커밋된 표로 확인했다. 무작위 하늘 표본의 밴드 세기가 빈 플럭스 칸(NaN)을 "있음"으로 세던 것을 해부 도구와 같은 규칙(없음)으로 고쳤다(|b| > 45°의 "z-only 0개"는 옛 규칙의 값이라 원자료로 다시 세야 한다). Codex 검토 3건: (1) `ls_id`를 텍스트로 읽는다. float로 읽혀 반올림 뒤 2쌍이 겹쳤고, 형태·관측 횟수 열에 영향이 있을 수 있다. (2) 등급 구간 분모를 최상위 객체로 센다(COSMOS 쪽과 같게). (3) 실패한 하늘 지점은 완료로 표시하지 않는다. 31/46과 짝 시험은 영향이 없다. 영향 받은 표는 원자료로 다시 만들어야 한다. CI: `Test Preprocess Pipeline`이 2.62.15의 새 시험(별·WD 스크립트 로드)에서 `joblib`이 없어 실패하던 것을, 워크플로가 `scikit-learn joblib`을 설치하게 고쳤다. |
| 2.62.15 | 2026-11-30 | #109 | **벤치마크 분할을 행 번호가 아니라 안정 키로 고정**(PATCH: 기존 객체 0개 이동, 벤치마크 출력 바이트 동일. 보고서 `WORK_REPORT_2026-11-30b.md`, 설계 `benchmark/split_key/SPLIT_KEY_DESIGN_2026-11-28.md` 선택지 B, 사용법 `benchmark/split_key/README.md`). ① **무엇**: `benchmark/split_key/split_frozen.csv`(5개 표 17,046개 객체: `specobjid`·`desi_targetid`·`external_id` → 분할)를 커밋하고 `validate_catalog_truth.py`(등록된 truth 파일이면 자동, `--split-table`), `train_validate_star_wd.py`·`train_validate_wd_subtype.py`(와 XP·외부 검증 스크립트), `server_fill_dependence.py`, `doc_claims_check.py`가 먼저 이 표로 찾게 했다. 표에 없는 새 객체만 안정 키의 `SHA-256(소금+키)`로 정한다. 표에 없는 `benchmark_id`는 `KeyError`(조용히 옛 해시로 가지 않음). ② **왜**: `benchmark_id`는 빌더가 쓴 행 번호라 행 하나를 지우고 번호를 다시 매기면 SDSS 9,999개 중 5,563개의 분할이 바뀐다. 키만 바꾸면(A) 55–59 %가 이동해 모든 수치를 새로 내야 한다. ③ **측정**: 0/17,046 이동(`results_2026-11-30/frozen_vs_old_rule.csv`), SDSS test 1,991·DESI 962 그대로; 옛 판과 새 판 `validate_catalog_truth.py`를 SDSS·DESI 외부·radio/X-ray에 돌려 출력 15개 파일이 SHA-256까지 같음. ④ **시험** +13(`test_frozen_split.py`; 전체 731, CI 목록 731): 섞기·행 삭제 뒤 renumber·행 추가에서 기존 분할 불변(옛 규칙은 같은 상황에서 3분의 1 넘게 이동), 새 객체=키의 해시, 파일 SHA-256 고정, 옛 raw 해시 사용 금지 검사. 병합 전 검토: 0개 이동(`--verify` 재실행)과 `validate_catalog_truth.py` 산출물 5개의 바이트 동일을 직접 확인했다. 별·WD 학습은 옛 분할(main run 46370393877)과 새 분할(run 46372754540)에서 `metrics.json` 값 43개가 모두 같다. 정수 키가 실수로 읽힌 프레임을 거부한다(DESI targetid 4,795개 중 4,199개가 실수를 거치면 바뀜). 특징 파일의 안정 키 열은 후속으로 적었다. |
| 2.62.14 | 2026-11-30 | #108 | **변형을 비교하는 도구가 앵커 의존 지표를 비교 열로 내지 못하게 하고, 결정표의 연관 열을 앵커 무관 읽기로 바꿨다**(PATCH: 분류 결과·파이프라인 출력은 그대로, 측정 도구·시험·표만 바뀐다. 보고서 `WORK_REPORT_2026-11-28f.md`(재측정)·`WORK_REPORT_2026-11-30.md`, 정의 `benchmark/association_truth/METRICS.md`). ① **재측정**: 검토 세션이 찾은 `T(O)`의 앵커 의존(해상 행이 없는 객체의 대체 위치를 앵커 좌표에서 가져옴)을 고친 `measure_association.py`(2.62.10)로 같은 1단계 산출물을 다시 쟀다. 부호는 하나도 안 바뀌고 크기가 0~30 % 바뀌었으며 `same,nearest` AllWISE `right_object`는 0에서 +14로 올라왔다(28f §1·§2.2·§2.3, METRICS §5, `results_2026-11-28d/`; 옛 값은 `provisional_anchor_T/`). 예측은 측정 전에 기계론에서 도출해 커밋(66b7371; M1~M9 중 M1·M9 틀림, M4·M8 절반 틀림). ② **결정표**(`lowlat_qso/results_2026-11-30/`, 11행): 연관 열을 `right_object` %, `wrong_object` %, `unidentified` %, `shared`, `displaced`(반·목록별)로 바꾸고 옛 열(`false/missed`, 조각 객체 수, 새 연결의 틀린 연결 상한)은 `_legacy` 이름으로만 남겼다. 앵커 때문에 생기는 `missed`가 −1.0 %p(cal9 AllWISE)로 큰 이득처럼 보였으나 `right_object`는 +0.03 %p(+1행)다. 첫 10행의 연관 외 열은 `results_2026-11-28b`와 셀 단위로 같다. 11번째 행은 `V2_OBJECT_POSITION=best`(라벨·연관 열은 `base`와 같고, 위치 잔차 0.5″ 밖 4.51 → 1.35 %, 라벨 바뀐 행 0/253,818). 켤지는 사용자 결정이고 기본은 `anchor`. ③ **도구 단속**: `metric_names.py`(규칙을 코드로)와 `check`를 `compare_variants.py`·`right_object_recount.py`·`summarize_native_error_variants.py`·`outside_cosmos_summary.py`·`decision_table_combos.py`가 자기 출력에 돌린다. 앵커 의존 열은 원래 개수(수준)로만 남고 변화·비율·교환표는 `_legacy`를 붙인다(`d_correct_legacy` ...). `measure_association.py`는 행마다 `own_read`·`shared`·`displaced`를 내고 `compare_variants.py`의 `rates`/`exchange`/`paired`는 이것으로 만든다(옛 표는 `*_legacy.csv`). `right_object_recount.py`의 부트스트랩은 `missed` 대신 다섯 읽기를 쓴다. ④ **불변성 시험**: 다섯 읽기 각각이 앵커만 바뀔 때·행 순서를 섞을 때(5가지)·출력 좌표만 바뀔 때(`object_ra/dec`와 `V2_OBJECT_POSITION=best`가 더하는 열) 값이 같음(15개 + 통제 + 행 단위 + 도구별 합성 입력 시험). 옛 앵커 위치 `T(O)`로 되돌리면 6개가 깨진다(변이 시험). 시험 +27, 전체 718 통과(CI 목록 718). 병합 전 검토: 11행의 `exists` 열을 `position_exists_fixed_broken_position_effect`로 바꿨다(출력 좌표의 효과라 켬/끔 비교에 쓰지 않음, METRICS.md 6절, 시험 추가). `floored`를 후보에서 내렸고(고친 읽기로 `right_object` −126), ALGORITHM의 옛 "+129로 더 낫다" 문장을 고쳤다. 묶음 MINOR의 "틀린 새 연결 0"은 `_legacy` 열이고, 앵커 무관 대응은 `wrong_object`(변화 없음)다. |
| 2.62.13 | 2026-11-30 | #107 | **출력 위치를 연결 순서에서 분리하는 스위치 `V2_OBJECT_POSITION=anchor|best`**(PATCH: 기본 `anchor` = 출력이 이전 코드와 바이트 단위로 같다(NGC 4522 12′). `best`를 기본으로 올리면 사용자에게 보이는 `ra`·`dec`가 바뀌어 MINOR. 보고서 `WORK_REPORT_2026-11-28g.md`, 문헌 `LITERATURE_OBJECT_POSITION_2026-11-28.md`, 도구·결과 `benchmark/object_position/`). ① **무엇**: 최종 표(`classified_objects.csv`, `objects_summary.csv`)의 `ra`·`dec`만 구성원 중 순위 오차가 가장 작은 행 하나의 좌표로 바꾼다(SIMBAD의 "가장 정확한 측정"과 같은 규칙; 가중 평균·시점 이동 없음). 1~7단계·호스트·클러스터 묶음·이름·`separation_arcmin`·원뿔 자르기는 앵커 좌표로 끝난 뒤 `pipeline.py`의 마지막에서 한 번 바꾼다. 켜면 열 6개(`ra_anchor`, `dec_anchor`, `position_source`, `position_sigma_arcsec`, `position_epoch`, `position_shift_arcsec`)가 생기고 요약 표에는 `position_source`만 더한다. ② **왜**: 앵커는 연관 순서가 정하는데 연관의 유효 오차(PSF/6 바닥)로는 가장 정밀하지 않다: AllWISE가 앵커인 깨끗한 COSMOS 객체의 71 %가 정답에서 0.5″ 밖. 연관을 건드리지 않고 위치만 고친다(앵커 순서 키를 바꾼 `floored`는 러의 재집계에서 AllWISE `right_object` −179). ③ **측정**(깊은 COSMOS 26개 영역 전체 파이프라인, 스위치 끔·켬; 예측 선기록 487b612·843dab9): 깨끗한 객체 136,816개의 0.5″ 밖 **4.51 → 1.35 %**(보정 9 4.75 → 1.39, 확인 17 4.37 → 1.33), 1.0″ 밖 1.94 → 0.23 %, 99백분위 1.485″ → 0.531″; AllWISE 앵커 71.4 → 1.0 %, Pan-STARRS1 앵커 17.4 → 3.4 %; 밝은 쪽(i < 20)은 이득 없음. **라벨 열이 바뀐 행 0개**(26개 영역 모두 `ra`·`dec`만 다름). 정답 쪽: `pick` +661·`exists` +2,680은 정답 천체 근처에 객체가 오게 된 효과(0.5″ 안에 객체가 없는 정답 천체 3,916 → 1,217)이고 클래스만 보는 `exists_both_near`는 +2. 이동: 객체의 91.5 %는 0″, 0.5″ 넘게 2.7 %, 99백분위 1.36″(저위도 원뿔 140개: 96.6 %가 0″, 0.5″ 넘게 0.42 %); 비용: `apply` 영역당 0.028 s(전체 파이프라인의 0.031 %). ④ **고친 것 둘**(정직하게): 첫 구현의 동점 규칙(목록 우선순위만)이 3.24 %였고 바닥 밑의 측정 오차를 먼저 보면 3.16 %(28d의 `best_member` 재현); Pan-STARRS1은 `raMeanErr`(단일 에포크의 흩어짐)를 오차로 읽어 LS 행보다 정밀해 보였으나 PS1 위치가 훨씬 나쁘다(0.5″ 밖 17.1 % 대 1.9 %): PS1에 바닥 0.6″(한 값만, **같은 자료를 본 뒤의 선택이라 검증이 아님**). ⑤ **한계**: 고유운동이 큰 별은 시험하지 못함(깊은 COSMOS에 6개), 실사용 COSMOS 2′·은하면의 전체 파이프라인은 못 돌림(NGC 4522 12′만), NED·SIMBAD의 대표 위치 규칙은 원문을 못 읽음(2000년 SIMBAD 논문만 확인), 표시 좌표와 `separation_arcmin`이 최대 `position_shift_arcsec`만큼 어긋남. 시험 +12(`test_object_position.py`), 전체 691 통과. 병합 전 검토: RA 0° 근처에서 `position_shift_arcsec`가 틀리던 것(감싸지 않은 RA 차, 359.99995°와 0.00005° → 1.28×10⁶″)을 고쳤고 `shift_lowlat.py`도 같이 고쳤다(측정 원뿔은 0°에서 멀어 수치 불변). METRICS.md 6절을 새로 썼다: 출력 좌표가 바꾸는 읽기는 `pick`·`exists`·`every`·조각 수·위치 잔차이고, 연관 지표는 바꾸지 않는다(시험). 켠 실행과 끈 실행은 `pick`·`exists`·조각으로 비교하지 않는다. `separation_arcmin`은 앵커 기준이라는 점을 문서에 적었다. |
| 2.62.12 | 2026-11-28 | #106 | **VizieR 다중 위치 요청의 미러별 한도(CfA 50)와 교차검증의 수집기별 시간**(PATCH: 분류·수집 결과 같음, 보고서 `WORK_REPORT_2026-11-28_vizier_batch.md`). 무엇: `throttle.VIZIER_MAX_TARGETS`. 위치가 한도보다 많은 다중 위치 요청은 그 미러를 맨 끝으로 보낸다(다른 미러가 모두 실패하면 묻는다). 묶음 크기와 반으로 줄이기 규칙은 그대로다. 탐침 `Get_data/probe_vizier_batch.py`·`v2_vizier_batch_probe.yml`을 새로 만들었다. 교차검증 로그에 수집기별 `seconds`를 넣고, `collector_times.csv`를 쓴다. 왜: WD HR-gates(46108906185)의 500위치 Gaia 묶음이 CfA에서 60.3 s 만에 504로 3회 끝났다. 504는 CfA를 10분간 실패한 미러로 만들어, 다른 수집기의 원뿔 질의에도 영향을 줬다. 기준선 1은 PULSAR 조각이 60분 중 55분을 썼는데, 어느 수집기 때문인지 기록이 없었다. 측정(탐침 46118073648): CfA는 50위치 39–40 s(1.26 위치/s), 125는 두 번 중 한 번(102.5 s), 250은 504 ×2였다. IDIA는 50–500 모두 3.4–4.6 위치/s였다. 그래서 묶음을 CfA에 맞춰 50으로 줄이는 대안은 9,999개에 약 2.2시간(IDIA 500으로는 약 40분)이라 버렸다. 병합 전 확인(HR-gates 46119429444): CfA 504는 0회였고, 혼합 표본은 8,000/9,999(앞 실행 7,000)까지 가서 다시 90분에 취소됐다. IDIA 2.0–2.4 위치/s가 시간을 지배했고, CDS XMatch가 수집마다 135 s를 연결 대기에 썼다. 그래서 XMatch 연결 제한 10 s(`collect_star_gaia._query_xmatch`)와 HR-gates 한도 90 → 150분(측정한 85–105분 + 여유)을 더했다. 최종 확인(46353153882)에서 XMatch는 12 s로 줄었으나, IDIA가 0.9 위치/s로 느려 혼합 표본 4,000/9,999에서 150분에 다시 취소됐다. 구조적 해결(바뀌지 않는 교차 매칭의 캐시)은 검토 세션에 제안했다. |
| 2.62.11 | 2026-11-28 | #105 | **참조 천체 목록을 520개 검증 계획이 뽑힌 2.46.1 판으로 되살리고 SHA-256으로 고정**(PATCH: 분류 코드·모델·검증 점수 같음, 보고서 `WORK_REPORT_2026-11-28_refrestore.md`). 무엇: `reference_objects.csv.gz`·`REFERENCE_OBJECTS.md`를 85f8853에서 그대로 가져왔고(355,276 바이트, 14,108행, SHA-256 `b9cae15b…`), `truth_manifest.py build`로 `truth_tables_manifest.json`의 이 표 항목만 갱신했다(14개 표 `verify` OK). `doc_claims` 다시 실행, `NEXT_RELEASE_DOCS.md` 8·14번 처리 표시. 왜: 2.46.2(a6d47e1) 병합에서 정렬 없는 `row_limit` 질의로 목록이 다시 만들어져(1,686행), 계획 520개 중 54개가 공개 목록에 없었다(과제 머). 검토 세션 요청 1에 따라 복원 가능성(85f8853 뒤로 두 파일을 바꾼 커밋은 a6d47e1뿐)과 소비자(내용을 읽는 것은 `validate_reference_objects.py` plan 모드, `doc_claims_check.py`, 날짜 붙은 연구 `server_fill_dependence.py`; 결과가 바뀌는 것 없음)를 확인한 뒤 되살렸다. 측정: 되살린 목록에 `validate_reference_objects.py plan`(seed 7)을 돌리면 커밋된 `plan.csv`와 바이트 그대로 같다(2.46.2 목록으로는 430/520). `ref520_in_list` 466/520 `differs` → 520/520 `ok`, 나머지 29개 판정 그대로. |
| 2.62.10 | 2026-11-28 | #104 | **연관 지표를 앵커와 무관한 읽기로 다시 세고(과제 러), 문서 인용 수치를 커밋된 자료로 점검(과제 머)**(PATCH: 분류 결과 같음. 측정 도구·지표 문서·시험과 `ALGORITHM.md` 정정만, 보고서 `WORK_REPORT_2026-11-28f.md`). ① **정의**(`benchmark/association_truth/METRICS.md`): 연관 변형 비교는 `right_object`·`wrong_object`·`unidentified`(합 = 기대 짝이 있는 행)와 객체 구성만으로 정해지는 `shared`(자기 객체가 짝을 갖는데 다른 객체도 같은 원천을 가짐 = 조각)·`displaced`(자기 객체엔 짝이 없고 다른 객체가 가짐), 앵커 무관 우연 연결률 `shifted_any_pct`, 위치 잔차, 병합만 결론에 쓴다. `correct`·`missed`·`rightly_alone`·옛 이동 대조는 앵커에 따라 움직여 비교에 쓰지 않는다(시험이 도구의 `HEADLINE`과 문서 표시를 맞춘다). `measure_association.py`는 열만 끝에 추가. ② **재집계**(깊은 COSMOS 26개 영역, 같은 1단계 출력, 영역 부트스트랩): `same,nearest`의 "정답 연결 +46 / +32"는 숫자는 재현되나 AllWISE에서는 `right_object` 0(확인 17; 한 정답 원천이 두 객체에 있던 조각을 합침: `shared` −37 / −58), GALEX는 `right_object` +17 / +32(+1.07 %p, 0.68 – 1.45; 재라벨 몫 36 %). 2.61.0 순서 변경은 `right_object` +31, `shared` 841 → 432(−49 %). **`floored`는 AllWISE에서 `right_object` −179(−1.54 %p), `displaced` +173**(2.62.7 행의 "+129 / −147 / −2.07 %p로 더 낫다"는 폐기된 첫 `right_object`의 값; 우연 연결률 −2.07 %p와 위치 잔차 4.51 → 3.27 %만 좋아짐). AllWISE `eeMaj`의 "+5.2 %"(2.62.4·2.62.6 행)는 `right_object` −21(−0.18 %p)이고 효과는 전부 순서에서 온다. 옛 놓침률의 분모는 안 붙은 행이라 −1.17 / −1.04 %p가 기대 짝 행 기준 −0.62 / −2.20 %p다. "2.60.9 기준선 놓침 13.25 / 20.55 %"는 2.61.0 이후 기본값의 값(2.60.9 당시 13.68 / 21.95 %). 병합된 행은 고치지 않고 이 행과 `NEXT_RELEASE_DOCS.md` 17–18번으로 정정한다. ③ **문서 인용 수치 점검**(`benchmark/doc_claims/`): README·개요·덱·ALGORITHM·LOCKED 문서의 수치 30개를 커밋된 자료로 다시 세어 맞음 19, 틀리거나 오해 6(768칸 격자는 355칸에만 객체; 플레이트 142 = 51 + 7 + 84, 서로 다른 플레이트 84; LS-GBM 학습 132,207 + 보류 14,447, 시험 96.0 %; 검증 계획 520개 중 54개가 공개 목록에 없음; 28,194 대 28,195), 못 셈 2, 안 셈 3. 54 / 520의 원인: 2.46.2 병합(#55)이 계획을 뽑은 2.46.1 목록을 다시 뽑았다(1,686행; 행 수 상한이 걸리는 큰 VizieR 목록을 정렬 없이 받음). QSO_SPECTROSCOPIC 검증은 돌았다(blind 8/10, full 9/10). 틀린 것은 `NEXT_RELEASE_DOCS.md` 10–16번에 넣었고 `ALGORITHM.md` 세 곳과 빌더 머리 주석만 고쳤다. ④ 시험 +15(`test_right_object_recount.py` 8, `test_shared_displaced_metric.py` 2, `test_doc_claims_check.py` 5), 전체 통과(672). ⑨ **병합 전 검토**: 해상 행의 정답 id가 없는 객체의 T(O)가 **앵커 위치**에서 정해져, 저해상도 객체의 앵커만 바뀌어도 앵커 무관 지표(`right_object`·`wrong_object`·`unidentified`·`shared`·`displaced`)가 움직였다. 고정 규칙(해상 행 먼저, 그다음 PSF가 좁은 순 2MASS → GALEX → AllWISE, 같은 순위는 detection id)으로 고른 구성원 위치를 쓰게 고쳤다(앵커만 다른 두 경우의 시험; 옛 코드에서 실패). 그래서 이 행의 앵커 무관 수치는 잠정값이고 고친 도구로 다시 잰다. 특히 `floored`의 −179는 이 기제(앵커가 AllWISE → GALEX)와 맞아 영향이 클 것이다. `METRICS.md`의 시험은 `right_object_recount.py`의 머리 지표만 지킨다. 결정표의 연관 열을 포함한 다른 비교 도구는 아직 옛 지표를 쓴다(작업 세션 과제로 제안). Codex 검토 2건: `right_object_recount.py`가 옛 측정에 없는 셈(`alone_*`, `shared`, `displaced`)을 0으로 읽던 것을 고쳤다. 이제 필요한 셈이 없으면 재측정을 요구하며 멈추고, 이동 셈은 결측으로 둔다. `run_right_object_variants.sh`의 맨 `wait`가 실패한 배경 작업을 놓치던 것도 고쳤다. 이제 자식의 pid마다 기다리고, 실패하면 run_info를 failed로 남기고 멈춘다. Codex 2차 검토 2건: 이동 사본 없이 잰 변형에서 결측 이동 셈의 차이가 `int(NaN)`으로 멈추던 것을 결측으로 두게 고쳤다. 변형마다 (영역, 목록) 쌍이 기준과 다르면 같은 `fields`로 다른 영역 집합을 합산하던 것도, 빠진 쌍을 적어 멈추게 고쳤다. Codex 3차 검토 2건도 고쳤다. 이동 대조가 있는 변형끼리 이동 쌍이 다르면 멈춘다. 변형 실행 스크립트 4개는 상대 경로 인자를 `cd` 전에 절대 경로로 만든다. |
| 2.62.9 | 2026-11-28 | #103 | **독립 정답 목록 동결**(PATCH: 분류 결과 같음. 교차 검증이 이제 커밋된 목록을 쓴다). `v2/Classifier/truth/fixed/`에 다섯 집합을 넣었다: rgb_agb 453, variables 1,000(CEPHEID·LPV·MIRA·RR_LYRAE), pulsars 250, pn 250, sn 250, 모두 status ok. **list_sha256 `15899d4e842f88972904d67f1a2811fddc93e02a48719f73fe0337c5b87f447d`**. 두 동결 실행 46105524976(04:00 UTC)·46108866573(04:43 UTC)이 같은 값을 냈고, `v2_commit_frozen_truth.yml` 실행 46109780600이 둘을 `--verify`로 확인하고 비교한 뒤 커밋했다. 두 실행 모두 VizieR Strasbourg가 404라 CfA 미러가 답했다(다른 미러에서의 동일성은 아직 시험하지 못함). 정답 표의 열은 좁은 질의로 받았고 전체 행 대체는 쓰이지 않았다. **이후 할 일**(하나씩): 이 판이 main에 들어가면 push 실행이 동결 목록으로 교차 검증을 돌린다(기준선 1회째). 기준선은 서로 다른 시각에 3회 잰다. 그동안 Gaia는 ESA 아카이브 정지(12-02까지)로 VizieR I/355 사본에서 오므로, 기준선 기록에 그 점을 적고 ESA 복귀 뒤 한 번 더 잰다. 커버리지 기준선(`baseline_coverage.json`)과 보정 재적합은 그 뒤에 따로 한다. |
| 2.62.8 | 2026-11-28 | #102 | **동결 정답 목록을 손이 아니라 워크플로로 커밋한다**(PATCH: 분류 결과 같음, 보고서 `WORK_REPORT_2026-11-28e.md`). `v2_commit_frozen_truth.yml`(수동 실행 전용, main에서는 거부)은 freeze_truth 실행의 아티팩트 `frozen-truth-candidate`를 받아 `--verify`로 확인한다(파일 SHA-256, 클래스별 id 집합, 모든 집합 status ok). `compare_run_id`로 다른 시각의 두 번째 동결 실행을 주면 두 목록의 `list_sha256`이 같아야만 커밋한다(빌더가 결정적이라는 주장을 시험). 매니페스트와 그 파일만 `v2/Classifier/truth/fixed/`에 복사하고(같은 목록을 다시 커밋하면 그 목록으로 잰 `baseline_coverage.json`은 남기고, 목록이 바뀌면 지운다: Codex 검토), 실행한 가지에 커밋하며, 요약에 파일별 SHA-256과 `list_sha256`을 찍는다. 이유: 이 컨테이너는 아티팩트를 받을 수 없고, 손으로 넣는 것보다 동결 실행 → 아티팩트 → 확인 → 커밋의 사슬이 로그로 남는다. 두 동결 실행 46105524976·46108866573(CfA가 답함, Strasbourg 404)은 다섯 집합 모두 ok, 행 수 453·1,000·250·250·250, 아티팩트 44,823 B로 같다. 시험 +5(`test_commit_frozen_truth.py`). |
| 2.62.7 | 2026-11-28 | #101 | **정답표 보호·분할 키 설계·AllWISE 순서 키 분리·문헌 행 수집 도구, `typed_close` 재측정, `lit_keep` 합본 행**(PATCH: 분류 결과 같음, 새 스위치는 모두 기본 꺼짐이고 꺼진 출력은 바이트 단위로 같다. 보고서 `WORK_REPORT_2026-11-28d.md`). ① **`typed_close`**: 검토 세션이 고친 규칙으로 내 사본에서 다시 쟀다: 문헌 전용 2,544 → 2,189(옛 규칙 2,121), 새 연결 126행(옛 203), 확장 다리 55 / 0 / 71(옛 103 / 0 / 100), 0.6″ 밖 연결 17행은 전부 판정 불가, 라벨 변화 0; `density`는 판정 가능한 연결의 맞음이 61 % → 30 %로 더 나빠졌다. ② **결정표 10번째 행** `fixed + same,nearest + surveys2 + lit_keep`: 앞 아홉 행은 같고 실사용 COSMOS에서만 다르다(라벨 변화 13 → 2, QSO 라벨 0 → 15). ③ **과제 거**: `build-reference-objects.yml`의 push 트리거를 없애고 두 재생성 워크플로가 기본으로는 커밋본을 SHA-256으로 확인만 하게 했다(`regenerate=true`일 때만 옆 폴더에 씀); 정답표 14개의 `truth_tables_manifest.json`과 시험 8개; 분할 키를 안정 식별자로 바꾸면 객체의 55–59 %가 분할을 옮기고 새 test의 58–63 %가 옛 train(설계만, 분할 고정을 권장); `desi_external` 셀은 창 아래쪽 0.19° 안, 셀 단위 구간은 Wilson보다 1.44배 넓고, 검증 계획 520개 중 54개가 커밋된 참조 표에 없다. ④ **과제 너**: AllWISE `eeMaj` 이득은 전부 순서 키에서 오고(`allwise_order` = `allwise`, `allwise_sigma` = 기준), 2.62.4가 적은 '올바른 연결 +5.2 %'의 대부분은 재라벨이다(어느 객체에 있는가로 +42, 놓침 −51, 앵커 무관 우연 연결 +0.63 %p). 순서 키를 하한 적용 σ로 잡는 `V2_ASSOC_ORDER_KEY=floored`는 +129 / −147 / −2.07 %p로 더 낫지만 객체 1.2 %가 바뀌고 동점이 늘어 기본으로 올리지 않았다. 섞기 재현성 0 유지. ⑤ **과제 더**: 깊은 COSMOS 26개 영역의 NED·SIMBAD 행만 모으는 워크플로·수집기·오프라인 병합·분석 도구와 시험 15개(수집은 이 환경에서 실행하지 못했다). ⑥ **객체 위치 잔차**(정답 대비 객체 위치): 순서 `new` 0.5″ 밖 4.51 %, `file` 4.46 %, `floored` 3.27 %; AllWISE 앵커 객체는 중앙값 0.78″·71 %가 0.5″ 밖; 그룹을 두고 출력 위치만 가장 정밀한 구성원으로 하면 3.16 %(설계 검토, 구현 안 함). ⑦ **병합 전 검토**: Stage 1 `load()`가 순서 키 인자로 행마다 위치 오차·PSF를 다시 계산하던 것을 한 번으로(NGC 4522 0.93 → 0.84 s, main 0.86 s, 출력 바이트 동일); 결정표 b를 병합된 도구로 다시 만들어 세 스위치·`lit_keep` 행의 새 연결 상한 셀을 빈칸으로(앞 9행이 main 표와 셀 단위 동일); 2.62.4 행의 "+5.2 %"는 이 행에서 정정(대부분 재라벨, `right_object` +0.44 %); 2.61.0 보고서에 위치 꼬리 정정 절(0.5″ 밖 4.46 → 4.51 %); `NEXT_RELEASE_DOCS.md`에 플레이트 142 대 84, 검증 계획 54/520 누락, 2.61.0 위치 꼬리. ⑧ **Codex 검토 5건**: `right_object`가 앵커에 따라 움직이던 것(`rightly_alone`이 짝을 아무 객체도 갖지 않은 행까지 포함): `measure_association.py`가 `alone_identified`·`alone_unidentified`로 나누고 `right_object = correct + alone_identified`. 그래서 ④의 +42·+129는 잠정값이고 다시 잰다. 또 문헌 수집 워크플로가 실패한 영역의 부분 결과를 잃던 것, `run_variant.py`가 최상위 파일을 영역으로 잡던 것, 문헌 분석이 QSO 수를 0으로 쓰던 것(빈칸으로), 매니페스트 결정성 시험이 허용된 특징 갱신에 실패하던 것(짝 폴더는 이름으로 비교)을 고쳤다. 재검토 2건: 안 붙은 섞인 행도 자기 객체로 읽어(`alone_identified` / `alone_wrong` / `alone_unidentified`, missed 판정과 무관) `right_object`·`wrong_object`·`unidentified`가 앵커에 무관해졌다. 분할 키 연구에서 소비 도구가 가르지 않는 `lamost_star_external`을 이동 표에서 뺐다(범위는 그대로). 시험 648. |
| 2.62.6 | 2026-11-28 | #100 | **무효였던 수치의 재측정, 세 스위치를 함께 켠 결정표 행, 결과 폴더마다 `run_info.json`, 조각·순서 규칙의 고침/깨짐 재채점**(PATCH: 측정 도구와 채점 열만 바뀌고 분류 결과는 같다. 보고서 `WORK_REPORT_2026-11-28c.md`, 작업 세션의 2.62.7 후보). ① **정정(병합된 행은 고쳐 쓰지 않는다)**: 2.62.2의 결정표 교환 열 `same,nearest` 10 / 6 → **4 / 0**, `+surveys2` 96 / 2 → **94 / 0**(확인 140; 보정 12 / 6 → 6 / 0, 76 / 1 → 75 / 0). 2.62.2·2.62.3의 단위 수정 1차 라벨 변화 28 → **27**, 앵커가 넘어간 객체 86 → **118**, 이동 중앙값 0.60″ → **0.45″**(고친 비교 도구). 2.62.4의 AllWISE `eeMaj` 올바른 연결 +5.1 % → **+5.2 %**(main 기본 `legacy`에서 다시 잼). 2.60.11의 `m15hc` 라벨 "+10 −1 / +9 −1"과 2.61.0의 "+10"은 정답마다 객체 하나를 골라 읽은 값(`pick`)이다. 0.5″ 안에 기대 클래스 객체가 있는지(`exists`)로는 `m15hc` 보정 +6 −0(p 0.031)·시험 +1 −0(p 1.0)이고, 2.61.0은 클래스만 보면 깨짐 3 / 고침 1(p 0.625)이며 나머지는 앵커가 0.5″ 고리를 드나든 위치 효과다(보정 −36, p 0.009). 이 판에서 `m15hc` 값을 이 세션의 2026-11-24 깊은 COSMOS 출력으로 독립 재현했다. 25f·25g·27_setc_ab 보고서 끝에 정정 절을 붙였다. ② **세 스위치 행**(`fixed`+`same,nearest`+`surveys2`): 확인 140개는 `same,nearest`+`surveys2`와 모든 열이 같다(96/143, 표본 밖 QSO 74/deg²). 보정 169개는 퀘이사 88 → 89/150, 표본 밖 QSO 95 → 93이다. 분광 QSO 막힘 0/32, Chandra 1형 잃음 0/123, 깊은 COSMOS 1차 라벨 변화 198 → 199. 실사용 문헌 QSO 16개는 여전히 모두 막힌다(`lit_keep`이 푼다). ③ **`run_info.json`**(`benchmark/run_info.py`): 커밋·dirty, `V2_*`, 코드가 실제로 읽은 유효값(하위 프로세스), 시각, 입력 SHA-256. 측정 도구 48개를 연결했고, 79개는 `run_info_pending.txt`에 있다. 새 `--out` 도구는 시험이 막는다. CLAUDE.md에 한 줄을 넣었다. ④ **검토에서 고친 것**: `run_info`가 심볼릭 링크 폴더를 빈 목록으로 해시하던 것(`os.walk(followlinks=True)`, 커밋된 `regroup_new_order` 기록 1개의 입력 해시는 무효), 저장소 안에 결과를 쓰는 도구가 자기 출력 때문에 늘 `dirty`로 기록되던 것(자기 출력과 기록은 상태 검사에서 뺀다), Codex 검토 2건(`run_stage1.py`가 워커가 실제로 쓰는 환경 대신 호출한 셸의 환경을 기록하던 것; `faint_cost classify`·`run_stage1`·`run_pe`가 이미 있는 출력을 건너뛰면서도 그 출력을 이번 실행에 돌리던 것: `run_info.reuse_info`로 이번에 계산한 것·넘겨받은 것과 넘겨받은 것의 출처를 적는다), 작업 가지에 없던 `third_candidate.py`의 연결, 결정표 도구가 세 스위치 행에 `same_nearest`의 새 연결 상한을 넣던 것(빈칸으로; `exchange.csv`를 2.61.8 결과에서 복사해 커밋된 입력만으로 재현, 34열 셀 단위 동일 + 상한 4열). 다음 릴리스 문서 목록 `document/NEXT_RELEASE_DOCS.md`를 새로 두었다. 시험 612. |
| 2.62.5 | 2026-11-28 | #99 | **`unit-tests.yml`이 모든 PR에서 돈다**(PATCH: 분류 결과 같음). `pull_request`의 경로 필터를 지웠다. 이유: 이 검사를 필수 검사로 지정하면, 필터가 건너뛴 PR은 검사가 보고되지 않아 병합이 막힌다("Expected — Waiting for status to be reported"). 필수 지정 여부와 무관하게 "어떤 PR이든 시험이 돈다"가 맞는 기본이다. 비용은 PR push마다 2–3분이다. main push의 필터는 그대로 두었다(필수 검사는 PR에서만 읽히고, 수집 워크플로의 데이터 커밋은 시험이 필요 없다). `test_ci_test_set.py`에 이를 고정하는 시험을 더했다(옛 워크플로에서 실패). 필수 검사 지정은 저장소 설정이라 사용자가 한다(체크 이름: 워크플로 "Unit tests"의 job `tests`). 시험 591. |
| 2.62.4 | 2026-11-28 | #98 | **차 보완·과제 타·파·하를 한 번에 병합: 저위도 교환 재측정, 시험 전부를 도는 CI, 정답 수집 순서 의존 조사, 문헌(NED·SIMBAD) 행과 카탈로그 위치 오차 스위치(모두 기본 꺼짐)**(PATCH: 기본 출력은 그대로이고 실사용 3개 필드의 Stage 1이 main과 바이트 단위로 같다. 작업 세션의 2.63.0–2.63.3 후보를 main 2.62.3 위에 다시 매김. 보고서 `WORK_REPORT_2026-11-27h.md`(보완 절), `…28a.md`(타·파), `…28b.md`(하)). **차 보완**: 고친 `combos_table.py`(긴 표)로 저위도 교환을 다시 쟀다. same_nearest 잃음/얻음 10/6 → 4/0, 조합 96/2 → 94/0. 깨진 COSMOS 라벨의 객체별 표와 r 없는 99개 전이표를 더했다. `same`이 상위 2개만 보는 특성을 시험으로 고정했다. **타**: `.github/workflows/unit-tests.yml`이 CLAUDE.md의 명령(`Preprocess/tests Classifier/tests app/tests`)을 offscreen Qt로 PR·main push마다 돌린다. 건너뛴 시험과 시험이 0개인 폴더는 실패로 친다(`assert_no_skips.py`, `test_ci_test_set.py`). **파**(조사만): 순서 의존으로 만든 정답 표 11곳을 찾았다. 커밋본을 덮을 수 있는 자동 경로 2곳은 지금은 돌지 않는다(검토에서 확인). **하**: 실사용 COSMOS 2′의 문헌 전용 객체 2,544개는 대부분 정말 광학 탐사에 없다. 스위치 `V2_ANNOT_ASSOC`(`typed_close`·`density`·`err`), `V2_POSERR_NATIVE`(`allwise`·`allwise_raw`·`galex`), `V2_LOWLAT_QSO=lit_keep`을 넣었다. `typed_close`(0.6″, COSMOS2020의 문헌 반경)는 Codex 검토에 따라 거리를 탐사 앵커가 아니라 같은 카탈로그의 typed 행들 사이에서 재도록 고쳤다(앵커 기준은 앵커 양쪽 0.5″의 두 항목, 1.0″ 떨어진 것을 합쳤다). 고친 규칙은 같은 로컬 사본에서 문헌 전용 2,472 → 2,142(옛 규칙 2,058), 새 연결 148행, 사전 다리 84 / 0 / 64(옛 규칙 159 / 1 / 81), 라벨 변화 2개(옛 규칙 1개: STAR→GALAXY)다. 작업 세션 사본에서 옛 규칙으로 잰 2,544 → 2,121, 103 / 0은 보고서 §3에 그대로 두고 옛 규칙의 값이라고 적었다(한 영역). AllWISE `eeMaj`는 처리 순서 키를 바꿔 올바른 연결 +5.1 %, 거짓률 같음. 섞기 재현성은 두 스위치 모두 0. 검토에서 순서 키가 하한 없는 형식 오차를 쓰는 문제(2MASS에도 해당)를 다음 과제 후보로 적었다. 시험 590. |
| 2.62.3 | 2026-11-28 | #97 | **VizieR가 적어 둔 위치 오차 열의 단위를 기록했다: VLASS `e_RAJ2000`은 deg, NVSS `e_RAJ2000`은 s로 2.62.2의 `fixed` 읽기가 맞다**(PATCH: 코드·출력 그대로, 기록과 확인 도구). ① **무엇**: `v2_vizier_units.yml` 첫 실행(run 46087889093, CfA 미러가 답함; 스트라스부르 404)에서 열 단위를 읽어 `benchmark/position_errors/UNITS.md` 1b절에 적었다. NVSS `e_RAJ2000`은 **s**(시간 초), `e_DEJ2000`은 arcsec로 문서화되어 있어 2.62.2의 `fixed` 변환이 맞다. LoTSS·TGSS·GALEX·AllWISE·2MASS·CSC·eRASS1·4XMM·FIRST는 모두 코드가 가정한 단위(arcsec, CSC는 95 % 반경)와 같다. VLASS(`J/ApJS/255/30`)는 0.1° 원뿔에 행이 없어 메타데이터를 받지 못했다. 그래서 `dump_vizier_units.py`의 VLASS 원뿔을 0.5°로 넓혀 다시 돌렸다(run 46088138972). `e_RAJ2000`·`e_DEJ2000`가 **deg**("1-sigma uncertainty in RA (E_RA)")로 문서화되어 있어 `fixed` 변환이 맞다. ② **왜**: 기본값을 `fixed`로 바꾸기 전에 문서의 단위를 확인한다(작업 규칙 1, 2.62.2 병합 전 검토). ③ **다음**: 두 단위가 모두 문서로 확인되었다. `fixed`를 기본으로 하는 MINOR(1차 라벨 28개 변화)는 검토 세션의 결정을 기다린다. 작업 세션이 앵커 변화(구성이 같은 객체 포함)와 저위도 교환을 다시 잰 뒤, 세트 C는 다른 라벨 변경 후보와 묶어 한 번에 채점한다. |
| 2.62.2 | 2026-11-28 | #96 | **(가) 과제 차: 탐사 수 스위치와 1단계 모호 해소를 함께 켠 결정표(측정만), (나) 과제 카: 위치 오차 열 단위 수정을 스위치로 넣음(기본값은 예전 읽기)**(PATCH: 기본 출력은 그대로. 작업 세션의 2.61.10·2.62.0 후보를 한 번에 병합하며 번호를 다시 매김. 카의 기본값은 `V2_POSERR_UNITS=legacy`로 두었다. VizieR 문서의 단위를 아직 읽지 못했기 때문이다(CDS 장애, 이 환경에서 `cdsarc`에 닿지 않음). 문서 확인 뒤 `fixed`를 기본으로 하는 MINOR에서 1차 라벨 28개가 바뀌며, 세트 C는 그때 다른 라벨 변경 후보와 묶어 한 번에 채점한다. 확인 도구는 수동 워크플로 `v2_vizier_units.yml`(미러 순환 사용). 보고서 `WORK_REPORT_2026-11-27h.md`·`…27i.md` 각 끝의 병합 전 검토 절.) **(가)** **탐사 수 스위치(`surveys2/3`, `spectro_keep`)와 1단계 모호 해소(`same,nearest`)를 함께 켠 조합의 결정표를 냈고, 2.61.8의 고침/깨짐 수를 정정했다**(PATCH: 측정 도구·표·문서·정정과 `label_changes.py` 결함 수정만, 기본 동작과 결과는 같다, 보고서 `WORK_REPORT_2026-11-27h.md`, 표 `benchmark/lowlat_qso/results_2026-11-27h/decision_table.csv`). ① **무엇**: 8행 결정표(base, surveys2, surveys3, surveys2+spectro_keep, same,nearest, same,nearest+surveys2(+spectro_keep), same,nearest+surveys3): 저위도 보정 169·확인 140 원뿔(표본 퀘이사, 표본이 아닌 QSO 라벨 밀도의 전체·LS 있는 원뿔·없는 원뿔 영역 부트스트랩, 위치로 짝지은 교환), 분광 QSO 32, 깊은 COSMOS 26(Chandra type 1 손실·후보 표시 순도/재현율), 실사용 3개 영역, COSMOS2020 연관 지표; 도구 `combos_table.py`, `decision_table_combos.py`, `recount_fixed_broken.py`, `faint_cost.py` 변형 3개. 행마다 보정/확인 이력을 적었다(아무것도 맞추지 않은 표본은 세트 C뿐). ② **왜**: 두 스위치를 따로만 쟀고, 연관을 고치면 `spectro_keep`이 필요 없어지는지와 합쳤을 때 효과가 더해지는지 몰랐다. 모든 행을 `V2_POSERR_UNITS=legacy`(2.62.0 이전 읽기)로 돌려 스위치만 다르게 했다. ③ **측정**: 확인 140 원뿔에서 표본이 아닌 QSO 라벨 175 → 81(`same,nearest+surveys2`, `surveys2` 단독과 같음; `surveys3` 계열 36), 표본 퀘이사 95 → 96/143, 잃는 퀘이사 0. 분광 QSO 32개: 기본 연관에서 `surveys2/3`가 5/32를 막고 `same,nearest`에서는 `spectro_keep` 없이 0/32(Wilson 상한 10.7 %, `spectro_keep`을 만든 표본이라 독립 아님). 깊은 COSMOS: Chandra type 1 AGN 모든 행에서 0/123 손실, 123 → 124(`same,nearest`), 후보 표시 22–24 순도 0.365·재현율 0.468 불변, 탐사 1개짜리 QSO 라벨 36/51개(`surveys2/3`)가 막힌다. **새로 드러난 비용**: 실사용 COSMOS 영역의 QSO 라벨 16개는 전부 NED·SIMBAD에만 있는 객체이고 `surveys2/3`가 16개를 모두 막는다(`spectro_keep`은 분광 규칙만 예외). ④ **정정**: 2.61.8의 "고침 2 / 깨짐 3, p = 1.00"은 LS r 등급이 있는 객체만 센 값이다. 짝지은 객체 전부로는 확인 **20 / 5(p = 0.0041)**, 보정 14 / 3, 26개 34 / 8이고, 0.5″ 안에 기대 클래스가 있는지로는 1 / 2이다(이득은 가장 가까운 객체가 합쳐진 객체가 되는 것). 깨진 5개는 모두 GALAXY 객체가 0.10–0.35″에 남아 있다. "틀린 연결 0"은 늘어난 연결 98개 중 정답이 알려진 85개의 값이고 Wilson 상한 4.3 %라 "1 % 이하" 기준은 통계적으로 확인되지 않았다. `label_changes.py`의 `attrs` 결함(두 필드의 미짝 객체 수가 다르면 죽음)을 고쳤다. ⑤ **기본값은 그대로**. 한계: 분광 32개 비독립, 깊은 COSMOS의 진실은 X선 type 1, 실사용 영역은 위도 한계를 푼 실행, `best`·`all`·`profiles`의 정답 라벨은 입력이 지워져 재집계하지 못했다. **(나)** **1단계가 위치 오차 열의 단위를 카탈로그별로 바르게 읽는 스위치 `V2_POSERR_UNITS=fixed`: VLASS `e_RAJ2000`은 도(×3600), NVSS `e_RAJ2000`은 시간 초(× 15 cos δ)**(작업 세션 후보는 `fixed` 기본의 MINOR였다. 병합 판은 기본 `legacy`라 출력이 그대로다. 켜면 영향 영역에서 객체의 앵커·위치와 일부 연결·라벨이 달라진다. 보고서 `WORK_REPORT_2026-11-27i.md`, 근거표 `benchmark/position_errors/UNITS.md`, 사전기록 `PREDICTIONS.md`). ① **무엇**: `association_model.native_radec_errors_arcsec`(카탈로그별 변환), `V2_POSERR_UNITS`(`legacy` 기본·`fixed`, 다른 값은 오류), 근거 코드 주석. 22개 카탈로그의 위치 오차 열 전수표(수집기 열, 문서의 단위, 코드의 가정, 근거 수준), 도구 `check_units_from_rows.py`·`run_pe.py`·`compare_by_members.py`·`summarize_compare.py`·`dump_vizier_units.py`(VizieR가 저장한 열 단위를 찍음, 네트워크 필요), 시험 16개. Fleuren et al. 2012의 arXiv 번호(1202.3891)와 식 번호를 원문으로 확인해 문헌 문서의 "읽지 못했다"를 고치고 `posterior_calibration.py`의 신뢰도 식 번호(eq. 6 → 3)를 바로잡았다. ② **왜**: VLASS 표의 `e_RAJ2000`은 같은 표의 `e_RAMdeg`와 384행 모두 같고(중앙값 0.079″), 코드는 초각으로 읽어 오차가 ~3×10⁻⁵″(쌍 바닥값 0.02″)였다. 처리 순서가 위치 오차 순이라 VLASS 행이 고유운동이 있는 Gaia 다음으로 먼저 처리되어 광학 행의 앵커가 되곤 했다. NVSS는 RA 오차가 시간 초라 RA·Dec 오차비가 0.071로 나왔다(시간 초로 읽으면 0.94, 등방이면 1). ③ **측정**(저장된 22개 카탈로그 약 86만 행: 오차가 바뀌는 것은 VLASS 314행, NVSS 70행뿐): 영향 영역 179개(객체 366 964개, 전체 338개 중)에서 광학 행을 가진 채 전파가 앵커인 객체 116 → 55, 객체 수 −37, VLASS 행 중 비전파 검출과 한 객체인 것 151 → 173, 1차 클래스 28개 변화(23개는 분류되지 않았던 단편이 분류된 객체에 흡수, 5개는 분류된 객체의 클래스 변화), `compact_class` 0, `subclass` 46, `extragalactic_class` 16. COSMOS2020 진실로 본 AllWISE·2MASS·GALEX 거짓·놓침은 1행 이내로 같다. **예측 일부가 틀렸다**: 연결이 바뀐 VLASS 행 26(예측 ≤ 10), NVSS 15(≤ 2), 객체 수 −37(±10), 1차 변화 28(0–10); 맞은 것은 앵커(−53 %)와 컴팩트 축 0. 그리고 "전파·X선은 1차에 기여 0"은 정확하지 않다(`radio_log_r`·`xray_log_fx_fo` 계수가 있다). ④ **기본값이 바뀐다**: 세트 C 재채점과 검토 세션의 결정이 필요하다(1차 변화는 0.008 %). `.github/workflows/v2_scientific_cross_validation.yml`이 `association_model.py` 변경으로 병합 뒤 자동으로 돈다. ⑤ **한계**: VizieR ReadMe 원문은 이 환경에서 읽지 못했다(VLASS·NVSS 판정은 데이터 근거, `dump_vizier_units.py`로 닫을 수 있음); 전파 연결이 맞는지는 진실이 없어 못 쟀고(VLA-COSMOS 3 GHz가 후보이나 받지 못함); VLASS 계통 오차(0.5″/1″, `profiles`)·PS1 오차 하한은 이번에 재지 않았고; AllWISE `eeMaj`·GALEX `Nerr`는 단위 문제가 아니지만 읽히지 않는다. **Codex 검토로 고친 도구**: `combos_table.py`가 위치 교환을 넓은 표로 넘겼다(main의 `lowlat_exchange.py`가 거부함). 그래서 결정표의 저위도 "기준 대비 제거·추가" 열은 무효이고 재측정이 필요하다. `compare_by_members.py`가 구성이 같은 객체의 앵커 변화를 빠뜨렸다. 그래서 보고서 i의 "앵커가 넘어간 곳 86개"와 위치 이동은 적게 잡혀 있다. 시험 565. |
| 2.62.1 | 2026-11-27 | #95 | **정답 목록을 동결하기 전에는 과학 교차 검증의 push 실행이 아무것도 하지 않고(SKIPPED_UNFROZEN), 정답 질의는 필요한 열만 받는다**(PATCH: 분류 결과·출력은 그대로, 워크플로와 정답 빌더, 보고서 `WORK_REPORT_2026-11-27g.md` 11절). ① **무엇**: `build_independent_truth_sets.py --run-mode`가 워크플로의 방식을 정한다(`candidate` 동결 실행, `true` 동결 목록 사용, `false` 동결 전 수동 실행 UNFROZEN, `skip` 동결 전 push). `skip`이면 정답 빌드·검증·집계를 건너뛴다. 이때 경고와 단계 요약에 `SKIPPED_UNFROZEN`을 남긴다. `truth/fixed/truth_manifest.json`이 생기면 저절로 꺼진다. 정답 질의(`_vizier`)는 빌더가 읽는 열(식별자·등급·품질·위치)만 요청한다. 그 답이 실패하거나 열이 빠지면 전체 행(`**`)으로 다시 묻는다. ② **왜**: 2.62.0부터 동결 전 실행은 표 전체(ASAS-SN II/366 약 69만 행, 모든 열)를 받는다. 동결 전에는 병합마다 그 질의가 다시 나가는데, 결과는 UNFROZEN이라 판끼리 비교할 수 없고 장애 중에는 커밋되지도 않는다(검토 세션). 동결·재동결 질의도 II/366의 경우 필요한 열이 다섯 개뿐이다. ③ **측정**: 시험 4개 추가(방식 결정, 동결 뒤 자동 해제, 좁은 질의, 실패·누락 시 전체 행). 전체 547개 통과, 워크플로의 단위 시험 단계(저장소 루트 pytest) 105개 통과. ④ **한계**: VizieR가 모르는 열 이름을 받았을 때 오류인지 무시인지는 여기서 확인하지 못했다(어느 쪽이든 전체 행으로 다시 묻는다). |
| 2.62.0 | 2026-11-27 | #94 | **과학 교차 검증 워크플로가 정답 목록을 고정하고, 장애가 있던 실행을 DEGRADED로 표시하며, `models.json`을 자동 커밋하지 않는다**(MINOR: 작업 세션의 2.61.9 후보에 검토에서 `models.json`을 장애 실행 전 값(e19159e)으로 되돌린 것을 더함. 주 라벨과 high_confidence는 그대로이고 바뀌는 출력은 `variability_reliability` 열뿐이다. RR Lyrae 점수 0.9에서 신뢰도 0.153 → 0.358, LPV는 0.866 → 0.866. 워크플로와 검증 도구, 보고서 `WORK_REPORT_2026-11-27g.md`). ① **무엇**: `Classifier/truth/deterministic.py`(순서와 무관한 SHA-256 bottom-k 선택)와 매니페스트·`--verify`·`--require-complete`를 가진 정답 빌더(표 전체 질의, 실패한 유형은 오류), 검증기의 시드 표본·수집 오류 행 재평가·`run_status` OK/DEGRADED(오류, 평가 중단, 기준선 대비 커버리지 하락 0.05), `aggregate_independent_truth.py`(워크플로의 heredoc을 스크립트로), `fit_axis_calibration.py --fitted-on-json`(출처 기록), `push_with_retry.sh`의 `PUSH_PREFER=ours`. 워크플로: 정답은 `truth/fixed`(없으면 UNFROZEN으로 같은 결정적 목록을 만듦), 입력 `freeze_truth`·`refit_calibration`·`commit_degraded`, DEGRADED 실행은 아티팩트만, **`models.json`은 커밋하지 않음**, "Unit tests" 단계를 pytest로. ② **왜**: 질의에 `ORDER BY`가 없어(ADQL 2.1 2.2절: 순서는 임의일 수 있음) 봇 커밋 25개 동안 변광 4개 등급의 표본이 6~7가지, 아카이브 장애로 PN 정확 일치율이 같은 표본에서 0.000~0.892. `models.json`은 예측 파일의 결정적 함수(8개 봇 커밋에서 재적합이 파일을 재현)이고 25번 중 19번 연속 커밋 사이에 바뀌었으며 지금 main의 값(RR Lyrae 0.309)은 장애 실행의 산출물. 병합 실패(run 46050644800)는 같은 파일의 내용 충돌 6번 연속. ③ **측정**: `*_reliability` 열에만 쓰이고 라벨은 안 바뀐다(RR Lyrae 신뢰도 점수 0.9에서 0.153~0.578). CI가 도는 Classifier 시험이 6 → 97개(CI식 환경에서 확인), 존재 541개 중 CI가 도는 수 433 → 524. 새 시험 18개, 전체 537개 통과. ④ **이 컨테이너에서 못 한 것**: 동결 목록 만들기(VizieR 접근 불가)와 기준선 측정은 검토 세션이 `freeze_truth` 실행으로(보고서 7절). 워크플로 자체는 Actions에서 돌려 보지 못했다. **병합 전 검토**(보고서 10절): `models.json`을 411ba89 직전 판(e19159e)으로 되돌림. 근거: 411ba89는 RR Lyrae 정답 집합이 바뀐 장애 날 실행의 산출물이다(250개 중 115개만 남음). 같은 실행에서 AGB 수집기는 VizieR 404였다. e19159e의 RR Lyrae 집합은 25번의 봇 커밋 중 17번 나온 가장 흔한 상태이고 계수 1.366도 그때 값이다. 동결 목록 위 재적합(보고서 §7의 ③)이 이 값을 대신한다. 배포 앱 v2.60.2의 `models.json`은 또 다른 날의 표본이다(RR Lyrae 1.307, LPV 2.627, MIRA 계수 0.0). 다음 릴리스 노트에 적을 일. `PUSH_PREFER=ours`는 이 워크플로의 커밋 단계에만 걸리고, 같은 스크립트를 쓰는 다른 워크플로의 기본값은 그대로다. Codex 검토 반영: `-X theirs`는 충돌하지 않은 다른 실행의 hunk를 남겨 보고서가 두 실행의 섞임이 될 수 있었다. 이제 원격 가지 위에 이 실행의 산출물 경로(`PUSH_PATHS`) 전체를 되써서 다시 커밋한다. 한 표만 실패한 수집기(`*_query_status = error:…`)도 DEGRADED로 판정한다. 다른 정답 목록에서 잰 기준선은 쓰지 않는다(`baseline_mismatch`). 시험 544. |
| 2.61.8 | 2026-11-27 | #93 | **1단계 `ambiguous_new`(2등 점수가 1등의 0.67배 이상이면 검출을 새 천체로 둠)를 재고, 이를 줄이는 선택 스위치 `V2_ASSOC_AMBIG`를 넣었다**(PATCH: 스위치를 켜지 않으면 출력이 이전과 같다, 보고서 `WORK_REPORT_2026-11-27f.md`, 문헌 `LITERATURE_ASSOCIATION_AMBIGUITY_2026-11-27.md`). ① **무엇**: `V2_ASSOC_AMBIG`(쉼표 목록, 기본 꺼짐, 모르는 단어는 오류) = `same`(후보 두 그룹의 앵커가 0.3″ 안이면 한 천체로 보고 붙임), `nearest`(가까운 후보가 0.3″ 안이고 2등이 3배 이상 멀면 붙임), `profiles`(위치 오차 0.6″ 기본값을 받던 SDSS 밝은 점광원 r<20 0.1″·SDSS 관측 시각·VLASS 0.5″/1″·LoTSS ⊕0.2″), `spectra`(LAMOST·SDSS 분광을 DESI처럼 표적으로), `best`(문헌 기준: 항상 최선 후보, 참고용), `all`. 켜면 열 `ambiguity_resolution`이 생긴다. `V2_ASSOC_DIAG=1`은 후보 두 개의 점수·거리를 열로 쓴다(기본 꺼짐). 측정 도구 `benchmark/association_ambiguity/`(위치로 객체를 짝짓는 라벨 변화·교환표 포함). ② **왜**: `ambiguous_new`가 정확한 일치를 버린다는 의심. 0.67은 문헌 값이 아닌 2.38.0의 공학적 문턱이고(Marrese 2017·2019는 최선 이웃을 그냥 채택, NWAY는 2등을 표시만 함), 모호 행의 74 %(해상도 높은 행)는 같은 정답 천체의 조각이다. ③ **측정**(문턱은 보정 필드만으로 정하고 확인 세트는 한 번만 잼, 선기록 `PREDICTIONS.md`): `ambiguous_new`는 검출의 0.2–0.8 %(AllWISE 1.7–3.5 %, GALEX 5–12 %)이고 2.60.9 놓침의 AllWISE 25.5 %·GALEX 50.6 %가 이 경로다. 확인 COSMOS 17개 필드에서 `same,nearest`는 정답 연결 AllWISE +46·GALEX +32, **틀린 연결 0**, 놓침 −1.17 / −1.04 pp, 추가 조각 객체 1493 → 1393, 주 라벨 107개(0.064 %) 변경(고침 2·깨짐 3, McNemar p=1.0). 저위도 확인 140개 원뿔에서 QSO 재현율 95 → 96/143, 샘플이 아닌 QSO 라벨 175 → 171. 분광 QSO 중 `surveys2/3`가 보류하던 5/32가 0/32. `best`는 틀린 연결 순증 AllWISE +4·GALEX +14(검토 뒤 정정: 처음 표는 양쪽 모두 붙은 행의 결과 변화를 빼서 +5·+13)라 제안하지 않는다. `profiles`는 처음 판(SDSS type 6 전부 0.1″)이 SDSS 330행을 갈라 조각 +22를 만들어 밝은 점광원으로 줄였고 이득이 없어 제안하지 않는다. 섞기 차이 0, Stage 1 시간 차이 없음(3.8 s/필드). ④ **기본값은 그대로**: 켜면 주 라벨이 바뀌어 세트 C 채점이 다시 필요하다. 제안은 `V2_ASSOC_AMBIG=same,nearest`이고 결정은 검토 세트 몫이다. ⑤ **알려진 한계**: `surveys2/3`와 함께 켠 거짓 QSO 제거량은 재지 않았다; 저위도 `profiles` 단독 효과는 분리하지 못했다. **병합 전 검토**(보고서 11절): 문턱은 첫 커밋부터 그대로이고 확인 결과는 그 뒤 커밋에서 처음 나옴; 틀린 연결 0/85(95 % 상한 4.2 %); 깨진 라벨 3개는 미식별; VLASS 오차 단위는 기본 경로에서 그대로(별도 과제). Codex 검토로 고친 측정 도구 둘(`compare_variants.py`의 순증이 양쪽 모두 붙은 행의 결과 변화를 빠뜨림, `lowlat_exchange.py`가 번호가 밀린 객체에 기준 변형의 좌표를 씀 → 긴 표 `qso_labelled_not_sample_long.csv.gz`)과 `profiles`의 SDSS −9999 등급 처리. 저위도 위치 짝짓기 교환표는 무효(재측정 필요). `analyse_ambiguity.py`가 모호 행이 없을 때(`best`) 표를 쓰지 못하던 것도 고침. 시험 519 → 521. |
| 2.61.7 | 2026-11-27 | #92 | **과학 교차 검증 워크플로의 단위 시험이 다시 통과한다**(PATCH: 코드·결과 불변). ① **무엇**: 2.61.6에서 추가한 `Classifier/tests/test_collect_star_gaia.py`가 모듈 첫머리에서 pytest를 가져온다. pytest가 없으면 `unittest.SkipTest`로 모듈째 건너뛴다(pytest로 돌리면 전과 같다). ② **왜**: `v2_scientific_cross_validation.yml`의 "Unit tests" 단계는 pytest 없이 `python -m unittest discover -s v2/Classifier/tests`를 돌린다. 그래서 2.61.6 병합 뒤 main 실행(run 46068934724)이 `ModuleNotFoundError: No module named 'pytest'`로 첫 단계에서 멈췄고, 검증 산출물을 만들지 못했다. 같은 폴더의 `test_compact_pulsar.py`는 pytest를 함수 안에서만 가져와 문제가 없었다. 워크플로에 pytest를 설치하는 안은 버렸다. unittest는 pytest 함수 시험을 모으지 않으므로 설치해도 그 시험은 돌지 않고, 워크플로만 바뀐다. ③ **측정**: pytest를 막은 unittest 발견 실행이 오류 1 → 0(7개 실행, 1개 모듈 건너뜀). pytest 전체 508개 통과(같음). |
| 2.61.6 | 2026-11-27 | #91 | **VizieR 교차대조(`Evaluate WD HR-locus gates`)가 잘린 응답에서 미러를 바꿔 다시 받는다**(PATCH: 정상 경로의 요청·결과는 같다, 보고서 `WORK_REPORT_2026-11-27e.md`). ① **무엇**: `Get_data/throttle.py`의 미러 순환이 HTTP 200이지만 `</VOTABLE>` 앞에서 끊긴 VOTable과 전송 도중 끊긴 본문(`ChunkedEncodingError`, `ContentDecodingError`)을 그 미러의 실패로 판정해 다음 미러를 묻고 그 미러를 뒤로 민다(모든 미러가 자르면 `ChunkedEncodingError`); `distrust_last_mirror()`로 호출자가 못 읽은 응답의 미러를 실패로 표시할 수 있다. `Classifier/collect_star_gaia.py`의 `_vizier_fallback`은 시도마다 그 표시를 하고, 읽을 수 없는 응답이 2번 나오면 배치를 반으로 줄여(500 → … 최소 50) 줄인 크기를 나머지 배치에도 쓴다(연결 거부·오류 상태·시간 초과는 줄이지 않고 같은 크기로 예전처럼 최대 4번 다시 한다). ② **왜**: 워크플로 run 46031822845(2026-11-27)가 CDS XMatch ConnectTimeout 뒤 VizieR 우회에서 `1027:862: no element found`로 4번 연속 실패했다. 잘린 200 응답을 미러 층이 성공으로 기록해 그 미러가 먼저 물렸고, 끊긴 본문은 순환이 잡는 예외에 들지 않았으며, 재시도는 주석과 달리 같은 미러에 갔다. 같은 요청(500개 위치)은 같은 곳에서 잘리므로 미러를 바꾸고 크기를 줄여야 한다(이 컨테이너에서도 CfA가 500개 위치 요청을 `Connection reset by peer`로 끊었다). ③ **측정**: 시험 14개 추가(`test_vizier_mirrors.py` +6, `test_collect_star_gaia.py` 8; 전체 499개 통과). 같은 100개 위치의 실제 VizieR 응답으로 이전 코드와 이번 코드의 교차대조 표가 같고(95행 × 234열) `evaluate_wd_hr_gates.py` 결과 JSON도 바이트 단위로 같다. ④ **한계**: 이 컨테이너는 VizieR 미러가 대부분 막혀 있어(CfA 504 60 s, IDIA ProxyError 301 s …) 500개 위치 실데이터 전체는 받지 못했다; 워크플로를 한 번 돌려 확인해야 한다. **병합 전 검토**(보고서 9절): 잘림 판정은 VizieR 미러 호스트 요청에만 걸리고, 그 요청은 모두 VOTable이라 TSV·FITS·JSON·gzip 전송·행 0개 응답을 오판하지 않음. 실패 기억 공유는 기존 시간 초과와 같은 길(같은 기계 안, 좋은 답이 지움; 세트 C 작업은 러너가 달라 공유 없음). 고침: 모든 미러가 실패한 요청 뒤 `distrust_last_mirror`가 이전 배치에 잘 답한 미러를 밀던 것(요청 시작 때 `last_host`를 지움). 코드 검토 반영: 잘린 답 뒤 다른 미러의 연결 오류가 잘림 신호를 덮어 배치를 줄이지 못하던 것(잘림 오류 우선), astroquery 캐시 때문에 재시도가 같은 읽을 수 없는 본문을 다시 읽던 것(재시도는 `cache=False`), 전송 중 끊긴 본문(`ChunkedEncodingError`·`ContentDecodingError`)도 같은 잘림 신호로 우선, 마지막 미러의 오류 상태(404·5xx)보다도 잘림이 우선. CI 반영: 처음 판이 도달 실패까지 크기마다 2번만 시도해 VizieR 장애에서 예전(4번)보다 빨리 멈추던 것(PR의 `Validate WD Subtype` 실행이 404 → 시간 초과로 2번 만에 끝남; 이제 최대 4번, 읽을 수 없는 응답만 2번 뒤 반으로). 실사용 수집 3개 영역(main 대 이 브랜치, 같은 시각): 30개 수집기의 행 수가 같다(NGC 4522 1,128, COSMOS 6,453; 은하면은 main 쪽 NED 오류 하나만 다름, NED는 VizieR가 아님). CI의 WD 워크플로 3개는 오늘의 CDS 장애로 실패(main도 같은 단계 실패): WD HR 교차대조 단계에 미러별 요청 로그(`V2_HTTP_LOG=1`)를 켜서 본 결과, 500개 위치 요청에 스트라스부르 404, CfA 504(60 s 게이트웨이 제한), NAOJ·IUCAA·China-VO 연결 불가, IDIA 300 s 시간 초과(한 번만 453 s에 성공); 잘림은 없었다. 시험 499 → 508. |
| 2.61.5 | 2026-11-27 | #90 | **탐사 수 스위치가 어두운 퀘이사·분광 QSO에 치르는 비용**(PATCH: 새 스위치 `spectro_keep`도 기본 꺼짐이라 기본 결과는 2.61.4와 같다, 보고서 `WORK_REPORT_2026-11-27d.md`, 설명 `benchmark/lowlat_qso/LOWLAT_QSO.md` 8절, 표 `benchmark/lowlat_qso/results_2026-11-27c/`). ① **(a) 검토된 탐사 단위 세기로 다시 분류**: 보정 169 + 확인 140 영역, 변형 5개 모두 커밋된 표와 객체 단위까지 같다. ② **(b) `spectro_keep`**: 스펙트럼 등급 QSO(SPC-SDSS/DESI/LAMOST-003, raw score ≥ 0.5)는 `surveys2`/`surveys3`/`pm`으로 막지 않는다. 저위도 290개 원뿔에 분광 수집기만 돌려 보니 스펙트럼 등급 QSO 34개, 기준이 QSO로 부른 32개 중 `surveys2`·`surveys3`가 각각 5개(16 %)를 막고(모두 LAMOST 행 하나뿐인 객체, 표본 퀘이사 자신) `spectro_keep`이면 0개. 블라인드 측정에는 스펙트럼이 없어 영향이 없다. ③ **(c) 확인용 수집 시각**: 13:15:59(스크립트)·13:16:02(첫 영역)~14:08:24 UTC, 예측 커밋 8b108c2(13:15:51)의 8초 뒤. ④ **어두운 쪽 비용(위도 한계를 푼 깊은 COSMOS 26개 영역)**: 기준이 QSO로 부른 Chandra 1형 AGN 123개 중 잃은 것 0(상한 3.0 %; r < 22 0/97, 22–24 0/26, 분광 1형 0/107), `wise_second`도 0. 기준은 탐사 1–2개의 1형 AGN 90개를 하나도 QSO로 부르지 않아(상한 4.1 %) 막을 맞는 라벨이 없다. 거짓 쪽: 은하 7개 중 2·4개, 2형 14개 중 1·2개 제거, r ≥ 24의 QSO 라벨 25개 → 4·1개. ⑤ **천장(구조적 한계)**: LS 밖 저위도 원뿔의 PS1 i 21–22 객체 중 탐사 3개 이상은 1.0 %(2개 이상 16.4 %), i ≥ 22는 0.7 %(8.0 %) → LS 밖에서 `surveys3`는 i ≳ 21을 QSO로 부를 수 없다. COSMOS 1형 AGN은 r 22–23에서 3개 이상 84.6 %(LS 없이 67.9 %), 23–24에서 54.1 %(21.3 %). 벤치마크: SDSS 하늘 분광 퀘이사 중 탐사 3개 미만 12.6 %(SDSS 영상을 한 탐사로 세면 0.4 %), DESI 퀘이사 r ≥ 22의 33 %. ⑥ **결정표**(`decision_table.csv`): `surveys2 + spectro_keep` = 거짓 QSO 159 → 74 deg⁻², 맞는 라벨 손실 0(밝은 표본 0/143·0/150, COSMOS 0/123, 분광 0/32); `surveys3` = 159 → 32이지만 어두운 쪽 천장이 낮다; `wise_second` = 159 → 129. 기본값은 바꾸지 않았다. ⑦ **한계**: 세트 A/B 원자료(`validation-data` 브랜치에만 있고 건드리지 않음)에서는 재지 못했고 bngp_162p01 한 개도 조사하지 못했다; COSMOS 정답은 Chandra 1형이라 X선에 안 잡히는 퀘이사는 없다; 스펙트럼은 LAMOST DR5 카탈로그·SDSS·DESI만이고 SIMBAD/NED 유형은 수집하지 않았다. 시험 8개(전체 484개 통과), A/B 변형 `llsurveys2spectro`·`llsurveys3spectro`. **병합 전 검토**(보고서 끝, `LOWLAT_QSO.md` 8.3 정정·8.7): `surveys2`/`surveys3`가 막은 분광 QSO 5개는 영상 대응이 없는 것이 아니라 1단계가 LAMOST 행을 `ambiguous_new`로 따로 둔 것(LAMOST는 위치 오차 기본값 0.6″, 대상 일치는 DESI만)이라 탐사 수가 실제로 틀렸다; `spectro_keep`은 이 연관 결함을 가리는 임시 조치로 적고 1단계 고침 뒤 재측정을 요구. COSMOS '잃은 것 0'은 기준이 탐사 1–2개 1형 AGN을 애초에 부르지 않아 측정되지 않은 것이라고 구분. `sdss_sky` 12.6 %는 탐사 6개뿐인 특징 묶음의 상한이고 '+SDSS 영상' 0.42 %가 실사용에 가깝다. 코드 검토 반영: 벤치마크 비용 표의 등급이 PS1 대신 LS를 먼저 쓰던 순서를 고쳐 다시 만듦(DESI r ≥ 22의 탐사 3개 미만 33 → 45 %, 결정표 DESI 천장 0.669 → 0.554). |
| 2.61.4 | 2026-11-27 | #89 | **출력 표에서 열 80개가 사라진다(같은 값은 `<카탈로그>__<이름>` 열에 있음, 옛 열은 `V2_KEEP_SHARED_BARE=1`로 복원).** **둘 이상의 카탈로그가 같은 이름으로 내는 "접두어 없는 열" 80개를 Stage 2가 쓰지 않는다**(PATCH: 분류 결과는 같다, 다만 출력 표의 열이 바뀌는 인터페이스 변화라 검토에서 MINOR로 볼 수도 있다. 보고서 `WORK_REPORT_2026-11-27c.md`, 표·도구 `benchmark/shared_columns/`). ① **무엇**: `02_integrate_objects.py`가 `type`(Legacy Surveys 문자열과 SDSS 정수), `pmra`/`pmdec`(Gaia와 SIMBAD), `RAJ2000`(7개 카탈로그), `objid`, `_r`, `z` 등 80개 이름의 접두어 없는 열을 쓰지 않는다(고정 목록 `SHARED_FIELDS` + 이번 실행 raw 머리글에서 서로 다른 카탈로그 둘 이상이 가진 이름). 한 카탈로그에만 있는 이름(`W1mag`)과 객체 단위 `entity_kind`·`ref_epoch`는 그대로. `V2_KEEP_SHARED_BARE=1`이면 예전 열을 다시 쓴다. 읽는 코드: `Classifier/branches/star.py`·`Classifier/subclass.py`·`Classifier/validate_real_samples.py`가 `gaia_dr3__` 열만 읽는다(Gaia 행이 없는 객체에서 SIMBAD의 `pmra`를 Gaia 고유운동으로 읽던 자리). `coarse_gbm.py`·`CatalogFields`의 폴백은 한 카탈로그 벤치마크 표용이라 유지. ② **왜**: 예전 접두어 없는 열은 "그룹 안 처음 유효한 값"이라 공용 이름은 어느 카탈로그의 값인지 알 수 없고 행 순서에 달려 있었다. 접두어 없는 열을 직접 읽는 실행 코드 6곳(위 3곳 + `coarse_gbm` `type` 폴백, 3단계 `field("ned","Type")`, 4단계 `CatalogFields`)에서 다른 카탈로그 값을 읽을 수 있었다. ③ **측정**: 입력 320개(저위도 309 + 깊은 COSMOS 8 + 실사용 3), 객체 **380,492개**에서 전/후 라벨·상태·근거 차이 **0**, `p_*` 변화 **0.0**; 병합 뒤 최종 트리를 main과 견준 68개 입력(83,657개)도 같다. 달라진 열은 `rule_feature_coverage`(규칙 입력 열 중 값이 있는 열의 개수, 정보용) 하나. 로컬 벤치마크 출력 3개 파일 md5 동일. 열 수: 입력당 19–63개(중앙값 3 %) 감소(NGC 4522 2′ 1,648 → 1,587, COSMOS 2′ 2,512 → 2,457). 앱·`objects_summary.csv`(29열)는 공용 이름을 읽지 않는다. 시험: 새 8개(Stage 2 동작·머리글 검사·되돌리기·Gaia 읽기·표 일치), 병합 뒤 전체 475개 통과. ④ **한계**: 접두어 없는 열을 읽는 외부 스크립트는 `V2_KEEP_SHARED_BARE=1`이 필요하다. 6곳이 실제로 다른 카탈로그 값을 읽은 객체 수는 재지 않았다(라벨은 안 바뀜). 커밋된 `real_sample_validation.csv`는 다시 만들지 않았다. ⑤ **병합 전 검토**(보고서 10절): 동일성 비교는 `classified_objects.csv`의 모든 공통 열(하위 분류·태그·보조 해석·고신뢰 포함)을 보았고 달라진 것은 `rule_feature_coverage` 하나. SIMBAD 고유운동 고침은 블라인드 입력에서 시험되지 않아 NGC 4522 원자료(SIMBAD 포함)로 옛/새 코드를 다시 돌림: 82개 객체, SIMBAD만의 `pmra`를 Gaia로 읽은 객체 0, 공통 열 동일. `coarse_gbm`은 `V2_COARSE_MODEL=gbm`일 때만 쓰여 기본 확률 변화 0.0이 맞음. 앱은 고정 표시 열만 써서 영향 없음(GUI 통합 시험 통과). `real_sample_validation.csv`는 이 병합으로 `v2_scientific_cross_validation.yml`이 자동으로 다시 만듦(경로 조건에 Stage 2 포함). 코드 검토(Codex) 반영: `star.py`의 Gaia 고유운동 읽기가 접두어 열만 보게 되면서 단일 카탈로그 Gaia 표(`collect_star_gaia.py` → `evaluate_wd_hr_gates.py`)의 고유운동 보조 관문이 늘 기권하게 된 것을 고침(`catalogs`가 없는 표에서는 맨 이름이 Gaia의 것). 시험 475 → 476. |
| 2.61.3 | 2026-11-27 | #88 | **저위도 QSO 라벨 제한 스위치와 새 영역 확인**(PATCH: 스위치는 모두 기본 꺼짐이라 기본 결과는 2.61.2와 같다, 보고서 `WORK_REPORT_2026-11-27b.md`, 문헌 `LITERATURE_LOWLAT_QSO_2026-11-27.md`, 설계·결과 `benchmark/lowlat_qso/LOWLAT_QSO.md` 7절, 표 `benchmark/lowlat_qso/results_2026-11-27b/`). ① **해부**(보정 영역 169개에서 표본 퀘이사가 아닌데 QSO인 170개): 45 %(77)가 탐사 하나에만 서 있다(Legacy Surveys 색만 28 %, AllWISE 색만 16 %); 한 원뿔에 30개; WISE 색은 AGN과 젊은 별(Koenig & Leisawitz 2014 Class I/II 73 %)을 가르지 못한다; Gaia 행이 있는 33개는 전부 Fu et al. (2021) 고유운동 컷 통과, 시차 S/N > 3은 0. ② **스위치**(`Preprocess/lowlat_qso.py`, `V2_LOWLAT_QSO`, |b| < 20°에서만): `surveys2`/`surveys3`(QSO 라벨에 서로 다른 탐사 2/3개 이상, 모자라면 UNKNOWN·LOW_CONFIDENCE; 주석 목록은 세지 않음), `pm`(Fu 2021 5.3절 고유운동 필요조건), `wise_second`(AllWISE 색 규칙 둘은 AllWISE 하나로는 안 섬), `wise_footprint`(Stern 규칙을 R90 영역에만). 근거: 모든 퀘이사 선택이 탐사 둘 이상을 쓴다(Fu+2021, Storey-Fisher+2024), Stern 신뢰도 95 %는 고위도, Assef R90은 |b| > 10°·은하 중심 30° 밖. ③ **새 영역 140개 확인**(같은 규칙으로 남은 풀에서 뽑고 SHA-256 `8638a9df…`을 잠그고 예측·채택 기준을 수집 전에 커밋; 퀘이사 143개): base 재현율 66 %(95/143), 거짓 QSO 159 deg⁻² [90–242]. `surveys2`: 퀘이사 0개 잃음, 74 [45–108]로 줄임(쌍 제거 밀도 85 [42–141]); `surveys3`: 0개 잃음, 32 [17–50](127 [66–203]); `wise_second`: 0개 잃음, 129(30 [18–43]); `pm`: 변화 0; `wise_footprint`: 퀘이사 2·4개 잃어 채택 안 함. 사전 예측 20개 중 19개 맞고 1개(`surveys3`의 PS1 i < 19.5 밀도 ≈ 10 예상, 관측 6.4) 틀림. ④ **깊이**: Legacy Surveys 행이 있는 원뿔(면적 14 %)은 base 811 deg⁻²로 고위도 r < 23 퀘이사 총 밀도의 2.7배(대부분 거짓)이고 `surveys2`는 335, `surveys3`는 134로 줄이므로 `surveys2`만으로는 이 깊이에서 모자라다; LS 밖(PS1 + AllWISE 깊이)은 57 → 33 → 16. ⑤ **고위도 동일·속도**: |b| 42–72° 5개 영역(객체 32,866개)에서 모든 스위치를 켜도 라벨·상태·근거·확률 변화 0; 영역당 시간 중앙값 4.3 s(base) vs 4.0–4.3 s. ⑥ **한계**: 표본 퀘이사는 모두 탐사 3개 이상이라 "0개 잃음"은 밝은 표본의 말이고(탐사 2개짜리 표본 퀘이사 9개는 base도 이미 못 부름), 순도는 잴 수 없으며, 스위치를 켜면 세트 C 채점이 적용된다(`cpln`은 별만이라 저위도 QSO·은하 손실을 못 본다). 시험 13개(`test_lowlat_switches.py`), A/B 변형 `llsurveys2`·`llsurveys3`·`llwise2`·`llsurveys2wise2`. ⑥ **병합 전 검토**(보고서 10절, `LOWLAT_QSO.md` 7절 검토; 측정은 그대로, 스위치를 켰을 때만 달라짐): 탐사를 카탈로그 이름이 아닌 탐사 단위로 셈(Gaia+SOS, ZTF 두 표, DESI 스펙트럼+FastSpecFit, SGA+LS는 각각 하나; 커밋된 표는 이름 기준이지만 해당 쌍이 QSO 라벨에 나올 가능성은 낮음, 오프라인 재분류로 확인 권고). 막힌 객체에 보조 해석 QSO(`LOWLAT_QSO_HELD`)와 이유 열 `lowlat_qso_hold`를 남기고 UNKNOWN 이유로 보임(전에는 "확률이 겹침"으로 보임). `wise_footprint`가 은하 중심 30° 안에서는 |b| ≥ 20°에서도 작용하던 것을 한계 아래로 제한. 수집 시각은 저장소에 없어 사전 등록 순서는 작업 세션 기록으로 확인 필요. 분광 QSO 예외는 기본값 결정 전 검토. 코드 검토(Codex) 반영: 변형 비교(`ab_variants.py`)가 어느 변형에서든 기록이 없는 영역을 모든 변형에서 빼고 `coverage.json`·INCOMPLETE로 알림(전에는 재현율 분모와 '잃은 퀘이사'에는 남고 밀도에서는 빠짐), 거짓 라벨이 하나도 없는 변형도 비교됨(커밋된 표는 두 집합 모두 영역이 완전해 그대로). 막힌 QSO가 BGS 은하 판정을 통과하는 분해된 천체이면 높은 확신의 GALAXY로 바뀌던 것을 고쳐 계속 UNKNOWN(보류)으로 둠(보류가 '정해지지 않은 라벨'이 되어 BGS 덮어쓰기를 열던 경로 분리; 재현율·거짓 밀도는 둘 다 'QSO 아님'이라 그대로). 객체별 표가 뒤 변형이 더한 라벨의 좌표 등을 잃던 것, `by_depth.py`의 공통 영역 검사도 고침. 시험 460 → 467. |
| 2.61.2 | 2026-11-27 | #87 | **저위도 QSO 재현율 측정**(PATCH: 측정 도구와 표만, 분류 결과는 바뀌지 않음, 보고서 `WORK_REPORT_2026-11-27.md`, 설계 `benchmark/lowlat_qso/LOWLAT_QSO.md`, 표 `benchmark/lowlat_qso/results_2026-11-27/`). ① **표본**(원문·공개표로 확인): Huo et al. 2025(LAMOST DR10, 1,982개)와 Fu et al. 2022(204개 + 별 17·은하 2); 둘 다 PS1 + AllWISE로 뽑았으므로 재현율은 **상한**. 수집 전에 영역 169개(|b| 4구간, 반경 3′, 퀘이사 150 + 비퀘이사 19)를 고정 규칙으로 뽑고 SHA-256을 잠갔다. ② **결과**(블라인드, 2.61.0 분류기, Gaia는 VizieR 사본): QSO 재현율 **57 %**(86/150, 49–65 %); |b| 0–5° **10 %**·5–10° 46 %·10–15° 78 %·15–20° 75 %; E(B−V) ≥ 0.3에서 21 %; AllWISE R90 규칙이 발화한 60개는 87 %, 아닌 90개는 38 %. 알려진 비퀘이사 19개 중 QSO 0개. ③ **놓친 64개의 원인**: 국소 Gaia 밀도 위치 사전확률 21, QSO 등급 사전확률 26, 증거만으로 STAR 14, veto 1, 기권 2. 사전확률을 빼면 증거 결정 객체의 89 %가 QSO(비용인 거짓 QSO는 측정 못 함). ④ **거짓 QSO 규모**: 표본 퀘이사가 아닌 QSO 표시 객체가 1.18 deg²에 170개(144 ± 11 deg⁻²; PS1 i < 19.5는 19.5 ± 4.1 deg⁻² 대 기대 퀘이사 5–8 deg⁻²): 대부분 거짓, 100개는 PS1 등급 없음, 77개는 한 서베이만의 행. ⑤ **도구·시험**: `build_lowlat_truth.py`, `select_fields_lowlat.py`, `score_lowlat_qso.py`, 워크플로 `v2_lowlat_qso.yml`(수동, Gaia ESA 복귀 12-02 이후 재측정용), 시험 7개. 분류기·문턱·사전확률은 바꾸지 않았다; 다음 과제 후보는 보고서 6절. ⑥ **병합 전 검토**(보고서 8절, `LOWLAT_QSO.md` 6절; 측정은 그대로): 번호를 병합 순서대로 2.61.1 → 2.61.2. 144 deg⁻²는 깊이를 섞은 값이라 그것만으로는 거짓의 증거가 아니다(고위도 r < 23 퀘이사 약 300 deg⁻²). LS DR10 영역 14개에서는 800 ± 85 deg⁻²(2.6–2.7배, 적어도 약 60 % 거짓, 표본 퀘이사 14개는 모두 QSO), 나머지 136개 영역은 77 ± 9 deg⁻²로 판정 불가. 한 서베이 표시 77개 중 36개가 세 LS 영역에 몰림. AllWISE만의 행은 Stern·R90 자르기 규칙으로 QSO가 되며(2.44.0이 뺀 것은 연속 특징뿐), Stern에는 위도 제한이 없다(문헌 검토의 |b| < 10° 권고 미구현, 여기서 영향은 최대 3개). 169개 영역은 세트 C와 겹치지 않으며(최근접 0.52°), 이 수치로 규칙을 맞추면 개발 세트가 되므로 새 잠금 추출이 필요하다고 문서에 적음. 코드 검토 반영: 검출 없는 영역(빈 결과 형식)이 채점 전체를 멈추던 것을 고치고(→ NO_OBJECT), 기록 없는 영역은 `REGION_MISSING`·`coverage.json`·`INCOMPLETE`로 드러냄(커밋된 결과는 169개 모두 있어 그대로), 대응 객체가 하나도 없는 실행의 요약 `KeyError`도 고침, 핵심 아카이브가 실패한 영역을 `run_archives_status`로 `coverage.json`·`DEGRADED`에 드러냄, 기록이 하나도 없는 실행도 표와 coverage를 씀(밀도는 NaN). 시험 443 → 447. |
| 2.61.1 | 2026-11-27 | #87 | **2.61.0의 잠긴 세트 C 점수와 세트 B A/B 기록**(PATCH: 기록·문서 정정만, 분류 코드 변화 없음, 보고서 `WORK_REPORT_2026-11-27_setc_ab.md`). ① **세트 C**(run 45989734347, 집계만): 3,170개, 정확도 **99.65 %**(99.40–99.86), 균형 94.03 %, 오류 11(별 5·은하 5·QSO 1). 2.52.0·2.60.4와 잡음 안에서 같다. Gaia는 60개 영역 모두 VizieR 사본(ESA 12-02까지 중단), LS는 TAP 44·0행 14·뷰어 2, 핵심 수집기 실패 0. 새 열 `truth_with_fragments_top` 245. ② **세트 B A/B**(run 45994902700, 78개 영역 3,427개): 2.61.0의 밝기 순서는 조각이 붙은 정답을 옛 파일 순서보다 줄인다(881 대 910, 최상위만 198 대 217; 밝기 키 몫 −32 / −22). 라벨 차이는 1개(WiggleZ 은하, 2.61.0이 QSO로 틀림, McNemar p = 1.0). 1단계 시간은 잡음 수준(중앙값 5.18 대 5.01 s). hc는 라벨 변화 0·최상위 조각 −1·객체 −0.07 %, m15hc는 라벨 +1·최상위 조각 −5. 깊은 COSMOS와 같은 방향이나 더 작다. 기본값은 그대로. ③ **세트 C 조각 555 → 742**: A/B가 새 순서를 원인에서 뺀다. 2.61.0은 입력에 따라 달라지는 모든 열(객체 수·미연관 1.61 %·DSC 적용률·조각)에서 2.52.0과 같고 2.60.4만 벗어나므로, 2.60.4 실행 날(Data Lab 502)의 수집이 유력하다(증명 아님, 천체별 기록 없음). 2.60.4 기록의 "2.54.0 조각 접기 효과"는 정정했다. 접기는 `objects_summary.csv`에만 작용하고 이 수는 `classified_objects.csv`의 모든 행을 센다. README·개요의 세트 C 행은 다음 릴리스까지 2.60.4로 둔다. |
| 2.61.0 | 2026-11-27 | #86 | **1단계 연관이 입력 파일의 행 순서에 의존하지 않게 했다**(MINOR: 객체 구성과 1차 라벨이 달라질 수 있다, 보고서 `WORK_REPORT_2026-11-25g.md`, 문헌 `LITERATURE_ASSOCIATION_ORDER_2026-11-25.md`, 표와 도구 `benchmark/order_dependence/`). ① **무엇**: `01_source_association.py`의 정렬 키 끝을 입력 행에서 `(밝기, 적경, 적위, 목록 식별자, 행)`으로 바꾸고(밝기는 목록마다 한 밴드: LS r, PS1 r, SDSS modelMag_r, AllWISE W1, 2MASS K, GALEX NUV, Gaia G), 같은 식별자의 중복 행 중 남기는 것도 같은 순서로 정한다. 이전 동작은 `V2_ASSOC_TIE_ORDER=file`, 밝기 없이 위치만은 `=position`. ② **왜**: 2.60.10 보고가 뷰어 행과 TAP 행의 파일 순서만 달라도 객체 약 0.4 %가 달라진다고 했다. 깊은 COSMOS 26개 영역에서 행을 섞으면 객체의 **1.1 %**(영역당 0.69–1.84 %)가 달랐고, 원인은 거의 전부 Legacy Surveys 행(목록 하나만 섞으면 LS 1.1 %, SDSS 0.015 %, 나머지 0)이다: 같은 가정 오차를 가진 행(해상된 LS 모형의 0.6″ 바닥, AllWISE·SDSS·GALEX는 전 행)이 입력 행으로만 가려졌다. 2단계 이후는 순서와 무관하다(세 실사용 영역에서 0건). ③ **측정**(깊은 COSMOS 26개 영역 전체 파이프라인): 섞어도 객체·상태·라벨·고신뢰·`objects_summary.csv` 행이 **0건** 다르다(전 2,751개). NGC 4522 12′의 TAP 행과 뷰어 행 한쪽에만 있는 객체 198 / 222 → 0. 연관: AllWISE 놓침 13.68 → 13.25 %(1,586 → 1,536행), GALEX 21.95 → 20.55 %(658 → 616), 거짓 연관율 같음(2.08 %, 6.23 → 6.26 %), 위치만 쓰는 순서는 옛 놓침과 같아 개선은 밝기 키에서 온다. 정답 라벨: 변화 81 / 50개(보정 / 시험), 맞는 쪽 +10 / +10(McNemar p 0.31 / 0.19)으로 순서 노이즈(89 / 68)와 같은 크기. 객체 254,534 → 253,933, 요약 행 247,658 → 247,644, 고신뢰 203,978 → 203,692. 조각: 같은 정답의 중복 행 606 → 229, 조각 붙은 정답 천체 1,532 → 1,217. 1단계 시간 같음. ④ **hc 재측정**: 이 위에서 `hc`의 추가 이득은 중복 −14 %, 조각 정답 −2.8 %, 틀린 병합 상한 +11 / +7로 줄었다(2.60.11 표는 순서 의존 코드 위의 값). 라벨은 구조상 불변. `m15hc`는 중복 −30 %, 라벨 +11 −1(p 0.006). 기본값은 바꾸지 않았다. ⑤ **도구·시험**: `order_dependence/shuffle_check.py`·`before_after.py`, 시험 17개(`test_row_order_independence.py`; `file`로 돌리면 섞기 시험이 실패함을 확인), A/B 변형 `tieorderfile`·`tieorderposition`. 문헌: Budavári & Basu 2016, Marrese et al. 2017·2019는 원문으로 확인(순서 규칙은 없고 점수로 결정); Wilson & Naylor는 읽지 못해 근거로 쓰지 않았다. 밝기 순서는 문헌이 아니라 이 프로젝트의 선택이다. 세트 C는 1차 라벨이 달라질 수 있어 채점 대상이다. **병합 전 검토**(보고서 g 끝 절): 깊은 COSMOS 영역 12의 모든 원자료 행을 섞어 끝까지 돌려도 객체 10,595개의 구성·연관 상태·1차 라벨·고신뢰가 같고 `objects_summary.csv`는 바이트까지 같다(남은 차이는 부동소수점 덧셈 순서, 확률 ≤ 1.2×10⁻¹⁴). 밝기 키는 목록 이름 뒤에 있어 같은 목록·같은 위치 오차 안에서만 비교된다. |
| 2.60.11 | 2026-11-25 | #85 | **조각 규칙 `hc`를 기본값으로 할지 정하는 수치**(PATCH: 기본값 변경 없음, 결과 같음, 보고서 `WORK_REPORT_2026-11-25f.md`, 도구·표 `benchmark/association_truth/`). ① **고친 코드로 재측정**(26개 깊은 COSMOS 영역, 보정/시험): `hc`는 같은 정답 천체의 중복 행 606→269 / 531→212(−56 % / −60 %), 조각 붙은 정답 천체 1,532→1,210 / 1,288→981(−21 % / −24 %), `objects_summary.csv` 행 −417 / −381, 라벨 변화 0 / 0(구조상: 자식·부모 모두 GALAXY라 부모를 거쳐 읽은 라벨이 같다). `m15hc`는 중복 −63 % / −67 %, 라벨 +10 −1 / +9 −1(p 0.012 / 0.022)이지만 이득은 1.5″ 부분에서 나온다(m15 단독이 같은 11 / 11). ② **틀린 병합을 유형별로**(`wrong_merge_types.py`): 이전의 "틀림"은 부모에 정답이 없어도 센 상한이었다. 실제(별·QSO를 삼킴 + 이웃 천체를 삼킴) 20 / 22 → hc 24 / 28(새로 묶인 417 / 381행 중 1.0 % / 1.6 %), 상한 50 / 45 → 72 / 57. 상한의 큰 몫인 `parent_no_truth`(부모 위치에 COSMOS2020 천체 없음)는 판정하지 못했다. 천체 목록은 보정 절반만 낸다. ③ **최상위 천체만 센 조각 열**(`n_fragments_top`, A/B의 `truth_with_fragments_top`·`top_level_objects_in_fields`): 세트 C의 `truth_with_fragments`(555/3,162 = 17.6 %) 정의는 그대로다. ④ **정답 여유 반경 6.35′**(6′ 안만 센다): AllWISE 거짓 2.08 %·놓침 13.68 %로 0.1 %p 안에서 그대로. 검토된 연관 코드로 컷 곡선·배정 막힘을 다시 만들어 AllWISE 재현율이 현재 k = 1.75에서 63.9 % → 75.0 %로 바뀐 것을 표에 반영. ⑤ **재현되지 않던 세 결과를 스크립트로**(`isotonic_check.py`, `fragment_variants_summary.py`, `calibration_summary_{conditional,unconditional}` 이름). 표마다 명령은 `results_2026-11-25/README.md`. ⑥ 세트 B hc A/B 실행 명령과 `validation-data`에 필요한 것은 보고서 8·9절(워크플로 실행과 `validation-data` 수정은 하지 않았다). **병합 전 검토**(보고서 끝 절): 채점 코드는 열만 더한다(세트 C의 `truth_with_fragments` 정의·수는 그대로). 컷 곡선 재현율(75.0 %)과 놓침(13.7 %)의 정의 차이를 적었다. 세트 B A/B는 과제 (가) 병합 뒤 한 번만 돌린다(조각 수 자체가 바뀔 수 있어서). |
| 2.60.10 | 2026-11-25 | #84 | **Legacy Surveys 뷰어 두 번째 경로를 반경 20′까지, Data Lab 502에 덜 취약한 워크플로**(PATCH: 정상일 때 뷰어 요청 0, 결과 같음, 보고서 `WORK_REPORT_2026-11-25e.md`). 2026-11-25 세트 C 1차 시도가 `desi_legacy` 40/60 실패(Data Lab 502)로 관문에서 멈췄고 뷰어 경로는 10′까지라 12′ 영역을 대신할 수 없었다. ① **타일링**(`desi_legacy.viewer_tiles`): 한 요청은 한 변 25′ 이하, 12.5′까지 한 요청(세트 C 12′), 13–20′는 2×2 요청 네 개(20′ 308 MB·101초); 답 하나 250 MB·한 원뿔 170초 상한; DR10 South 한정·극 근처 제외·하루 캐시는 그대로. 세트 C 60개 중 0 → 51개 영역이 대체 경로를 갖는다(9개는 DR9 North). ② **측정이 잡은 결함**: 뷰어가 큰 상자 가장자리 약 1픽셀(상자 너비의 1/2300) 안쪽 행을 내주지 않아 24′ COSMOS 상자에서 원뿔 안의 TAP 행 3개가 없었다 → 모든 타일을 `max(3″, 변의 0.5 %)` 넓혀 묻는다(합성 서버 시험이 손실 2.3배까지 흉내). ③ **Data Lab과 동일성**: 12′ 8개·RA 0 걸침·16′·20′ 모두 `ls_id` 집합과 45개 열이 같다(`benchmark/ls_viewer_check/metrics_tiles_2026-11-25.json`). 헤지 대기는 면적에 비례(12′ 65초; 오늘 12′ TAP 11–43초). ④ **워크플로**(세트 C, A/B): 수집 시작 0–89초 무작위 지연, 실패한 `desi_legacy`만 2분 뒤 한 번 다시 묻는 단계(`.github/scripts/retry_failed_archive.py`, `retry_failed(only=)`); 세트 C의 규칙·관문은 그대로(`LOCKED_TEST_SET_C.md`에 기록, 시험이 고정). ⑤ **알아 둘 발견**: 같은 행이어도 파일 순서(TAP은 공간 정렬, 뷰어는 `ls_id` 순)가 1단계의 동점 처리에 쓰여 뷰어 행으로 분류하면 객체 0.4 %가 한쪽에만 있고 라벨 0.08 %가 다르다(TAP 행을 섞으면 0.19 %). 뷰어 경로의 결함이 아닌 기존 순서 의존성이고 처방(동점 처리를 순서와 무관하게)은 라벨이 바뀌므로 다음 과제로 올림. **병합 전 검토**(보고서 끝 절): main(#83 이후) 위에 다시 올렸다. 세트 C 워크플로가 영역별 Legacy Surveys 출처(`ls_source_regions`: tap / viewer_fallback)를 `run.json`에 남기게 했다. 뷰어 행은 순서가 달라 연관 동점 처리로 라벨이 조금 다를 수 있기 때문이다. 행 순서 의존성(같은 행을 섞으면 0.19 %)은 별도 과제다. Codex 지적으로 10′ 넘는 남쪽 원뿔의 재시도 예산을 헤지 대기 + 뷰어 기한으로 늘렸고(20′: 260초, 나머지는 90초 그대로), 뷰어 기한을 내려받는 동안에도 지키게 했다. 재시도는 실패했을 때만 한다(뷰어 결과는 두고 `ls_source_regions`에 센다). |
| 2.60.9 | 2026-11-25 | #83 | **연관 단계를 처음으로 COSMOS2020 정답에 대어 쟀다**(PATCH: 기본값 변경 없음, 결과 같음, 보고서 `WORK_REPORT_2026-11-25d.md`, 도구·결과 `benchmark/association_truth/`). ① **측정**(26개 깊은 영역, 보정 15·시험 11을 이름 해시로 지표 전에 고정): 저해상도 목록의 정답 대비 **거짓 연관율** AllWISE 2.09 %(Wilson 1.8–2.4)·2MASS 0.10 %·GALEX 6.2 %, **놓침**(짝 있는 행 중) 13.8 %·1.5 %·22 %. 옮긴 목록 시험(2.49.0 정의, GALEX 추가)은 7.6·3.7·30 %로 정답 대비 거짓율보다 크게 나온다: 다른 양을 재므로 1.75σ·2.5σ 문턱은 정답 대비로는 보수적이나 문턱을 풀어도 AllWISE 재현율은 68 %까지만. 조각: 정답 천체의 7.6 %에 한 카탈로그 객체가 더 붙고 81 %가 LS 행, 그중 2.5 %만 진짜 이웃. ② **조각 줄이기**: 환경 변수 스위치(`V2_FRAG_HOST_CANDIDATE`, `V2_FRAG_MIN_ARCSEC`, `V2_FRAG_FAINTER_MAG`, `V2_HALO_FRACTION`; 기본은 2.41.0 값). 큰 은하 조건을 만족하는 두 Tractor 모형 중 얕은 서베이 행을 가져간 쪽을 조각으로 허용하면(hc) 같은 정답의 중복 행 −56 %/−60 %(보정/시험), 조각 있는 정답 천체 −21 %/−24 %, 틀린 병합 +25/+13개, 라벨 변화 0; hc + 1.5″(m15hc)는 −32 %/−34 %, 22개 라벨 변경(+19 −2, McNemar p < 0.001, 세트 C 채점 대상). SGA 타원 안 LS 행은 이미 구성 요소로 묶여 있음(242개 중 238개), 밝은 별 마스크 확대(halo1)는 COSMOS2020이 포화 별 둘레를 가려 판단 불가. legacypipe 원문 확인(BRIGHT 반경은 절반, MEDIUM 전체). ③ **사후확률**: 1단계에 `likelihood_ratio`, `lr_sum_candidates` 열 추가(기존 열 같음). 현재 `L/(L+1)`은 합이 실제 짝 수의 0.979배(AllWISE)·0.874배(GALEX), Fleuren 2012 `R = L/(ΣL+1−Q0)`(Q0 AllWISE 0.984, GALEX 0.83)는 합은 맞추나 Brier 악화(AllWISE 0.0215→0.0269) → 미채택. 보정 영역에서 맞춘 단조 재보정이 시험 영역 ECE를 AllWISE 3.9→0.3 %, GALEX 13.7→0.9 %로 낮춤(구현 안 함: 한 영역에서 맞춘 표, 라벨이 바뀜). ④ **오차 모형·동시 배정(측정·설계만)**: AllWISE·2MASS 핵 σ가 현재 모형의 0.37·0.50배, GALEX 1.33배, 꼬리가 두꺼움(AllWISE 고립 행의 13.7 %가 핵의 3σ 밖); 같은 목록의 다른 행에 막힌 놓침은 AllWISE 28개(0.24 %)뿐이라 일대일 배정 이득 거의 없음. ⑤ **채택**: set B·벤치마크 McNemar를 이 환경에서 잴 수 없어 기본값을 바꾸지 않았다. `experiment-ab-fields.yml`에 변형 `fraghc`, `fragm15hc`, `halo1` 추가(검토 세션이 set B A/B 실행). COSMOS는 높은 은위도 한 구역이라 은하면 혼잡을 대표하지 않음. 시험 7개. **병합 전 검토**(보고서 11절): 기본값 결과가 같음을 NGC 4522와 깊은 COSMOS 한 영역으로 끝까지 확인했다(제품 20개 중 18개 바이트 동일, `source_association.csv`는 진단 열 2개만 추가). hc 스위치를 켰을 때 조각 사슬이 생기고 결과가 행 순서에 따라 달라지던 것을 고쳤다(밝은 후보부터, 조각을 받은 객체는 조각이 되지 않음; 보고서의 hc 수치는 고치기 전 코드로 잰 것). 스위치 값 검사(빈 값 = 기본, nan·범위 밖 = 오류)를 넣고 `V2_FRAG_RADII`를 문서에 적었다. `compare_ab_fields`의 조각 수는 묶인 행까지 세므로 A/B 전에 최상위 수를 더해야 한다. 재현 스크립트가 없는 결과 셋을 보고서에 표시했다. |
| 2.60.8 | 2026-11-25 | #83 | **검증 워크플로의 NED 동시 조회 제거와 SDSS 디스크 캐시 끄기**(PATCH: 블라인드 결과 같음, 보고서 `WORK_REPORT_2026-11-25c.md`, 표 `benchmark/service_limits/workflows_2026-11-25.md`). ① **무엇**: NED는 초당 1회·"동시 자동 질의 금지"인데 matrix 병렬 워크플로 6개(최대 20·26개 job이 동시)가 NED를 물었다. 새 환경 변수 `V2_SKIP_COLLECTORS`(쉼표 목록 또는 `blind`: 블라인드 실행이 어차피 지우는 수집기 전부; 건너뛴 것은 요약표에도 없고 오타는 오류)를 `controller.collect_all`에 넣고, 블라인드만 채점하는 세트 C·A/B 영역 워크플로는 `blind`로 NED·SIMBAD·분광·문헌을 묻지 않게 했다. 완전 모드도 쓰는 독립 정답 두 워크플로와 참조 천체 워크플로는 새 입력 `with_ned`(기본 false)가 true일 때만 NED를 묻고 그때는 `max-parallel: 1`. 연습 점검(`v2_practical_probe.yml`)은 `max-parallel: 1`. 시험이 "수집기를 돌리는 matrix job은 NED를 건너뛰거나 한 번에 하나"를 강제한다. ② **블라인드 결과 같음**(NGC 4522 2′, 전체 수집 대 `blind` 수집): 블라인드 입력 19개 파일 중 17개 바이트 동일(요약표는 설계상 다르고 PS1은 행 순서만 다름), 블라인드 분류 625개에서 1·2차 라벨·고신뢰·세부 분류 0건·확률 최대 차이 0.0, 수집 61.2 → 42.4초. NED 행은 원래 블라인드 입력에 들어가지 않았다(워크플로의 복사 단계가 `ned_*`를 뺌). ③ **의미가 바뀌는 곳**: 완전 모드를 쓰는 독립 정답·참조 천체 워크플로는 기본이 "NED 없이"라 완전 모드 숫자가 이전과 다를 수 있다(공식 수치는 블라인드). 같은 조건이 필요하면 `with_ned=true`(한 번에 job 하나). ④ **SDSS 디스크 캐시 끄기**: astroquery SDSS 메서드는 `cache=True`를 명시해 전역 스위치를 무시하고 SkyServer 답을 7일간 `~/.cache/astropy`에 남겼다(`V2_CACHE=0`과 `archive_cache` 규칙 우회, 2.60.0의 VizieR와 같은 결함) → `_sdss()._request`가 `cache=False`를 강제. ⑤ **한도 계산**: 공식 속도 한도를 읽은 곳은 NED와 SkyServer(분당 60회)뿐. 검색당 SkyServer 3(블라인드)–6번이라 job 하나는 한도의 5–10 %, 러너가 IP를 공유하면 세트 C·A/B(20 병렬)는 60번/분으로 한도와 같고 참조 천체 완전 모드(26 병렬)는 156번/분(공유 IP 가정). 러너 IP 공유 여부는 확인하지 못해 조치하지 않았다(필요하면 `max-parallel` ≤ 10). 시험 7개(`test_service_limits.py`). **병합 전 검토**(보고서 8절): 세트 C와 충돌하지 않는다(건너뛰는 14개 = 블라인드 복사가 늘 지우던 14개, 관문·수집 조건 기록·90일 입력 보관 영향 없음). 완전 모드 수치 비교 주의를 `independent_fields/README.md`에 적었다. CI(Test Preprocess)가 astroquery를 설치하도록 했다(과제 2의 시험이 CI에서 모듈을 찾지 못해 실패하던 것). |
| 2.60.7 | 2026-11-25 | #83 | **작은 고정 목록을 첫 사용 때 한 번 받아 사용자 캐시에 두기**(PATCH: 기본 꺼짐이라 결과 같음, 보고서 `WORK_REPORT_2026-11-25b.md`). ① **무엇**: `Get_data/local_lists.py`(새 파일). Suh (2021) AGB 표 4개(18,381행)와 Roma-BZCAT 5판(3,561행)을 사용자 컴퓨터가 VizieR에서 **직접 한 번** 받아(전천 원뿔 1요청, 행 수가 고정판과 다르면 저장 안 함) `$V2_CACHE_DIR/lists/<목록>/`에 pickle.gz와 `manifest.json`(표 ID·날짜·행 수·SHA-256)으로 두고, 이후 원뿔은 사본에서 VizieR와 같은 모양(`TableList`)으로 답한다. 365일이 지났거나 해시가 다르거나 `python v2/Get_data/local_lists.py --refresh`이면 다시 받는다. 받기 실패·조회 예외는 그 검색을 VizieR 원격으로 보낸다(600초 동안 다시 받지 않음). `V2_CACHE=0`이면 사본도 다운로드도 없다. 저장소·앱 묶음에는 데이터가 없다(`THIRD_PARTY_NOTICES.md` 문구 추가). ② **왜 기본 꺼짐**: 두 목록 모두 이용 조건을 원문에서 확인하지 못했다(Suh: DOI 권리 표기 `Refer to CDS usage`와 AAS의 2021-10-11 이전 논문 재사용 허가 조항, BZCAT: 인용 요청뿐). `V2_LOCAL_LISTS=auto`(기본)는 `terms_verified` 목록만 쓰고 지금은 없다. `all`로 켠다. 뺀 목록(MYStIX·eRASS1 군집·HASH·TGSS·ATNF·ZTF·LoTSS)과 이유는 보고서 2절. ③ **측정**(세 영역 × 원격/사본 × 2회, 빈 사용자 캐시): 사본이 있으면 두 수집기의 요청 0번(원격: 영역당 4번, 21–26초 스레드 시간), 영역 전체 요청 −4…−8번, 첫 사용 다운로드 6–13초씩(원격 조회 한 번과 같은 정도). **벽시계 수집 시간은 변하지 않았다**(건강한 날 임계 경로는 `desi_legacy`·`gaia_dr3`, 변동 ±8초). 수집기 출력은 12번 실행 모두 바이트 단위로 같다(전부 0행). **VizieR와 동일성**: 40개 원뿔(2–30′, 행이 있는 23개 58행) 모든 칸·열·dtype·표 목록이 같고 `_r`만 최대 5×10⁻⁴′ 다르다. ④ **측정이 잡은 오류**: BZCAT 위치는 시분각 문자열이라 도 열 가정이 `[bzcat] error`를 냈다 → `positions()`가 배정밀도로 읽고 `cone()`은 예외에서 원격으로 대체. 앱 진행 줄은 `[lists]` 줄을 보여 준다. 시험 16개(`test_local_lists.py`). **병합 전 검토**(보고서 11절): pickle 저장을 gzip ECSV로 바꿨다(같은 폴더의 해시는 보안이 아니어서, 남이 건넨 캐시 폴더에서 `=all`이면 코드 실행이 가능했다; 기본 꺼짐에서는 닿지 않음). 받은 뒤 다시 읽어 같은지 확인한다. 받기 실패를 프로세스 사이에서도 기억하고, 잠금 파일로 한 프로세스만 받는다. 명령 표기를 `refresh/status/remove`로 바로잡았고, `V2_LOCAL_LISTS=1/on`은 오류로 멈춘다. 시험 3개 추가. |
| 2.60.6 | 2026-11-25 | #82 | **Gaia DR4 전환 준비**(PATCH: DR3 결과 같음, DR4 전환 자체는 DR4 공개 2026-12-02 뒤 별도 지시). ① **Gaia 의존 목록**(`GAIA_DR4_READINESS_2026-11-25.md` 3절): 수집기·연관·증거 규칙·융합·사전확률·세부 분류·축·학습 자료 42항목에 읽는 열, DR3 가정, 근거, DR4에서 바뀔 가능성. ② **DR4 변화 조사**(`LITERATURE_GAIA_DR4_2026-11-25.md`): 직접 확인한 것과 못 한 것을 나눔. ESA가 내려받게 한 DR4 데이터 모델 초안(2026-06-26, 1,231쪽)에서 표 141개·열 4,629개를 읽어(`benchmark/gaia_dr4/`) DR3 수집기가 요청하는 64열의 위치를 대조: **7열은 초안에 없고**(`phot_bp_rp_excess_factor`, DSC 백색왜성·쌍성 확률, `classlabel_espels_flag`, `best_class_name`·`best_class_score`, `in_vari_classification_result`), 천체물리 23열 중 20열은 `ap_xp`/`ap_rvs`/`ap_class`/`ap_emission`으로 옮겨졌고, `source_id`는 릴리스 사이에 유지되지 않으며, 시차 영점이 천체별 `tentative_parallax_bias`로 바뀐 듯함. 기준 시기 J2017.5(66개월). DSC는 3개 클래스(백색왜성·쌍성 철회), 사전확률은 DR3와 같음(arXiv:2605.23388). DR3 표가 공개 뒤에도 제공되는지와 시차 영점·RUWE 권고는 **미확인**. ③ **전환 프로토콜을 DR4를 보기 전에 잠금**(같은 문서 4절): 스키마 점검, 같은 원자료에서 Gaia만 바꾼 짝 비교(깊은 COSMOS 26개 영역, 실사용 세 영역, A/B 부분집합)와 재는 지표, 채택 기준(COSMOS2020 정확도 차이 95 % 하한 ≥ −0.10 %p 등), 세트 C는 전환 뒤 한 번만, DR3 경로 유지. ④ **코드 준비**: 수집기가 읽는 표·열을 릴리스별 제품 지도(`gaia_release.py` `Product`, DR3 = 지금까지와 같은 지도, DR4 = `None`)로 모음(기존 구조는 천체물리 표가 쪼개진 DR4에 충분하지 않았음). DR4를 고르면 DR3 열 목록으로 DR4 표를 묻지 않고 DR3 사본으로 가서 DR3로 표시. 분류 쪽 DR3 상수(시차 영점 0.017, CRF 오차 배율 1.1, 밀도 기준 5,000, RUWE 1.4, C* 계수)를 `Preprocess/gaia_assumptions.py`로 모으고 데이터의 `gaia_release`로 고름(DR4는 값이 없어 `LookupError`: 조용한 DR3 가정 방지). `check_gaia_release.py`에 DR4 발견 모드. **DR3 결과 동일**: 같은 원자료 4곳(NGC 4522 2′, COSMOS 2′, 은하면 1′, 커밋된 NGC 4522) × 5개 결과 파일을 모든 셀 비교해 다른 셀 0, 시험 319 → 330개. 보고서 `WORK_REPORT_2026-11-25.md` **병합 전 검토**(보고서 5절): DR3 동일성을 로컬 1차 분류 벤치마크로 다시 확인했다(main과 출력 바이트까지 같음, 평가 122.6 s 대 122.7 s). DR4를 골랐는데 사본이 답하면 실행 기록에 그 사실을 찍는다(경고 띠는 2.57.0부터 사본 사용을 알림). `check_gaia_release.py`는 초안 대조 목록을 자르지 않고 모두 찍는다(첫 점검 기록용). 프로토콜 (라)에 세트 C 전환 뒤 채점은 보존한 블라인드 입력(2.60.4)에서 Gaia 파일만 바꾸고 천체 짝을 만들지 않는다는 절차를, (마)에 사본으로 오래 머물 때 약해지는 판정(백색왜성 궤적의 색 오차, `in_vari_compact_companion`, `in_vari_agn`; 1차 규칙은 그 18열을 읽지 않음)을 더했다. (다)의 문턱은 바꾸지 않았다. Codex 지적(P2)으로 DR4 점검이 아카이브의 `ref_epoch`를 읽지 못하거나 2017.5와 다르면 실패하게 했다(수집기가 이 시기를 행에 적고 Stage 1이 고유운동 전파에 씀; 시험 추가, 338개 통과). |
| 2.60.5 | 2026-11-25 | #81 | **잠근 세트 C 채점: 2.60.4(1차 분류 코드는 2.60.2/2.60.3과 같음)**(PATCH: 코드 변화 없음, 측정과 문서만. 보고서 `WORK_REPORT_2026-11-25_setc.md`, `v2/benchmark/locked_c/2.60.4/`). ① **점수**: 60개 영역(정답 59), 3,162개, 정확도 **99.65 %**(99.40–99.86), 균형 정확도 94.02 %(81.87–99.45). 오류 11개(별 5, 은하 5, QSO 1)로 2.52.0과 같아 잡음 안에서 변화가 없다. 다수 기준선 95.26 %, DSC 적용 98.0 %에서 DSC 99.52 % / 파이프라인 99.81 %. ② **영역 묶음별(처음, 2.59.0의 `--by-pool`)**: clam 99.61 %(2,065개), **cpln(저위도) 99.89 %**(879개, 모두 별: 밝은 별이 붐비는 하늘에서 별로 남는지만 잼), csth 99.08 %(218개, 은하 93; DSC 97.30 % / 파이프라인 99.46 %). ③ **수집 조건**(2.60.4의 기록): 핵심 수집기 실패 0, Gaia는 ESA 57개 영역 / VizieR 사본 3개 영역, 날짜 2026-11-25, commit a1dc84f. **Gaia DR4 전환 전 기준점**이다(블라인드 입력은 run 45590188973의 90일 아티팩트). ④ **1차 시도**(run 45583226997)는 Data Lab TAP의 502로 Legacy Surveys가 40/60 영역에서 실패해 관문에서 멈췄다. 채점 기회는 쓰이지 않았다. 세트 C는 반지름 12′이라 뷰어 대체 경로(10′ 이하)를 쓸 수 없다는 약점이 다시 확인됐다(2.52.0 때도 두 번). ⑤ 개요·README·개요 PDF와 덱 9쪽의 세트 C 행을 이 점수로 바꿨다. 시험 326개 통과. |
| 2.60.4 | 2026-11-25 | #80 | **12쪽 "파이프라인·기술 스택" 덱을 2.60.2 기준으로 다시 만들고 생성기를 둠**(PATCH: 문서만, 분류·수집·결과·앱 변화 없음. 보고서 `WORK_REPORT_2026-11-25_deck.md`). ① `v2/document/PIPELINE_STACK_v2.60.2.pptx`·`.pdf`·`_preview.png`(영어, 12쪽): 무엇인가, 한눈에(주장하지 않는 것 포함), 처리 흐름, 자료원 30, **분류를 정하는 것**(규칙군 제거 실험 막대: X선·전파 0 / 0), 증거 결합, 판정 출처, 검증 설계, 성능(표본·주의점과 함께), 어두운 쪽 한계와 "QSO?" 표시(순도 29/119, 재현율 47/97), 운영, 기술 스택. ② **왜**: 2.44.0 덱은 손으로 그려 다시 만들 수 없었고 머리 수치(29 아카이브, 36 + 2, 99.16 %, 141 시험)가 모두 낡았다. 이제 글은 `deck_content.py` 한 곳에 있고 표·수치는 `overview_content.py`에서 읽으며 `build_deck.py`가 PPTX(python-pptx) → PDF(LibreOffice) → 미리보기를 만든다. 표지의 파장 그림은 분류를 정하는 대역만 색칠해 "전 파장 분류기"로 읽히지 않게 했다. ③ README 맨 위 "Read first"에 새 덱 링크(개요와 같은 원본·버전이므로), 2.44.0 덱은 15절에 옛 자료로 남김. ④ **측정**: 시험 319 → 326(`test_deck.py` 7개: 쪽 수, 낡은 수치 없음, 개수가 코드와 일치, 덱의 모든 백분율·큰 개수가 개요에 있음, PPTX 재현, PDF 글리프). PDF 12쪽을 모두 그림으로 그려 넘침·겹침·빈 글리프가 없음을 확인. ⑤ **병합 전 검토**(보고서 6절): 2MASS 근적외선이 1차 분류의 보조 규칙인데(`nir_star.py`, 2.41.0: 다른 근거가 없거나 STAR와 충돌하는 밝은 점광원 → STAR) 표지와 5쪽 결론에서 빠져 있어 넣었다. 5쪽 "X선·전파·UV는 태그용"은 규칙표(전파·X선 2행)와 어긋나 "X선·전파는 라벨을 바꾸지 않음(0 / 0)"으로 고쳤다. CI(`test-preprocess.yml`)가 reportlab·python-pptx·pypdf를 깔고 `v2/document/**`·`README.md` 변경에도 돌게 해 개요·덱 시험이 건너뛰어지지 않게 했다. 옛 2.44.0 덱은 2.36.1 개요처럼 낡았다는 표시와 함께 남긴다. ⑥ **세트 C 수집 조건 기록**(보고서 `WORK_REPORT_2026-11-25_setc.md`, 채점·분류 코드 변화 없음): `v2_locked_set_c.yml`이 영역별 Gaia 출처(`tap` = ESA, `vizier_fallback` = VizieR 사본)와 핵심 수집기 실패 영역 수를 `run.json`에 영역 수로 남기고, 블라인드 입력과 정답을 90일 아티팩트(`craw-<영역>`)로 보관한다. **왜**: ESA 아카이브가 11-25 11:00 UTC부터 12-02까지 멈춰, DR4 전후 비교에서 Gaia 판 효과와 아카이브 상태 효과를 가르려면 이번 채점의 Gaia 출처가 필요하다. 입력은 정답과 함께면 천체별 오류를 다시 만들 수 있어 `validation-data`에 영구 커밋하지 않고 비교 한 번에 쓰는 90일 아티팩트로 두었다(규칙 2·5 유지, `LOCKED_TEST_SET_C.md`). 이 변경으로 2.60.3 코드의 세트 C 채점을 시작했다(run 45583226997, 점수는 다음 기록). |
| 2.60.3 | 2026-11-24 | #79 | **README와 개요 PDF를 영어로 다시 쓰고 한 원본에서 생성**(PATCH: 문서·릴리스 도구만, 분류·결과·앱 변화 없음). ① `README.md`와 `v2/document/OVERVIEW_v2.60.2.pdf`(영어, 9쪽)를 새로 썼다. 사용자 결정(2026-11-24): 전문적인 내용이라 영어로 쓴다. 2.36.1 개요 PDF의 구성(한눈에 보기·처리 흐름·자료·1차 분류·후처리·세부 분류·성능)을 따르고 한계·검증 설계·운영·주장하지 않는 것·수치 출처 표를 더했다. 모든 수치는 eab50c6의 저장소 파일에서 다시 확인했고 옆에 출처를 적었다. 옛 개요 PDF(2.36.1, 한국어)와 2.44.0 발표 자료는 지우지 않고 README 15절에 라벨을 붙여 연결했다(갱신하지 않음). ② 원본 `v2/document/overview_content.py`와 생성기 `build_overview.py`(ReportLab, DejaVu 글꼴, 글리프 확인, 재현 가능한 출력)를 저장소에 넣었다. 이유: 2.36.1 PDF의 생성기가 저장소에 없어 README와 PDF가 따로 낡았다. 시험 `test_overview_docs.py`가 README = 원본의 렌더링, 본문의 수집기(30)·증거 규칙(35)·요약 열(29) 수 = 코드, 상대 링크, 한글 없음, PDF 글리프를 확인한다. ③ 옛 README에서 바로잡은 것: 증거 규칙 "37개" → 35개(옛 표의 합도 35였음), `classified_objects.csv` 열 수 1,500–2,400 → 833–2,513(2.60.2 세 영역), 속도표를 2.54.0 → 2.60.2 측정으로, 순도 표(2.36.0, 18개 영역) 삭제. ④ 릴리스 노트: build-app.yml이 `## <버전>` 제목을 찾았으나 CHANGELOG가 표라 릴리스 본문이 늘 "See v2/CHANGELOG.md"였다(v2.60.2 포함). `.github/scripts/release_notes.py`가 표의 해당 버전 행을 본문으로 만든다(제목 형식도 계속 지원, `test_release_notes.py`; 지난 릴리스는 건드리지 않음). 시험 307 → 319개. 보고서 `WORK_REPORT_2026-11-24b.md`. 병합 전 검토(9절): "r ≥ 24 is not classified"를 "r ≥ 24에서는 QSO를 되찾지 못함(1형 0/33), 별·은하는 라벨을 받음"으로, "1.5–3 minutes"를 표에 맞춰 "2–4 minutes(128–235 s)"로, 문헌 문서 언어를 실제대로(Preprocess·Classifier 영어, v2/LITERATURE*.md 대부분 한국어) 나눔, 머리글을 "Program version"으로 하고 그 뜻을 생성기에 정함 |
| 2.60.2 | 2026-11-24 | #78 | **깊은 COSMOS 새 17개 후보 확인 측정 + 0행 VizieR 조회 줄이기**(PATCH: 분류·결과 변화 없음). (1단계, 측정만) QSO 후보 표시(FAINT_QSO_CANDIDATE, 문턱 0.1 고정)를 깊은 COSMOS 26개 영역에서 확인했다(Wilson·영역 부트스트랩 구간, 영역별 순도표, 고신뢰 r>22 GALAXY ≥98 % 확인, 버린 변형 pi22/pi22lit/(나)qa 재측정). 분류 코드는 바꾸지 않았다(안 A: 문턱 0.1·사전확률 유지). 앱 툴팁·README·ALGORITHM의 후보 수치를 문턱 선택에 쓰지 않은 21개 영역의 값으로 바꿨다: 순도 21 %(7/34, 시험 4개) → **24 %(29/119, 18–33 %)**, 재현율 33 % → **48 %(39–58 %)**. 후보 순도는 HST/ACS가 덮은 곳의 후보만 세는 정의로 고정하고(이유: 새 영역에서 정의대로 안 세면 0.357로 부풀려짐) 2.58.0의 "정답 등급 없는 후보 43개 중 10개"가 재현되지 않음(40개 중 7개)을 보고서에 적었다. (2단계) 이유: 차가운 새 영역의 VizieR 요청 중 0행으로 끝나는 조회가 느렸는데, 원인은 CfA 미러가 데이터베이스 오류를 HTTP 200 빈 VOTable로 돌려주는 것을 "빈 원뿔/카탈로그 없음"으로 읽어 미러를 연달아 건너뛴 것이었다. 바꾼 것: ① 미러 응답의 오류 문구를 읽어(데이터베이스 오류는 같은 미러에 한 번 더, "찾을 수 없음"은 그 목록에서 24시간 뒤로) 애매한 "표 없음"은 전체 하늘 존재 확인으로 가리고, 시간 초과 미러는 프로세스 안에서도 뒤로 보낸다. ② 같은 카탈로그의 표 여럿(AGB 4표, Gaia SOS 3표)을 한 요청으로 묻는다(실패 시 표별 조회로 되돌림). ③ LoTSS DR2(Dec ≥ +16°), FIRST(공식 덮개 두 구역), MYStIX(20개 영역) 밖에서는 묻지 않는다. 채택하지 않은 것: 작고 고정된 목록의 로컬 사본(재배포 허락 문구를 찾지 못함; THIRD_PARTY_NOTICES). 측정(세 영역, `V2_CACHE=0`, 빈 `XDG_CACHE_HOME`, 전 n = 9 → 후 n = 6): 수집 시간 평균 **227 → 173초(−24 %)**, 전체 요청 93.7 → 80.5(−14 %), VizieR 요청 74.1 → 59.0(−20 %), 수집기 스레드 시간 969 → 781초; `agb_suh2021` 요청 8–11 → 2–3, `gaia_dr3_variability_sos_vizier` 7–13 → 3–9; 연속 검색(캐시 켬) 두 번째·세 번째 요청 51·48번. 결과 동일성: 행이 있는 원뿔의 수집기 출력은 열·행·모든 셀 같음, 영역 건너뛰기로 빠진 빈 파일을 뺀 재분류는 세 영역 모두 모든 셀 같음. 한계: 이 날 CfA가 불안정해 같은 코드 반복에서 수집 시간이 154–274초로 흔들림. 보고서 `WORK_REPORT_2026-11-24.md` 9–14절. 병합 전 검토(15절): 26개 영역 후보 측정을 처음부터 다시 돌려 `groups_base.csv` 모든 셀이 같음(29/119, 47/97). ACS 판정 반경은 문서의 1.5″가 아니라 코드의 1.0″라 문서를 고침(표시 수치 같음). ACS 영역 안인데 그 기준으로 빠지는 후보는 21개 영역에서 9개(모두 정답 없음, 모두 거짓이어도 순도 0.244 → 0.227). 미러의 데이터베이스 오류·"목록 없음" 답이 모든 미러를 돈 뒤 빈 원뿔로 반환되던 경로를 막음(이제 수집기 오류로 보고, 시험 3개); 확인 질의가 503 등으로 실패하면 존재 확인으로 빈 원뿔이라 정하지 않고 다음 미러로(Codex). 시험 307개(앱 시험 포함) |
| 2.60.1 | 2026-11-24 | #77 | **깊은 COSMOS 원래 9개 영역 원자료 보존**(PATCH: 분류·결과 변화 없음). `v2_deep_cosmos.yml`에 입력 `set`(`second` 기본 = 잠근 17개, `first` = 2.52.0–2.59.0의 9개 영역)을 더해, 9개 영역도 같은 조건(블라인드, ESA Gaia 가용성 확인, `--require-gaia-tap`)으로 수집해 `validation-data`의 `deep_cosmos1/<실행 번호>/`에 남긴다. 이유: 이 영역들의 원자료가 저장소에 없어 측정할 때마다 다시 수집했고, 그날의 아카이브 상태(Gaia 사본, Data Lab 정체)에 따라 수치가 흔들렸다(2.58.0 검토). Gaia ESA가 11-25 11:00 UTC부터 DR4 준비로 중단되기 전에 ESA DR3 기준 자료를 남기려는 것(사용자 결정 2026-11-24). 새 17개 영역 수집(실행 45322742717)과 함께 돌림 |
| 2.60.0 | 2026-11-23 | #76 | **수집 요청 수 줄이기**(2.59.0 후속, 보고서 `WORK_REPORT_2026-11-23d.md`, 이용 한도 `Get_data/LITERATURE_ARCHIVE_LIMITS_2026-11-23.md`). 요청 앞의 3–5초 때문에 수집 시간은 요청 수가 정한다. ① **SIMBAD 요청 분해와 축소**: 빈 원뿔 8번 = Strasbourg `capabilities` 404 2번 + astroquery의 필드 이름 검증 메타 질의 4번 + 원뿔 1번 + `otypedef` 1번, 천체 300개마다 참고문헌 질의 1번 추가(COSMOS 2′ 3,226천체 19번). 이제 원뿔과 `otypedef`를 TAP 동기 질의 한 번(`LEFT JOIN`, `otype` 유일 확인)으로, 참고문헌을 원뿔 조건 하위 질의 한 번으로 받는다(원뿔 조건을 JOIN에 직접 쓰면 서버 8.5초, 하위 질의 1.7초). 결과: NGC 4522 2′ 9 → 3번(32–39 → 13.8초; 실패한 서버 기억이 있으면 2번 10.0초), COSMOS 2′ 19 → 3번(78–85 → 14.7–16.8초; 2번 9.0초), 은하면 1′ 8 → 2번(32–35 → 8.3–10.6초; 1번 5.0초). 실패한 서버(Strasbourg는 CDS 보안 사고로 2026-11-15부터 404)는 `V2_FAILURE_MEMORY_S`(600초)동안 맨 뒤로 보내고 검색 사이에서 공유(`archive_cache.note_source`; `V2_CACHE=0`이면 끔; 순서만 바꾸고 건너뛰지 않음). SIMBAD가 질의를 400으로 거부하면 이전 astroquery 경로. 행 수 상한 2,000,000 초과는 오류(잘린 목록 방지). 큰 원뿔: 10′ 59,540천체 요청 3번 58.6초(788 MB), 20′ 192,486천체 요청 2번 161.6초(1.9 GB; 시간은 VOTable 해석이 정함). ② **결과 동일성**: 세 영역(NGC 4522·COSMOS·은하면) 전체 파이프라인에서 1차·2차 라벨, 세부 분류 코드, 고신뢰 변화 0. SIMBAD 수집기 출력은 행 집합이 같고 열 값도 같되 COSMOS 3,226행 중 37행의 참고문헌 3편만 다르다(`obj_freq`·연도가 같은 동률을 서버 순서가 정했었음; 이제 `bibcode` 순, 독립 계산한 상위 3편과 3,215/3,215 일치. 앱의 문헌 표시에만 쓰임). 열 순서는 프로세스마다 달랐던 것이 고정. ③ **요청 로그**: `V2_HTTP_LOG=1`이 Gaia의 `http.client` 요청을 찍고(전에는 없었음), 수집기가 시작한 보조 스레드 이름(`Thread-N`)을 `<수집기>/<작업>`으로(`throttle.child_name`), 표를 만드는 `benchmark/request_counts.py`(`--whatif`로 대기를 달리할 때의 계산). ④ **수집기별 요청 수**: 새 영역(VizieR 디스크 캐시 없음)은 83–96번이고 VizieR가 57–60번(계획 세션의 17–31번은 VizieR가 astroquery 디스크 캐시에서 나오던 조건: `Vizier.query_region(cache=True)`가 컨트롤러의 `cache_active = False`와 `V2_CACHE=0`을 무시, 고치지 않고 보고). 임계 경로는 VizieR 미러 순회(`agb_suh2021` 8–13번 84–110초)와 Data Lab 정체다. **VizieR 미러 기억을 검색 사이에서 공유**(실패·시간 초과·5xx 미러를 10분간 맨 뒤로, 순서만): 죽은 미러로 가는 요청 6–15번 → 연속 검색의 두 번째·세 번째에서 0번(전체 80·73번). Gaia 요청 구성(시작 알림 1 + ESA 4 + GAVO 1)과 줄일 수 있는 것은 보고서 4.5절. ⑤ **이용 한도 조사**(9개 서비스 원문 인용, 직접 확인한 것과 보조 에이전트가 읽은 것을 구분): 공식 속도 한도를 읽은 곳은 NED(초당 1회, 단일 스레드)와 SDSS(분당 60회)뿐이고 SIMBAD·VizieR 공식 문서는 CDS 사고로 읽지 못했다. 대기가 수집기 스레드 시간의 52–70 %. 대기를 달리하면(계산만, 규칙 그대로): 공식 한도가 있는 서비스만 1초 → 차가운 영역 −2…−7초, 정상인 날 0초; 모든 호스트 1초(근거 없는 상한) → −38…−43 %. 정상인 날(VizieR 캐시 있음) 은하면 수집 44.6 → 30.9초(−31 %), SIMBAD가 임계 경로였던 COSMOS는 모형으로 92 → 35초(Data Lab 정체로 직접 측정은 못 함). 병합 전 검토(보고서 10절): astroquery의 `Vizier.query_region`이 `cache=True`를 명시해 2.19.0의 캐시 끄기가 VizieR에서 작동하지 않던 버그를 고침(`cache=False`, 7일 디스크 재생과 `V2_CACHE=0` 무시가 없어짐), 천체 60,000개를 넘는 SIMBAD 원뿔은 참고문헌을 묻지 않고 캐시에도 넣지 않음(20′ 1.9 GB), 벤치마크 워크플로의 NED 동시 질의는 다음 할 일. 시험 283개(앱 시험 포함) |
| 2.59.0 | 2026-11-23 | #75 | **DESI 영역 밖 생략, 후보와 고신뢰 충돌 해소, 확인용 영역 준비**(2.58.0 후속, 보고서 `WORK_REPORT_2026-11-23c.md`, 문헌 `LITERATURE_FAINT_QSO_2026-11-23.md` 5절). ① **DESI DR1 영역 밖은 묻지 않음**: DESI DR1 공식 타일 목록(`tiles-iron.csv`, 중심 4,648개)을 `Get_data/desi_dr1_tiles.csv.gz`에 두고 `footprint.py`에 `tiles` 종류를 더함 → 원뿔이 모든 타일의 반경 1.7° + 마진 1° 밖이면 `desi_spectroscopy`·`desi_fastspec`는 `outside_footprint`(저장소의 DESI 천체 162,821개가 가장 가까운 중심에서 최대 1.622°라 1.7°가 맞음; 은하면 영역은 11° 밖). 바깥 영역은 DESI가 어차피 0행이라 결과 변화 0. ② **FastSpecFit 대기 상한**: 탐침 33번 중 Data Lab이 답한 27번은 4.9–19 s(중앙값 10.8 s)였고, 정체가 있던 두 실행의 6번은 모두 246 s(80 s 시도 3번이 전부 실패, 대기 중 회복 0/18) → 시도 2회 × 50 s(예산 110 s)로 줄임(정체 시 약 250 s → 100 s, 정상일 때는 같음). 잃는 것은 방출선 세부 분류뿐(FastSpecFit 있음/없음 비교: COSMOS 3,621개 중 하위 분류 코드 6개, NGC 4522 657개 중 2개, 1차·2차 라벨 변화 0). 놓친 줄은 `--retry-failed all`로만 되받음(기본 `key`는 묻지 않음). 세 실제 영역 전체 시간(수집 정체와 VizieR 미러 상태가 섞인 값): 은하면 259 → 146 s, NGC 4522 63 → 60 s, COSMOS 269 → 258 s; 지금 시간은 DESI가 아니라 VizieR 미러 수집기(`gaia_dr3_variability_sos_vizier` 147 s, `agb_suh2021` 92–124 s)가 정함. ③ **후보 표시와 고신뢰의 모순 해소**: 2.58.0은 `FAINT_QSO_CANDIDATE`가 붙은 천체에도 측광 고신뢰 GALAXY를 줄 수 있었음 → 후보에는 측광 고신뢰를 주지 않음(분광 고신뢰는 유지). 깊은 COSMOS 9개 영역 r > 22 GALAXY(COSMOS2020 읽기 20,851개): 고신뢰 20,671 → 20,631개(−40: 은하 39·별 1), 순도 0.9818 그대로(자연 순도 바닥 98 %), 완전도 0.9733 → 0.9715(−0.18 %p). 확장 정답(Chandra 1형 포함)에서는 50개가 풀리고 그중 10개(20 %)가 Chandra 1형. LS가 없는 영역에서는 후보 규칙이 다른 r로 떨어지지 않음(시험 추가). ④ **`PI_QSO` r > 22 점검(채택하지 않음)**: 0.0011의 출처는 분자(22–23 한 등급 분량 110 deg⁻²)와 분모(22부터 끝까지의 모든 천체)의 구간 불일치로, 값은 24–25 구간의 실제 몫(0.0012/0.0011)과 같고 22–24보다 3~7배 낮음. 문헌 밀도(Palanque-Delabrouille+2016 표 7)는 저장소 값보다 20–40 % 높음. 등급별 몫 변형 둘(보정 영역 측정값 `pi22`, 문헌 `pi22lit`)을 2.52.0 분할로 시험: 시험 정확도 고침 0 / 깨뜨림 3(p = 0.25), 0 / 5(p = 0.0625), ECE 0.268 → 0.276 / 0.303 %, NLL 0.1030 → 0.1042 / 0.1044, 확장 정답 r 22–24 ECE 0.408 → 0.637 / 0.665 % → 기준 미달, 기본 코드는 그대로(`V2_FAINT_QSO_SHARE_TABLE`로 되풀이 가능). ⑤ **확인용 깊은 영역 17개 준비(수집은 하지 않음)**: `select_deep_cosmos_2.py`가 규칙(격자 0.21°, 기존 9개와 겹침 없음, Chandra 개수 ≥ 중앙값의 60 %)으로 17개를 고정(`deep_cosmos_fields_2.csv`, sha256 `94948fbc…e66e79`), 기대 1형 약 90개(시험 9개 영역 약 46개)로 후보 재현율·순도 구간 반폭 0.187·0.133 → 0.131·0.089(시험 9개만), 0.096·0.065(17개), 워크플로 `v2_deep_cosmos.yml`(잠금 해시 확인 + ESA 가용성 확인 + `--require-gaia-tap`, 수집물은 `validation-data` 브랜치만), 권고는 문턱 0.1 고정 확인(안 A). Gaia ESA 복구 전에는 수집하지 않음. ⑥ 코드: `_query_with_retries`가 호출마다 시도 횟수·예산을 받음, `collect_deep_cosmos.py --fields-file/--require-gaia-tap`, `faint_qso_candidates.py census/highconf/--fields-file`, `build_faint_qso_share.py --census`. 분류 결과(1차 라벨)는 변하지 않고 고신뢰만 후보에서 줄어듦. 병합 전 검토(보고서 10절): 저장소 DESI 분광 천체 56,715개가 모두 타일 중심 1.619° 안(가장자리 생략 없음 확인), FastSpecFit 반경별 시간(XMM-LSS 2–30′ 9.5–46.3 s, 반경보다 서버 변동)으로 2 × 50 s 유지, `PI_QSO` r > 22를 "알려진 불일치"로 코드 주석·`ALGORITHM.md`에 적음(채택 기준 맹점과 확장 정답 결과 포함). 시험 267개(앱 시험 포함) |
| 2.58.0 | 2026-11-23 | #74 | **어두운 QSO 후보와 세트 C 묶음 집계**(2.57.0 후속, 보고서 `WORK_REPORT_2026-11-23b.md` 2단계, 문헌 `LITERATURE_FAINT_QSO_2026-11-23.md`). ① **QSO 후보 표시**: 2.56.0이 잰 구멍(X선 1형 AGN의 QSO 라벨 재현율 r 22–23 0.19, 23–24 0.07, ≥ 24 0.00; 깊은 COSMOS 9개 영역을 다시 수집해 재현: 150개, 보정 90·시험 60)을 라벨은 건드리지 않고 메움 → 22 ≤ LS r < 24, 라벨이 QSO가 아니고 `p_qso` ≥ 0.1이면 `secondary_class = QSO`(`FAINT_QSO_CANDIDATE`). 문턱은 보정 영역(홀수 5개 영역)에서 후보(라벨 ∪ 표시)의 F1이 최대인 값 0.1(F1 곡선은 0.05–0.3에서 0.42–0.44로 평평). 시험 영역: 1형 재현율 라벨만 1/21 = 4.8 % → 후보 포함 7/21 = 33 %, 순도 7/34 = 21 %(정답 등급 없는 후보 10개까지 16–40 %), 후보 표시만의 오탐은 일반 은하 0.44 %(22/4,987), Chandra 2형 3.4 %(2/58). 1차 라벨 변화 0(실제 출력 두 영역에서 확인) ② **어두운 사전확률 QSO 몫은 채택하지 않음**: `V2_FAINT_QSO_SHARE=half`(보정 영역 1형 몫 0.95 %/0.41 %, 현재 0.11 %의 4–9배)는 시험 영역 1형 라벨 3개를 고치지만 은하 2개·2형 1개를 깨뜨려 순효과 0, COSMOS2020 A/B에서 고침 0 / 깨짐 6(정확 McNemar p = 0.031, 보정+시험), 시험 ECE 0.27 → 0.28 %(확장 정답 0.41 → 0.67 %), NLL 같거나 나쁨. `full`은 QSO를 줄여 1형 라벨이 1 → 0. 밝은 영역·r ≥ 24·r 없음 라벨 변화 0, SDSS 하늘 전체·DESI·기준 정답 벤치마크 라벨 변화 0 ③ **세트 C 영역 묶음별 집계**: `compare_ab_fields.py --by-pool`, `field_stats.by_pool`, `v2_locked_set_c.yml`이 `summary_by_pool.csv`(csth/cpln/clam)를 집계만 커밋 ④ `summary.py`가 `secondary_class_reason` 열을 요약에 포함(29열). 분류 정확도는 변하지 않음. ⑤ **병합 전 검토**(보고서 17절): 후보는 분류가 아니라 실마리라 앱 "Also" 열에 회색 "QSO?"와 측정 순도 툴팁으로 표시(2.46.0 AGN 숙주 이중 해석과 구별), 독립 영역 채점의 "이중 라벨 중 하나" 줄은 후보를 세지 않음, `ALGORITHM.md` 보정 범위에 "r 22–24의 `p_qso`는 과소 확신(2.52.0 보정이 해당하지 않음)"을 적음. Codex 검토: 참조 천체 검증도 후보를 이중 해석으로 세지 않음, 툴팁 수치를 기본 문턱의 측정값으로 한정하고 천체의 P(QSO)를 보임. 1차 라벨 그대로라 세트 C는 채점하지 않음. 시험 256개(앱 시험 포함) |
| 2.57.0 | 2026-11-23 | #73 | **아카이브 장애 대비**(2.56.0 실사용 평가 후속, 보고서 `WORK_REPORT_2026-11-23b.md` 1단계). ① **불완전 실행 표시**: 같은 2′ COSMOS 검색이 Legacy Surveys 시간 초과 때 270행·고신뢰 24, 다음 실행 3,582행·786이었는데 그 사실은 JSON·콘솔·앱 경고에만 있었음 → 결과 표 두 개의 모든 행에 `run_archives_status`(`complete`/`key_archives_missing`/`archives_missing`/`degraded`/`unknown`)와 `run_archives_missing`(`collector:status`) 열(머리 주석은 `read_csv`가 데이터로 읽어 열로 함). 대체 자료로 받은 Gaia·PS1은 수집 요약에 `ok`라 경고가 전혀 없었음 → `degraded`로 표시하고 잃는 열을 경고에 명시 ② **실패한 수집기만 다시 받기**: `pipeline.py --retry-failed [key|all]`, 앱의 "Ask failed archives again" 버튼. 정확한 원뿔을 `search.json`에 저장(폴더 이름은 반올림이라 캐시가 빗나감), 실패 기억(10분)·`RETRY_BUDGET_S` 규칙, 대체 자료(Gaia 사본)는 원래 자료로 다시. NGC 4522 0.5′: 전체 178.5 s → 실패한 둘 30.5 s / 핵심 하나(캐시) 5.6 s(분류 포함 7.9 s), 라벨 변화 0 ③ **Legacy Surveys 두 번째 경로**: 뷰어 `cat.fits`(NERSC)가 같은 Tractor 행을 줌(`ls_id`와 45열 일치: NGC 4522 2′ 417행, COSMOS 2′ 1,046행, 은하면 0행, 상대오차 < 1e-6). Data Lab이 30초 안에 답하지 않거나 실패하면 함께 묻고 먼저 온 답을 씀(요청 헤징; 정상인 날은 요청 없음). DR10 South 영역만(검토 ⑤), 반경 ≤ 10′, RA 0/360은 두 상자. Data Lab 장애 중 실측: 이전 246 s 실패 → 36.7 s(28행)·37.3 s(COSMOS 912행). 2026-11-17 "뷰어가 HTML을 돌려줌"은 `cat.json` 형식이었고 `cat.fits`는 자료를 줌 ④ **Gaia 점검 대비**: ESA 서버가 점검 중에는 모든 주소가 HTTP 200으로 점검 안내 HTML을 줌 → 동기 실패 뒤 VOSI 가용성 한 번으로 알아보고 비동기 재시도 4번(약 33 s)을 건너뜀, 사본(`I/355` 3개 질의) 병렬, `V2_GAIA_SOURCE=vizier`. NGC 4522 2′ 같은 시각 A/B 44.5/44.4 s → 19.8/18.5 s. 오늘 100–138 s의 원인은 ESA 점검 + VizieR 미러 순회. 사본만 쓴 세 영역(657+3,621+722개 천체)에서 라벨 변화 0; 사본이 못 채우는 열은 62개 중 18개(광속·색 9, 변광 요약 9; FLAME·ESP-UCD는 검토 ⑤에서 사본으로 채움) 수집 캐시는 코드 해시가 바뀌어 한 번 비워짐. 분류 코드는 바꾸지 않음. ⑤ **병합 전 검토**(보고서 16절, 측정은 `compare-archive-alternatives.yml`): CI에 astropy가 없어 Preprocess 시험이 실패하던 것 고침. LS 뷰어를 실제 TAP과 비교(`benchmark/compare_ls_viewer.py`): DR10 South 세 원뿔(417·436·154행, 분할선 바로 남쪽·Dec 33.5 SGC 포함)은 45열 같음, DR9 North 세 원뿔은 다름(Data Lab은 DR9 id `brickid<<16`을 씀 → 고침; i 밴드는 뷰어에 없거나 0, `fracflux_*` 최대 3 %, 광속 3e-4) → 뷰어는 원뿔 전체가 DR10 South일 때만. Gaia 사본: `I/355/paramp`에 ESP-UCD(`Teff-UCD`, `Flags-UCD`)와 FLAME(`Mass-Flame`, `Age-Flame`, `Flags-Flame`, `Evol`)이 있어 받음 — ESA 값과 비교(세 영역): 진화 단계·플래그 같음, 질량·나이 차이 ≤ 5e-4(반올림), DSC ≤ 5e-9; ESP-UCD는 Best+2018 왜성 200개에서 Teff 차이 ≤ 0.005 K·플래그 200/200 같음. Gaia 점검 중에도 초저온 왜성 표시(Best+2018 기준 ESA로 532개 선택)와 FLAME 거성 근거가 유지됨. 남는 결손은 광속·색 9열과 `in_vari_*` 9열. Codex 검토: `--retry-failed`가 다른 검색의 결과를 돌려주던 것, PS1 사본의 빈 응답이 `complete`로 보이던 것 고침. 1차 분류 경로 그대로라 세트 C는 채점하지 않음. 시험 248개(앱 시험 포함) |
| 2.56.0 | 2026-11-23 | #72 | **수집기 수정**(2.55.0 실사용 평가 후속, 보고서 `WORK_REPORT_2026-11-23.md`). ① **SkyServer 오류 페이지**: SDSS 분광이 한 영역에서 계속 실패하던 원인은 영역이 아니라, SkyServer가 가끔 HTTP 200으로 보내는 오류 페이지("Skyserver Error … 403 - Forbidden", 같은 요청 12번 중 4번까지 관측)를 astroquery가 일주일 캐시해 같은 원뿔에 재생한 것(표로 읽으면 `InconsistentTableError`). SDSS 클라이언트가 오류 페이지를 알아보고 캐시에서 지운 뒤 캐시 없이 다시 물음(5번, 남는 실패 0.4 %). SDSS 측광도 같은 페이지로 실패하고 있었음(기준 실행 COSMOS·은하면) ② **SDSS 선 질의 길이**: GET 질의 문자열이 2,048자를 넘으면 SkyServer가 404(2,073자 응답, 2,123자 404). id 80개씩 묶으면 BOSS의 19–20자리 id에서 넘어 MPA-JHU(Dn4000)를 잃었고, 2.53.0의 EW 오차 열 뒤로는 Portsmouth도 넘어 오차 없이 재질의. 질의 길이로 묶음. SDSS×DESI 겹침 3,489개: Hα EW 오차 0 → 2,623개(EW 있는 2,625개 중), WHAN 오차 규칙으로 230개 판정 보류(은퇴 166, AGN 34, 복합 20, 별 생성 10) ③ **실패 기억 범위**: 수집기 이름만 보던 기억을 원뿔 단위로. 다른 영역까지 건너뛰는 것은 시간 초과이거나 10분 안에 두 영역에서 실패했을 때뿐(2.55.0이 줄인 대기는 시간 초과에서 나오므로 그대로 유지; 빠른 해석 오류 한 번이 다른 영역의 분광 근거를 끄지 않음) ④ **Gaia 시간**: 원인은 비동기 TAP 작업 4개 × 요청 3–4개 × 요청당 3–5초 대기. 동기 요청 먼저(꽉 찬 2,000행·실패만 비동기), 출력은 source_id 순. 세 영역 64.2/59.8/58.6 s → 32.2/26.7/28.9 s, 81열 값 같음. 2.55.0 원자료를 새 코드로 분류하면 라벨·확률 같음(분류 코드 변경 없음, 세트 C 채점 안 함). ⑤ **측정(분류 변경 없음)**: X선 규칙 통제 시험(`benchmark/evaluate_xray_rules.py`). Rodriguez 2024 F_X/F_opt 선(4XMM, 은하 조건, 대응 ≤ 1.5″): 강착 천체 완전도 101/135 = 0.75(CV 74/75, HMXB 16/41), X선과 독립인 SDSS 분광 별 오탐 9/126 = 0.071, HamStar 0.6 %(HamStar가 같은 평면으로 선택돼 낮게 편향; 강착 천체 정답 3″ 안 80개 제외). 4XMM×Gaia 은하 표본 41,760개에 적용하면 정밀도 상한 ≈ 0.80(SDSS 별 대조군으로는 기대 오탐이 선 위 전체를 넘음) → 넣지 않음. Lin+2012 F_X/F_IR 별 판정(Ks 상한 'U' 제외): 분광 별 162/209 = 0.78, X선 쌍성 22–32 %를 별로 부름 → 넣지 않음. SDSS 별의 X선 대응은 우연 일치가 4XMM 19 %, eRASS1 65 %(1.5″ 안 4 %) ⑥ **어두운 X선 AGN 재현율**(`benchmark/measure_cosmos_xray_agn.py`, Chandra COSMOS Legacy, deep_cosmos 9개 블라인드): Type 1의 QSO 재현율 보정 0.30 / 시험 0.35, LS r < 21 0.96, 21–22 0.76, 22–23 0.19, 23–24 0.06, ≥ 24 0.00(놓친 것은 거의 GALAXY), Type 2를 QSO로 부르는 비율 0.022. 시험 204 통과 ⑥ **병합 전 검토**: 30 s 이상 걸린 실패도 모든 영역에 적용(`SLOW_FAILURE_S`; 예: HEASARC 66 s 'System overloaded'); WHAN 오차 규칙의 정밀도를 같은 은하의 DESI 선 판정으로 잼: 판정 비율 74.8 → 68.2 %, DESI와 일치 81.8 → 82.4 %(보류된 230개의 이전 판정은 76.0 %); 문헌 조사 `LITERATURE_REMAINING_ITEMS_2026-11-13.md`를 main에 넣음; Codex 검토로 X선 시험의 표본 내보내기 열 이름·HamStar 대조군의 강착 천체·Ks 상한을 고쳐 다시 잼(위 ⑤의 값, 판단 같음). 1차 분류 판정 경로는 그대로라 잠근 세트 C는 채점하지 않음 |
| 2.55.0 | 2026-11-17 | #71 | **r 미검출 천체, 실패 수집기 대기, 판정 출처**(2.54.0 재평가 후속, 보고서 `WORK_REPORT_2026-11-17.md`). ① **LS z 전용 검출**: LS r을 측정했는데 검출되지 않은 어두운 천체를 2.54는 STAR(p ≈ 0.95)로 냈음(COSMOS 2′ STAR 92개 중 30개; 저장된 세트 A/B 결과의 LS 전용 z ≥ 20 14,775개 중 14,760개). 원인은 LS-GBM 학습 자료(149,769개)에 r 관측·미검출 천체가 4개뿐이고 r 결측 분기가 r 측정 없는 밝은 별 206개에서 배운 것. COSMOS 중심 6′에서 이런 천체 244개 중 9.0 %만 0.5″ 안에 COSMOS2020 대응 천체가 있음(우연 3.5 %, 같은 z의 r 검출 천체 83.8 %): 대부분 잡음·조각. → LS에만 있고 g·i에서도 S/N < 3이면 `UNKNOWN`/`UNCONFIRMED`(`detection_quality.flag_ls_z_only`); 다른 탐사에 잡힌 r 미검출 천체는 LS-GBM을 학습 범위(r·z 검출) 안에서만 쓰고(`V2_LS_GBM_DOMAIN`) 어두운 별:은하 사전확률을 r 3σ 상한에서 찾음(Gaia·다른 r·z < 20 제외, `V2_FAINT_PRIOR_UNDETECTED`). 정답 A/B(87개 영역, 31,622개): 96.69 → 96.70 %(고침 7 / 깨짐 4, p = 0.55), 밝은 영역 변화 0, 속도 같음; `snr3`(r S/N ≥ 3)는 r ≥ 25에서 4/14(p = 0.03)로 버림; 미확인 규칙의 정답 영향은 최대 −4개. SDSS·DESI 벤치마크 라벨 변화 0. COSMOS 2′ STAR 92 → 63 ② **실패 수집기 대기**: ATNF는 HEASARC 30 s 뒤 VizieR `B/psr`(오늘 HEASARC 66–1,019 s 실패, VizieR 3–9 s); 핵심이 아닌 수집기의 실패를 10분 기억해 다시 기다리지 않음(경고는 유지, `V2_FAILURE_MEMORY_S`); 최근 실패한 Legacy Surveys는 시도 1회(90 s)만 기다림(장애 중 매번 246–300 s; 내부 대체 경로가 있는 Gaia·PS1은 그대로); 수집기별 `BUDGET_S` ③ **판정 출처**: Stage 5가 목록 표지(분광·NED·SIMBAD·SGA)를 뺀 클래스(`primary_without_catalog`)를 같은 사전확률로 계산; 그 클래스가 같으면 `INFERRED`. COSMOS 2′ `CATALOG` 3,151 → 2,346, 측광 고신뢰 중 `CATALOG` 803 → 23, 라벨 같음, Stage 5 시간 같음. 진단: `v2_r_undetected_cosmos.yml`, 프로브에 LS·ATNF 경로 확인. Codex 리뷰 3건 반영. 시험 204개 |
| 2.54.0 | 2026-11-15 | #69 | **실사용 개선**(보고서 `WORK_REPORT_2026-11-15.md`; 측정은 진단 워크플로 `v2_practical_probe.yml`, 원자료 `validation-data/practical_probe/`). ① **수집 시간**: 요청 단위 기록(`V2_HTTP_LOG=1`)으로 원인을 찾음. CDS Strasbourg 404 장애 중 0행 VizieR 질의가 표 없는 미러 응답을 믿지 않는 규칙(2.47.0) 때문에 미러 6곳을 다 돌아 질의당 약 48 s였음. astroquery mini 형식의 빈 원뿔은 표가 없고 mini 없이 1행을 물으면 빈 `<TABLE>`이 옴(없는 목록은 둘 다 표 없음, CfA·IDIA 확인). 같은 미러에 그렇게 확인해 빈 원뿔이면 받아들이고, 행이 오면 다음 미러로 감. 연결 안 되는 미러와 404·5xx 서버는 10분간 맨 뒤로. Gaia VizieR 대체 결과는 하루 캐시(전에는 부분 결과로 분류돼 다시 돌려도 56–60 s). NVSS·VLASS(δ < −40°), TGSS(δ < −53°), eRASS1-DE(l 범위) 밖은 조회 안 함(`footprint.py`). 세 영역 수집 311/341/312 → **85–101/87–131/129–135 s**(두 번 실행), 다시 돌리기 61/62/61 → **6–7/15/5–15 s**, 1차 분류 라벨 같음 ② **대체 경로**: SIMBAD → Harvard 미러(장애 중 세 영역 모두 성공, COSMOS 3,271행). PS1 → VizieR DR2 사본 `II/389/ps1_dr2`(objID로 맞춘 값이 MAST와 같음: 등급 차 < 10⁻⁶, 검출 수·플래그·시기 같음. 검출 2회 천체만 없음) ③ **문헌 표지만 있는 천체**: 근거가 NED/SIMBAD 종류뿐이면 라벨은 두고 상태 `LITERATURE_LABEL`, 확률 없음(전에는 표지 가중치가 P ≈ 0.80이 됨). COSMOS 2′ 2,361개(QSO 11개 모두), 라벨 변화 0, 잘못 붙은 측광 고신뢰 6개 해제. SDSS·DESI 벤치마크 같음 ④ **요약 결과**: `objects_summary.csv`(26열, 탐사에 검출된 독립 천체; COSMOS 1,102행 0.31 MB, 전체 표 10.5 MB)와 `literature_only_entries.csv`. 앱에 "Show literature-only"(기본 끔), P(class)에 `literature` 표시 ⑤ README를 2.54 기준으로(세트 C·COSMOS·하늘 전체 SDSS 수치), ALGORITHM 수집·문헌 표지 절. 시험 191개(앱 시험 포함) |
| 2.53.2 | 2026-11-14 | #68 | **잠근 세트 C 2.52.0 채점 기록**(분류 결과 같음, 보고서 `WORK_REPORT_2026-11-14.md` 4절). 2.52.0(commit `16cfdc3`) 60개 영역(정답 59) 3,170개: 정확도 **99.65 %**(99.40–99.86), 균형 정확도 94.03 %(81.87–99.45), 다수 기준선 95.24 %, Gaia DSC 같은 천체 99.52 % 대 99.81 %. 2.51.0(99.62 %, 오류 12개)과 오차 안에서 같음(오류 11개: 별 5, 은하 5, QSO 1). 앞의 두 시도는 Legacy Surveys 시간 초과(영역의 40 %, 81.7 %)로 관문에서 멈춰 기회를 쓰지 않았고, 회복 확인(상태 검사 5.4 s) 뒤 세 번째 시도에서 핵심 수집기 실패 0. 2.51.0 채점 때는 `desi_legacy`가 5개 영역에서 실패해(관문 아래) 정답 수·DSC 비율(91.5 → 97.8 %)이 조금 다름. 2.53.x는 1차 분류 코드가 같아 채점하지 않음. `benchmark/LOCKED_TEST_SET_C.md` 점수표·해설, 로드맵 4번 갱신 |
| 2.53.1 | 2026-11-14 | #67 | **고정 STAR 모델 검증 입력을 저장소로**(보고서 `WORK_REPORT_2026-11-14.md`). `validate-star-diverse.yml`이 고정 모델을 만료된 아티팩트(run 36295747956, 2026-10-27 만료)에서 내려받아 모든 실행이 실패하던 문제의 근본 해결: 고정 모델·원래 SDSS 특징표·외부/이전 Gaia 매칭을 `Classifier/star_diverse_validation/inputs/`에 둠(약 2.5 MB). 아직 살아 있는 run 36306280498의 전체 아티팩트에서 한 번 복사했고, 모델 SHA256이 프로토콜 기록값과 같았으며 발표된 `metrics.json`(183/194, 혼동행렬 `[[2209,127],[36,1935]]`, log loss 0.10478)을 그대로 재현한 뒤에만 커밋. 이후 실행은 불러오기 전 해시를 확인하고 매번 같은 재현을 확인함. `refresh=true`는 새 수집으로 평가만 하고 커밋하지 않음(프로토콜이 정답을 고정). 분류 결과 변화 없음 |
| 2.53.0 | 2026-11-13 | #66 | **세부 분류 문헌 재검토 반영**(보고서 `WORK_REPORT_2026-11-13.md` 2부, 표 `Classifier/LITERATURE_SUBCLASS.md` 끝). ① **백색왜성 관문에 오차 반영**: 시차·색 오차로 GF21 식 1 선 아래일 확률을 계산해 ≥ 0.75 예, ≤ 0.25 아니오, 사이 보류(`plx4_or_pm10_p75`, GF21 P_WD 권장 문턱). 거짓 WD SDSS train/test/DESI 34/7/11 → 29/4/8(참 WD 같음), F1 0.779/0.881/0.738 → 0.800/0.901/0.765; 원래 평가의 교차 매칭 정답에서도 LAMOST 같음(472/475, 거짓 0), SDSS STAR 거짓 4 → 2, SDSS 혼합 37 → 29 ② 얇은 원반(V_T < 40 km/s) 표시 제거: 100 pc 안 별의 약 95 %라 정보 없음(두꺼운 원반·헤일로 유지) ③ 먼지층 지수형 134 pc → sech² 188 pc(Drimmel & Spergel 2001 태양 근처 값; 134 pc는 안쪽 원반) ④ WHAN: Hα EW + 2σ < 3 Å일 때만 은퇴, 3 Å에서 2σ 안이면 선 진단 보류. SDSS·DESI 수집기가 EW 오차 저장(Portsmouth 열이 없으면 오차 없이 재질의). DESI 은하 1,738개 중 102개 보류 ⑤ W2−W3 인용 수정(Jarrett 경계 1.5/3.0; 별 생성 3.5는 우리 측정 선택: 3.0–3.5 train 0.62만 별 생성) ⑥ DESI ELG 세 번째 색 조건 g−r < −1.2(r−z) + 1.6(Raichoor+2023 표 2): 정밀도 0.951 → 0.958. 세부 분류 벤치마크 별 분광형 문자 정확도 SDSS train 54.81 → 54.84 %, test·DESI 같음, 처리 시간 같음. ⑦ 거성 분광형 눈금: 광도 계급 III인 측광 분광형을 van Belle+2021 간섭계 거성 Teff–분광형 눈금(표 8)으로 변환(BP−RP = 1.2: K3 → G7.5 III; 벤치마크 바뀐 별 1개, 정답 F9: K2 → G2.5). WD 관문 평가의 Gaia 교차 매칭(`collect_star_gaia.py`)도 CDS XMatch가 막히면 VizieR 다중 위치 질의로 물러남(2.51.3과 같은 방식, 묶음마다 4번까지 재시도, XMatch처럼 Gaia 2016년 위치로 거리 측정). 백색왜성 XP 분광형 모델의 학습·외부 검증 표를 만료되는 아티팩트 대신 저장소(`Classifier/wd_subtype_xp_data/`)에 둠: 만료로 모델 빌드 워크플로가 늘 실패하던 문제의 근본 해결. 다시 모은 표가 원래 검증 수치를 그대로 재현(외부 213개, 배포 모델 p ≥ 0.90 124/213 100 %) |
| 2.52.0 | 2026-11-13 | #65 | **사전확률을 한 층으로 합치고 확률 보정**(로드맵 4번, 보고서 `WORK_REPORT_2026-11-13.md`, 문헌 `LITERATURE_PRIOR_CALIBRATION.md`). ① 위치(국소 Gaia 밀도)·QSO 등급·반증·어두운 별:은하 사전확률을 결정 **전에** 확률에 한 번 적용(Saerens+2002 사전확률 이동, `Preprocess/class_prior.py`, `V2_PRIOR_LAYER`, 기본 unified). 별:은하 비율은 STAR+GALAXY 몫 안에서만 옮김(QSO 몫 그대로). 2.51은 별:은하 사전확률을 결정 뒤 라벨에만 적용해 COSMOS 정답 1,635/28,194개에서 확률과 라벨이 어긋났음 ② 어두운 별:은하 비율을 **COSMOS2020 정답 수 세기**로(`faint_class_prior_cosmos.csv`, 보정용 COSMOS 영역 5개 15,949개, `V2_FAINT_PRIOR`, 기본 cosmos). 2.46.0 표는 별 중심 영역에서 우리 라벨을 세어 r = 25에서 별 58 %(정답 9 %) ③ 덮어쓰기 규칙 라벨에 `p_*`를 맞춤(`primary_confidence` = 라벨의 `p_*`), `coarse_probability_calibrated` = True, 앱 머리글 "P(class)", 사전확률 인자 열 7개 ④ 온도 보정(r 칸별)·클래스별 편향 항은 시험 후 버림(ECE +0.04점, 구간 −0.18 – +0.21) ⑤ r > 22 GALAXY 고신뢰 임계값 0.5 → 0.6(COSMOS 순도 97.85 → 98.17 %, 시험 98.23 %). 측정(A/B `prior_layer_2_52`, 87개 영역 새로 수집, 결과 보기 전에 정한 보정/시험 영역 분할, 시험 13,857개): 라벨 정확도 94.99 → **96.65 %**(+325/−95, p = 1.6e-30), ECE 1.33 → **0.37 %**, NLL 0.242 → 0.098, 밝은 영역 라벨 같음. 대가: COSMOS r > 23 STAR 재현율 81 → 65 %(정밀도 47 → 64 %, STAR F1 0.75 → 0.81). SDSS 97.99 %, DESI 90.33 %, 하늘 전체 SDSS 93.79 %(라벨 변화 0), Stage 5 시간 같음. `V2_PRIOR_LAYER=legacy V2_FAINT_PRIOR=labels`로 2.51 재현 |
| 2.51.3 | 2026-11-13 | #64 | **하늘 전체 SDSS 벤치마크 완료**(`benchmark/sdss_sky/`, 결과 같음). 처음 보는 9,999개(플레이트 1,957–2,533, 768칸 중 261–355칸, \|b\| < 20° 537개)에서 현재 융합 **93.79 %**(93.24–94.30). 옛 플레이트 편중 벤치마크 97.99 %보다 약 4점 낮다. QSO 재현율 84.1 %(옛 94.3 %), 별 정밀도 90.9 %(어두운 QSO → 별), r > 21 88.0 %. 단일 GBM은 94.67 %(+186/−98, p = 2×10⁻⁷)지만 실제 하늘(COSMOS)에서는 −2.6점이라 기본값 아님(분광 표적 표본과 실제 하늘의 차이). ALGORITHM 측정표에 추가, `STATUS_2026-11-12.md` 2.3. 수집 견고성: CDS XMatch(`cdsxmatch.u-strasbg.fr`)가 접속을 받지 않아 XMatch → VizieR 거울 다중 위치 질의(500개씩) → 천체별 원뿔 순으로 물러남(Gaia 포함). 벤치마크 워크플로는 취소된 실행이 결과를 커밋하지 않고(`!cancelled()`), 빈 표를 빠진 목록으로 세며, 여러 이전 실행을 재사용하고, 새 실행이 이전 실행을 취소하지 않음 |
| 2.51.2 | 2026-11-12 | #63 | 현황 기록과 수집 보완(분류 결과 같음). ① **현황 기록** `STATUS_2026-11-12.md`: 잠근 세트 C 첫 채점 99.62 %(99.34–99.86, 별 95.5 %, Gaia DSC 같은 천체 99.31 %), LS 정상 89개 영역 A/B(현재 94.81 %, 밝은 영역 98.92 %, COSMOS 94.31 % 대 다수 기준선 91.09 %), 단일 GBM은 실제 하늘에서 −2.4점(391/1,139, p ≈ 10⁻⁸⁵, 어두운 은하 → 별)이라 채택 안 함, 파장대 기여(X선·전파 0, LS가 있으면 DSC 0, WISE·광학 형태·색 기여), 과학적 의미와 논문화 판단(JOSS 기준만 검증됨) ② `LOCKED_TEST_SET_C.md`에 2.51.0 점수 기록 ③ **2MASS·GALEX 일괄 수집**: 벤치마크 수집기가 천체마다 원뿔 질의 대신 CDS XMatch 한 번(`collect_catalog_truth.py`, 실패 시 원뿔로 돌아감). 하늘 전체 SDSS 벤치마크에서 원뿔 방식이 300분 제한을 넘겼음 ④ `build-sdss-sky-benchmark.yml`: 이전 실행의 표본·목록 재사용(`reuse_run`, `catalogs`), 수집 조각이 시간 초과돼도 평가 실행, 빠진 목록 기록 ⑤ 표본 추출 수정: specObjID는 하위 10비트가 늘 0이라 나머지 추출이 비었음 → plate·fiber 해시. 새 표본은 플레이트 2,533/2,137/1,957, 등면적 칸 261/263/355, \|b\| < 20° 537개 ⑥ A/B 채점이 사전확률 전 확률·등급을 `truth_probs`에 저장, 진행 순서 `ROADMAP_2026-11-12.md` |
| 2.51.1 | 2026-11-11 | #62 | 검증 도구(결과 같음). ① **아카이브 상태 검사**(`.github/scripts/archive_health.py`, `archive-health.yml`): COSMOS 3′ 원뿔에서 Gaia·Legacy Surveys·PS1·AllWISE·2MASS 수집기를 돌려 하나라도 실패하면 멈춤. 세트 C 채점과 89개 영역 A/B가 시작 전에 이 검사를 거침(2026-11-11 VizieR 404·NOIRLab 502로 하루 실행이 모두 깨졌던 일의 재발 방지) ② **하늘 전체 SDSS 벤치마크 빌더**(`benchmark/build_sdss_sky_truth.py`, `build-sdss-sky-benchmark.yml`, `sky_benchmark_report.py`): specObjID 나머지로 뽑은 분광을 등면적 768칸(24 sin Dec × 32 RA)에 칸마다 하나씩 돌아가며 채움, 저위도 포함, 학습·조정에 쓴 천체(1.5″ 안) 제외, 칸 단위 train/calibration/test(`validate_catalog_truth.py --split-column`). 지금 SDSS 벤치마크는 9,999개가 768칸 중 25칸(은하는 4칸)·플레이트 142개(은하 7개)에 몰려 있음(검토 3.1, 6.7–6.8) |
| 2.51.0 | 2026-11-11 | #61 | 과학 검토(`SCIENTIFIC_REVIEW_2026-11-11.md`)를 받아 방향 바로잡기(보고서 `WORK_REPORT_2026-11-11.md`). ① **조회와 추론 분리**: 1차 클래스·세부 분류·축 5개에 출처 열(CATALOG / EXTERNAL_CLASSIFIER / INFERRED / NONE, `Classifier/provenance.py`), 앱 "Class from"·"Sub-class from" 열, 문헌 확정 천체 검증의 "추론만" 점수 ② **파장대별 기여 측정**(규칙 끄기): SDSS·DESI 시험과 89개 영역에서 광학 색(SDSS −47, DESI −161), WISE(−22, −18), Gaia 천체측정(−23, −9), DSC(영역 −103)가 일하고 X선·전파는 0(영역 +1/−0) → 1차 분류는 광학·적외선·천체측정 분류기라고 문서에 명시 ③ **융합 가중치에서 탐사 영역 표시자 4개 제거**(xray_detected, radio_detected, wise_w2_w3_present, ps1_var_present): SDSS 97.94 → 97.99 %, DESI 90.02 → 90.33 %, 영역 +186/−150(p = 0.056) ④ **단일 GBM 1차 분류기**(`V2_COARSE_MODEL=gbm`, 기본 꺼짐, `Preprocess/coarse_gbm.py`): 탐사를 뺀 14개 벤치마크 경우 모두 같거나 나음(SDSS 98.84 %, p = 0.0003; LS·Gaia 없음 89.75 → 96.18 %). 실제 영역 QSO 정밀도가 떨어져(85 → 80 %, 64 → 38 %) 기본값으로 하지 않음 ⑤ **잠근 시험 세트 C**: A·B·COSMOS와 3.5° 이상 떨어진 60개 영역(저위도 12), SHA-256 잠금, 판마다 한 번·집계만, 아카이브 장애 시 채점 안 함(`benchmark/LOCKED_TEST_SET_C.md`, `v2_locked_set_c.yml`). 2.51.0 채점은 아카이브 정상화 뒤 ⑥ **통계**: 영역 부트스트랩 95 % 구간, 균형 정확도, 클래스별 정밀도, 정확 McNemar, 다수 클래스·Gaia DSC 기준선, 짝 없는 정답 비율(`benchmark/field_stats.py`) ⑦ 오류 수정: LAMOST DoubleStar → 백색왜성 오판정, 저위도 먼지 비율 불연속, 축 "calibrated" → reliability(+측정 표본 상태), coarse_probability_calibrated = False, 묵은 수치 ⑧ **VizieR 404 거울 전환**: Strasbourg가 하루 종일 404를 내 AllWISE·2MASS가 빠졌음(`Get_data/throttle.py`), COSMOS 정답 질의도 거울 사용. 정정: 2.50.0의 "DESI 90.07 %"는 학습 분할을 포함한 4,795개 값. 시험 분할 962개는 90.02 % |
| 2.50.0 | 2026-11-10 | #60 | 분류 기준 점검(`LITERATURE_CRITERIA_AUDIT_2026-11-10.md`): 기준 126개 목록(문헌 값 54, 인용하되 우리가 정한 값 62, 인용 없음 10), 논문 27편 원문 대조, 독립 영역 정답 약 24,700개로 규칙별 정밀도, 89개 영역(정답 31,622개)과 SDSS·DESI에서 규칙 끄기 시험. 고친 것: PS1-QSO-HIZ-001에 Richards+2002의 15 < i ≤ 20.2 제한 추가(독립 영역 0/20), PS1-QSO-Z6-001을 규칙표에서 뺌(Bañados+2016 후보 선택, 0/10), DECam 소광 계수 인용(LS 계수; SF11 표 6은 3.237/2.176), Galaxy Zoo 문턱을 우리 선택으로 명시, BGS 인용(Hahn+2023), Stern W2 ≤ 15.05와 FLAME > 490·1.0 < M 통일, 전파·X선 비 밴드 주석. 유지: AST-EXT-001(정밀도 6.6 %지만 SDSS에서 끄면 −2; Gaia-CRF3는 퀘이사 후보 거르기에만 씀), PS1-MORPH-001(82.6 %, 끄기 효과 잡음 수준). 5단계: 밝은 별 조각은 세트 B 미분류 9개 중 약 3개만 남아 그대로, 기권 문턱 0.5 유지(세트 B 오류 0.94 %, 분류율 99.5 %); COSMOS 어두운 천체(LS r ~25)는 확률 과신이라 등급별 보정을 다음 과제로. 규칙 끄기 스위치 `V2_DISABLE_RULES`. 분류 정확도 같음(SDSS 97.94 %, DESI 90.07 %, 독립 영역 0/0) |
| 2.49.0 | 2026-11-09 | #59 | 개선 로드맵 1–4단계(보고서 `WORK_REPORT_2026-11-09.md`): ② 연관 받는 반경을 옮긴 목록의 거짓 연관률 5 %로 보정(NWAY p_any 보정; AllWISE 1.75σ, 2MASS 2.5σ, `Preprocess/assoc_max_nsep.csv`, 기본값, 끄기 `V2_ASSOC_MAX_NSEP=0`): 89개 영역 정답 31,610개 +8/−6, 거짓 연관 AllWISE 20.9 → 5.6 %(세트 B)·22.4 → 7.8 %(COSMOS, 보정에 안 씀), 2MASS 10.6 → 4.9 %, 시간 +0.6 % ③ COSMOS 깊은 정답 영역 9개(COSMOS2020 HST/ACS + SED 일치, F814W < 24.5, 28,210개; `experiment-ab-fields.yml` fieldset=deep): 어두운 별 재현율 85 %라는 새 약점 ④ Galaxy Zoo DESI(Walmsley+2023) 수집기와 과반 투표 형태(매끈 → 조기형, 나선팔 → 나선, 큰 교란·병합 → 상호작용): 은하 문헌 확정 50개 blind 세부 17 → 26(나선 1 → 8, 상호작용 0 → 4, 렌즈형 6 → 3) ① LS 강제 측광 WISE는 W1 663개 변경에도 분류 0/0이라 선택 기능으로 둠(`V2_WISE_FROM_LS=1`). 정정: 2.48.0의 옮긴 목록 시험은 AllWISE·2MASS를 같은 방향으로 옮겨 서로 짝을 찾은 것까지 거짓으로 셌음. 다시 세면 2.48.0은 AllWISE 20.2 → 15.3 %, 2MASS 13.2 → 10.1 %(정답 +2/−0). 이후 시험은 반대 방향으로 옮김 |
| 2.48.1 | 2026-11-09 | #58 | 추가 개선 과제 16개와 방법론·자료 측면 해결 방법 정리(`IMPROVEMENT_ROADMAP_2026-11-09.md`): 연관(WISE 거짓 연관 46 %, 조각, 과도천체 숙주), 큰 범주(어두운 은하, 은하↔QSO, 기권 보정), 세부 종류(펄서 원형 편광, PN Hα, XRB f_X/f_opt, Galaxy Zoo DESI 형태, YSO·준왜성·Gaia vari, 초저온 왜성 고유운동), 자료 기반(HATS/LSDB 캐시, COSMOS2020·Euclid Q1 깊은 정답, Gaia DR4). 실행 순서: LS 강제 WISE 측광 → 거짓 연관률 문턱 보정 → COSMOS2020 정답 → Galaxy Zoo DESI. 분류 결과 같음 |
| 2.48.0 | 2026-11-08 | #57 | 비슷한 역할의 파이프라인과 비교(`LITERATURE_SIMILAR_PIPELINES_2026-11-08.md`, 보고서 `WORK_REPORT_2026-11-08.md`): NWAY·MUWCLASS·Tranin+2022·Clarke+2020·Hughes+2022·Gaia DSC·ALeRCE. 다른 설계를 세트 A로 학습해 세트 B에서 비교하면 Clarke SDSS판만 +4(3,788개 중)이고 그 우위는 같은 분포 정답 학습에서 옴(벤치마크로 학습하면 영역 73 %) → 채택 안 함. 연관 단계에 NWAY 설계 적용: ① 색 사전확률(Salvato+2018; G−W1, G−Ks, 세트 A로 만든 표 `Preprocess/phot_prior.csv`) ② 우연 일치를 짝 후보 목록의 밀도로(Budavári & Szalay 2008; 이전에는 검출 자신의 목록 밀도). 같은 원자료 A/B(세트 B 26개 영역, `experiment-ab-fields.yml`): 2′ 옮긴 목록의 거짓 연관 AllWISE 27,094 → 23,251(−14 %), 2MASS 2,708 → 2,049(−24 %), 정답 옆 조각 272 → 267, 정답 973개 고침 0·깨짐 0, 전체 시간 +1.0 %(영역당 중앙값 +4.6 %). 끄기: `V2_ASSOC_PHOT_PRIOR=0`, `V2_ASSOC_CANDIDATE_DENSITY=0` |
| 2.47.0 | 2026-11-07 | #56 | 문헌 확정 천체 검증에서 찾은 문제 네 가지를 문헌 근거로 고침(문헌 `LITERATURE_REFERENCE_FIXES_2026-11-07.md`, 보고서 `WORK_REPORT_2026-11-07.md` 7절): ① SIMBAD·NED 등 문헌 행을 측정 뒤 가장 가능성 큰 천체에 붙임(Wenger+2000, Mazzarella+2007, Budavári & Szalay 2008; 물리 종류가 있는 NED·SIMBAD 행끼리는 따로 둠: 초신성과 숙주 은하) ② Gaia DR3 변광 분류 이름을 하위 종류로(Rimoldini+2023; RS는 자전 변광성) ③ 모호한 전파 행은 전파 전용 천체에 묶음(de Gasperin+2018) ④ PN 적외선 색 후보(Akras+2019); X선 쌍성 F_X/F_IR(Lin+2012)은 F_IR 정의를 확인 못 해 보류. VizieR 보조 미러의 표 없는 응답을 성공으로 받던 버그 수정(2.46.2 검증에서 AllWISE·2MASS·GALEX가 모두 비었음). 같은 520개: blind 큰 범주 88.7 → 89.5 %, 세부 34.7 → 45.8 %(δ Sct 0 → 9/10, RS CVn 0 → 5, CV 0 → 5); full 큰 범주 82.3 → 87.9 %, 미분류 66 → 34, 세부 49.7 → 55.0 %, 펄서 큰 범주 0 → 6. 자료 회복이 섞인 비교다. 줄어든 것: AGB 탄소별 full 10 → 6(2MASS 회복으로 기존 적색 거성 덩어리 규칙 적용 2, 연관 문제 2), 별 생성 은하 full 6 → 3(COMPOSITE) |
| 2.46.2 | 2026-11-07 | #55 | 문헌 확정 천체 52종류 × 10개(520개)로 천체마다 전체 파이프라인 검증(`benchmark/validate_reference_objects.py`, 보고서 `reference_objects/validation/REFERENCE_VALIDATION_2026-11-07.md`). blind(분광·문헌 목록 제외): 큰 범주 88.7 %, 세부 종류 34.7 %(상위 단계 포함 47.5 %). 찾은 문제: 문헌 전용 행이 측광 천체와 합쳐지지 않아 full 모드에서 미분류 42개(고유운동 큰 L형 왜성 9/10), 펄서·신성·행성상 성운·X선 쌍성 세부 0. 분류 결과 같음 |
| 2.46.1 | 2026-11-07 | #54 | 문헌으로 정체가 확정된 천체 목록(`v2/reference_objects/`, 빌더 `benchmark/build_reference_objects.py`, 워크플로 `build-reference-objects.yml`): 큰 범주(STAR·GALAXY·QSO)와 세부 항목 52종류, 14,108개, 종류마다 천체 코드 / 정체(한국어 + 영문 코드) / 카탈로그 / 논문 출처. 분광·전문가 시각 분류·확정 표시가 있는 항목만, 종류당 최대 300개 무작위(seed 1). 23개 논문·카탈로그(SDSS DR18·DR16Q, Véron-Cetty & Véron 2010, Roma-BZCAT, Nair & Abraham 2010, Arp 1966, Geier+2017, Kirkpatrick+2021, Esplin & Luhman 2019, ASAS-SN, GCVS, Ritter & Kolb, Liu+2006, Acker+1992, Asiago, Abell+1989 등). 100개 미만: ULTRACOOL_Y_DWARF 23(알려진 수 자체가 적음). 분류 결과 같음 |
| 2.46.0 | 2026-11-07 | #53 | 남은 오류의 문헌 근거와 적용(문헌 `LITERATURE_REMAINING_ERRORS_2026-11-06.md`, 보고서 `WORK_REPORT_2026-11-07.md`): ① 어두운 천체(LS r ≥ 20)의 STAR/GALAXY 확률에 등급·은위별 별:은하 사전확률(Henrion+2011, Jurić+2008, Yasuda+2001; `Preprocess/faint_class_prior.py`, 표는 200개 독립 영역의 우리 분류 결과로 셈, QSO는 손대지 않음) ② AGN 은하의 GALAXY/QSO 이중 표기(사용자 결정): 퍼진 숙주가 보이는 QSO → 보조 GALAXY, WISE AGN 색 은하 → 보조 QSO(`secondary_class`, `Preprocess/agn_host.py`; Schneider+2010, Bolton+2012, Stern+2012, Assef+2018), 앱 표에 "Also" 열. 독립 영역 같은 천체 24,663개 99.294 → 99.311 %(고침 4: 은하, 깨짐 0; 다른 세트로 만든 표로도 같음), A 99.295 %·B 99.333 %; 이중 표기 중 하나가 맞으면 99.355 %(+11). 확장형 QSO→은하(−1~−5)와 Gaia–LS 밝기 불일치 근거 제거(−4~−7)는 손해라 버림. SDSS 97.94 %, DESI 90.02 %(같음; 벤치마크 특징에 LS r 열이 없어 사전확률 미적용) |
| 2.45.0 | 2026-11-06 | #52 | 남은 오류 중 미분류 정리(보고서 `WORK_REPORT_2026-11-06.md`): ① 밝은 별 조각 그룹화를 여러 얕은 탐사(PS1·SDSS·GALEX 등)가 함께 잡은 행까지 확대(Gaia·Legacy Surveys가 없으면 조각) ② 자기 자신이 SGA-2020 은하이면 이웃 은하 타원 안이어도 "큰 은하 안" 미분류로 두지 않음(Moustakas+2023 그룹 적합). 독립 영역 같은 천체 24,663개 99.157 → 99.294 %(고침 34: 별 24·은하 10, 깨짐 0), A 99.281 %·B 99.314 %. SDSS 97.94 %, DESI 90.02 %(같음). 앱 구동 GIF(`document/app_demo_v2.44.gif`) |
| 2.44.1 | 2026-11-01 | #51 | 파이프라인·기술 스택 개요 덱(`v2/document/PIPELINE_STACK_v2.44.0.pdf`/`.pptx`, 12장, 영어)을 README 맨 위에 미리보기와 함께 게시. 혼합 원천 특징(`fracflux_r`, Gaia G − LS r)을 융합에 넣은 시험은 독립 영역 재생에서 A 99.11 → 98.93 %, B 99.03 → 98.91 %로 손해라 채택하지 않음(코드 변경 없음). 분류 결과 같음 |
| 2.44.0 | 2026-11-01 | #50 | Tractor 적합도·별 궤적·WISE 색 특징과 재학습(보고서 `WORK_REPORT_2026-10-30.md`): Legacy Surveys `dchisq_1..5`·`shape_r_ivar`·`fiberflux_r`·`fracflux` 수집(벤치마크·LS-GBM 학습셋 15만 개 보강), REX−PSF 상대 χ² 이득(Chaussidon+2023, Liu+2025)·크기 유의도·z−W1 궤적 초과량(Zhou+2023)을 LS-GBM과 융합에, AllWISE W1−W2·W2−W3(Wright+2010) 연속 특징(WISE-COLOR-001, 단독으로는 근거 아님). LS-GBM 보류셋 95.57 → 96.00 %, 융합 시험 DESI 92.41 → 93.66 %·SDSS 98.54 → 98.79 %, 파이프라인 DESI 88.98 → 90.02 %·SDSS 97.94 %. 독립 영역(400개 재수집) 같은 천체 24,636개 99.05 → 99.16 %(고침 51, 깨짐 23), blind A 99.15 %·B 99.16 %. 수집 안정성: VizieR 연결 제한 10 s·HTTP 500 거울 전환, Gaia VizieR 대체에도 fidelity. CI(requests·scipy)·앱 의존성(scipy) 수정 |
| 2.43.0 | 2026-10-29 | #49 | 근거 없는 천체의 사전확률(`Preprocess/sparse_priors.py`, 보고서 `WORK_REPORT_2026-10-29.md`): ① Gaia G < 19이고 5·6변수 해이거나 국소 Gaia 밀도 ≥ 10⁵ deg⁻²(구상성단 중심, BP/RP·운동이 없는 2변수 해)면 STAR(Fabricius+2021, Bailer-Jones+2023) ② 광학 탐사에 없는 AllWISE 원천이 W2−W3 > 2, W3 검출, \|b\| ≥ 20°면 GALAXY. 정답 재생: Gaia 규칙 44개 모두 별(고침 18, 나빠짐 0), 중적외선 1개(고침 1). 독립 영역 blind A 98.88 → 98.99 %, B 99.10 → 99.14 %, 구상성단 98.96 → 99.63 %. SDSS 97.94 %, DESI 88.98 %(예측 변화 0) |
| 2.42.1 | 2026-10-29 | #48 | 남은 약점 254건(독립 영역 24,705개 중)을 다섯 갈래로 나누고 보완 가능성·문헌 조사(`LITERATURE_WEAKNESSES_2026-10-29.md`): 어두운 별·은하 구분(Liu+2025 dchisq, Zhou+2023 z−W1 궤적), 은하·QSO 혼동(Chaussidon+2023 퍼진 QSO, Hviding+2022, Hainline+2016), 혼잡 영역 별(Fabricius+2021, Vasiliev & Baumgardt 2021, Gaia DR3 2변수 해). 우리 자료에서 미리 잰 효과와 우선순위 7개(1순위: Gaia 점광원 사전확률, 근거 없는 G < 19 천체 18/18이 별). 분류 결과 같음 |
| 2.42.0 | 2026-10-28 | #47 | 성운 속 젊은 별과 SGP 띠 은하(보고서 `WORK_REPORT_2026-10-28.md`, 문헌 `LITERATURE_FAINT_GALAXY_YSO.md` 3–4절): ① MYStIX MPCM 수집기(X선·IR 초과 구성원만, OB 분광 제외), 구성원은 STAR ② Gaia 천체측정 신뢰도 fidelity_v2(Rybizki+2022, GAVO) ≥ 0.9면 성운 C*와 무관하게 고유운동 사용 ③ DESI BGS Gaia 별·은하 구분(Gaia 없음 r < 20 또는 G − r > 0.6인 퍼진 LS 원천 → GALAXY, 근거가 0.9 미만일 때만). 독립 영역 blind A 98.72 → 98.88 %, B 98.84 → 99.10 %(고침 59, 새 오류 10 중 8은 2.40.0 QSO 사전확률이 세트 A 띠에 처음 적용된 것), 별 생성 영역 98.5 → 99.5 %(ONC 84.4 → 95.6, NGC 2024 86.2 → 98.3, M8 → 100 %), SGP 띠 95.2 → 96.5 %. SDSS 97.94 %, DESI 88.98 %(예측 변화 0) |
| 2.41.0 | 2026-10-27 | #46 | 어두운 은하와 성운 속 젊은 별(문헌 `LITERATURE_FAINT_GALAXY_YSO.md`, 보고서 `WORK_REPORT_2026-10-27.md`): ① 근거가 없거나 별 쪽과 충돌하는 깨끗한 2MASS 점광원(Ks < 13, Xflg = 0)은 하늘 밀도 사전확률로 별(Maddox+2008 등), 같은 천체에는 WISE R90 AGN 색 미적용(Koenig & Leisawitz 2014) ② 은하의 측광 행을 가져간 어두운 LS 조각(Δr ≥ 2)과 LS 확인 없는 탐사 행을 1 r_e 안 은하 아래로 묶음(대조군 우연 비율 24 %). 독립 영역 blind A 98.26 → 98.72 %, B 98.57 → 98.84 %(고침 98·새 오류 3), 별 생성 영역 97.6 → 98.5 %, SGP 띠 93.4 → 95.2 %, 고신뢰 99.75 / 99.78 %. SDSS 97.94 %, DESI 88.98 %(예측 변화 0) |
| 2.40.2 | 2026-10-26 | #45 | 세트 B(처음 보는 200개 영역) 검증: blind 98.6 %(10,205개, 세트 A 98.3 %), 고신뢰 99.78 %(9,696개), full 99.1 %, 재현율 별/은하/QSO 99.5/93.3/94.3 %. 보고서 `benchmark/VALIDATION_SET_B_2026-10-26.md`, 점수표 `benchmark/independent_fields_b_scores/`. 분류 결과 같음 |
| 2.40.1 | 2026-10-26 | #44 | 검증 세트 B: 기존 200개 영역과 3.5° 이상 떨어진 새 200개 영역(특이 영역 50개: 새 구상성단 12·산개성단 12·별 생성 영역 13·별폭발 은하 5·마젤란 외곽 8, 탐사 영역 150개) 목록(`benchmark/select_fields_b.py`)과 워크플로(`v2_independent_truth_b.yml`). 분류 결과 같음 |
| 2.40.0 | 2026-10-26 | #43 | 밝기별 QSO 사전확률(절반 세기, c1a_half)을 기본값으로(사용자 결정): 200개 영역 재생 1차 분류 96.21 → 96.31 %, QSO 정밀도 79.5 → 86.9 %, 재현율 94.4 → 90.9 %, 영역 QSO 밀도 919 → 271 deg⁻². QSO가 많은 벤치마크는 SDSS 98.64 → 97.94 %, DESI 92.52 → 88.98 % |
| 2.39.1 | 2026-10-26 | #42 | 2.39.0 확인 검증(200개 영역, Legacy Surveys가 끊긴 20개 영역 재실행): blind 98.3 %(같은 정답 천체 98.20 → 98.32 %, 고침 26·새 오류 9), full 98.8 %, 고신뢰 99.76 %(13,566개). 1차 분류 QSO 예측: 마젤란 5,657 → 160, 그 밖 36,491 → 25,331, QSO 정밀도 77.1 → 79.5 %. 점수표 갱신. 분류 결과 같음 |
| 2.39.0 | 2026-10-25 | #41 | 200개 독립 영역 재생(정답 14,498개)으로 QSO 후보를 다시 판정: 2.38.0의 공분산 고유운동 검정(c2)은 영역에서 손해(1차 분류 96.12 → 96.01 %)라 되돌림. 국소 별 밀도 사전확률(c1b), DESI W1·W2 < 22.3(c3a), 마젤란 안 Gaia DSC 무시(c7)를 기본값으로: 각각 영역 +0.04 / +0.09 / ±0 %p, 마젤란 QSO 예측 5,657 → 291(조합). SDSS 98.64 %, DESI 92.52 % |
| 2.38.0 | 2026-10-25 | #40 | QSO 구분 후보 8개(문헌 근거 `LITERATURE_QSO.md`)를 같은 증거로 비교(`benchmark/compare_qso_options.py`), 손해 없는 3개 채택: 공분산 고유운동 검정(Li & Fynbo 2026, 재학습), X선 별 경계(Salvato+2018), 마젤란 고유운동 Luri+2021 값. SDSS 98.69 → 98.74 %, DESI 92.41 → 92.62 %, 실제 하늘 QSO 순도(r 20–21) 8.4 → 10.6 %. 순도↔재현율 후보(밝기별 사전확률 등)는 선택지로 남김 |
| 2.37.1 | 2026-10-25 | #39 | QSO 구분 문헌 근거 모음(`LITERATURE_QSO.md`): 천체측정·사전확률·마젤란·색·ML·중적외선·X선·변광 문헌 30여 편, 그중 17편은 원문(arXiv PDF)에서 기준값 확인(새 워크플로 `literature-excerpts.yml`). 2.37.0 인용 정정(Gaia DR3 고순도 목록은 마젤란을 빼지 않음). 적용 후보 8개 우선순위. 분류 결과 같음 |
| 2.37.0 | 2026-10-25 | #38 | 성운 속 별: 시차 ≥ 15σ면 Gaia 색 오염(C* > 5σ)과 상관없이 별로 확정(ONC 64.4 → 73.3 %). 마젤란 성운 사전확률(별 밀도 + 성운 평균 고유운동): LMC·SMC 11개 영역 QSO 예측 24,427 → 5,657개, 미분류 32,766 → 22,276개. 26개 영역 재검증 오판 6건 수정·새 오판 0, blind 98.1 → 98.2 %. SDSS 98.69 %, DESI 92.41 %(예측 변화 0) |
| 2.36.4 | 2026-10-24 | #37 | VizieR 미러 자동 전환(본서버 거부·시간 초과·5xx → CfA·NAOJ·IUCAA·China-VO·IDIA). 200개 독립 영역 검증(성단 24, 별 생성 영역 13, LMC·SMC 11, 별폭발 은하 5 포함): blind 98.1 %(14,371개), 고신뢰 99.76 %. 분류 결과 같음 |
| 2.36.3 | 2026-10-24 | #36 | 100개 독립 영역(서로 ≥ 3.5°, b −87°…+85°) 전체 파이프라인 검증: blind 97.6 %(6,399개, 미분류 1.0 %), 고신뢰 5,728개 99.74 %, 같은 천체에서 Gaia DSC 96.6→우리 99.4 %. 원자료 233 MB는 `validation-data` 브랜치로, main에는 점수표·보고서만. 분류 결과 같음 |
| 2.36.2 | 2026-10-23 | #35 | README를 프로그램 개요 PDF(`document/OVERVIEW_v2.36.1.pdf`)와 같은 11개 절 구성으로 다시 씀(현재 성능 수치로 갱신: 이전 README는 2.25.0 수치). 분류 결과 같음 |
| 2.36.1 | 2026-10-23 | #34 | 앱 패키지 수정: 2.30.0부터 추가된 최상위 모듈(detection_quality·radio_sources·clusters·catalog_coverage·high_confidence)이 패키지에 빠져 앱 빌드가 매번 실패하던 문제 — 최상위 `v2/*.py`를 모두 넣도록 바꿈. 분류 결과 같음 |
| 2.36.0 | 2026-10-22 | #33 | 분광 분류를 DESI DR1·LAMOST DR5로 확장(SDSS에 이어 3개 탐사; 독립 정답에서 LAMOST S/N ≥ 10 일치 44/45). 빠진 아카이브 경고(결과 파일 + 앱 배너). 실제 하늘 비율 기준 순도표(밝기·확신도별): 별·은하는 대부분 98 % 이상, 측광 QSO는 4–30 %. 고신뢰 기준(분광 확인 또는 실제 하늘 순도 ≥ 98 %) — 독립 정답에서 1,482개 99.73 % 정확, 앱 하늘 지도에 금색 테두리. SDSS 98.69 %, DESI 92.41 %(같음) |
| 2.35.0 | 2026-10-21 | #32 | 독립 정답(LAMOST·2QZ·2SLAQ·2dFGRS·6dFGS·WiggleZ·RAVE)으로 18개 영역(r = 12′) 검증: blind 97.2 %(미분류 0.9 %, 1,728개), 같은 천체에서 Gaia DSC 96.3→우리 99.4 %, LS-GBM 96.0→96.5 %, PS1 형태 92.5→97.5 %. 찾은 문제 5개 수정 — LAMOST/SDSS 반복 분광 합침(full 별 재현율 55→98 %), r 없는 곳 LS-GBM 끔, 밝은 별 헤일로 가짜 천체 3,471개를 별 아래로, 은하 위도 사전확률(은하면 가짜 QSO 616→3), Gaia DSC 청크. SDSS 98.69 %, DESI 92.41 %(같음) |
| 2.34.2 | 2026-10-21 | #31 | 다른 천체 분류 시스템과의 비교: 같은 검사 천체에서 Gaia DSC·LS 단독 ML·형태·WISE 색 기준보다 모두 높음(SDSS 98.7–98.9 % vs 85.9–97.3 %, DESI 92.5–95.8 % vs 77.3–92.2 %), 발표 성능 표(`benchmark/COMPARISON_2026-10-21.md`). 분류 결과 같음 |
| 2.34.1 | 2026-10-20 | #30 | 어두운 별 미분류·정확도 개선 방법 6가지를 문헌대로 시험했으나 유의한 진전이 없어 채택 안 함(결과 같음). 학습 옵션(클래스 균형, S/N 특징)만 남김 |
| 2.34.0 | 2026-10-20 | #29 | PS1가 한 은하를 여러 번 잰 측정(중복·조각)을 그 은하의 부속으로 묶음 — 4개 영역 85개, 같은 은하 판정 사례의 90 %(75/83). GALAXY 이중 계수 13건·STAR 오판 4건 해소, 최상위 미분류 68개 감소. 1차 분류 모델은 같음 |
| 2.33.0 | 2026-10-19 | #28 | 모든 아카이브 요청 전 3–5초 대기. NED 좌표 버그 수정(Dec·RA가 0 근처인 영역에서 4.8° 떨어진 곳을 조회 — RA 20의 문헌 전용 미분류 247개가 이것), SDSS 사각형 경계 정밀도(최대 1.8″), Gaia·PS1 좌표 고정 소수점. 연관 실패 진단: 퍼진 LS 은하 위의 PS1 단독 행 99건 중 86건(87 %)이 같은 은하(수정은 보류) |
| 2.32.0 | 2026-10-18 | #27 | 은하단 소속 판정(Wen & Han 2024, eRASS1 은하단): 가장 밝은 은하단 은하(BCG), 분광 적색이동으로 소속/비소속. 확장형 eRASS1 X선원은 점광원 X선 증거에서 제외. 2.30.0 버그(PS1 없는 영역에서 파이프라인 중단) 수정. 1차 분류 결과 같음 |
| 2.31.0 | 2026-10-18 | #26 | 전파로만 잡힌 천체 판정: 목록 가짜 항목(VLASS 품질·중복 표지, FIRST 측엽 확률) → UNCONFIRMED, 다중 성분 전파원(전파은하 lobe 등) → RADIO_COMPONENT, 나머지는 '모은하가 광학 한계보다 어두운 AGN' 설명. 1차 분류 결과 같음 |
| 2.30.0 | 2026-10-18 | #25 | Pan-STARRS1에만 2회 잡혔고 더 깊은 Legacy Surveys 영상에 없는 천체를 UNCONFIRMED(가짜 검출·일시 천체 가능성)로 분리 — 4개 영역 미분류의 34–48 %. DESI 분광 천체는 하나도 해당하지 않음, 1차 분류 결과 같음 |
| 2.29.0 | 2026-10-18 | #24 | 태양계 천체(소행성) 판정: PS1 자체 태양계 일치 표지, SDSS 이동 천체 속도(Ivezić+2001). 4개 영역에서 오판 0, 판정 0 — SkyBoT 확인 결과 이 깊이·면적에는 알려진 소행성이 거의 없고, RA 20의 PS1 단독 천체 과잉은 소행성이 아님을 확인. 1차 분류 결과 같음 |
| 2.28.0 | 2026-10-16 | #23 | 연관 버그 3건(DESI 분광이 영상 대상과 떨어지던 문제) 수정, 1차 분류 설계 의도 점검 도구, 새 세부 분류 3종: QSO 측광 z < 2.1(순도 95.8–99.4 %), 어두운 은하 별 생성(DESI ELG 색, 순도 94.3 %, 활동성 적용률 3.6 → 21.6 %), Hα가 없는 분광의 별 생성(청색 진단도, 85.7 %). 어두운 WD 기준 3종은 측정 후 채택 안 함 — SDSS 98.69 %, DESI 92.41 %(같음), 실제 영역 정답 111 → 115 |
| 2.27.0 | 2026-10-15 | #23 | 전체 코드 검수: DSC-001이 별 확률 0인 Gaia 천체(41 %)에 증거를 내지 않던 버그, SDSS CalciumWD 인식 수정, 결과가 같은 버그 10여 건, 코드 순 858줄 간결화(출력 동일 확인). ZTF 변광(E)은 측정 후 채택 안 함 — SDSS 98.69 %, DESI 92.41 % |
| 2.26.0 | 2026-10-15 | #23 | X선(fX/fopt)·전파 세기 증거(관측 영역 편향을 피하려 선형 전용), 벤치마크 Gaia 고유운동 매칭, 고적색이동 QSO 규칙, DESI 융합 학습 세트 8,257개 — SDSS 97.99 → 98.69 %, DESI 92.62 → 92.52 % |
| 2.25.0 | 2026-10-15 | #22 | 1차 분류 혼합 융합: 학습된 증거에 경사 부스팅 나무 + 선형 모델 기하평균, 학습 근거 없는 증거는 문헌 사전 가중치 그대로 — SDSS 97.84 → 97.99 %, DESI 91.89 → 92.62 %, 기권 임계 하한 0.50 |
| 2.24.0 | 2026-10-15 | #21 | 오염된 벤치마크 자료 복원, 자료를 다시 쓰는 워크플로 20개를 수동 실행 전용으로, 융합 가중치 재학습(SDSS 97.59 → 97.84 %, DESI 90.96 → 91.89 %). 정확도 개선안 #1·#2는 측정 후 채택하지 않음 |
| 2.23.0 | 2026-10-14 | #20 | 전체 코드 검토(4개 영역) 오류 30여 건 수정, 앱 북마크 페이지, 전체 코드 모양 정리(black, 결과 동일) |
| 2.22.0 | 2026-10-13 | #19 | 알고리즘 검토 수정(은하 핵의 가짜 고유운동 → 별 0.99 오판, SIMBAD 유형 계층, MK 광도 계급 등)과 새 대상 4종: 뜨거운 준왜성(완전도 84.8 %, 순도 81 %), 초저온 왜성(M7 이후 92.7 %), YSO 변광, 블레이자(Roma-BZCAT). README·라이선스 |
| 2.21.0 | 2026-10-13 | #19 | 앱: 메인 화면의 터미널(로그 패널)을 없애고, 하나의 로그 파일에 계속 기록해 별도 창(View > Log)에서 보여줌. README 개편, MIT 라이선스·제3자 고지(앱 번들에 포함) |
| 2.20.1 | 2026-10-13 | #18 | 앱 배포: 수동 실행(release=true)으로 GitHub Release를 만들 수 있게 함 (분류 결과 동일) |
| 2.20.0 | 2026-10-13 | #17 | 병합 뒤 남은 일: 실제 아카이브로 열 이름 확인 → X선(Chandra·eRASS1·4XMM)·LoTSS 수집기가 실제로는 매번 실패하던 것 수정, HASH 상태 코드, Gaia 점수 하한 철회, 앱 정렬 5배, 앱 릴리스 배포 |
| 2.19.0 | 2026-10-12 | #16 | 전체 코드 검수: 멈춘 아카이브 스레드 누적·캐시 디스크 무한 증가 수정, PS1 위치 오차 단위(1000배) 등 연관 버그 4건, 조밀 영역 연관 3.4배·항성 계열 조회 100배 빠르게 |
| 2.18.0 | 2026-10-12 | #16 | 문헌 정합성 검토 3차(은하·QSO·현상): 방출선 진단을 SDSS subclass보다 먼저, W2−W3 별 생성 기준 3.5, Gaia 변광 분류 점수 하한, HASH 등급·SN 시기 — 은하 활동성 정확도 79.5 → 87.9 %, Portsmouth BPT 일치 84.1 → 86.9 %
| 2.17.0 | 2026-10-12 | #16 | 문헌 정합성 검토 2차(별): 생산자 권고를 따르도록 DSC 쌍성·WD, `is_cstar`, FLAME, GSP-Spec, 거성 기준 수정 — 들판 LPV 탄소별 비율 25.7 → 3.3 %(LAMOST 3.4 %), AGB 화학형 94.6 → 95.8 %
| 2.16.0 | 2026-10-12 | #16 | 문헌 정합성 검토 1차(연관·1차 분류): Gaia DSC 사전확률 제거, R90·시차 증거 적용 범위, 탐사 위치 오차·PSF 수정 — DESI 88.46 → 90.96 %, 기권 5.3 → 2.6 %
| 2.15.0 | 2026-10-12 | #16 | 세부 축 판정의 확신도 = 독립 정답에서 측정한 규칙 정밀도 |
| 2.14.0 | 2026-10-12 | #16 | 펄서 후보 확신도 = 하늘 전체 사후확률(은하면, 유의한 편광, 가파른 스펙트럼) |
| 2.13.0 | 2026-10-12 | #16 | 물리 상태 축: 적색 거성(RGB 또는 AGB) 판정, 교차 검증 RGB 0 → 51.7 %, AGB 0 → 41.2 % |
| 2.12.0 | 2026-10-12 | #16 | Gaia LPV 진폭으로 미라 판정: 미라 정확 일치 25.6 → 94.8 % |
| 2.11.1 | 2026-10-12 | #16 | RR Lyrae ↔ 식쌍성 혼동 분석: 오류는 정답(ASAS-SN) 쪽, ZTF g/r 진폭비를 증거에 표시 (분류 결과 동일) |
| 2.11.0 | 2026-10-12 | #16 | 어두운 천체 1차 분류: DESI 분광 15만 개로 학습한 그래디언트 부스팅 증거, 융합 가중치 부호 제약(Gaia만 있는 별이 GALAXY로 가던 오류 수정) |
| 2.10.1 | 2026-10-11 | #15 | 데스크톱 앱 배포 빌드(PyInstaller, Windows·macOS·Linux 워크플로, 오프라인 스모크 테스트) (분류 결과 동일) |
| 2.10.0 | 2026-10-11 | #14 | 코드 검수 수정: 펄서 후보 규칙을 α·점원성으로(편광은 유의할 때만 보조 증거, 재현율 13.8 → 21.6 %), 캐시 오류 6건, 워크플로 3건 |
| 2.9.1 | 2026-10-11 | #14 | 아카이브 결과 로컬 캐시·미러: 같은 영역 재실행·확대 시 네트워크 없이 수집 (분류 결과 동일) |
| 2.9.0 | 2026-10-11 | #14 | Gaia DR4 대비: 릴리스 설정 한 곳, 행마다 실제 릴리스·기준 에포크, 스키마 점검 (DR3 결과 동일) |
| 2.8.0 | 2026-10-11 | #14 | ZTF 주기 변광성(Chen 2020) 증거: 미라(Mira) 세부 분류 가능(정확 0 → 25.6 %) |
| 2.7.0 | 2026-10-11 | #14 | DESI DR1 방출선(FastSpecFit)으로 은하 활동성 판정: SDSS 선이 없는 은하에도 BPT·WHAN 적용 |
| 2.6.5 | 2026-10-11 | #14 | 어두운 천체 UNKNOWN 감소: 색 kNN에 r 등급 축, 융합 재학습(DESI 기권 7.7 → 5.9 %), SDSS 벤치마크 LS 특징 복구 |
| 2.6.4 | 2026-10-11 | #14 | 워크플로 정리: push 경합 재시도, 무거운 재수집은 수동 실행, 브랜치 실행이 main을 건드리지 않음 (분류 결과 동일) |
| 2.6.3 | 2026-10-11 | #14 | ATNF 없이 전파 성질로 펄서 후보 판정(TGSS 150 MHz 수집기 추가), NVSS·FIRST 위치 손실 수정 |
| 2.6.2 | 2026-10-11 | #14 | 밝은 별 검증 세트(APOGEE, ESP-ELS, LAMOST): GSP-Phot 금속 결핍 표지 제거, ESP-ELS 분류 이름을 쓰지 않음, GSP-Spec 플래그 0 손실 수정 |
| 2.6.1 | 2026-10-11 | #13 | 수집기 시간 초과 스레드로 인한 종료 시 충돌 방지 (분류 결과 동일) |
| 2.6.0 | 2026-10-11 | #12 | 분광 자료 분류 기준(별 log g·[Fe/H], 방출선 별, 은하 BPT·WHAN), AGB 비-AGB 오염 제거와 GCVS 재보정 |
| 2.5.3 | 2026-10-11 | #12 | AGB 화학형 측광 기준을 Suh 2021 정답 세트로 재보정(92.2 %, 적용률 91.3 %) |
| 2.5.2 | 2026-10-10 | #12 | 장시간 구동 안정성: 검색 간 결과 섞임, 빈 영역 오류, 앱 누수·종료 충돌 수정 (분류 결과 동일) |
| 2.5.1 | 2026-10-10 | #12 | 인용 문헌 모음 `v2/document` (156편, 분야별) |
| 2.5.0 | 2026-10-10 | #12 | AGB 화학형: 탄소별(C-rich)·O-rich 규산염 AGB·S형 세부 분류 |
| 2.4.1 | 2026-10-10 | #11 | 버전별 변경 이력·버전 표시 (분류 결과 동일) |
| 2.4.0 | 2026-10-10 | #10 | 단위 통일, from paper, Gaia 운동 판정, 미분류 이유 |
| 2.3.0 | 2026-10-10 | #9 | 세부 분류 속성 확장, 설계 이유 기록 규칙 |
| 2.2.0 | 2026-10-10 | #8 | 큰 은하 통합, 문헌 기반 세부 분류기, 하늘 지도 아이콘·확대 |
| 2.1.1 | 2026-10-09 | #7 | 앱 검색 영역 입력, 실제 카탈로그 이름, Stage 5 수정 |
| 2.1.0 | 2026-10-09 | #6 | 분류기 정확도·속도 개선, 첫 standalone 앱 |
| 2.0.2 | 2026-10-08 | #5 | Gaia SOS 검증 질의 축소 |
| 2.0.1 | 2026-10-08 | #3, #4 | 별 물리 상태 기권, Gaia SOS 변광 세부형 |
| 2.0.0 | ~2026-10-04 | — | v2 파이프라인 기준선 (수집 → 전처리 1–5단계 → 분류기) |

---

## 2.40.2 — 세트 B 검증 결과 (#45)
자세한 내용은 `benchmark/VALIDATION_SET_B_2026-10-26.md`.
- **무엇:** 2.40.0 코드로 세트 B 200개 영역을 돌렸고, Legacy Surveys 조회가 시간 초과된 29개 영역은 다시 돌렸다. 채점 결과와 보고서를 더했다.
- **왜:** 2.38–2.40의 QSO 판단이 세트 A로 정해졌으므로, 처음 보는 영역으로 확인했다(사용자 요청).
- **측정:**
  - blind 98.6 %(10,205개, 185개 영역; 정답 없는 15곳 제외), 고신뢰 99.78 %(9,696개), full 99.1 %.
  - 재현율 별/은하/QSO 99.5 / 93.3 / 94.3 %(세트 A 99.2 / 93.5 / 94.4 %).
  - 새 구상성단 99.6 %, 새 산개성단 99.8 %, LAMOST 99.4 %.
  - 약한 곳은 세트 A와 같다: SGP 2dFGRS 은하 92.5 %, 성운 속 별(NGC 2024) 79.3 %.
  - 분류 결과는 같다(문서·점수표만).

## 2.40.1 — 검증 세트 B (#44)
- **무엇:**
  - 독립 정답 검증용 새 200개 영역 목록을 만들었다. 기존 세트 A 200개와 서로 3.5° 이상 떨어져, 두 세트는 정답 천체가 겹치지 않는다.
  - 특이 영역 50개(A에 없는 천체): 구상성단 12, 산개성단 12, 별 생성 영역 13, 별폭발·상호작용 은하 5, 마젤란 외곽·다리 8.
  - 탐사 영역 150개: 2dFGRS/2QZ 남쪽 띠 30, 북쪽 띠 15, Stripe 82 9, 6dFGS/RAVE 남쪽 15, LAMOST 81. 띠 영역은 3.5° 간격으로 남은 자리를 모두 썼다.
  - 워크플로 `v2_independent_truth_b.yml`, 결과 폴더 `benchmark/independent_fields_b/`(원자료는 validation-data), `compare_qso_options.py score --root` 추가.
- **왜:** 사용자 요청. 2.38–2.40의 판단이 세트 A에 맞춰졌을 수 있으므로, 처음 보는 영역으로 2.40.0을 검증한다.
- **측정:** 분류 결과 같음(검증 도구만 추가).

## 2.40.0 — 밝기별 QSO 사전확률 기본값 (#43)
- **무엇:**
  - QSO 확률비에 √(실제 하늘 QSO 확률비 / 학습 확률비)를 r 구간별로 곱한다(`qso_options.magnitude_prior`, half). 실제 하늘 QSO 비율은 2.36.0 `natural_purity` 값(0.07–0.8 %)이고, 학습은 종류별 거의 같은 수(1/3)다.
  - 전체 세기는 선택지 c1a로 남는다.
  - README 성능 절을 200개 영역 결과로 바꿨다.
- **왜:**
  - 2.39.1 확인 검증 뒤 사용자가 결정했다(c1a_half 기본값 채택).
  - 융합 모델은 종류가 고른 표본으로 학습되어, 실제 하늘에서는 QSO를 너무 자주 부른다(측광 QSO 실제 순도 4–30 %).
  - 근거: 사전확률 보정(label shift, Saerens+2002), 개수 사전확률(Bovy+2011), Gaia DSC의 G≥20 퀘이사 순도 20 → 62 %(Jamal & Bailer-Jones 2024).
  - 절반 세기(제곱근)를 고른 이유는, 200개 영역에서 전체 세기(c1a)보다 정확도와 재현율이 모두 나았기 때문이다(96.31 대 96.25 %, 90.9 대 82.7 %).
- **측정:**
  - 200개 영역 재생(2.39.0 실행, Stage 5): 96.21 → 96.31 %, QSO 정밀도 79.5 → 86.9 %, 재현율 94.4 → 90.9 %. 마젤란 QSO 160 → 20, 그 밖의 QSO 25,331 → 6,965, 영역 QSO 밀도 중앙값 919 → 271 deg⁻².
  - 벤치마크(종류가 고른 정답 표본): SDSS 98.64 → 97.94 %(QSO 재현율 97.5 → 94.3 %, 정밀도 100 %), DESI 92.52 → 88.98 %(QSO 재현율 73.9 %, 정밀도 95.6 %).
  - 시험 121개 통과.

## 2.39.1 — 2.39.0 확인 검증 (#42)
- **무엇:**
  - 2.39.0 코드로 200개 독립 영역을 다시 돌렸다(run 40225202967).
  - Legacy Surveys(Data Lab)가 응답하지 않은 20개 영역은 다시 실행했다.
  - 점수표(`benchmark/independent_fields_scores/`)와 후보 재생 표(`benchmark/qso_options/qso_options_fields_2.39.0.csv`)를 갱신했다.
- **측정:**
  - blind 98.3 %(14,503개), full 98.8 %.
  - 같은 정답 천체 13,939개에서 2.37 대비 98.20 → 98.32 %. 판정이 바뀐 44개 중 고침 26, 새 오류 9이고, 새 오류는 특정 영역에 몰리지 않았다.
  - 고신뢰 99.76 %(13,566개). 같은 천체에서 13,032 → 13,050개라, 2.36.0 고신뢰 기준표를 그대로 둔다.
  - 1차 분류(Stage 5) 96.12 → 96.21 %, QSO 정밀도 77.1 → 79.5 %, QSO 재현율 95.9 → 94.4 %.
  - QSO 예측: 마젤란 11개 영역 5,657 → 160, 그 밖의 영역 36,491 → 25,331(−31 %), 영역 QSO 밀도 중앙값 1,301 → 919 deg⁻².
  - 선택지 c1a_half를 더하면 96.31 %, QSO 정밀도 86.9 %, 재현율 90.9 %, 밀도 271 deg⁻².
  - 처음 집계는 Legacy Surveys가 빠진 20개 영역 때문에 98.0 %, 고신뢰 11,280개로 나왔다. 재실행 후 위 값으로 고쳤다.
  - 코드 변경은 없다(문서·점수표만).

## 2.39.0 — 200개 영역으로 QSO 후보 재판정 (#41)
자세한 내용은 `WORK_REPORT_2026-10-25.md` 2.39.0 절, 표는 `benchmark/qso_options/qso_options_fields.csv`.
- **무엇:**
  - c2(공분산 고유운동 검정 + 재학습 가중치)를 되돌렸다. 대각 근사와 2.37 가중치로 돌아가고, c2는 선택지로 남는다.
  - c1b(국소 Gaia 별 밀도 사전확률)를 기본값으로 했다. 10번째 이웃까지의 거리로 그 위치의 별 밀도를 재고, 학습 하늘 대비 min(1, ρ_ref/ρ)를 은하·QSO 확률비에 곱한다. Gaia 원천이 11개 미만이면 기존 위도·마젤란 사전확률을 쓴다.
  - c3a(LS W1·W2 < 22.3 AB가 아니면 QSO 확률비 ×0.1)를 기본값으로 했다.
  - c7(마젤란 영역 안에서 Gaia DSC 무시)을 기본값으로 했다.
- **왜:**
  - 2.38.0 검증의 200개 영역(blind, 정답 14,498개)에서 모든 후보를 같은 증거로 다시 돌렸다.
  - 벤치마크는 QSO가 하늘보다 훨씬 많고 영역 효과(별 밀도·마젤란)가 없어, 영역 결과를 우선했다.
- **측정 (200개 영역, Stage 5 기준):**
  - 기준 96.12 %.
  - c2 96.01 %(QSO 예측 +3 %, 마젤란 +9 %).
  - c1b 96.16 %(QSO 예측 −16 %, 마젤란 −59 %), c3a 96.21 %(QSO 정밀도 77.1 → 79.2 %), c7 96.12 %(마젤란 QSO 5,657 → 3,162).
  - c1b + c3a + c7 조합(c2 포함 상태로 잰 값): 마젤란 QSO 291, 그 밖의 영역 QSO 25,985(기준 36,491).
  - 벤치마크: SDSS 98.69 → 98.64 %, DESI 92.41 → 92.52 %(2.37.1 대비).
  - 새 기본 조합 그대로의 200개 영역 확인 실행은 병합 뒤 따로 한다.
  - 시험 121개 통과.

## 2.38.0 — QSO 구분 후보 비교와 채택 (#40)
자세한 내용은 `WORK_REPORT_2026-10-25.md` 2.38.0 절.
- **무엇:**
  - `Preprocess/qso_options.py` + `V2_QSO_OPTIONS`: 문헌 후보를 켜고 끄는 스위치. `benchmark/compare_qso_options.py`(bench / field / score)는 같은 Stage 4 증거에 후보별로 Stage 5를 다시 돌려 비교한다. 결과는 `benchmark/qso_options/qso_options_bench.csv`.
  - 기본값으로 채택한 것:
    - c2: AST-EXT-002·AST-GAL-002 고유운동 유의도를 √(D²/1.1485)로 바꿈(전체 공분산 마할라노비스 거리, Gaia-CRF3 척도; Li & Fynbo 2026). Gaia 수집기가 `pmra_pmdec_corr`를 받는다. 융합 가중치 재학습.
    - c6: X선 짝이 Salvato+2018 식 2의 별 쪽에 있으면 QSO 확률비 ×0.1.
    - c5: 마젤란 평균 고유운동을 Luri+2021 표 4 값으로(LMC 1.871/0.391, SMC 0.686/−1.237).
  - 200개 영역 검증 워크플로가 blind 결과에 모든 후보를 다시 적용해 남긴다(`qso_options_blind.csv.gz`).
- **왜:** 측광 QSO의 실제 하늘 순도가 4–30 %로 낮다. 문헌 후보 중 무엇이 우리 자료에서 실제로 듣는지는 같은 조건에서 재야 안다.
- **측정:**
  - SDSS 98.69 → 98.74 %, DESI 92.41 → 92.62 %, 실제 하늘 QSO 순도(r 20–21) 8.4 → 10.6 %.
  - 테스트 예측 변화: SDSS 5개(고침 3, 새 오류 2), DESI 12개(고침 6, 새 오류 4).
  - 채택하지 않은 것:
    - 밝기별 사전확률(c1a): 순도 25.7 %, QSO 재현율 51 %.
    - DESI tanh 기준(c3b): 순도 22.3 %, 재현율 84 %.
    - Quaia 색(c4): SDSS −0.6 %p.
    - r > 22 기권(c8): DESI −5.7 %p.
    - c1a·c3b는 순도와 재현율을 맞바꾸는 선택지로 남겼다.
  - c2 이득은 재학습 흔들림(±0.1 %p)과 비슷한 크기다.
  - 200개 영역 재생은 진행 중이다(별 밀도·마젤란 후보는 영역에서만 효과가 보인다).
  - 시험 118개 통과.

## 2.37.1 — QSO 구분 문헌 근거 모음 (#39)
- **무엇:**
  - `LITERATURE_QSO.md`: 퀘이사를 별·은하와 구분하는 문헌 근거를 모았다. 갈래는 천체측정, 사전확률·개수 밀도, 광학 색·기계학습, 중적외선, X선·전파·UV, 변광, 마젤란 기준값이다. 각 항목에 기준값, 보고된 순도·완전도, 필요한 자료, 확인 수준(V 원문 / A 초록 / U 미확인)을 붙였고, 끝에 우리 코드에 적용할 후보 8개와 미확인 항목을 정리했다.
  - `.github/workflows/literature-excerpts.yml`, `.github/scripts/literature_excerpts.py`: 클라우드 세션이 arXiv에 접속하지 못해, Actions에서 arXiv PDF를 받아 정규식에 맞는 줄만 로그로 출력하는 도구를 만들었다(본문 저장 없음, 요청 간 3–5초). 17편을 원문으로 확인했다.
  - 인용 정정: 2.37.0의 'Gaia DR3 고순도 퀘이사 목록은 마젤란 영역을 뺀다'는 원문과 다르다. 원문은 qso_candidates와 Purer 모두 LMC·SMC 주변에 별 오염 과밀이 있다고 쓴다. 근거를 'DSC 퀘이사의 38 %가 LMC(Delchambre+2023), 마젤란 주변을 빼면 후보의 41 %가 사라짐(Bailer-Jones+2023), I < 20 퀘이사 ~25 deg⁻² 대 별 > 10⁶ deg⁻²(Kozłowski+2013)'로 바꿨다(코드 주석, `Preprocess/LITERATURE.md`, 2.37.0 기록).
  - `document/papers.csv`·`PAPERS.md`에 14편을 더했다(퀘이사·AGN 15 → 29).
- **왜:** 측광 QSO 판정의 실제 하늘 순도가 4–30 %이고 마젤란 QSO 과잉이 남아 있어, 다음 개선의 근거를 먼저 모았다(작업 규칙 1).
- **측정:** 주석·문서만 바꿨다. 분류 결과는 같고, 시험 118개 통과.

## 2.37.0 — 성운 속 별의 시차, 마젤란 성운 사전확률 (#38)
자세한 내용은 `WORK_REPORT_2026-10-25.md`.
- **무엇** (`Preprocess/05_likelihood_vectors.py`):
  - 결정적 시차 규칙: Gaia 시차가 15σ 이상이고 천체측정·연관 신뢰도가 0.8 이상이면, BP/RP 초과(C*)가 5σ를 넘어도 STAR로 확정한다. 고유운동은 계속 C* 조건을 지킨다.
  - 마젤란 성운 사전확률 `magellanic_factor`: LMC·SMC 안에서 GALAXY·QSO 확률비에 두 인자를 곱한다(1 이하).
    - 별 밀도 비 ρ_ref/ρ(R): 200개 영역의 Gaia 개수로 맞춘 지수 원반. LMC ρ0 = 1.2×10⁶ deg⁻², h = 1.97°; SMC 1.09×10⁶, 0.66°. 같은 위도 기준 밀도 1.2×10⁴(LMC), 6.6×10³(SMC). 인자가 1이 되는 반경은 LMC 9.1°, SMC 3.4°.
    - 고유운동 우도비: '성운 소속(평균 운동 + 내부 분산)' 대 '배경(0)'. LMC (1.88, 0.31) ± 0.4, SMC (0.82, −1.21) ± 0.3 mas/yr, Gaia 오차 ×1.1. 0에는 맞고 성운에는 안 맞는 밝은 퀘이사는 인자가 다시 1로 돌아간다.
- **왜:**
  - 200개 영역 검증에서 ONC가 64 %였다. 성운 배경 때문에 진짜 젊은 별의 C*도 5σ를 넘어서, 시차가 수십 σ여도 결정 규칙이 쓰이지 않았다.
  - LMC·SMC 영역마다 QSO 예측이 수천 개(~10⁵ deg⁻²)였다. 실제 배경 퀘이사는 ~10² deg⁻²라 대부분 어두운 성운 별이다. Gaia DR3도 같은 오염을 겪는다(DSC 퀘이사 판정의 38 %가 LMC; Delchambre+2023). (2.37.1 정정: 처음 적은 'Gaia DR3 고순도 목록이 마젤란 영역을 뺀다'는 원문과 다르다.)
- **측정** (마젤란 11, 별 생성 13, 47 Tuc, ngp_175m03 — 26개 영역 재실행):
  - 정답 천체 오판 수정 6건(ONC 4, NGC 2264 1, SMC bar 1), 새 오판 0. ONC 64.4 → 73.3 %(미분류 12 → 8), SMC bar 90.5 → 92.9 %.
  - 200개 영역 blind 98.1 → 98.2 %(14,378개), 고신뢰 99.76 %(13,435개). full 98.8 %.
  - 마젤란 11개 영역(정답 없는 천체 포함) 예측: QSO 24,427 → 5,657, GALAXY 4,873 → 3,497, 미분류 32,766 → 22,276, STAR 85,467 → 116,102. 남은 QSO도 실제 퀘이사보다 훨씬 많다(어두운 별의 고유운동 오차가 커서 구별 불가).
  - 벤치마크(마젤란·C* 열 없음): SDSS 98.69 %, DESI 92.41 %, 예측 클래스 변화 0. 시험 118개 통과.

## 2.36.4 — VizieR 미러 전환과 200개 영역 검증 (#37)
자세한 내용은 `benchmark/VALIDATION_200_FIELDS_2026-10-24.md`.
- **무엇:**
  - `Get_data/throttle.py`: VizieR 요청이 거부되거나, 시간 초과(접속·응답)가 나거나, 502/503/504로 답하면 공식 미러(CfA, NAOJ, IUCAA, China-VO, IDIA)로 다시 보낸다. 응답한 미러를 10분 동안 먼저 쓰고, 재시도마다 3–5초 간격을 지킨다.
  - 검증을 200개 영역으로 넓혔다. 성단, 별 생성 영역, LMC·SMC, 별폭발 은하를 포함하고, 영역별 반경과 고정 중심을 지정할 수 있게 했다.
  - 정답에 APOGEE DR17, Gaia-ESO DR5, 2dF SMC, 마젤란 퀘이사 탐사(MQS)를 더했다.
- **왜:**
  - 2026-10-24에 CDS 본서버가 몇 시간 동안 접속을 거부했고, 이어서 60초 안에 답하지 못했다. 이때 VizieR를 쓰는 수집기 15–19개가 함께 실패했다. 앱 사용자도 같은 장애를 겪는다.
  - 사용자 요청으로 특이 영역을 검증군에 넣었다.
- **측정:**
  - blind 98.1 %(14,371개), 고신뢰 99.76 %.
  - 종류별: 산개성단 99.5 %, 구상성단 98.5 %, 별 생성 영역 97.7 %, SMC 93.2 %, LMC 100 %(34개).
  - 찾은 문제:
    - ONC 64 %: 성운 때문에 DSC는 '은하', PS1 형태는 '퍼짐'으로 보고, C* 조건 때문에 결정적 시차 규칙도 쓰이지 않는다.
    - ω Cen 중심부의 별이 미분류로 남는다.
    - SMC 별 일부가 QSO로 분류된다(시차 0).
  - 분류 결과는 같다. 시험 116개 통과.

## 2.36.3 — 100개 독립 영역 검증과 검증 자료 분리 (#36)
자세한 내용은 `benchmark/VALIDATION_100_FIELDS_2026-10-24.md`(32개 영역 중간 결과는 `benchmark/VALIDATION_32_FIELDS_2026-10-23.md`).
- **무엇:**
  - 독립 정답 검증을 18개에서 100개 영역으로 늘렸다(2dFGRS/2QZ 띠, Stripe 82, LAMOST 관측 범위). 영역끼리는 3.5° 이상 떨어져 있다.
  - 채점에 고신뢰 정확도와 실패한 아카이브 열을 넣었고, 영역 안에 정답이 없는 영역(정답 조회 실패)은 건너뛴다.
  - 결과물에 고신뢰·분광 종류 열과 아카이브 상태를 남긴다.
  - 원자료는 브랜치 `validation-data`에 두고, main에는 점수표(`benchmark/independent_fields_scores/`)와 보고서만 둔다. 워크플로는 main에서 실행되면 커밋하지 않는다.
- **왜:**
  - 사용자 요청으로 30개, 이어서 약 100개 지점에서 전체 파이프라인을 검증했다.
  - 원자료가 233 MB라 main에 두면 저장소가 매 병합마다 크게 무거워진다.
- **측정 (blind):**
  - 97.6 %(6,399개), 영역 중앙값 100 %. 95 % 이상 79곳, 90 % 미만 8곳.
  - 밝기별: r ≤ 18 99.2–99.8 %, r 21–22 91.1 %, r > 22 79.5 %.
  - 고신뢰 표시 5,728개(정답 천체의 89.5 %) 중 99.74 % 정확.
  - 같은 천체에서 Gaia DSC 96.6 → 99.4 %, PS1 형태 95.1 → 98.2 %.
  - 문제: 어두운 은하, 측광 QSO 정밀도(78.9 %), LS가 PS1보다 1등급 넘게 어두운 짝(88.8 %, 연관 오류 의심), LS DR10에 r 밴드가 없는 남쪽 구역.
  - 분류 결과는 같다.

## 2.36.2 — README 개편과 프로그램 개요 PDF (#35)
- **무엇:** 프로그램 개요 PDF(`document/OVERVIEW_v2.36.1.pdf`, 5쪽)를 더했다. 루트 README를 같은 11개 절 구성으로 다시 썼다: 한눈에 보기, 처리 흐름, 관측 자료, 1차 분류, 후처리, 세부 분류, 성능, 앱, 코드 구성, 개발 체계, 한계.
- **왜:** README의 정확도 표가 2.25.0 수치(SDSS 97.99 %, DESI 92.62 %)에 머물러 있었다. 수집기 수(27)와 규칙 수(25)도 옛 값이었고, 2.26.0 이후 기능(분광 증거 확장, 독립 검증, 고신뢰, 아카이브 경고)이 빠져 있었다.
- **측정:** 분류 결과는 같다(문서만 바꿈).

## 2.36.1 — 앱 패키지에 빠진 모듈 (#34)
- **무엇:** `app/packaging/finding_objects.spec`이 최상위 모듈을 이름 목록(pipeline·designations·host_groups)으로만 넣고 있었다. 이제 최상위 `v2/*.py`를 모두 넣는다.
- **왜:** 2.30.0에서 `detection_quality.py`가 생긴 뒤부터, 묶인 앱의 파이프라인이 그 단계에서 FileNotFoundError로 멈췄다. 그래서 앱 빌드 워크플로가 2.30.0–2.36.0 병합마다 스모크 시험에서 실패했고, 그 기간에는 새 앱이 배포되지 않았다. Windows에서는 오류 창이 떠서 900초 제한에 걸렸다. 모듈을 하나 더할 때마다 목록을 고쳐야 하는 방식이 원인이라 목록을 없앴다.
- **측정:** 로컬 PyInstaller 6.22.3 빌드에서 스모크 시험이 통과했다(84개 천체, 원본 실행과 같음, 고신뢰 3개). 분류 결과는 같다.

## 2.36.0 — 분광 분류 확장, 빠진 아카이브 경고, 실제 하늘 순도와 고신뢰 표시 (#33)
자세한 내용은 `WORK_REPORT_2026-10-22.md`, 근거는 `Preprocess/LITERATURE.md`(2.36.0).
- **무엇:**
  - DESI DR1(Redrock SPECTYPE)과 LAMOST DR5(1D 파이프라인 class)의 분광 분류를 증거로 쓴다(`SPC-DESI-*`, `SPC-LAMOST-*`). 이전에는 SDSS 분광만 증거였고 두 탐사는 수집만 하고 있었다.
  - 아카이브 조회 실패를 `catalog_coverage.json`에 남기고, 앱 결과 표 위에 경고 띠로 보여 준다(`catalog_coverage.py`).
  - 실제 하늘 비율 기준 순도·완전도표를 만들었다(`benchmark/natural_purity.py`, 결과 `benchmark/natural_purity/`).
  - 고신뢰 기준 `high_confidence`(+ 근거 `high_confidence_basis`)를 결과에 더하고, 앱 하늘 지도에서 금색 테두리로, 표에서 "High confidence only" 필터로 따로 볼 수 있게 했다(`high_confidence.py`, `Classifier/high_confidence.json`).
  - 같은 브랜치의 QSO 강화 실험(측정 후 채택 안 함): GALEX UV, u 대역(SDSS·KiDS·SkyMapper), PS1 다중 관측 변광. PS1 수집기는 이제 밴드별 `MeanPSFMagStd/Npt`를 함께 받고, 변광 특징 `PS1-VAR-001`은 규칙만 있고 가중치가 없어 꺼져 있다. 수집 워크플로는 모두 수동 실행 전용.
- **왜:**
  - 좋은 분광 분류는 측광보다 훨씬 확실하다. 이미 받은 DESI·LAMOST 분광을 버릴 이유가 없다.
  - 2.35.0 검증에서 결과가 나빴던 영역의 주 원인이 아카이브 접속 실패였는데, 결과에는 아무 표시가 없었다.
  - 검증 표본(분광 탐사)의 종류 비율은 실제 하늘과 다르다. 어두운 하늘은 은하가 압도적이라, 표본에서 81 %였던 QSO 순도가 실제 영역에서는 훨씬 낮다.
- **측정:**
  - 벤치마크: SDSS 98.69 %, DESI 92.41 %(분광 특징이 없는 벤치마크라 같음, 예측 변화 0).
  - LAMOST: 다른 탐사가 정답인 천체 5개 중 1개 고침, 0개 나빠짐(full 모드). LAMOST가 정답인 천체에서는 97.95 → 99.73 %(순환 검사, 분광이 있으면 분류가 분광을 따른다는 확인).
  - 실제 하늘 순도(확신도 ≥ 0.5 / ≥ 0.9): 별 75.5 / 97.6 %, 은하 98.8 / 99.5 %, QSO 4.1 / 6.4 %. 영역들의 측광 QSO 예측 밀도는 약 1,750개/deg²로, 문헌상 실제 퀘이사(r < 23까지 약 230개/deg²)의 7배가 넘는다.
  - 고신뢰: 독립 정답 1,728개 중 1,482개 표시, 그중 99.73 % 정확(표시 안 된 나머지 82.1 %). 18개 영역 전체 천체의 66 %가 고신뢰(대부분 은하). 측광만으로는 QSO가 고신뢰가 되지 못한다.

## 2.35.0 — 독립 정답 18개 영역 검증과 찾은 문제 수정 (#32)
자세한 내용은 `WORK_REPORT_2026-10-21.md`, 근거는 `Preprocess/LITERATURE.md`(2.35.0).
- **무엇:**
  - 학습에 쓰지 않은 분광 탐사 7종을 정답으로 18개 하늘 영역에서 검증했다(`.github/workflows/v2_independent_truth.yml`, `benchmark/score_independent_fields.py`, 산출물 `benchmark/independent_fields/`).
  - 그 과정에서 찾은 문제 5개를 고쳤다.
    - LAMOST·SDSS 반복 분광을 표적당 한 행으로 합친다(`lamost_spectroscopy.py`, `sdss_spectroscopy.py`).
    - LS-GBM은 g·r·z 영상이 모두 있을 때만 증거를 낸다(`ls_gbm.py`).
    - 밝은 별 헤일로에서 한 탐사에만 잡힌 천체를 그 별 아래로 묶는다(`host_groups.attach_bright_star_artifacts`, 앱 표시 포함).
    - |b| < 20°에서 GALAXY·QSO 오즈에 sin|b|/sin 20°를 곱한다(`05_likelihood_vectors.latitude_factor`).
    - Gaia 선택 테이블을 2000개씩 질의한다(`gaia_dr3.py`).
- **왜:**
  - 반복 분광 하나하나가 증거 없는 별도 천체가 되었다(영역당 368–606개).
  - r 밴드가 없는 곳에서 LS-GBM이 은하를 STAR 1.00으로 판정했다.
  - 밝은 별 주위의 PS1 단독 행이 배경의 40–100배였다.
  - 은하면에서 원반 별이 "움직임 없음" 때문에 QSO로 판정되었다.
  - 붐비는 영역에서 DSC가 마감시간에 걸려 빠졌다.
- **측정:**
  - blind(분광·문헌 목록 제외) 1,728개: 정확도 97.2 %, 분류된 것 98.1 %, 미분류 0.9 %. 재현율 별 99.7 / 은하 91.7 / QSO 98.3.
  - full 1,741개: 96.4 %.
  - 같은 천체 비교(그쪽 → 우리):

    | 비교 대상 | 그쪽 | 우리 |
    |---|---:|---:|
    | Gaia DSC | 96.3 % | 99.4 % |
    | LS-GBM | 96.0 % | 96.5 % |
    | LS 형태 + WISE | 97.1 % | 96.6 % |
    | LS 점/퍼짐 | 96.6 % | 96.1 % |
    | PS1 점/퍼짐 | 92.5 % | 97.5 % |

  - 벤치마크는 그대로다: SDSS 98.69 %, DESI 92.41 %.
- **채택 안 함:** LS-GBM이 있을 때 LS 색 kNN을 빼는 안. 95.70 → 95.78 %로 유의하지 않았다.

## 2.34.2 — 다른 분류 시스템과의 비교 (#31)
- 무엇: `benchmark/compare_external_classifiers.py`(같은 test 천체에서 Gaia DR3 DSC-Combmod, LS 단독 GBM, LS 형태+WISE W1−W2 ≥ 0.8, LS·PS1 점/퍼짐 2분류와 정면 비교)와 `benchmark/COMPARISON_2026-10-21.md`(정면 비교 + 발표 성능 표).
- 왜: 우리 분류기의 위치를 다른 시스템과 같은 천체에서 확인하기 위해. 분류 코드는 바꾸지 않았다(PATCH).
- 측정: SDSS test에서 우리 98.7–98.9 %, 비교 대상 85.9–97.3 %. DESI test에서 우리 92.5–95.8 %, 비교 대상 77.3–92.2 %.

## 2.34.1 — 어두운 별 개선 방법 측정(채택 없음) (#30)
자세한 내용은 `WORK_REPORT_2026-10-20b.md`, 근거는 `Preprocess/LITERATURE.md`.

| 방법 | DESI test | SDSS test | 판정 |
|---|---|---|---|
| 기준(2.34.0, 융합 재학습 대조군) | 92.41 %, 미분류 10 | 98.69 % | — |
| 클래스 균형 LS-GBM | 92.31 %(어두운 별 127→132/149, QSO 93.6→89.8 %) | 98.74 % | 채택 안 함(p = 1.0) |
| + S/N 특징 | 91.79 % | 98.54 % | 채택 안 함 |
| 융합에 r 등급 특징 | 92.31 % | 98.54 % | 채택 안 함 |
| 균형 + r 등급 | 92.10 % | 98.69 % | 채택 안 함 |

- 적외선 초과 특징과 은위 특징은 GBM holdout에서 차이가 없었다.
- Gaia 고유운동은 개선 여지가 없었다(오분류 별 중 3σ 이상이 4개).
- 출하 모델·융합 가중치는 2.34.0과 같아서 분류 결과도 같다.

## 2.34.0 — PS1 중복·조각을 은하에 묶기 (#29)
사용자 요청: 은하 쪼개짐 검토 결과대로 수정. 자세한 내용은 `WORK_REPORT_2026-10-20.md`.

| 변경 | 이유 |
|---|---|
| `host_groups.attach_ps1_fragments`(분류 뒤): PS1(또는 PS1+SDSS)만으로 측정된 천체가 퍼진 LS 은하의 반광반경 2배 안(최소 1″)에 있으면 그 은하의 부속(`parent_object_id`)으로 둔다. 역할은 `ps1_duplicate`(Kron 밝기가 은하 전체와 0.5등급 이내) 또는 `component` | 검토: 이 자리의 PS1 행은 영상에서 모두 같은 은하였고, Gaia 천체는 없었으며, 각 행이 은하 전체 밝기를 잰 중복 측정이었다. PS1 MeanObject가 1″ 안의 검출을 묶는 방식(Chambers+2016 §4.2) 탓이다 |
| 제외: 1″ 안에 다른 LS 천체, 0.7″ 안에 다른 천체의 Gaia/SDSS, 은하보다 0.75등급 넘게 밝음 | 별개 천체를 묶지 않기 위해. 은하 위의 별(Gaia)과, SDSS가 둘로 나누는데 LS가 합친 이웃 은하(RA 245)가 여기서 걸러진다 |
| 은하 위의 유일한 SDSS 천체는 그 은하의 SDSS 측정으로 본다 | 1차 측정에서는 같은 은하 사례의 46 %만 묶였다. 은하의 SDSS 측정이 PS1 행과 한 천체로 묶여 다른 PS1 행을 "별개 천체"로 막고 있었다 → 90 % |
| 묶인 PS1 측정은 UNCONFIRMED 판정에서 뺀다 | 은하의 측정이지 확인 안 된 검출이 아니다 |

**측정**(10-18 실행 결과에 규칙 적용; 영역 RA 20 / 250 / 245 / 150 +12)
| 영역 | 묶임 | 같은 은하 사례 중 | 최상위 미분류 | GALAXY 이중 계수 해소 | STAR 오판 해소 |
|---|---:|---:|---:|---:|---:|
| RA 20 | 28 | 27/29 | 735 → 714 | 5 | 2 |
| RA 250 | 20 | 17/20 | 252 → 235 | 3 | 0 |
| RA 245 | 12 | 10/12 | 158 → 149 | 2 | 1 |
| RA 150 +12 | 25 | 21/22 | 247 → 226 | 3 | 1 |

- 모은하는 85개 모두 GALAXY다.
- 남은 같은 은하 사례 8건은 보수적인 제외 조건에 걸렸다(밝기 4, Gaia/SDSS 3, LS 1).
- 반광반경 2배 밖(밝은 은하의 넓은 빛 가장자리) 사례는 묶지 않는다.
- 1차 분류 모델·벤치마크는 바뀌지 않았다(분류 뒤에 묶음).

## 2.33.0 — 요청 간격과 좌표 표기 (#28)
사용자 요청: 모든 자료 요청 전 3–5초 대기, NED 좌표 버그 수정과 다른 질의 점검, 은하 쪼개짐 확인(수정 보류). 자세한 내용은 `WORK_REPORT_2026-10-19.md`.

| 변경 | 이유 |
|---|---|
| `Get_data/throttle.py`: `requests.Session.request`와 `http.client.HTTPConnection.request` 앞에서 3–5초(무작위) 대기, 요청마다 한 번. 컨트롤러·`_catalog_utils`·나머지 수집기 6개·독립 수집 스크립트 24개에서 설치 | 사용자 규칙. 수집기마다 넣으면 한 질의 안의 여러 요청(비동기 TAP 상태 확인, 열 목록 조회, 재시도)을 놓침 |
| Gaia TAP 시간 예산 30 → 50 s, 선택 테이블 60 → 80 s(합계 180 s 유지) | 비동기 작업 하나가 요청 4–5회 |
| NED: 하위 클래스로 `lon`/`lat`을 고정 소수점으로 보냄 | astroquery가 FK5 회전 잔차(~5e-7)를 `4.847e-07`처럼 보내고 NED가 지수를 버림 → RA 20, Dec 0 영역이 Dec +4.85를 조회. RA ≈ 0 영역도 같은 문제 |
| SDSS 사각형 질의(반경 > 3′) 경계를 1e-8°까지 씀 | astroquery `{:g}`(6자리): RA 245에서 경계가 최대 0.0005°(1.8″) 이동 |
| Gaia ADQL·PS1 요청 좌표를 고정 소수점으로 | 0에서 1e-4° 이내 좌표가 지수 표기가 됨 |
| 현장 검증 워크플로: 연관 진단(`diag_association.py`), 이전 실행 결과로 진단(`from_run`), 좌표 표기 프로브(`probe=coords`) | 아카이브가 막힌 날에도 진단 가능 |

**측정**
- NED: RA 20 영역이 이전에는 247행 모두 중심에서 288–293′ 밖이었다. 수정 후 356행 모두 영역 안(1.5–3.9′).
- 대기 비용(RA 245, 같은 영역; main 대 2.33.0)
  - 2MASS 0.9 → 4.0 s, AllWISE 1.4 → 4.5 s
  - SIMBAD 1.7 → 31.8 s, NED 2.5 → 24.3 s, Gaia 8.7 → 57.2 s
  - 수집은 6개 병렬이라 전체 수집 시간은 가장 느린 수집기가 정한다.
- 오늘 Data Lab(LS·DESI FastSpecFit)은 대기가 없는 main에서도 3회 모두 응답 시간 초과(서버 쪽). MAST(PS1)·SDSS는 SSL 인증서 오류.
- 은하 쪼개짐 진단(4개 영역, 이전 실행 결과): 퍼진 LS 은하 위의 PS1 단독 행 99건 중 86건이 같은 은하의 조각. 이 자리에 다른 LS 천체는 없고, SDSS도 대부분 1개로 봄. 조각이 된 PS1 천체 13건은 GALAXY로 이중 계수, 3건은 STAR로 오판. 수정은 사용자 확인 후.
- 1차 분류 규칙·모델은 바꾸지 않았다(벤치마크는 보존된 특징을 쓰므로 같음).

## 2.32.0 — 은하단 (#27)
사용자 요청 3번 중 은하단 부분. 자세한 내용은 `WORK_REPORT_2026-10-18.md`.

| 변경 | 이유 |
|---|---|
| 수집기 `galaxy_clusters.py`: Wen & Han 2024(DESI Legacy Surveys 은하단 158만 개)와 eRASS1 은하단(Bulbul+2024)을 영역 + 20′ 안에서 받음 | 은하단 중심이 영역 밖이어도 영역을 덮을 수 있음(z = 0.05에서 r500 ≈ 16′) |
| 1단계는 이 파일을 읽지 않음 | 은하단은 검출이 아니라 분류의 맥락 정보 |
| `clusters.py`: GALAXY 천체 중 은하단 위치 3″ 안의 가장 가까운 은하 → BCG(은하단마다 하나), r500 안에서 분광 적색이동이 |Δv| ≤ 2500 km/s → MEMBER, 아니면 NON_MEMBER. 적색이동이 없으면 판정하지 않음 | Wen & Han 2024 §3의 소속 기준. 적색이동 없이 "은하단 영역"으로 표시하면 Abell 2142 영역에서 1,475개가 표시되어 정보가 없었음(z ~ 0.5–1 은하단 수십 개가 겹침) |
| eRASS1 은하단은 P_cont < 0.5만 | Bulbul+2024 Table 1: 순도 95 % |
| XRAY-001: 확장형 eRASS1 X선원(EXT_LIKE > 0)은 대응 천체의 X선으로 쓰지 않음 | 은하단 고온 가스의 방출(Merloni+2024 Table 4; Bulbul+2024). SDSS 벤치마크 7행이 해당, test 분할에는 없어 정확도 같음 |
| 2.30.0 버그 수정: Pan-STARRS1 자료가 없는 영역(Dec < −30)에서 `detection_quality.py`가 파이프라인을 멈춤 | 열이 없을 때 Series 대신 스칼라가 됨. 회귀 시험 추가 |

**측정**
| 영역 | 은하단 목록 | BCG | MEMBER | NON_MEMBER |
|---|---|---:|---:|---:|
| Abell 2142 (RA 239.58, Dec +27.23) | WH24 36 | 2 | 23 | 14 |
| Abell 3667 (RA 303.13, Dec −56.83) | WH24 32, eRASS1 3(A3667 자체: z = 0.0555, M500 = 7.6 × 10¹⁴ M☉) | 2(IC 4965 포함) | 28 | 8 |
| RA 245 | WH24 28 | 1 | 1 | 0 |

1차 분류와 DESI 채점은 같다(벤치마크 SDSS 98.69 %, DESI 92.41 %).

## 2.31.0 — 전파로만 잡힌 천체 (#26)
사용자 요청 3번(전파 lobe와 은하단) 중 전파 부분. 은하단은 2.32.0에서 다룬다. 자세한 내용은 `WORK_REPORT_2026-10-18.md`.

| 변경 | 이유 |
|---|---|
| `radio_sources.py`: 전파 탐사(VLASS, FIRST, NVSS, LoTSS, TGSS)에만 있는 UNKNOWN 천체를 판정하는 파이프라인 마지막 단계 | 광학·적외선 측정이 없어 1차 분류기가 판정할 수 없는 천체 |
| 목록 가짜 항목 → UNCONFIRMED: VLASS 중복(Duplicate_flag 2)·저품질(Quality_flag ∉ {0,4})·빈 섬(S_Code E), FIRST 측엽 확률 P(S) ≥ 0.1 | Gordon+2021 주 표본 기준(가짜 < 1 %), Helfand+2015 |
| 같은 탐사 성분이 60″ 안, 플럭스 비 < 10, S1 + S2 ≥ K(d/100″)² → RADIO_COMPONENT, 쌍 중심 10″ 안의 광학/적외선 천체를 모은하 후보로 | van Velzen+2015 이중 lobe 묶기, Huynh+2005·Williams+2019 플럭스-거리 조건. 플럭스-거리 조건이 없으면 깊은 LoTSS에서 우연한 쌍이 지배(60″ 안 우연 이웃 ~0.7개): RA 250의 판정 6 → 3 |
| 나머지는 상태를 바꾸지 않고 이유만 "모은하가 광학 한계보다 어두운 AGN(고적색이동·먼지)"로 | LoTSS 전파원의 13–27 %가 광학 대응체 없음(Williams+2019, Shimwell+2022), 대부분 z ~ 3–4 AGN(Kondapally+2021) |
| 가짜 항목은 다른 성분의 짝이 되지 않음 | RA 20에서 저품질 성분이 두 성분의 짝으로 쓰였음 |

**측정** (4개 영역)
| 영역 | 전파 단독 천체 | RADIO_COMPONENT | UNCONFIRMED | 설명만 추가 |
|---|---:|---:|---:|---:|
| RA 20 | 11 | 8 (한 밝은 확장 전파은하의 성분 사슬 포함) | 1 | 2 (NVSS) |
| RA 250 | 9 | 3 | 0 | 6 (LoTSS 5, NVSS 1) |
| RA 245, RA 150 | 0 | – | – | – |

1차 분류와 DESI 채점은 같다(RA 20 35/35, RA 250 39/38).

## 2.30.0 — 확인되지 않은 단일 탐사 검출 (#25)
2.29.0에서 RA 20의 PS1 단독 천체 과잉이 소행성이 아님을 확인한 뒤, 이 천체들을 측정 신뢰도 관점에서 분리했다. 자세한 내용은 `WORK_REPORT_2026-10-18.md`.

| 변경 | 이유 |
|---|---|
| `detection_quality.py`: PS1에만 있고(문헌 DB 제외), 검출 2회 이하, 1–2개 밴드, 가장 밝은 등급 ≤ 22.5, 2″ 안에 Legacy Surveys 천체가 없고 60″ 안에 LS 천체가 3개 이상(관측 영역 안) → `classification_status = UNCONFIRMED` | 같은 밤 노출 쌍의 검출은 GPC1 가짜 신호일 수 있음(Chambers+2016 §4.2.2; Magnier+2020c §6.4는 3회 이상 요구). LS는 PS1 단일 노출보다 약 2등급 깊어(Dey+2019 Table 4) 실제 천체라면 보여야 함 |
| 파이프라인 마지막 단계에서 적용, 앱 상태 필터에 `UNCONFIRMED` 추가 | 1차 분류는 바꾸지 않고 "분류 불가"와 "검출 자체가 의심"을 구분 |
| numpy만 사용(구면 거리 직접 계산) | 앱 배포본에 scipy가 없음 |

**측정**
| 영역 | 전체 | UNCONFIRMED | 남은 NO_EVIDENCE | DESI 분광 천체 중 UNCONFIRMED |
|---|---:|---:|---:|---:|
| RA 20, Dec 0 | 3,226 | 236 | 401 | 0 |
| RA 150, Dec +12 | 1,338 | 104 | 111 | 0 |
| RA 245, Dec +43 | 689 | 63 | 75 | 0 |
| RA 250, Dec +30 | 1,401 | 108 | 116 | 0 |

- 1차 분류와 DESI 채점은 네 영역 모두 같다(RA 20 35/35, RA 245 42/42, RA 250 39/38, RA 150 5/5).
- PS1 단독이지만 2″ 안에 LS 천체가 있는 행(영역마다 17–49개)은 연관 실패로 보고 표시하지 않았다.
- RA 20의 남은 NO_EVIDENCE 중 247개는 SIMBAD/NED에만 있는 항목이다(이번 실행에서 NED가 응답함).

## 2.29.0 — 태양계 천체 판정 (#24)
사용자 요청: 놓치고 있는 천체를 1번(태양계 천체)부터 버전을 나눠 진행. 자세한 내용은 `WORK_REPORT_2026-10-18.md`.

| 변경 | 이유 |
|---|---|
| 한 탐사에만 잡힌 UNKNOWN 천체 중 이동 천체를 `classification_status = SOLAR_SYSTEM`으로(1차 분류는 UNKNOWN 유지) | 별·은하·QSO가 아닌 천체. 한 시기에만 검출되므로 다른 탐사와 연관되지 않음 |
| PS1 `objInfoFlag`의 태양계 일치 비트(MOST_SOLSYS_DET, 또는 검출 3회 이하에서 HAS_SOLSYS_DET) | PS1 파이프라인이 알려진 태양계 천체와 직접 맞춘 결과(Flewelling+2020). 추가 질의 없음 |
| SDSS 이동 천체: 점광원, 14.5 < r < 21.5, 0.05 < v < 0.5 deg/day, v ≥ 3σ | Ivezić+2001 SDSS 이동 천체 목록 기준. 형태·등급 조건 없이는 첫 시험에서 어두운 은하 1개를 잘못 판정(SkyBoT에 대응 천체 없음) |
| 수집기: PS1 `objInfoFlag`·`qualityFlag`, SDSS `rowv`·`colv`·오차·`mjd`(받지 못하면 이전 열로 재질의) | 위 판정에 필요한 열. 질의 횟수는 같음 |
| 실제 영역 검증에 SkyBoT 확인 추가(후보마다, 그리고 SDSS 관측 시각의 영역 전체) | 판정의 정답 확인 |

**측정** (RA 20, 150, 245, 250; 앞의 둘은 황도 근처)
| 항목 | 결과 |
|---|---|
| PS1 단독 천체 787개 중 태양계 비트 | 0 (주대 소행성은 PS1 쌍 노출 사이 ~9″ 움직여 검출 1회짜리 행으로 나뉘고, 수집기는 이를 버림) |
| SDSS 속도 후보 10개의 SkyBoT 일치 | 0 |
| SDSS 관측 시각에 영역 안의 알려진 태양계 천체 | 1개(2010 CA98, V = 22.2, SDSS 한계보다 어두움) |
| 판정 수 / 오판 | 0 / 0 |
| 1차 분류(SDSS·DESI 벤치마크, 실제 영역 DESI 채점) | 같음 |

결론: 이 깊이와 영역 크기에서는 태양계 천체가 미분류의 원인이 아니다. RA 20의 PS1 단독 천체 과잉(6.3 vs ~3 /arcmin²)은 다른 원인이며 2.30.0에서 다룬다.

## 2.28.0 — 연관 버그 수정, 설계 의도 점검, 새 세부 분류(QSO 측광 적색이동, 어두운 별 생성 은하, 청색 진단도) (#23)
사용자 요청: 확인된 버그를 고치고 알고리즘이 의도대로 동작하는지 확인, 이어서 현재 자료로 더 분류할 수 있는 대상을 찾아 규칙(문헌 근거 → 측정)에 따라 기준을 세우고 구현. 자세한 내용은 `WORK_REPORT_2026-10-16.md`.

**측정**
| 항목 | 2.27.0 | 2.28.0 |
|---|---:|---:|
| SDSS (test, 기권 = 오답) | 98.69 % | 98.69 % |
| DESI (test, 기권 = 오답) | 92.41 % | 92.41 % |
| 실제 영역 3곳(DESI 분광 117개) | 정답 111 / 판정 112 | **정답 115 / 판정 116** (RA 20 35/35, RA 245 42/42) |
| QSO 측광 z < 2.1 순도 (DESI / SDSS test) | — | 95.8 % / 99.4 % (z < 2.1 QSO의 70 % / 81 %에 적용) |
| 어두운 은하 활동성 적용률 (DESI 벤치마크 은하) | 3.6 % | 21.6 % (LS_ELG 정밀도 94.3 %) |
| 세부 분류 처리 시간 | 0.055 ms/천체 | 0.072 ms/천체 |
| Hα 없는 DESI 은하의 분광 활동성 | 0 | 209 / 2,623 (정밀도 0.857) |
| 시험 | 78 | 85 |

| 변경 | 이유 |
|---|---|
| DESI 분광의 위치 오차 0.1″(영상 대상 위치) | 0.6″ 기본값에서는 은하 옆 별의 분광이 모호해짐(RA 250) |
| 분광은 영상 뒤에 연관하고, LS 대상 0.3″ 안이면 그 그룹에 결정적으로 붙음. 거리는 그룹 앵커가 아니라 LS 구성원까지 | DR10 south 식별자가 DR9 TARGETID와 달라 별칭 연결이 실패하고, 조각난 은하나 PS1 앵커(0.71″) 때문에 분광이 엉뚱한 천체로 감(RA 250, RA 20) |
| 중복 분광 제거를 거리 기반(0.5″, 가장 좋은 ΔΧ²)으로, 두 번째 분광은 이웃에 붙지 않음 | 반올림 격자 키가 칸 경계의 중복을 놓침 |
| `benchmark/check_intent.py`: 결정 규칙·증거 방향·보정·관측 영역 키 점검 | 정확도가 아니라 "의도대로 동작하는가"를 확인. 결정 규칙 위반 0, 증거 방향 위반 2개 키(최대 −0.06), 보정 정상 |
| QSO 측광 적색이동 등급 `PHOT_Z_KNN`(z < 2.1만) | 분광이 없는 QSO의 적색이동 등급. z ≥ 2.1은 표본에 따라 순도 0.40–0.91이라 채택 안 함 |
| 은하 활동성 `LS_ELG`(Raichoor+2023 ELG 색 → 별 생성) | 어두운 은하에는 WISE W3·GALEX가 없어 활동성이 거의 비어 있었음. 정답: DESI FastSpecFit [O II] EW |
| 은하 분광 활동성 `DESI_BLUE`: Hα가 분광 밖(z > 0.49)이면 청색 진단도(Lamareille 2010)의 별 생성 쪽. FastSpecFit 수집기가 [O II]·Hβ 등가폭을 받음 | DESI 벤치마크 은하의 60 %는 Hα가 없어 WHAN·BPT가 판정하지 못함. 같은 분광의 BPT와 비교해 정밀도 0.857, Hα 없는 은하 2,623개 중 209개 판정 |
| 채택 안 함: WD 환산 고유운동(GF21, Kilic+2006), GALEX 뜨거운 별(Bianchi+2011), LRG 색 → 휴지, 청색 진단도 AGN 쪽, [O II] EW < 5 Å → 휴지 | 측정 순도 각각 ≤ 50 %, WD 약 50 %, 63 %, 30 %, 58 % |

## 2.27.0 — 전체 코드 검수와 간결화, ZTF 변광 측정(채택 안 함) (#23)
사용자 요청: 버전을 바꿔 E(ZTF 변광)를 진행하고 두 버전의 정확도를 각각 보고, 이어서 전체 코드 검수와 불필요하게 복잡한 코드의 간결화. 자세한 내용은 `WORK_REPORT_2026-10-15d.md`.

**측정 (test split, 기권 = 오답)**
| 항목 | 2.26.0 | 2.26.0 + ZTF (채택 안 함) | 2.27.0 |
|---|---:|---:|---:|
| SDSS | 98.69 % | 98.74 % | **98.69 %** |
| DESI | 92.52 % | 92.41 % | **92.41 %** |
| 보정 log-loss (선형 / 나무) | 0.1433 / 0.1170 | 0.1473 / 0.1170 | 0.1427 / 0.1182 |
| 실제 영역 3곳(DESI 분광 117개) | 정답 111 / 판정 113 | | 정답 111 / 판정 112, LOW_CONFIDENCE 189 → 144 |
| Python 코드 | | | 순 −858줄 (67개 파일) |
| 시험 | 78 | | 78 |

| 변경 | 이유 |
|---|---|
| DSC-001: 별·백색왜성·쌍성 확률이 모두 0이어도 증거를 냄 | 확신하는 은하·QSO 판정이 "없음"으로 처리되어 벤치마크 DSC 행의 41 %에서 규칙이 꺼져 있었음 |
| SDSS CalciumWD(DZ)를 백색왜성으로 인식 | 이전에는 Gaia 색으로 주계열 분광형을 받을 수 있었음 |
| ZTF 변광(ZTF-VAR-001)은 채택 안 함. 수집기·규칙 코드·벤치마크 특징은 남김 | 점광원 한정에서도 test 차이는 천체 1개 수준, 보정 log-loss 악화, 실제 영역 질의가 느림 |
| 수집 워크플로 `shards` 입력, IRSA 거절 시 오류 본문 기록·긴 대기 | 3 작업 × 32 동시 질의에서 IRSA가 400으로 거절. 18 러너 × 4 동시 질의로 오류 0 |
| 결과가 같은 버그: Gaia 릴리스 전환 시 캐시 전체 삭제, PN B1950 좌표, 앱 북마크 패널·닫기 직전 노트·로그 창, DESI 학습 세트 `--exclude` 순서, `--drop-keys` 비교 실험, 검증 스크립트 RA 경계 | 4개 영역 코드 검수 |
| 간결화: 수집기 공통 도우미, 4단계 `hit()`/`feature()`, 5단계 `_fuse_linear`, 분류기 `_rowutil`·표 기반 분기, 앱 표 기반 메뉴·라벨 | 수정 전후 출력이 바이트 단위로 같음을 영역마다 확인 |

## 2.26.0 — X선·전파 증거, 정답 점검, 고적색이동 QSO, DESI 융합 학습 세트 (#23)
사용자 요청: 정확도 개선안 A(X선·전파), B(정답 표지 점검), C(고적색이동 QSO), D(DESI 학습 세트 추가). 설계 이유와 버린 대안은 `WORK_REPORT_2026-10-15c.md`.

**측정 (test split, 기권 = 오답)**
| 항목 | 2.25.0 | 2.26.0 |
|---|---:|---:|
| SDSS | 97.99 % | **98.69 %** (기권 0.10 %) |
| DESI | 92.62 % | **92.52 %** (기권 0.83 %) |
| 분류된 것의 정확도 SDSS / DESI | 98.63 / 93.40 % | 98.79 / 93.29 % |
| 재현율 DESI STAR / GALAXY / QSO | .915 / .946 / .915 | .893 / .948 / .932 |
| X선 검출 SDSS test QSO 251개 재현율 | | X선 없이 .972 → .984 |
| 실제 영역 3곳(DESI 분광 117개) | 정답 110 / 판정 113 | 정답 111 / 판정 113 (RA 250 z = 3.77 QSO가 이제 QSO). LOW_CONFIDENCE 206 → 189개 |
| 시험 | 78 | 78 |

| 변경 | 이유 |
|---|---|
| XRAY-001: X선 검출, log(fX/fopt) (Maccacaro et al. 1988; 탐사 대역을 Γ = 1.8로 0.3–3.5 keV로 환산) | AGN·QSO는 fX/fopt가 높고 별·은하는 낮음. 밝은 QSO가 은하로 보이는 경우의 독립 증거 |
| RADIO-001: 전파 검출, 전파 세기 R (Ivezić et al. 2002) | 같은 목적. 별은 탐사 한계에서 거의 검출되지 않음 |
| `fit_fusion_weights.py --linear-only XRAY- RADIO-`: 두 키를 나무에서 빼고 선형 모델에만 | 관측 영역 편향: X선 대응체가 있는 QSO가 SDSS 정답 33 %, DESI 정답 4 %(eRASS1이 반쪽 하늘). 나무의 결측 분기가 "X선 없음"을 "QSO 아님"으로 배워 DESI 별 재현율이 0.893 → 0.852로 떨어졌음. 선형 모델은 없는 증거를 0으로 둠 |
| PS1-QSO-HIZ-001 (Richards et al. 2002 gri 분기) | z ≈ 3.5–4.5 QSO는 Lyα 숲으로 g−r이 붉어 별처럼 보임. 벤치마크 순도 7/8 |
| 벤치마크 Gaia 매칭을 정답 시기로 고유운동 보정(15″ 후보) | 고유운동이 큰 SDSS 별 46개가 Gaia 대응체를 잃던 수집 문제. 실제 파이프라인은 이미 보정함. 정답 표지 오류는 찾지 못함 |
| DESI 융합 학습 세트 8,257개(train 전용, 다른 벤치마크·검증 영역과 겹치지 않는 RA 창) | 어두운 천체 학습 자료를 늘려 선형 모델의 부호 제약 불안정(새 특징 하나에 DESI 별 재현율이 크게 흔들림)을 없앰 |
| 수집 워크플로 수정: Get_data 경로(_catalog_utils), VLASS 식별자 열, PS1 빈 응답, 실패한 수집기가 성공으로 보이던 문제(pipefail) | 2.25.0의 수집 워크플로가 X선·LoTSS·VLASS·PS1에서 실제로는 실패하고 있었음 |

## 2.25.0 — 혼합 융합(나무 + 선형), 개선안 #4 검증, 전파·X선 수집 워크플로 (#22)
사용자 요청: 병합 뒤 개선안 1(비선형 융합 실용화), 2(밝은 QSO → GALAXY: 변광·X선·전파), 4(아주 어두운 별 → GALAXY) 진행. 설계 이유와 버린 대안은 `WORK_REPORT_2026-10-15b.md`.

**측정 (test split, 기권 = 오답)**
| 항목 | 2.24.0 | 2.25.0 |
|---|---:|---:|
| SDSS | 97.84 % (기권 0.6 %) | **97.99 %** (0.65 %) |
| DESI | 91.89 % (기권 1.5 %) | **92.62 %** (0.83 %) |
| 분류된 것의 정확도 SDSS / DESI | 98.38 / 93.25 % | 98.63 / 93.40 % |
| 실제 영역 3곳(DESI 분광 117개) | 정답 111 / 판정 113 (판정률 96.6 %) | 정답 110 / 판정 113 — z = 3.77 QSO 1개가 STAR로 바뀜. LOW_CONFIDENCE 217 → 206개 (임계 하한으로 유지) |
| Gaia만 남긴 경우 argmax (SDSS / DESI) | 95.5 / 81.5 % | 96.4 / 85.4 % |
| Legacy Surveys 없이 argmax (DESI) | 77.0 % | 80.2 % |
| 5단계 시간 | 0.03 ms/천체 | 0.39 ms/천체 (1.48만 개 5.7 s) |
| NGC 4522 실제 영역 | | 분류 결과 동일 |
| 시험 | 77 | 78 |

| 변경 | 이유 |
|---|---|
| `fit_fusion_weights.py --gbm`: 학습 근거가 있는 증거 키로 경사 부스팅 나무(7잎, 학습률 0.03, 1500회)를 같은 증강·분할로 학습, 보정 분할에서 온도 1.3, `fusion_weights_gbm.npz`로 내보냄 | 선형 합은 증거 사이 상호작용(예: 형태에 따라 색의 의미가 다름)을 표현할 수 없음. 없는 증거를 0이 아닌 결측으로 다룸 |
| 5단계: 나무 로그오즈 + 학습 근거 없는 키의 사전 가중치, 이를 같은 학습의 선형 모델과 기하평균(가중 0.5) | 나무만 쓰면 Gaia만 있는 어두운 별의 재현율이 0.886 → 0.834로 떨어짐(드문 증거 조합에서 방향이 불안정). 기하평균은 모든 결측 경우에서 선형 이상이고 이 재현율을 유지 |
| 나무 파일이 없으면 선형 모델로 동작 | 앱·이전 설정과의 호환 |
| 기권 임계 규칙에 하한 0.50(5단계 MIN_CONFIDENCE) 추가 → 0.50 | 하한 없이는 혼합 모델이 최저값 0.34를 골라, 실제 영역의 LOW_CONFIDENCE 217개(대부분 r ≈ 24.5의 LS 단독 천체, 벤치마크보다 어두움)가 모두 강제 분류됨. 최고 확률이 0.5 미만이면 틀릴 가능성이 더 큼 |
| 개선안 #4(어두운 별 → GALAXY에 S/N별 형태 가중)는 하지 않음 | 해당 14개 중 9개가 S/N 17–240의 해상 모델(REX/DEV/EXP): 낮은 S/N이 원인이 아님 |
| 새 수동 워크플로 `collect-truth-radio-xray.yml`: SDSS·DESI 정답 천체의 eRASS1·4XMM·CSC·FIRST·VLASS·LoTSS·NVSS 대응체 수집(질의 실패 1 % 넘으면 반영 안 함) | 개선안 #2: 보존된 전파·X선 특징 파일이 비어 있어(2.20.0 전 수집기 열 오류) 1차 분류 증거를 학습·검증할 수 없었음. 실행은 main 병합 뒤(수동 실행은 기본 브랜치에 있는 워크플로만 가능) |

## 2.24.0 — 벤치마크 자료 복원, 융합 재학습, 개선안 #1·#2 검증 (#21)
사용자 요청: 정확도 개선안 1번(밝은 QSO → GALAXY 오류)과 2번(어두운 별 ↔ QSO)을 진행하고 정밀도를 다시 판단할 것. 설계 이유와 버린 대안은 `WORK_REPORT_2026-10-15.md`.

**측정 (test split)**
| 항목 | 2.23.0 | 2.24.0 |
|---|---:|---:|
| SDSS 1차 분류 (기권 = 오답) | 97.59 % | **97.84 %** |
| DESI 1차 분류 (기권 = 오답) | 90.96 % | **91.89 %** |
| DESI 재현율 STAR / GALAXY / QSO | | 0.899 / 0.948 / 0.905 |
| NGC 4522 실제 영역(84개) | | 분류 결과 동일 |
| 시험 | 77 | 77 통과 |

| 변경 | 이유 |
|---|---|
| `v2/benchmark`의 보존 자료 31개와 `lamost_star_external_truth.csv`를 2.22.0 시점(282017f)으로 복원 | 2.23.0의 코드 모양 정리가 수집 스크립트를 건드려 push로 자동 실행된 워크플로들이 보존 자료를 덮어씀. DESI 정답·특징은 부분 재수집본(249개 적음)으로 바뀌어, 같은 2.22 코드로도 DESI가 91.79 → 77.6 %로 떨어졌음 |
| 자료를 커밋하는 워크플로 20개에서 `push:` 트리거 제거(수동 실행 전용) | 보존 자료는 의도적으로만 바뀌어야 함. `v2_scientific_cross_validation`은 결과 보고만 하므로 그대로 |
| 융합 가중치를 복원된 자료로 재학습(증강 3그룹, 기존 설정 그대로) | 2.23 가중치보다 SDSS +0.25 pp, DESI +0.93 pp. `Preprocess/README.md`의 명령이 증강 2그룹만 적고 있던 것도 수정 |
| 개선안 #1(해상된 천체 × W1−W2 상호작용 특징, Assef+2018 R75)은 채택하지 않음 | 남은 QSO → GALAXY 오류의 W1−W2 초과량 중앙값이 0(R75 아래) — 중적외선으로 구별되지 않음. 특징을 넣으면 부호 제약이 다른 증거를 떨어뜨려 DESI STAR 재현율 0.899 → 0.855 |
| 개선안 #2(CatWISE2020 고유운동, GALEX 자외선 초과)는 구현하지 않음 | 해당 오류 별의 W1 중앙값 17.5 mag: CatWISE 고유운동 오차 ~100 mas/yr(Marocco+2021)로 무의미, GALEX 검출 0 % |

## 2.23.0 — 전체 코드 검토, 북마크 페이지, 코드 모양 정리 (#20)
사용자 요청: 코드 전체를 검토해 오류를 고치고, 코드를 보기 좋게 바꾸고, 앱에 별도 페이지로 북마크 기능을 만들 것. 설계 이유와 측정은 `WORK_REPORT_2026-10-14.md`.

**측정**: SDSS 97.59 %, DESI 90.96 %(둘 다 그대로, 예측 파일까지 같음). 세부 분류 벤치마크 지표 282개 중 1개만 변함(K/M형 ±2 아형 82.49 → 82.66 %). 시험 74 → 77개 통과. 코드 모양 정리 전후로 파이프라인 결과·두 벤치마크 예측·세부 분류 지표가 바이트 단위로 같음.

**수집기**
| 변경 | 이유 |
|---|---|
| SDSS 측광·분광: 반경 3′ 초과 시 사각형 질의 후 원으로 자름 | astroquery가 3′ 넘는 원뿔을 거부해 그런 영역은 SDSS 전체가 빠졌음 |
| Gaia 동기 질의가 2000행에서 잘리면 실패로 처리(VizieR 전체본 사용) | 잘린 결과가 90일 캐시에 저장되었음 |
| Suh AGB·ASAS-SN·PN 분광: 표 하나가 실패하면 상태 열에 기록(캐시 안 함), 모두 실패면 오류 | 실패한 표가 조용히 빠진 채 "정상"으로 캐시됨. PN은 실패가 "스펙트럼 0개"로 읽혔음 |
| DESI FastSpecFit: 시간 제한이 있는 HTTP 세션 사용. Legacy Surveys: 시간 초과 뒤에는 열 축소 재시도 안 함 | 버려진 스레드가 쌓였고, 재시도는 300 s 예산 안에 끝날 수 없었음 |
| 수집기 시간 초과 판정과 결과 기록을 잠금으로 묶고, 결과 파일은 임시 이름으로 쓴 뒤 바꿈 | 끝난 수집기가 시간 초과로 기록되거나, 시간 초과로 기록된 파일이 1단계에서 쓰였음 |
| PS1·DESI 중복 제거, 캐시 후보 선택, `--radius` 단독 사용, SIMBAD·FIRST·NVSS 좌표 파싱 | RA 0/360 경계, 지워진 캐시 파일, 조용히 무시된 반경, 값 하나로 수집기 전체 실패 |

**전처리**
| 변경 | 이유 |
|---|---|
| 우연 일치 밀도: 단위 벡터 평균 중심과 대원 거리로 반경 계산 | RA 0 근처에서 밀도가 10⁻¹² 수준이 되어 우연 일치 판정이 꺼졌음(같은 영역이 RA 100°와 0°에서 다르게 연관) |
| 3단계 SIMBAD 신뢰도를 4단계와 같은 유형 계층으로 | 2.22.0 계층 변경 뒤에도 하위 유형(Sy1, BLL, cC*, Mi*)은 신뢰도 0이라 증거가 나오지 않았음 |
| 2–5단계와 분류기가 ID 열을 문자열로 읽음(`table_io.py`) | Gaia source_id, PS1 objID 등 64비트 ID가 float로 바뀌어 끝자리가 틀렸음 |
| 2단계: 천체 단위 열(ref_epoch 등)을 구성원 원자료로 덮지 않음 | 11/83 천체의 ref_epoch이 Legacy Surveys의 0으로 바뀌었음 |
| 고유운동 전파를 단위 벡터로 | 극 근처에서 Dec > 90° |

**분류기**
| 변경 | 이유 |
|---|---|
| SIMBAD WD*와 MK 백색왜성형(DA…)은 WD | Gaia HR 판정이 기권하면 색으로 "B9.5형 별"이 되었음 |
| SIMBAD MK 광도 계급이 측광 거성 판정보다 우선(물리 축·세부 분류 같은 기준) | "K2V"가 측광으로 "K2 III"가 됨, 두 곳이 서로 다른 답 |
| "from paper"는 축이 거부한 목록 일치(HASH 비-PN, 적색 덩어리보다 어두운 Suh, 오래된 초신성)를 쓰지 않음 | UNKNOWN 천체가 "from paper: Planetary nebula"로 표시되었음 |
| AGB가 아닌 O형 별 이름에서 "AGB" 제거, RGB 끝보다 어두운 Suh 천체는 물리 축도 RED_GIANT | 이름·축 불일치 |
| SFD 적색화는 시차가 있으면 별 앞쪽 몫만(먼지 원반 척도 높이 134 pc, Drimmel & Spergel 2001), A_G 대체값 하나로 통일 | 20 pc 별이 전체 시선 적색화로 BP−RP 0.4 mag 보정되었음 |
| Gaia VizieR 대체 경로에 BP/RP 초과 계수 대응 | 대체 경로에서 WD·준왜성 C* 판정이 항상 꺼졌음 |

**앱**
| 변경 | 이유 |
|---|---|
| **북마크 페이지**(위쪽 탭, Ctrl+B): Ctrl+D·☆ 버튼·오른쪽 클릭으로 추가, 메모, 검색, 원래 결과로 열기, 그 위치로 새 검색, CSV 내보내기. 사용자별 `bookmarks.json`(원자적 저장, 손상 시 보존 후 새로 시작) | 요청 |
| 하늘 지도: 위치가 없을 때 그리기 오류 방지, 그리기 중 예외에도 QPainter 종료 | 결과 전에 필터를 바꾸면 앱이 강제 종료(segfault) |
| 이름 해석에 요청 번호 | 늦게 온 이전 이름 결과가 그 뒤에 입력한 좌표를 덮었음 |
| 작업 프로세스 출력 UTF-8 고정, 종료 코드 로그, 내보내기 실패 알림 | Windows에서 글자 깨짐·결과가 있는데 "실패", 실패 원인 없음 |
| 빌드 산출물을 업로드 전에 zip(권한·심볼릭 링크 유지) | Linux·macOS 릴리스의 실행 파일이 실행 권한을 잃었음 |

**외부 서비스 변경 대응**: Gaia XP 스펙트럼 수집(`collect_gaia_xp_coefficients.py`)이 ESA 아카이브의 `data_structure` 변경("RAW"·"INDIVIDUAL" 폐기)으로 모두 실패하던 것을 `DATAMODEL_GAIA`로 바꿈(Actions 검증 통과). DESI DR1 외부 검증의 정답 구축(VizieR V/161 질의)은 이번에 모든 구간이 0행이었음: 코드는 그대로이고 10-09에는 성공했으므로 서비스 쪽 변화로 보고 기록만 함.

**코드 모양**: `black`(120자)으로 v2 Python 147개 파일 정리, 설정은 루트 `pyproject.toml`. 한 줄에 여러 문장(`;`), 한 칸 들여쓰기, 한 줄 if 문을 표준 형태로 바꿈. 동작 변화 없음(위 측정).

## 2.22.0 — 알고리즘 검토 수정과 새 대상 4종 (#19)
사용자 요청: 알고리즘 설명 파일(`ALGORITHM.md`, 2.21.0 뒤 작성)을 만든 뒤 알고리즘 코드를 검토하고, 추가할 대상이 있으면 추가할 것. 자세한 설계 이유와 측정은 `WORK_REPORT_2026-10-13.md`.

**검토로 찾아 고친 것** (재현 또는 실제 표로 확인한 것만)

| 변경 | 이유 | 측정 |
|---|---|---|
| Gaia 고유운동·시차 증거에 Riello+2021 C*(BP/RP 플럭스 초과의 유의도)를 붙이고, \|C*\| > 5σ인 퍼진 천체는 "결정적 운동" 규칙(별 0.99)과 은하 안 예외(전경 별)에서 뺌 | NGC 4522 핵 근처 두 조각이 14σ의 가짜 고유운동으로 "STAR 0.99, K5형 별"이 되었음(C* 15.4σ, DSC 은하 0.9998) | 두 조각 → 은하의 부분. 벤치마크 결과 변화 없음(벤치마크 특징에는 C* 열이 없음) |
| SIMBAD 유형을 SIMBAD `otypedef` 계층으로 해석(`Classifier/simbad_otypes.py`, 표 226개) | 실제 코드는 가장 구체적인 하위 코드(cC*, BLL, Mi*)인데 규칙은 정확히 같은 코드만 봄. AGB 코드는 `AB*`(`AGB*`는 표시 이름) → SIMBAD AGB 경로가 한 번도 작동하지 않았음. 1차 분류 SIMBAD 증거도 BLL·Sy1·변광성 코드에서 비어 있었음 | 계층은 Actions에서 SIMBAD TAP으로 받음 |
| MK 광도 계급 정규식: 뒤에 붙는 b·e·n·CN을 허용 | `K2IIIb` → II, `B1Ve` → 없음으로 잘못 읽음 | 9개 예 시험 |
| 물리 축 RED_GIANT도 광도 계급 III을 정함(분광 II·Ib·Ia는 유지) | 2.13.0 뒤 RED_GIANT가 빠져 FLAME 거성이 "IV 준거성"으로 표시됨 | 시험 |
| 큰 은하 묶기의 LAMOST 적색편이 열 이름(`lamost_dr_catalog__z`) | 없는 열을 읽어 LAMOST z만 있는 배경 천체가 은하에 합쳐짐 | — |
| SDSS 벤치마크 로더가 VizieR의 PQSO/PGal/PSS를 Gaia DSC 열로 읽음 | 열 이름 차이로 SDSS 벤치마크에 DSC가 한 번도 들어가지 않았음 | SDSS 97.69 → **97.59 %**(DSC 포함이 실제 실행과 같은 조건). DSC로 융합 재학습 시 SDSS 97.34 %·DESI 90.12 %로 나빠져 기존 가중치 유지. DESI 90.96 % 그대로 |
| UNKNOWN 이유의 "충돌 증거" 목록을 5단계와 같은 기준으로(kNN·GBM 제외, WD·쌍성 = STAR) | 실제로 충돌에 쓰이지 않은 증거가 이유로 표시됨 | — |
| AGN 1·2형 표지의 근거를 실제로 맞은 쪽(SDSS 또는 SIMBAD)으로 표시 | SIMBAD Sy1인데 SDSS 근거로 표시됨 | — |
| 별 가지가 Gaia 고유운동을 `gaia_dr3__` 열에서 먼저 읽음 | SIMBAD도 같은 이름의 열을 줌 | — |
| `ALGORITHM.md`의 사실과 다른 설명 4곳 수정(초신성 1년 규칙은 관측 시각이 없어 작동하지 않음, QSO 광도 기준은 M_i(z=0), 분광 증거는 실제 실행에서 쓰임, 시차 오차 0.3 mas는 001만) | 검토 결과 | — |

**새 대상** (문헌 기준을 먼저 확인하고, 증거와 별개인 정답으로 측정; `Classifier/LITERATURE_MULTI_AXIS.md` 7절)

| 대상 | 기준 | 독립 정답 측정 (Actions, `benchmark/new_targets/`) |
|---|---|---|
| HOT_SUBDWARF (물리 축) | Culpan+2022 Table 1: −0.7 ≤ BP−RP ≤ 0.7, −5 ≤ G_abs ≤ 7, 시차 S/N > 5, \|C*\| < 0.6, 주계열 제거 다항식. SIMBAD HS* | 알려진 준왜성 완전도 **84.8 %**(단일 sdB/sdO 92–94 %, 쌍성 sdB+ 59 %). 무작위 통과 표본의 SIMBAD 유형 순도 **81.0 %**(WD 6.8, O/B/A 4.8, CV·PN 4.0, HB 3.1, FGKM 0.4 %) |
| ULTRACOOL_DWARF (물리 축) | Gaia ESP-UCD Teff < 2700 K, 품질 0·1(Sarro+2023). 수집기에 `teff_espucd`·`flags_espucd` 추가. SIMBAD BD* | Best+2018 분광 M/L/T: 선택된 것의 **92.7 %가 M7 이후**. 완전도 M7 58 %, L0 32 %, T 0 %(Gaia가 못 봄) |
| YSO (변광 축) | Gaia 변광 분류 YSO(Marton+2023 오염 ~10 %). 이전에는 OTHER_VARIABLE. SIMBAD TT*·Or* | 문헌 측정값 사용(별도 측정 없음) |
| BLAZAR (외부은하 축) | Roma-BZCAT 5판 일치(새 수집기 `bzcat.py`, 유형 BL Lac/FSRQ/모은하 우세/불확실), SIMBAD Bla·BLL | 목록 일치(신원 증거) |

추가하지 않은 대상과 이유: X선 쌍성(목록 조회만 가능, 검증할 규칙 없음), 격변 변광성(준왜성·WD 작업과 겹쳐 다음으로), 볼프-레이에 별(유일한 측광 경로 ESP-ELS가 이미 부정확으로 측정됨), 은하단(여러 천체를 묶는 새 단위 필요), E+A 은하(Hδ·[O II]를 수집하지 않음), 공생별·초고속 별·중력렌즈 퀘이사(드묾, 큰 작업).

측정: 시험 74개 통과. SDSS 97.59 %, DESI 90.96 %. 실제 영역 245/+43: DESI 분광 42개 중 41개 정답(97.6 %), 분광 천체 UNKNOWN 0.

## 2.21.0 — 앱 로그를 하나의 파일로 (#19)
사용자 요청: 메인 화면의 터미널을 없애고, 로그는 따로 파일로 만들어 보여줄 것. 실행마다 새 파일을 만들지 말고 한 파일을 갱신하며, 파일이 없으면 새로 만들 것.

| 변경 | 설계 이유 |
|---|---|
| 메인 화면의 로그 패널 삭제. 결과 표가 그 자리를 씀 | 요청 |
| `app/app_log.py`: 사용자별 로그 파일 하나에 시간 표시를 붙여 추가. 실행마다 `==== run Finding Objects 2.21.0 ====` 구분 줄을 씀 | 실행 기록이 한 파일에 쌓여 이전 실행과 비교하기 쉬움 |
| 매 기록을 추가 모드로 열어 씀(출력 덩어리마다 한 번) | 파일이 없거나 실행 중에 지워져도 다음 기록에서 저절로 새로 만들어짐. 파일을 계속 열어 두지 않아 Windows에서도 사용자가 지우거나 옮길 수 있음 |
| 크기 상한: 실행 시작 때 5 MB를 넘으면 오래된 부분을 버리고 최근 2 MB만 남김(같은 파일에 다시 씀, 회전 파일 없음) | "한 파일" 요구를 지키면서 몇 달 사용해도 디스크가 무한히 늘지 않게 |
| 로그 창(View > Log, Ctrl+L, 또는 Log 버튼): 1초마다 새로 쓰인 줄만 덧붙여 실시간으로 따라감. 파일이 줄거나 지워지면 다시 읽음. 다시 읽기·폴더 열기·로그 비우기 버튼 | 실행 중에도 메인 화면을 가리지 않고 진행 상황을 볼 수 있음 |
| 위치: Windows `%LOCALAPPDATA%\FindingObjects\finding_objects.log`, macOS `~/Library/Logs/FindingObjects/`, Linux `~/.local/state/finding_objects/`. `FINDING_OBJECTS_LOG`로 바꿀 수 있음 | 각 OS의 사용자 로그 위치 관례 |

시험: 한 파일에 두 실행이 순서대로 기록되는지, 지운 뒤 다시 생기는지, 크기 상한, 로그 창의 실시간 추적과 재생성(테스트 69개 통과).

## 2.20.1 — 앱 릴리스 경로 (#18)
| 변경 | 이유 |
|---|---|
| `build-app.yml`을 수동 실행할 때 `release=true`를 주면, 빌드한 커밋에 `v<VERSION>` 태그를 만들고 3개 OS zip을 GitHub Release로 게시 | 개발 세션의 git 프록시가 태그 push를 받지 않아, 태그 push 경로만으로는 릴리스할 수 없었다. 태그 push 경로도 그대로 둔다 |

분류 결과는 2.20.0과 같다. 이 버전이 첫 GitHub Release다.

## 2.20.0 — 병합 뒤 남은 일: 실제 아카이브 확인, 수집기 수정, 앱 배포 (#17)
2.19.0 보고서에서 "컨테이너에서 확인할 수 없었다"고 남긴 항목을 GitHub Actions에서 실제 아카이브로 확인했다(`v2_column_probe.yml`). 그 과정에서 수집기 버그가 드러났다.

**실제 아카이브 확인 결과**

| 항목 | 확인 내용 | 조치 |
|---|---|---|
| PS1 `epochMean` | 존재, MJD(중앙값 55947) | 그대로 |
| PS1 `raMeanErr` | arcsec(중앙값 0.024″) | 2.19.0 단위 수정이 맞음 |
| Legacy Surveys `ra_ivar`·`dec_ivar`·`ref_epoch` | 존재. 오차 중앙값 0.04″. `ref_epoch`는 Gaia 별만 2016, 나머지 0 | 그대로(0은 무시됨) |
| Gaia LPV `mdwlrp`·`isCstar` | 존재 | 그대로 |
| **Chandra CSC 2** | 식별자 열은 `2CXO`(`name` 아님). `r0`는 95 % 반경(2.16.0 환산이 맞음) | **수집기가 결과가 있는 모든 질의에서 실패하고 있었음** → 수정. COSMOS 3′에서 27행, 위치 오차 중앙값 0.44″ |
| **eRASS1** | 식별자 `IAUName`, 좌표 `RA_ICRS`, 1σ 오차 `posErr` | 같은 이유로 매번 실패 → 수정. 오차 중앙값 5.1″ |
| **4XMM-DR13** | VizieR ID는 `IX/69`(`IX/74/4xmmdr13s`는 없는 표). 오차 `ePos`(SC_POSERR) | 항상 0행이었음 → 수정. COSMOS 3′에서 19행 |
| **LoTSS DR2** | 식별자 `Source`(`Source_Name` 아님) | 결과가 있으면 매번 실패 → 수정 |
| HASH `PNstat` | T/L/P 외에 약 40개 코드(VizieR ReadMe 주 3): c 새 후보, s 확인 필요, HII, Sy*, G, Y*O, X·N "PN 아님" 등 | 코드를 그대로 해석: T/L → PN, P → 가능, c/s/o/ooun/k → 미판정, 나머지 → PN 아님. 2.18.0은 단어를 추측해 모르는 글자를 PN으로 둠 |
| 나머지 22개 수집기 | 두 영역(COSMOS, HETDEX)에서 모두 정상 | — |

벤치마크의 X선 특징 파일이 비어 있던 것도 같은 원인이다. X선은 지금까지 실제로 분류에 들어간 적이 없다.

**교차 검증 결과로 되돌린 것**

2.18.0의 Gaia 분류 점수 하한(0.5)은 철회했다.
- 근거로 삼은 "0.5 미만 정답률 35 %"는 Cepheid·RR Lyrae·LPV·미라만 있는 정답 세트에서 잰 값이었다. 거기서는 다른 유형(식쌍성·자전)의 낮은 점수 판정이 정답이 될 수 없었다.
- 측정 가능한 유형에서는 이 하한이 맞은 판정 12개를 "변광"으로 바꿨다.
  - Cepheid 정확 일치: 93.2 → 90.4 %.
  - RR Lyrae: 82.4 → 81.6 %.
  - LPV: 63.6 → 62.4 %.
- 철회 후 교차 검증에서 2.15.0 값으로 돌아왔다.
  - Cepheid 93.2 %.
  - RR Lyrae 82.4 %.
  - LPV 63.6 %.
  - 미라 94.8 %(계열 99.6 %).
- 행성상성운(PN) 정확도는 92.8 → 89.2 %가 됐다.
  - 정답 세트는 Acker(1992) PN 목록이다.
  - 그중 10개를 HASH(2016)가 PN이 아닌 코드(모방체 등)로 분류해, 이제 PN으로 부르지 않는다.
  - 더 최근에 정리된 HASH 판정을 따른 결과라, 오류라기보다 두 카탈로그의 불일치다.
  - 판정한 것의 정밀도는 0.996 → 0.957이다.

**실제 영역 종단 검증**(DESI 분광 대조, 분광은 증거로 쓰지 않음)

| 영역 | 버전 | DESI 분광 천체 | 판정률 | 판정한 것의 정확도 | 비고 |
|---|---|---|---:|---:|---|
| RA 245, Dec +43, 3′ | 2.10.x(10-11) | 42 | 97.6 % | 95.1 % | — |
| 〃 | 2.19.0(main) | 42 | 100 % | 97.6 % | NED 시간 초과 |
| 〃 | 2.20.0 | 42 | 97.6 % | **100 %** | NED 정상, SDSS 503 |
| COSMOS 150.1, +2.2, 3′ | 2.20.0 | 68 | 92.6 % | 96.8 % | X선 27+19행 수집. 천체 8,185개 처리 129 s |

**이름 기반 블라인드 검증**: 2026-10-09부터 9개 천체 모두 `ValueError`로 실패하고 있었다. 오류 내용만 기록되고 위치는 남지 않아 지금까지 몰랐다.
- 이름 해석에 Sesame + SIMBAD TAP 예비 경로를 추가했다.
- 오류 시 traceback을 남긴다.
- 그 traceback으로 진짜 원인을 찾았다. 이미 분류된 행을 다시 분류하면 축 열 이름이 중복되고, 보정 단계가 두 열짜리 표를 한 열로 읽었다(`control_axes.annotate`).
- 고친 뒤 결과는 **9/9 정답**이다: GD 71 WD, RR Lyr, δ Cep, 미라, 게성운 펄서, M 57, SN 2018fhw, SN 2011fe, 3C 273.

**큰 은하 이름**: main에서 2.19.0 수집기로 다시 받은 NGC 4522 자료에는 LS의 실제 위치 오차가 있다. 그 결과 은하 중심(SGA·Gaia)과, 3.2″ 떨어진 밝은 매듭(SDSS 분광·2MASS·NED가 가리키는 곳)이 두 천체로 나뉜다. 둘 다 SGA 타원 안이라 큰 은하 통합이 매듭을 host의 identity 부분으로 묶었다. 하지만 이름은 통합 전에 붙인 중복 번호("NGC 4522 [2]")가 남았다. 이제 통합 뒤에 host가 원래 이름("NGC 4522")을 되찾고, 그 부분은 "NGC 4522 (NED entry)"가 된다(`host_groups._attach_identity`).

**앱**

| 변경 | 측정 |
|---|---|
| 표 정렬: 행마다 `data()`를 두 번 부르던 비교를 열별 키 배열 비교로 | 20,000행 14.3 → 2.7 s, 결과 동일(NaN 먼저, 오름차순 확인) |
| 아이콘 종류를 한 번만, 필요한 4개 열로만 계산해 표와 지도가 공유 | 전체 열 `to_dict` 두 번 → 4열 한 번 |
| Tk 초안(`backend.py`, `finding_objects_app.py`) 삭제 | 배포에 포함되지 않던 코드 |
| `v*` 태그를 push하면 3개 OS 빌드를 zip으로 GitHub Release에 게시(`build-app.yml`). 태그와 `v2/VERSION`이 다르면 실패 | 30일 지나면 사라지던 빌드를 영구 배포 |

## 2.19.0 — 전체 코드 검수: 개선과 메모리 누수 (#16)
세 영역(앱, 자료 수집, 전처리·분류기)을 나눠 검토하고, 지적 사항은 코드에서 실패 경로를 확인한 뒤 고쳤다.

**메모리 측정**: 한 프로세스에서 같은 파이프라인을 8번 연속 실행했다.
- 추적 메모리: 1.6 → 1.7 MB로 일정.
- 모듈 수: 603으로 일정.
- 결론: 파이썬 객체 누수는 없다. 최대 RSS가 실행당 약 1 MB 늘지만, 추적 메모리가 일정하므로 할당자 동작이다.
- 앱은 실행마다 별도 프로세스(QProcess)를 쓰고, 모델·지도·로그도 교체되거나 상한이 있다(5000줄).

| 문제 | 실패 경로 | 수정 | 확인 |
|---|---|---|---|
| 멈춘 아카이브 스레드 누적 | pyvo 요청에 소켓 시간 제한이 없음. Data Lab이 멈추면 버려진 스레드가 영원히 남고, Gaia는 버려진 뒤에도 재시도를 계속함 | Legacy Surveys: 시간 제한이 있는 공용 세션(연결 재사용). Gaia: 마감 시각이 지나면 재시도 중단, 선택 테이블 3개는 공동 마감 180 s | 세션 형식 확인 |
| 캐시 디스크 무한 증가 | 수집 코드가 바뀌면 모든 수집기가 새 해시 폴더로 옮겨 가고 옛 폴더는 남음. 크기 상한 없음. 실패 시 임시 파일이 남음. astroquery 자체 캐시(~/.astropy)도 정리되지 않음 | `archive_cache.prune()`: 옛 해시 폴더와 1시간 지난 임시 파일 삭제, 2 GB 상한(`V2_CACHE_MAX_MB`)을 넘으면 오래된 파일부터 삭제. 쓰기 실패 시 임시 파일 정리. astroquery 디스크 캐시 끔 | 단위 확인 |
| 캐시 경쟁 | 만료 파일 삭제가 잠금 밖에서 일어나, 다른 쓰기가 방금 넣은 파일을 지울 수 있음 | 파일 교체·색인·만료 삭제를 한 잠금 안에서 | — |
| 부분 결과가 캐시됨 | SIMBAD 참고문헌·유형표 실패와 Legacy 천체측정 열 누락 재시도가 정상 결과로 7–90일 저장됨 | `*_query_status` 열을 추가해 캐시 제외 | — |
| SIMBAD 적경 15배 오류 | 한 행이라도 육십진법이면 모든 행을 시(hour)로 다시 읽어 "150.1"이 150.1 h가 됨 | 숫자가 아닌 행만 변환 | — |
| **PS1 위치 오차 1000배 과소** (2.16.0 이전부터) | MAST `raMeanErr`는 arcsec인데 mas로 보고 1000으로 나눔(중앙값 4.8 mas → 0.005 mas). PSF/6 하한이 가려 왔음 | 나누지 않음 | 원자료 중앙값 0.0048″ |
| 2.16.0 회귀: NGC 4522 핵이 은하에서 분리 | LS 대체 오차 0.10″ 때문에 핵(PS1·2MASS)과 Tractor 모델 중심의 2.2″ 차이가 8σ가 됨 | LS 대체 오차 0.6″, 분해된 Tractor 유형은 0.6″ 하한 | 앱 통합 시험 통과 |
| 연관 신뢰도 덮어쓰기 무효 | 별칭 일치와 `new_source_ambiguous`의 신뢰도 1.0이 경쟁 그룹의 위치 사후확률에 가려져, 자기 카탈로그 증거가 약해짐 | `association_posterior`도 1.0 | 벤치마크 동일 |
| 음의 시차가 별 증거 | \|ϖ\|/σ를 써서 −10σ(가짜 해)도 별 증거가 되고 결정적 운동 규칙이 STAR로 확정 | 양의 시차만 | 벤치마크 동일 |
| 앱 표시 잘림 | 판정 근거의 "<"("\|b\| < 5")를 HTML 태그로 읽어 설명이 잘림 | `html.escape` | — |
| 이름 조회 경쟁 | Return 키로 조회가 여러 번 동시에 돌고, 늦게 온 옛 답이 새 좌표를 덮음 | 최신 조회 답만 반영 | — |
| 실행마다 원자료 폴더 누적 | 새 위치마다 work/raw/<tag>가 생기고 지워지지 않음 | 최근 10개만 유지 | 단위 확인 |

**속도**

| 대상 | 전 | 후 | 결과 동일 여부 |
|---|---|---|---|
| Stage 1 연관(조밀 영역 5,439 검출, NVSS 포함) | 10.2 s | 3.0 s | 동일(ID·별칭·신뢰도) |
| 항성 계열 조회(`_nearest`, `_ms_abs_g`, 별당 약 5회) | 약 1 ms | 약 6 µs | 동일(세부 분류 예측 파일 일치) |
| 하늘 지도 마우스 이동(5,000개) | 행마다 파이썬 반복 | 0.29 ms | — |
| 검색창 입력 | 글자마다 다시 거름 | 200 ms 지연 | — |
| 수집기 모듈 | 호출마다 다시 실행 | 파일 버전당 한 번 | — |
| 캐시 원뿔 거르기 | 행마다 반복 | numpy | — |
| Stage 4 규칙 표 | 행×규칙마다 생성 | 모듈 상수 | — |

남긴 항목(낮음):
- 표 정렬 `lessThan`의 정렬 키 캐시.
- 앱의 `to_dict` 두 번 호출.
- 배포되지 않는 Tk 초안(`finding_objects_app.py`, `backend.py`) 정리.

## 2.18.0 — 문헌 정합성 검토 3차: 은하·QSO·현상 (#16)
`LITERATURE_REVIEW_2026-10.md` §3.3의 수정 항목.

| 변경 | 근거 | 측정 |
|---|---|---|
| 은하 활동성 순서: SDSS BROADLINE → 방출선 WHAN·BPT → SDSS subclass(대체) | SDSS 파이프라인의 SF/AGN 경계(Bolton et al. 2012)는 Kewley·Kauffmann 선이 아니고, 은퇴 은하 판정(Cid Fernandes et al. 2011)이 없다. 넓은 선은 좁은 선 맞춤이 놓쳐 먼저 둔다 | subclass가 있는 SDSS 은하 1,190개에서 Portsmouth BPT 일치 84.1 → 86.9 %. 남은 불일치 22개는 WHAN 은퇴 은하를 Portsmouth가 LINER로 부른 경우(문헌상 AGN 아님) |
| WISE W2−W3 별 생성 기준 3.0 → 3.5 | Jarrett et al. 2017: 2–3.5는 중간 원반, > 3.5가 별 생성 원반 | SDSS test: 규칙 정밀도 0.754 → 0.871, 활동성 정확도 79.5 → 87.9 %, 적용률 42.3 → 31.8 % |
| Stern AGN 규칙에 W1·W2 S/N ≥ 10 | Stern et al. 2012가 보정한 측광 조건(1차 분류 규칙과 같게) | 벤치마크 특징에 S/N 열이 없어 동일 |
| 섬유 구경 표지 `APERTURE_NUCLEAR`(SDSS z < 0.04, DESI z < 0.08) | Kewley, Jansen & Geller 2005: 빛의 20 % 이상을 담는 조건 | 표지만 추가 |
| 정지 은하의 전파 AGN 표지는 L1.4 > 1e23 W/Hz일 때만 | 그 아래는 별 생성 은하가 우세(Mauch & Sadler 2007; Best & Heckman 2012) | z가 없으면 "RADIO"만 |
| Gaia vari_classifier 점수 < 0.5면 유형 없이 "변광" | 점수는 계급 간 보정되지 않음(Rimoldini et al. 2023) | 교차 검증 192개: 0.5 미만 정답 35 %(31개), 이상 91 %(161개) |
| HASH 등급: True/Likely → PN, Possible → 별도 상태, 모방체·post-AGB → PN 아님 | Parker, Bojičić & Frew 2016 | 교차 검증 PN 정밀도 1.000(233)은 다음 실행에서 확인 |
| SN 카탈로그 대응이 사건 1년 이후 관측이면 모은하(`SN_HOST_PAST_EVENT`) | 시간 영역 분기와 같은 원칙 | 관측 시기가 있을 때만 작동 |
| Acker PN: "선 2개 이상" 조건 → 카탈로그 정체 증거, [S II]/Hα·[O III]/Hα 보고 | Acker 목록 자체가 PN 목록. 모방체 구분은 선비(Frew & Parker 2010) | — |
| 인용 수정: NUV−r > 5는 Salim 2014·Wyder et al. 2007(Kaviraj는 5.5), R_NUV = 8.2(Wyder), M*_B(Norberg et al. 2002), z ≥ 2.1(Chaussidon et al. 2023) | 검토 | 결과 동일 |
| 문서: ESP-ELS AGB 거부(2.6.2에 제거됨), GSP-Phot 금속 결핍 문구, 결정 트리 구조(현재는 학습된 융합) | 오래된 설명 | — |

## 2.17.0 — 문헌 정합성 검토 2차: 별 (#16)
`LITERATURE_REVIEW_2026-10.md` §3.2의 별 항목 중 생산자(Gaia DPAC) 권고와 어긋나던 다섯 곳과 주요 PARTLY 항목을 고쳤다.

| 변경 | 근거 | 측정 |
|---|---|---|
| Gaia DSC "binary" 표지 제거, DSC binary는 별 확률에 더함, DSC WD만으로는 WD로 보내지 않음(HR 위치 필요) | Delchambre et al. 2023 표 3: binary 순도 0.075·완전도 0.002, WD 순도 0.25 | (오프라인 정답 없음; 문헌 수치가 근거) |
| `is_cstar`는 G_BP < 19, 7 < median_delta_wl_rp < 11에서만(수집기에 `mdwlrp` 추가). AGB 화학형 모델 재학습 | Lebzelter et al. 2023 권고(Sanders & Matsunaga 2023 인용) | Suh 별에서 플래그 정밀도 0.762 → 0.977. 모델(test half): 정확도 94.6 → 95.8 %, 적용률 83.0 → 84.9 %, C 정밀도 0.87 → 0.92. **들판 LPV 2.4만 개의 탄소별 비율 25.7 → 3.3 %**(LAMOST 분광 3.4 %) |
| 벌지 방향 저위도(\|b\| < 5°, \|l\| < 30°)에서 측광 C 판정 보류 | Sanders & Matsunaga 2023: 소광된 O형이 C형처럼 보임 | 그 영역 C 판정 정답률 33 %(294개 중 98). 보류 후 C 정밀도 0.912 → 0.981 |
| GSP-Spec log g·[M/H] 보정 | Recio-Blanco et al. 2023 식 1–2, 표 3; Fouesneau et al. 2023 | APOGEE 대비 log g 중앙 잔차 −0.13 → +0.07, 거성 [M/H] −0.066 → +0.020 |
| 광도 계급 III: CMD에서 ΔM ≤ −3 또는 M_G < 4, log g 경로는 log g < 3.5(Ciardi 경계 안쪽 나머지는 IV) | Ruiz-Dern et al. 2018(M_G < 4), Ciardi et al. 2011(경계 근처는 준거성) | APOGEE 거성(log g < 3.5) 대비 III 정밀도: CMD 0.948 → 0.959(재현율 0.994 유지), GSP-Spec 0.948 → 0.995, LAMOST 0.949 → 0.994, GSP-Phot 0.963 → 0.982. 재현율은 log g 경로에서 2–6점 감소(경계 3.4–3.5 거성이 IV로) |
| CMD 백색왜성 영역을 GF21 식 1(M_G > 6 + 5(BP−RP))로, 주계열 아래 청색(BP−RP < 0.3)·3 mag 이상은 판정 안 함 | Gentile Fusillo et al. 2021; Culpan et al. 2022(고온 준왜성) | 기존 ΔM > 3은 WD 위치보다 약 2 mag 위 |
| FLAME 거성: 1.0 ≤ M < 2.0, 나이 > 1.5 Gyr, flags_flame 둘째 자리 0, 라벨 RGB → RED_GIANT | Fouesneau et al. 2023 §3.3.2, DR3 문서 11.3.6. FLAME 트랙은 RGB 끝에서 멈춰 RC·AGB도 "RGB"로 나옴 | Kepler 180개: 통과 10(RGB 8, AGB 2) → 9(RGB 8, AGB 1) |
| 물리 축: Suh 2021 대응이어도 M_Ks > −1이면 AGB 아님. 온도는 플래그 확인된 분광값만 | Suh 2021 표에 일반 탄소별 목록이 섞임(세부 분류기와 같은 기준) | — |
| AGB 후보는 RUWE 쌍성 표지 안 붙임 | Andriantsaralaza et al. 2022: AGB의 높은 RUWE는 크기·포화 탓 | — |
| 미라: 주기 필수, 80 ≤ P < 1000 d. 별칭 주기 구간 제외는 쓰지 않음 | Zhang & Sanders 2023 | 정답 세트 결과 동일(모두 주기 있음). 별칭 구간 제외는 미라 30개를 잃고 SR 6개만 거름 |
| ESP-ELS 플래그 설명(≤ 2 = 상위 두 확률 차 ≥ 0.4), RGB 끝 주석(색·금속량 의존, Górski et al. 2018), g/r 진폭비 인용(Kulkarni et al. 2025) | DR3 문서 11.3.7 | 결과 동일 |

## 2.16.0 — 문헌 정합성 검토 1차: 연관과 1차 분류 (#16)
인용 문헌과 2025년까지의 최신 문헌으로 1차 분류·위치 연관 단계를 검토했다(전체 판정표는 `LITERATURE_REVIEW_2026-10.md`). 근거와 어긋난 곳을 고쳤다.

| 변경 | 이유(근거) | 측정(test split) |
|---|---|---|
| Gaia DSC 확률에서 DSC의 계급 사전확률을 나눠 제거(별 0.989, QSO 0.001, 은하 0.0002) | DSC-Combmod 확률은 사전확률이 들어간 사후확률이다(Delchambre et al. 2023 표 2). 융합은 계급 균형 데이터로 학습하므로 1000:1 별 사전확률이 이중으로 들어갔다. 부록 C의 방법대로 나누고 재정규화 | 아래 |
| `classification_rules.csv`의 DSC-001·VAR-001 행 필드 누락 수정 | 한 칸씩 밀려 `likelihood_method`가 비어 가중치가 기본값 0.25로 떨어지고 있었다 | 위와 함께 |
| AllWISE R90 AGN 규칙을 Assef et al. 2018 §3의 적용 범위로: W2 S/N > 5, W1 > 8, W2 > 7(포화), \|b\| > 10°, 은하 중심 30° 밖 | 기존은 S/N ≥ 3만 확인. 은하면에서는 YSO·AGB·행성상성운이 AGN 색을 흉내 낸다 | 벤치마크(고위도) 결과 동일 |
| 시차 ≈ 0(AST-EXT-001) 증거는 σϖ ≤ 0.3 mas에서만 | Klioner et al. 2022 식 2는 QSO 후보를 거르는 기준이다. σϖ가 크면 먼 별도 통과해 정보가 없다 | DESI 89.29 → 89.50 %(재학습 전) |
| 탐사별 위치 오차·분해능: PS1 PSF 0.83 → 1.2″(Chambers et al. 2016 표 11; 0.83″는 관측소 시상), FIRST 5.4″, eRASS1 오차 4.5″·HEW 30″(Merloni et al. 2024), Chandra r0(95 % 반경)를 1σ로 환산 + 0.16″, 4XMM POSERR, Legacy Surveys 전용 프로파일(1.2″, ra_ivar/dec_ivar, ref_epoch) | 값이 문헌과 다르거나(PS1, eRASS1, FIRST) 해석이 틀렸거나(Chandra 95 % 반경을 1σ로 사용) 없었다(LS가 기본값 0.6″). 수집기는 새 열(PS1 `epochMean`, LS `ra_ivar/dec_ivar/ref_epoch`)을 받되 서버가 거부하면 없이 다시 요청 | 벤치마크는 이미 대응된 특징이라 동일. 실제 영역의 연관에 영향 |
| kNN 인용을 Ball et al. 2007(ApJ 663, 774; kNN)로 | 기존 Ball et al. 2006은 결정 트리 논문 | — |
| 융합 가중치 재학습 | 증거가 바뀜 | 부호 제약으로 빠지던 키 6 → 4개(AST-EXT-001, PS1-CKNN-001:GALAXY 복귀), 기권 임계 0.60 → 0.56 |

| 벤치마크 | 2.11.0 | 2.16.0 |
|---|---:|---:|
| DESI 정확도(UNKNOWN = 오답) | 88.46 % | **90.96 %** |
| DESI 기권률 | 5.30 % | 2.60 % |
| DESI 판정한 것의 정확도 | — | 93.38 % |
| SDSS 정확도(UNKNOWN = 오답) | 97.64 % | 97.69 % |
| SDSS 기권률 | 0.9 % | 0.75 % |

## 2.15.0 — 세부 축 확신도 보정 (#16)
약점 개선 계획 7번. 세부 축 판정 대부분은 점수가 없는 규칙이라, 기존 Platt 보정(점수 → 확률)은 행이 빠지거나 계수 0으로 끝나 "UNCALIBRATED"였다.

| 변경 | 이유 | 측정 |
|---|---|---|
| `rule_precision`: (상태, 판정)별로 독립 정답에서 측정한 정밀도를 확신도로. 상위 계열 판정은 하위 정답을 맞춘 것으로(미라를 LPV로). 정답 계급에 있는 판정, 20행 이상만. Wilson 95 % 하한 함께 저장 | 사용자가 보는 확신도가 실제 정답률과 맞도록 | 아래 표 |
| 점수가 있는 판정은 기존 Platt 보정 유지 | — | — |

| 규칙 | n | 정밀도 | 95 % 하한 |
|---|---:|---:|---:|
| Gaia SOS RR Lyrae | 200 | 1.000 | 0.981 |
| Gaia SOS 세페이드 | 225 | 1.000 | 0.983 |
| Gaia LPV 진폭 미라 | 184 | 0.940 | 0.896 |
| ZTF 미라 | 67 | 0.955 | 0.876 |
| ZTF LPV | 21 | 1.000 | 0.845 |
| Gaia 일반 분류기 LPV | 148 | 0.980 | 0.942 |
| HASH 행성상성운 | 233 | 1.000 | 0.984 |

정답 세트는 계급별 250개로 균형이라, 이 값은 그 구성에서의 정밀도다(하늘의 사전 분포를 반영한 사후확률이 아님).

## 2.14.0 — 펄서 후보 순도 (#16)
약점 개선 계획 5번. 오탐률 0.12 %는 NVSS 전체(177만 개)에서 약 2,000개의 오탐을 뜻한다.

| 변경 | 이유 | 측정 |
|---|---|---|
| 후보의 확신도를 하늘 전체 사후확률로: 사전 승산(알려진 펄서 전파원 116 / NVSS 177만) × 가파름·점원성 우도비 137 × 은하면 우도비(6.3 / 0.42) × 유의한 편광 우도비(7.3 / 0.79) | 표시는 그대로 두되(재현율 유지), 어느 후보를 믿을지 구분. 보통 펄서는 은하면에 모임(척도 높이 330 pc, Lorimer et al. 2006). 우도비는 전파원 단위 표본에서 측정 | 은하면·편광 0.29, 은하면만 0.042, 편광만 0.027, 둘 다 아님 0.003 |
| 표본에서 순위 확인 | 사후확률이 높은 묶음일수록 대조군이 적음 | 은하면·편광 2:0, 은하면 10:1, 편광만 4:0, 둘 다 아님 9:2(펄서:대조군) |

한계: 밀리초 펄서는 거의 등방이라 은하면 인자가 과소평가한다. 인자들은 독립으로 가정했다. LoTSS(펄서 전파원 116개 중 5개만 검출)와 Fermi 4FGL(감마선 펄서 ~10 %, 표본 재구축 필요)은 넣지 않았다. 원편광 탐사가 다음 후보다(Sobey et al. 2022; Wang et al. 2022).

## 2.13.0 — 물리 상태 축: 적색 거성 (#16)
약점 개선 계획 2번.

| 변경 | 이유 | 측정 |
|---|---|---|
| (2.11.0의 효과) Gaia만 있는 거성이 1차 분류에서 GALAXY로 가지 않음 | 교차 검증의 RGB/AGB 정답 453개가 모두 "비항성 경로"로 빠져 물리 축이 아예 평가되지 않았다 | 비항성 경로 453 → 0 |
| 새 계급 RED_GIANT(RGB 또는 AGB): 광도 계급 III이고 Teff < 5500 K | RGB와 AGB는 성진학 없이는 가를 수 없다. 거성 여부는 가를 수 있다: 세부 분류기의 광도 계급(Gaia CMD > 분광 log g > GSP-Phot log g, Ciardi et al. 2011 경계)은 APOGEE와 96.9–98.3 % 일치(2.6.2) | 아래 표 |
| Gaia FLAME RGB 규칙은 유지하되 주 경로로 쓰지 않음 | Kepler 거성의 FLAME 질량·나이가 비물리적(중앙값 3.3 M☉, 0.3 Gyr). Gaia DR3 문서와 Fouesneau et al. 2023도 거성 FLAME을 경고. 그래서 "질량 < 2, 나이 > 1 Gyr" 조건이 대부분을 거부 | FLAME RGB 15개 중 12개 정답 |
| 교차 검증: RGB·AGB 정답이 RED_GIANT로 판정되면 계열 일치로 셈 | 미라 → LPV, 펄서 → 펄서 후보와 같은 방식 | — |

| 정답(Vrard+2025 Kepler) | 2.12.0 | 2.13.0(계열 일치) |
|---|---:|---:|
| RGB 203개 | 0 % | **51.7 %** (RED_GIANT 93, FLAME RGB 12) |
| AGB 250개 | 0 % | **41.2 %** (RED_GIANT 103; FLAME이 3개를 RGB로) |

나머지는 검증 수집기에 GSP-Phot log g가 없는 별이다.

## 2.12.0 — Gaia LPV 진폭으로 미라 (#16)
약점 개선 계획 3번. ZTF는 적위 −28° 이남과 12.5등급보다 밝은 별을 덮지 못해, 그 밖의 미라는 Gaia "LPV"로만 분류됐다.

| 변경 | 이유 | 측정 |
|---|---|---|
| Gaia DR3 LPV 반진폭(G) ≥ 0.6 mag이고, 주기가 있으면 ≥ 80일 → MIRA | 미라는 진폭이 큰 LPV다(GCVS ΔV > 2.5 mag). Gaia `amplitude`는 G 모형 진폭의 절반이고(Lebzelter et al. 2023), Gaia DR2에서 미라형은 G 범위 ~1–2.5 mag(Mowlavi et al. 2018). 0.6(범위 1.2 mag)은 이 문헌 범위 안에서 반쪽 표본으로 고른 값 | ASAS-SN M/SR × Gaia LPV(M 3,681, SR 2,592), 홀수 절반: 정밀도 0.934, 재현율 0.968 |
| 탄소별 표지가 있으면 세부형 `C_STAR_CANDIDATE` 유지 | Gaia RP 스펙트럼 탄소별 판정(Lebzelter et al. 2023)을 잃지 않게 | 단위 테스트 |

교차 검증(ASAS-SN, 등급별 250개): 미라 정확 일치 25.6 → **94.8 %**. 이 규칙은 184개에 미라를 붙였고 173개가 정답(정밀도 0.94), SR 11개를 미라로 오판해 LPV(반규칙) 68.0 → 63.6 %. 정밀도가 0.93–0.95에서 더 오르지 않는 것은 진폭이 큰 ASAS-SN SR 별들 때문이다.

## 2.11.1 — RR Lyrae ↔ 식쌍성 혼동 분석 (#16)
약점 개선 계획 4번. 분류 결과는 같다.

| 변경 | 이유 | 측정 |
|---|---|---|
| ASAS-SN RRAB/RRC/EW/EA 각 3,000개 × ZTF 주기 변광성 정답 세트(`benchmark/build_rr_ew_truth.py`) | 교차 검증의 "RR Lyrae → 식쌍성" 10개가 어느 쪽 오류인지 가리기 위해 | 12,000개 중 ZTF 대응 5,746개 |
| ZTF g/r 진폭비를 물리적 판정 기준으로 사용 | 맥동성은 주기 동안 온도가 변해 파란 쪽 진폭이 크다(A_g/A_r ≈ 1.4). 접촉 쌍성은 거의 무색(≈ 1.05) | ASAS-SN RRC → ZTF EW 182개: 진폭비 1.05(쌍성), 주기 2배. ASAS-SN EW → ZTF RRc 41개: 1.40(맥동성) |
| 분류 규칙은 그대로, 진폭비를 ZTF 증거(`amplitude_ratio_g_r`)에 표시 | 두 카탈로그가 다를 때 진폭비는 ZTF 편이다. 진폭비로 ZTF 판정을 거부하는 규칙은 ASAS-SN도 맞다고 한 판정만 버렸다(분리 쌍성도 색에 따라 식 깊이가 다름) | 거부 규칙(홀수 절반): 맥동성 판정 37–56개, 식쌍성 판정 65–95개를 버리고 틀린 것은 0–2개만 걸러냄 |

## 2.11.0 — 어두운 천체 1차 분류 개선 (#16)
약점 개선 계획 1번.

| 변경 | 이유 | 측정 |
|---|---|---|
| 새 증거 LS-GBM-001(`Preprocess/ls_gbm.py`): Legacy Surveys 색·등급·r S/N·형태 유형으로 STAR/GALAXY/QSO 확률을 내는 그래디언트 부스팅 | 기존 1차 분류는 수천 개 벤치마크로 맞춘 로지스틱 융합과 색 kNN뿐이었다. DESI DR1 분광 15만 개(벤치마크 천체 모두 제외)로 학습 | 학습 분할 외 10 %: 95.6 % (r 22–23: 90.4 %) |
| 추론은 numpy만 사용(트리를 `ls_gbm_model.npz`로 내보냄) | 앱 번들에 scikit-learn을 넣지 않기 위해(빌드 크기·의존성) | scikit-learn과 확률 차이 0 |
| 융합 가중치 학습에 부호 제약: 어떤 계급의 증거가 그 계급의 승산을 가장 높이지 않으면 그 키를 빼고 다시 학습(빠진 키는 문헌 사전 가중치) | Gaia DSC "별"과 Gaia 시차·고유운동 "별"의 STAR 가중치가 음수로 학습돼, Gaia 증거만 있는 별이 GALAXY(확률 0.85)가 됐다. 벤치마크 천체는 모두 LS 자료가 있어 다른 증거와 겹친(공선성) 결과 | Gaia만 있는 별: GALAXY 0.85 → STAR 0.61 |
| Gaia 증거만 남긴 학습 복사본 추가(가중치 0.3) | 밝은 별(LS 포화·마스크)처럼 Gaia만 있는 경우를 가중치가 배우도록 | — |

| test 분할 | 2.10.1 | 2.11.0 |
|---|---|---|
| DESI DR1 (어두움): 기권 / 전체 정확도 / 분류된 것의 정확도 | 5.93 % / 87.3 % / 92.8 % | **5.30 % / 88.5 % / 93.4 %** |
| SDSS (밝음) | 0.75 % / 97.89 % / 98.6 % | 0.90 % / 97.64 % / 98.5 % |

SDSS가 0.25점 내린 것은 부호가 틀린 가중치를 뺀 대가다. 그 가중치들은 벤치마크(LS 자료가 모두 있는 천체)에서만 보정 역할을 했고, Gaia만 있는 천체를 완전히 틀리게 했다(교차 검증의 RGB/AGB 정답 453개 전부 비항성으로 판정).

## 2.10.1 — 데스크톱 앱 배포 빌드 (PR #15)
분류 결과는 같다. 작업 계획 9번(앱 패키징).

| 변경 | 이유 | 측정 |
|---|---|---|
| `app/packaging/finding_objects.spec`: PyInstaller one-folder 빌드. `v2/` 실행 파일들(수집기·전처리·분류기·모델·규칙표)을 데이터로, 그 파일들이 쓰는 외부 패키지를 hidden import로 | 파이프라인은 단계를 파일 경로로 불러와(importlib) PyInstaller 분석이 따라가지 못한다 | Linux 빌드 322 MB(PySide6 121 MB) |
| `app/packaging/requirements-build.txt`: PyInstaller 6.22.3 | 6.11.1로 만든 번들은 numpy 2.x의 새 모듈(`numpy._core._exceptions`)을 빠뜨려 시작하지 못했다 | — |
| 작업자 모드가 창 모드 빌드에서 표준 출력·오류를 다시 엶(`qt_app._worker_stdio`) | 창 모드 실행 파일은 `sys.stdout = None`으로 시작해 GUI가 진행률 줄을 받지 못할 수 있다 | 스모크 테스트가 진행 줄을 확인 |
| `app/packaging/smoke_test.py` + 워크플로 `Build desktop app`(Windows·macOS·Linux): 번들 실행 파일로 NGC 4522 원자료를 분류해 소스 실행과 비교, 통과하면 아티팩트 업로드 | 배포본이 소스와 같은 결과를 내는지 매 빌드 확인 | Linux: 87개 천체, 소스 실행과 모든 열 동일. 번들 작업자 실행 2.3 s |

## 2.10.0 — 코드 검수 수정 (PR #14)
main 병합 전 전체 코드 검수(수집기·캐시, 분류 규칙, 워크플로를 나눠 검토)에서 찾은 오류를 고쳤다. 펄서 후보 결과가 바뀌므로 MINOR로 올린다(작업 규칙 7).

### 분류 규칙
| 변경 | 이유(검수에서 찾은 문제) | 측정 |
|---|---|---|
| 펄서 후보 = α ≤ −1.5 그리고 S_tot/S_peak ≤ 1.5(Frail et al. 2018). 편광은 P/σ_P ≥ 3이고 5 % 초과일 때만 보조 증거(상태 `RADIO_STEEP_COMPACT_POLARISED`) | NVSS 편광 오차가 ~0.3 mJy라 3–7 mJy 후보에서 "편광률 > 5 %"는 1σ 수준의 잡음 판정이었다. 이 조건은 오탐을 하나도 줄이지 못하고 펄서 9개를 잃었다 | 전파원 단위: 재현율 13.8 → **21.6 %**(25/116), 오탐률 0.12 %(3/2,531) 그대로 |
| 펄서 평가를 NVSS 전파원 단위로(중복 제거) | 구상성단 Terzan 5의 펄서 33개가 NVSS 전파원 하나에 겹쳐 같은 적중을 33번 셌다. 2.6.3의 "재현율 32 %(48/152)"는 과대 추정이었다(전파원 단위로는 2.6.3 규칙 13.8 %) | 위 표 |
| ZTF 반규칙(SR) + Gaia 탄소별 표지: 세부형을 `C_STAR_CANDIDATE`로 유지 | ZTF 규칙을 Gaia 탄소별 확인보다 앞에 두면서 SR 별의 탄소별 표지가 사라졌다 | 단위 테스트 |
| GSP-Spec 플래그가 지수 표기(1.2e33)로 오면 판정 불가로 처리 | 소수점 앞자리만 남아 0으로 채워져 "모두 양호"로 잘못 통과했다(main에서는 거부됨) | 단위 테스트 |

### 아카이브 캐시(2.9.1)
| 변경 | 이유 | 측정 |
|---|---|---|
| 각거리를 haversine으로 | acos 공식은 같은 점에서도 0이 아닌 값(~7e−5′)을 내 같은 영역 재실행이 캐시를 놓쳤다 | 무작위 2만 위치 중 놓침 3,719 → 0 |
| 작은 원뿔로 재사용할 때 `query_radius_arcmin`을 요청 반경으로 | 저장된 반경이 남아 연관 단계의 천체 밀도가 (R/r)²배 낮게 계산됐다 | 단위 테스트 |
| 수집기의 검색 여유 `CACHE_FILTER_MARGIN_ARCMIN`(SGA-2020: 10′) | SGA는 영역 밖에 중심이 있는 큰 은하도 가져오는데, 캐시 필터가 이를 잘라 큰 은하 조각 판정이 빠졌다 | 단위 테스트 |
| 부분 결과는 저장하지 않음(`*_query_status`가 실패: Gaia VizieR 대체, 선택 질의 실패, LAMOST LASP·SDSS 방출선 질의 실패) | 일시 장애로 생긴 불완전한 결과가 90일간 재사용됐다 | 단위 테스트 |
| 키에 `Get_data`의 모든 모듈 해시 | 공용 도우미(`_catalog_utils.py`, `gaia_release.py`)를 바꿔도 옛 결과가 재사용됐다 | 단위 테스트 |
| 여러 프로세스 동시 사용: 고유 임시 파일 후 이름 바꾸기, 색인은 잠금 파일 아래 갱신, 만료 항목 정리 | 앱 작업자와 명령줄이 같은 폴더를 쓰면 색인 항목이 사라지거나 JSON이 깨질 수 있었다 | 4개 프로세스 × 25회 동시 쓰기: 색인 100/100 |

### 워크플로
| 변경 | 이유 |
|---|---|
| 교차 검증·NGC4522 워크플로의 동시 실행 그룹을 브랜치별로 | 브랜치 실행이 main 실행을 취소하거나 대기열에서 밀어낼 수 있었다 |
| 데이터 커밋 단계 `if: always()` → `if: ${{ !cancelled() }}` | 새 push로 취소된 실행이 부분 결과를 커밋해 다음 실행의 rebase가 충돌했다 |
| 교차 검증의 각 작업은 실행을 시작한 커밋(`github.sha`)을 검증 | 수 시간 걸리는 실행 중 브랜치가 움직이면 작업마다 다른 코드를 검증했다 |

검수에서 문제없음으로 확인: 수집기 열 이름과 접두사, `_degrees` 변환, DESI 방출선, Gaia 릴리스 설정, 색 kNN 등급 축, 은하 방출선 규칙 이름 리팩터링(모든 사용처), push 재시도 스크립트.

## 2.9.1 — 아카이브 캐시 / 로컬 미러 (PR #14)
분류 결과는 같다(같은 자료를 다시 쓰는 것뿐). 처리 속도 개선(작업 규칙 2).

| 변경 | 이유 | 측정 |
|---|---|---|
| `Get_data/archive_cache.py`: 수집기의 성공한 결과를 `V2_CACHE_DIR`(기본 `~/.cache/finding_objects/v2`)에 저장. 저장된 원뿔이 새 요청 원뿔을 포함하면 각거리로 걸러서 바로 반환 | 같은 영역을 다시 돌리거나 일부를 확대할 때마다 23개 아카이브에 다시 질의했다. NGC 4522 영역 수집은 합계 259 s, 가장 느린 것 122 s(NED 시간 초과), Gaia 33 s | 5,000행 × 65열: 읽기 0.15–0.22 s, 쓰기 0.67 s |
| 키에 수집기 소스 파일 해시와 Gaia 릴리스 포함 | 수집기(열, 필터)를 고치면 옛 결과를 절대 재사용하지 않음 | 단위 테스트 |
| 오류·시간 초과는 저장하지 않음. 빈 결과는 1일, SIMBAD·NED는 7일, 나머지(고정 릴리스 카탈로그)는 90일 후 만료 | 아카이브 장애가 빈 결과처럼 보일 수 있음. SIMBAD·NED는 계속 갱신됨 | 단위 테스트 |
| 캐시 파일은 문자열로 읽고 그대로 다시 씀 | 64비트 ID(SDSS specObjID, DESI TARGETID)가 실수로 바뀌면 다른 천체를 가리킴 | 단위 테스트(18446744073709551615 왕복) |
| 컨트롤러 요약에 `cache` 열(hit/miss/off). `V2_CACHE=0`으로 끔 | 결과가 어디서 왔는지 기록 | — |
| 과학 교차 검증은 캐시를 쓰지 않음(수집기를 직접 호출) | 검증은 항상 아카이브의 현재 값으로 | — |

## 2.9.0 — Gaia DR4 대비 (PR #14)
사용자 버전 지정에 따라 MINOR로 둔다. DR3 분류 결과는 같다(기능 추가).

| 변경 | 이유 | 측정 |
|---|---|---|
| `Get_data/gaia_release.py`: TAP 스키마, 기준 에포크(DR3 J2016.0, DR4 J2017.5), 지정명 접두사, VizieR 대체 경로를 한 곳에 둠. `V2_GAIA_RELEASE=DR4`로 전환 | Gaia 표 이름·에포크가 수집기 곳곳에 박혀 있어 DR4가 나오면 여러 곳을 고쳐야 했다 | 단위 테스트 |
| 각 Gaia 행에 `gaia_release`와 실제 `ref_epoch` 기록. TAP 실패 시 VizieR(DR3) 대체 행은 DR3·2016.0으로 표시 | 연관 단계는 행의 에포크로 고유 운동을 전파한다. DR4를 요청했는데 DR3 대체 자료가 2017.5로 표시되면 위치가 1.5년 치 고유 운동만큼 틀어진다 | — |
| 하류의 열 이름(`gaia_dr3__*`, 카탈로그 이름 "Gaia DR3")은 릴리스와 무관하게 유지 | 분류 규칙 23곳, 융합 가중치, 보존된 벤치마크 특징이 이 이름을 쓴다. DR4 열 구성이 아직 공개되지 않아 이름 변경은 위험만 있음 | — |
| `Get_data/check_gaia_release.py` + 워크플로: 수집기가 요구하는 열이 각 표에 있는지, 아카이브의 기준 에포크가 설정과 같은지 확인 | DR4 전환을 추측이 아니라 검사로 하기 위해 | DR3: 모든 열 있음, 에포크 2016.0 일치. DR4: 아직 표 없음(2026-10-11) |
| 파일 경로로 불려도 수집기가 같은 폴더의 도우미 모듈을 찾음 | 벤치마크 수집 스크립트는 `sys.path` 없이 수집기를 불러온다 | — |

## 2.8.0 — ZTF 시간 영역 증거 (PR #14)
변광 축은 Gaia DR3만 썼다. Gaia LPV 표는 미라(Mira)를 따로 표시하지 않아, 미라 정답 250개가 모두 "LPV"로만 분류됐다(정확 0 %).

| 변경 | 이유 | 측정 |
|---|---|---|
| 새 수집기 `Get_data/ztf_periodic.py`: ZTF 주기 변광성 카탈로그(Chen et al. 2020, VizieR J/ApJS/249/18, 78만 개). 유형, 주기, g/r 진폭, R21·φ21 | ZTF DR2 광도 곡선(수백 회 관측)으로 주기·진폭·모양을 재서 정한 유형. 미라와 반규칙(SR)을 구분한다 | 탐침: 유형 11종 확인(EW 10.5만, BYDra 2.8만, … Mira 1,099) |
| 변광 축 규칙 순서: SIMBAD > Gaia SOS RR Lyrae·세페이드 > **ZTF 유형** > Gaia LPV 탄소별 표지 > Gaia 일반 분류기 | Gaia SOS는 다파장 전용 모형이라 우선. ZTF는 주기 기반이라 Gaia 일반 분류기(점수만 있음)보다 구체적. 미라는 ZTF가 유일한 출처 | 아래 표 |
| 연관 모형: ZTF 측성 오차 0.15″, 시상 2″ | Bellm et al. 2019; Masci et al. 2019 | — |

교차 검증(ASAS-SN 변광성 II/366, ZTF·Gaia와 독립, 등급별 250개):

| 정답 | 정확 일치 이전 | 이후 | ZTF로 판정된 수(그중 정확) |
|---|---:|---:|---|
| MIRA | 0.0 % | **25.6 %** | 65 (98.5 %) |
| LPV | 68.8 % | 68.0 % | 24 (83.3 %, 3개를 미라로) |
| RR Lyrae | 82.4 % | 82.4 % | 11 (9.1 %, 10개를 식쌍성으로) |
| 세페이드 | 93.2 % | 93.2 % | 0 |

RR Lyrae → 식쌍성 10개는 RRc와 접촉 쌍성(EW)의 알려진 혼동(사인 곡선 모양, EW는 주기 2배)이고, 일부는 3–6″ 떨어진 이웃과 섞인 경우다. 이 천체들은 이전에도 맞지 않았으므로 RR Lyrae 정확도는 같다. 미라 계열(LPV 포함) 정확도는 99.6 %로 같고, 미라 세부 분류만 새로 생겼다.

## 2.7.0 — DESI DR1 방출선 (PR #14)
은하 활동성(별 형성/복합/AGN/은퇴) 판정은 지금까지 SDSS 스펙트럼의 방출선에만 기댔다. DESI DR1은 SDSS보다 어두운 은하를 훨씬 많이 관측했다.

| 변경 | 이유 | 측정 |
|---|---|---|
| 새 수집기 `Get_data/desi_fastspec.py`: Data Lab `desi_dr1.agngal`의 FastSpecFit 방출선(Hα, Hβ, [O III] 5007, [N II] 6584 플럭스·역분산, EW(Hα), 넓은 Hα). SDSS 수집기와 같은 `line_*` 열로 변환 | FastSpecFit 전체 VAC는 위치 검색이 안 된다(탐침: Data Lab에 표 없음, VizieR에 없음). `agngal`은 같은 FastSpecFit 측정값을 담고 위치 검색이 된다(1회 약 30 s) | — |
| 역분산이 0인 선은 비워 둠 | 관측 파장 밖(예: z > 0.49의 Hα)에서 FastSpecFit은 0을 준다. 0을 그대로 쓰면 "EW(Hα) < 3 Å → 은퇴 은하"로 잘못 판정된다 | 단위 테스트 |
| `galaxy_lines`가 출처별 접두사를 받음. SDSS 선이 먼저, 없으면 DESI. 규칙 이름에 출처 표시(`SDSS_*`, `DESI_*`) | 같은 문헌 기준(BPT, WHAN, Stasińska 2006)을 두 출처에 그대로 적용. SDSS 결과는 바뀌지 않음 | SDSS 벤치마크 판정 동일 |
| 연관 단계: DESI TARGETID → Legacy Surveys ID 별칭을 이 카탈로그에도 적용 | 같은 DESI 표적이 DESI 적색편이 행, Legacy Surveys 측광과 같은 천체로 묶임 | — |

DESI × SDSS 중복 은하 3,492개(z < 0.3, 같은 규칙, 서로 다른 스펙트럼과 측정 코드, `benchmark/evaluate_desi_lines.py`):

| 항목 | 값 |
|---|---|
| SDSS 선으로 판정 / DESI 선으로 판정 | 2,592 / 2,864 |
| DESI로만 판정(새로 생긴 판정) | 691 (20 %) |
| 둘 다 판정한 2,173개 일치율 | 80.7 % (인접 등급 포함 94.4 %) |
| BPT 판정 일치 / WHAN·[N II]–Hα 판정 일치 | 86.6 % / 76.8 % |
| DESI − SDSS: log [N II]/Hα, log [O III]/Hβ, EW(Hα) 비 | +0.053 dex, +0.005 dex, 0.82 |

불일치의 대부분은 SDSS 별 형성 → DESI 복합(181개)이다. DESI 광섬유(1.5″)가 SDSS(3″)보다 은하 중심부를 더 많이 담아 [N II]/Hα가 높고 EW(Hα)가 낮게 나오는 구경 효과다(Kewley, Jansen & Geller 2005). 이 차이는 물리적이므로 보정하지 않았다(보정해도 같은 표본에서 83.4 %).

## 2.6.5 — 어두운 천체의 UNKNOWN 줄이기 (PR #14)
사용자 버전 지정에 따라 2.6.x로 둔다. 다만 분류 결과는 바뀐다.

| 변경 | 이유(측정) | 측정 |
|---|---|---|
| Legacy Surveys 색 kNN(LS-CKNN-001)에 소광 보정 r 등급 축 추가(4 등급 = 색 1 등급). 최소 색 개수에는 세지 않음 | 어두운 천체(r > 21)는 색 오차가 커지고 STAR/GALAXY/QSO 구성비가 달라진다. XDQSO(Bovy et al. 2011)도 같은 이유로 등급별 밀도를 쓴다 | DESI DR1 test 분할에서 kNN 단독 정확도 0.805 → 0.834. 비율 ≥ 0.8인 경우 0.932 → 0.959 |
| 색 참조표 `color_reference.csv.gz` 재생성, 융합 가중치 재학습(train 분할만, `min_confidence` 0.60 → 0.57) | 새 kNN 축에 맞춘 가중치. 기권 기준은 SDSS·DESI 각각에서 분류된 것의 정확도 ≥ 92.5 %가 되도록 선택 | 아래 표 |
| SDSS 벤치마크의 `desi_legacy_trd.csv.gz`를 W1/W2가 있는 판(커밋 0dab259)으로 복구 | 10월 9일 preserve 워크플로가 W1/W2 없는 옛 파일로 덮어썼다(2.6.4에서 삭제). 그 뒤 SDSS 평가는 z−W1, W1−W2 색 없이 계산됐다 | — |

| test 분할 | 실행 | 기권 | 전체 정확도 | 분류된 것의 정확도 |
|---|---|---:|---:|---:|
| DESI DR1 (어두움) | 2.6.4 | 7.69 % | 85.2 % | 92.3 % |
| DESI DR1 | 등급 축 없이 재학습만(대조) | 7.48 % | 85.0 % | 91.9 % |
| DESI DR1 | 2.6.5 | **5.93 %** | **87.3 %** | **92.8 %** |
| SDSS (밝음) | 2.6.4 | 0.90 % | 97.84 % | 98.7 % |
| SDSS | 2.6.5 | 0.75 % | 97.89 % | 98.6 % |

대조 실행은 재학습만으로는 개선이 없음을 보인다. 개선은 등급 축에서 온다.

## 2.6.4 — 워크플로 정리 (PR #14)
분류 결과는 같다. GitHub Actions 운영 문제만 고쳤다.

| 변경 | 이유(겪은 문제) | 측정 |
|---|---|---|
| 데이터를 커밋하는 워크플로 17개가 공통 스크립트 `.github/scripts/push_with_retry.sh`로 push: `pull --rebase --autostash` 후 push, 실패 시 최대 6번 간격을 늘려 재시도 | 두 워크플로가 동시에 끝나면 늦은 쪽이 "cannot lock ref"/non-fast-forward로 실패했다(컨트롤러 테스트에서 재실행 필요) | — |
| `Build Catalog Truth Features`(13 jobs, 수 시간)를 수동 실행 전용으로 | `v2/Get_data/*.py`를 고칠 때마다 자동 시작돼 매번 손으로 취소했다. 벤치마크 재수집이 필요한 변경은 드물다 | — |
| 데이터 수집 워크플로 12개: 워크플로 파일 자체를 고쳐도 실행되지 않게 함(수집 스크립트 변경에만 실행). `recollect-ls-features`는 수동 전용 | 이 정리처럼 워크플로를 한꺼번에 고치면 12개가 동시에 데이터를 다시 모으게 된다 | — |
| `preserve-benchmark-catalog-features` 삭제 | 원본 아티팩트(run 36279183554)가 만료됨. 10월 9일 이 워크플로가 다시 돌아 SDSS 벤치마크 LS 특징을 W1/W2가 없는 옛 파일로 덮어썼다 | — |
| 과학 교차 검증, NGC4522 수집·테스트: `ref: main` 대신 실행한 브랜치를 checkout하고 그 브랜치로 push | 브랜치에서 실행하면 main 코드를 검증하고 결과를 main에 커밋했다(2.6.3 E35) | — |

## 2.6.3 — ATNF 없는 펄서 후보 (PR #14)
과학 교차 검증에서 ATNF를 뺀 펄서 정답 250개 중 하나도 분류하지 못했다(0 %). 밀집성 축에 ATNF 외의 판정 경로가 없었기 때문이다.

| 변경 | 이유(측정) | 측정 |
|---|---|---|
| 새 수집기 `Get_data/tgss.py`: TGSS ADR1 150 MHz (Intema et al. 2017). 연관 모형에 위치 오차 2″, 25″ 빔으로 등록 | 1.4 GHz만으로는 전파 스펙트럼 지수를 알 수 없음 | — |
| 밀집성 축 `PULSAR_CANDIDATE`: α(150 MHz → 1.4 GHz) ≤ −1.5, TGSS S_tot/S_peak ≤ 1.5, NVSS 편광률 > 5 % | Frail et al. 2018의 가파른 스펙트럼 + 점원 기준에 Han & Tian 1999의 편광 기준을 더함. 펄서 α 중앙값 −1.67 vs 일반 전파원 −0.73. 편광률 0.255 vs 0.024 | ATNF 펄서 152개(NVSS 검출) vs NVSS 대조군 2,532개: 재현율 0.316(48개), 오탐률 0.0012(3개). 은하면(|b| < 10°)에서 펄서 38 : 대조군 1 |
| "광학 대응체 없음" 기준은 쓰지 않음 | Gaia 5″ 안 이웃 비율이 펄서 52.6 %, 대조군 16.8 %. 은하면의 우연한 이웃 때문에 오히려 펄서를 떨어뜨림 | — |
| NVSS·FIRST 수집기: VizieR가 계산한 십진 `_RAJ2000/_DEJ2000` 사용, 없으면 60진 문자열 변환 | VizieR는 이 두 카탈로그의 RAJ2000을 "00 34 08.71" 같은 문자열로 준다. `pd.to_numeric`이 NaN으로 만들어 **모든 NVSS·FIRST 천체가 연관 단계 전에 버려졌다**. 전파 1.4 GHz 증거가 분류기에 한 번도 들어가지 않았던 것이다 | J0034−0721 실제 행 재현: 수정 전 TGSS만 남아 UNKNOWN, 수정 후 PULSAR_CANDIDATE |
| 과학 교차 검증 워크플로: 실행한 브랜치를 checkout하고 그 브랜치로 push | `ref: main`이 고정돼 있어 브랜치에서 실행해도 main 코드를 검증했고, 결과를 main에 커밋했다 | — |
| 교차 검증의 "family" 정답에 PULSAR → PULSAR_CANDIDATE 포함 | 후보 표지는 정확한 PULSAR와 따로 보고 | 정답 250개 중 1개 PULSAR_CANDIDATE(J0034−0721, 정확), 오분류 0. 이전 0 %. 250개 중 NVSS 검출은 23개뿐이고, 보정 표본 값으로 규칙을 통과할 펄서는 2개(J0034−0721, J0139+5814)라 상한이 약 0.8 %. J0139+5814는 2.8″ 떨어진 Gaia 이웃 천체가 선택된 것으로 보인다 |

한계: 규칙은 TGSS(150 MHz, 약 −53° 이북)와 NVSS(−40° 이북, 2.5 mJy 이상)에 모두 검출된 펄서에만 적용된다. 하늘 전체에서 펄서는 NVSS 전파원의 0.2 % 미만이므로, 오탐률 0.12 %라도 순도는 낮다. 그래서 "후보"로만 표시한다.

## 2.6.2 — 밝은 별 검증 세트 (PR #14)
2.6.0의 분광 규칙 일부는 어두운 SDSS/DESI 벤치마크로는 검증할 수 없었다. 밝은 별 정답(`benchmark/build_bright_truth.py`, `evaluate_bright.py`)을 만들어 검증했다.

| 변경 | 이유(측정) | 측정 |
|---|---|---|
| GSP-Phot [M/H] 금속 결핍 표지 제거. 분광 [Fe/H](LAMOST, GSP-Spec)만 사용 | APOGEE DR17 8,196개 대비 GSP-Phot [M/H] < −1의 정밀도 0.15, 재현율 0.14. 어느 기준값에서도 0–0.25 | GSP-Spec 0.78 / 0.89, LAMOST 0.98 / 0.88. SDSS 벤치마크에서 GSP-Phot 표지 292개 제거(분류는 동일) |
| ESP-ELS는 "Hα 방출선 별" 태그로만 사용. YSO·WR·PN 분류와 AGB 거부에는 쓰지 않음 | SIMBAD 유형과 비교: "TTauri" 2 % 일치(대부분 장주기 변광성), "HerbigStar" 30 %, "beStar" 27 %. flag ≤ 2로 제한해도 9–44 %. 2.6.0의 YSO → AGB 거부 규칙은 오히려 AGB 별을 잘못 거부했을 것 | 4,000개(Be 1,500, T Tauri 1,500, Herbig 1,000). 40–80 %가 어떤 종류든 방출선 별 |
| GSP-Spec 품질 플래그: 수집기가 0으로 채운 41자리 문자열에서 모수별 판정(`gspspec_<par>_ok`)을 저장 | VizieR가 플래그를 숫자로 줘서 앞자리 0이 빠짐(28–40자). CSV를 다시 읽을 때도 같은 일이 생김. 위치 기반 판정이 틀어짐 | 단위 테스트 |
| 광도 계급 규칙 검증(변경 없음) | — | APOGEE 대비 정확도: GSP-Spec 97.8 %(3,078), LAMOST 98.3 %(1,880), GSP-Phot 96.9 %(5,331) |
| 필드 LPV 탄소 비율 독립 확인 | LAMOST C/M 분광형이 있는 29개 | 판정한 26개 모두 정답. 탄소 비율 3.4 %(참) vs 3.8 %(예측). 은하면의 어두운 별(25.7 %)은 아직 독립 확인 못 함 |

## 2.6.1 — 종료 시 충돌 방지 (PR #13)
분류 결과는 같다.

| 변경 | 이유(재현한 오류) | 측정 |
|---|---|---|
| Gaia GSP-Spec·ESP-ELS 열을 별도 질의에서 기존 AP 질의로 합침. 열 이름은 아카이브 메타데이터로 확인 | 2.6.0 병합 후 과학 교차 검증의 펄서 조각이 보고서를 다 쓴 뒤 인터프리터 종료에서 segfault로 실패했다. TAP가 느리면 시간 초과한 질의가 데몬 스레드로 남는다. 2.6.0의 추가 질의가 이런 스레드를 늘렸다 | Gaia 질의 수는 2.5.3과 같아짐 |
| 파이프라인 CLI, 앱 작업자, 교차 검증 스크립트: 실행을 성공적으로 마치면 출력을 비우고 `os._exit`로 종료(인터프리터 정리 단계 생략). 오류는 그대로 예외로 끝남 | 첫 수정(남은 스레드가 있을 때만 `os._exit`) 뒤에도 같은 조각이 다시 segfault했다. Python 스레드가 남지 않은 상태에서도 C 확장 정리 중에 충돌한 것이다. 결과는 이전 성공 실행과 같았다(펄서 분류 0 %). 앱은 작업자 종료 코드가 0이 아니면 "Run failed"로 표시하므로, 결과를 다 쓴 뒤의 충돌이 실패로 보이면 안 된다 | 테스트 39 + 9 통과, 파이프라인 종료 코드 0 |

## 2.6.0 — 분광 분류 기준 · 비-AGB 오염 제거 (PR #12)
사용자 요청은 세 가지였다.
1. AGB가 아닌 별이 AGB로 잘못 분류되는 경우를 확인한다.
2. 분광 자료로 분류하는 데 쓸 기준 문헌을 정리한다.
3. 그 분류 기준을 구현한다.

SDSS/DESI 세부 분류 벤치마크 예측은 2.5.3과 행 단위로 같다. 벤치마크에는 분광 열을 넣지 않기 때문이다.

### AGB 오염 (요청 1)
| 변경 | 이유(찾은 문제) | 측정 |
|---|---|---|
| 좋은 시차(S/N ≥ 5, RUWE < 1.4)로 M_Ks > −1(적색 거성군보다 어두움)이면 AGB가 아님. 탄소별 중 M_G > 5는 "왜성 탄소별(dC)" `STAR:C:V` | Suh 2021 C-AGB 표에 왜성·CH 탄소별 263개가 섞여 있었다(LPV 0개, G−Ks 중앙값 2.2 vs 5.4). AGB는 적색 거성군(M_Ks = −1.61; Alves 2000)보다 밝다 | 좋은 시차의 O-AGB 중 이 선보다 어두운 별은 0개. 2.5.3 모델을 이 263개를 빼고 재적합하면 92.2 → 92.9 % |
| 필드 LPV 검증 표본(Gaia DR3 LPV, 무작위 1° 원뿔 66개, 23,969개; `build_agb_contamination.py`, `evaluate_agb_contamination.py`) | SIMBAD 유형은 대부분 Gaia LPV에서 들여온 "LP?"라 독립 정답이 될 수 없다. 그래서 Gaia 광도로 나눴다 | 적색 거성군보다 어두운 별 16개는 AGB 0개(거부 정상). 적색 거성 가지 끝(RGB tip) 위 254개는 AGB 248개 |
| **필드 LPV의 60 %가 탄소별로 나오던 문제 수정**: GCVS의 분광형 있는 LPV 6,491개(M → O형, C/R/N → C형; `build_agb_gcvs_truth.py`)를 정답에 추가하고, 포화된 WISE 등급(W3 < 3.8 등; Cutri+2012)을 가린 뒤 재적합 | Suh의 O형 AGB는 적외선으로 뽑힌 먼지 많은 별(Ks−W3 중앙값 1.93)뿐이다. 그래서 2.5.3 모델은 "먼지가 적으면 탄소별"로 배웠고, 먼지 없는 M형 거성을 탄소별로 불렀다. GCVS 별의 61 %는 W3가 포화돼 있다 | 보지 않은 절반 7,567개에서 정확도 **94.6 %**, 적용률 83 %(Suh 91.2 %, GCVS 98.3 %, C 정밀도 0.87, O 0.97). 필드 LPV 탄소 비율 60 → 25.7 %(Gaia 탄소 표지 24.4 %). 시차 좋은 RGB tip 위 별은 O형 232, C형 13 |
| Gaia C 표지 없는 ΔW + Ks−W3 모델 제거. ΔW+J−Ks(+C 표지) 모델 추가 | 이 모델은 73.8 %였고, 기권 폭을 넓히면 64 %로 오히려 떨어졌다(먼지 많은 O형과 먼지 없는 별이 겹침) | — |
| RGB tip(M_Ks = −6.2; Nikolaev & Weinberg 2000)과 적색 거성군 사이의 LPV는 "적색 거성(RGB 또는 초기 AGB)" `STAR:<M\|C>:III` | 측광으로는 RGB와 초기 AGB를 구분할 수 없다 | 필드 표본 340개가 해당 |
| 분광 log g > 3.5(왜성)나 ESP-ELS 어린 별(T Tauri, Herbig Ae/Be)이면 AGB가 아님 | 어린 별의 원반 먼지는 규산염 AGB 색을 흉내 낸다 | 단위 테스트 |

### 분광 기준 문헌 (요청 2)
- `Classifier/LITERATURE_SPECTROSCOPY.md`에 분광 자료 제품, 별·은하·퀘이사 기준, 구현 여부, 검증 결과를 정리했다.
- `v2/document`에 41편을 추가해 모두 197편이다.

### 분광 분류 기준 구현 (요청 3)
| 변경 | 근거 | 측정 (`benchmark/evaluate_spectro.py`) |
|---|---|---|
| 광도 계급: 분광 log g를 GSP-Phot log g보다 우선. 출처는 LAMOST LASP(V/164/stellar5)와 Gaia GSP-Spec(품질 플래그 0인 경우만). 경계는 Ciardi+2011 | Luo+2015, Recio-Blanco+2023, Babusiaux+2023 | LAMOST 별 388개: 시차 CMD 왜성과 219/221 일치, 시차 없는 별 152개에 계급 부여. GSP-Phot log g는 LAMOST 거성 22개 중 1개만 찾음 |
| 금속 결핍: 분광 [Fe/H] < −1이면 금속 결핍, < −2이면 극금속 결핍(Beers & Christlieb 2005). 분광값이 있으면 GSP-Phot [M/H]는 쓰지 않음 | — | GSP-Phot 금속 결핍 156개 중 LAMOST로 확인된 것은 91개 |
| Gaia ESP-ELS 방출선 별(flag ≤ 2): T Tauri·Herbig Ae/Be → `STAR:YSO`, WR → `STAR:WR`, PN → `STAR:PN`; Be·dMe는 태그 | Creevey+2023, DR3 문서 11.3.7 | 벤치마크 별은 어두워서 값이 없다. 문헌 검증치: Be 96 %, WR 229/443 |
| SDSS/LAMOST 탄소 스펙트럼을 AGB 화학형에 사용. SDSS "CarbonWD"는 DQ 백색왜성(이전에는 탄소별로 잘못 분류) | Bolton+2012, Green 2013 | — |
| 은하 방출선: SDSS 수집기가 Portsmouth 선(벤치마크 은하 100 %)과 MPA-JHU(1.6 %, Dn4000)를 가져온다. 규칙 순서는 WHAN 은퇴·수동(EW(Hα) < 3 Å) → BPT(S/N ≥ 3: Kauffmann+2003, Kewley+2001, Schawinski+2007) → [N II]/Hα 단독(Stasińska+2006) → Dn4000 ≥ 1.6. SDSS subclass가 있으면 그것이 우선 | Cid Fernandes+2010/2011, Balogh+1999 | 은하 3,333개 중 98.6 %에 활동성 부여. BPT 규칙과 Portsmouth BPT 일치 95.1 %. subclass 없는 은하 2,128개: 정지 1,667개(W2−W3 중앙값 1.92, > 3인 비율 2 %), 별생성 129개(81 %가 W2−W3 > 3) |
| WHAN만 쓰면 SDSS 별생성 은하 104개를 AGN으로 부름 → Stasińska 복합 구간(−0.4 ~ −0.2) 추가 | Stasińska+2006 | 104 → 19 |

### 기타
- **수집기:**
  - Gaia: GSP-Spec·ESP-ELS 열을 별도 질의로 가져온다. 실패해도 기존 열은 그대로이고, VizieR I/355/paramp로 대체할 수 있다.
  - LAMOST: LASP 열을 추가했다.
  - SDSS: 방출선을 추가했다. SkyServer는 80개 ID 단위로 질의한다. 400개씩 보내면 URL이 길어 404가 났다.
- **정답 생성기·워크플로:** `build_agb_contamination.py`, `build_agb_gcvs_truth.py`, `build_spectro_truth.py`.
- **앱:** YSO·WR·PN 별 색을 추가했고, 복합 은하는 AGN 색으로 표시한다.

## 2.5.3 — AGB 화학형 재보정 (PR #12)
AGB 후보의 탄소/산소 판정만 바뀐다. SDSS/DESI 세부 분류 벤치마크는 바이트 단위로 같다(AGB 게이트가 열리는 별이 없음).

| 변경 | 이유 | 측정 |
|---|---|---|
| 정답 세트 `benchmark/agb_truth/agb_chemistry_truth.csv.gz`: Suh 2021 O-AGB 5,301 + C-AGB 3,576개에 Gaia DR3·2MASS·AllWISE·Gaia LPV 측광 | 2.5.0에서 미뤄 둔 검증. CDS XMatch·Gaia 아카이브·TAPVizieR가 모두 실패해 VizieR 다중 원뿔 검색(ASU)으로 수집 | 8,877행 |
| 2.5.0의 문헌 단일 기준(ΔW ≥ 0.9, ≥ 1.7 "극단", Lian+2014 WISE 직선)을 **로지스틱 모델 3개의 연쇄**로 교체(`Classifier/agb_chemistry_model.json`, 적합 스크립트 `benchmark/fit_agb_chemistry.py`) | 문헌 기준은 이 표본(먼지에 싸인 은하계 AGB)에서 68.5 %, 75.4 %에 그침. 대부분의 분리는 Ks − W3(규산염 먼지가 W3를 밝힘: O-rich 중앙값 1.93, C-rich 1.02)에서 나오는데 문헌 기준에는 이 색이 없음 | 무작위 절반(seed 42)으로 적합, 나머지 4,417개로 평가: **정확도 92.2 %, 적용률 91.3 %**, C 정밀도 0.95 / 재현율 0.84, O 0.90 / 0.97. 모델별 95.5 % (ΔW+Ks−W3+is_cstar, 2,962), 81.0 % (ΔW+Ks−W3, 874), 90.9 % (J−Ks+WISE, 198) |
| p(C)가 0.5 ± 0.15 안이면 "AGB star (chemistry uncertain)", 코드 `STAR:?:AGB` | 애매한 별을 억지로 나누면 정밀도가 떨어짐. 분류기 전체의 기권 원칙과 같음 | 기권 383/4,417 |
| WISE만 있는 별에는 화학형을 붙이지 않음 | WISE 단독 모델 46.6 %(우연 수준) | — |
| `is_cstar` 단독(모델 입력 없는 후보)은 신뢰도 0.76으로 탄소별 | Suh 표본에서 측정한 정밀도 | 0.76 |
| "극단 탄소별" 라벨 삭제 | ΔW ≥ 1.7 경계가 이 표본에서 근거를 잃음. 먼지 정도는 신뢰도와 Ks − W3로 표시 | — |
| 규산염 먼지 기준 Ks − W3 > 1.0 유지 | 측정으로 확인: Suh O-AGB의 98.4 %가 만족 | 0.984 |

## 2.5.2 — 장시간 구동 안정성 (PR #12)
같은 입력에 대한 파이프라인 출력은 셀 단위로 동일하다. 벤치마크도 동일하다.

| 변경 | 이유(재현한 오류) | 측정 |
|---|---|---|
| 수집 모드의 원자료 폴더를 검색 위치별로 분리(`work/raw/<위치 태그>`) | 앱은 매 검색에 같은 작업 폴더를 씀. Stage 1은 폴더의 모든 CSV를 읽으므로 이전 검색 결과가 다음 결과에 섞이고 폴더가 끝없이 커짐(20° 떨어진 파일이 섞여 1184′ 밖 천체가 결과에 포함됨을 재현) | 실제 영역 검증 워크플로 통과(새 폴더 구조) |
| 검출이 없는 영역: Stage 1이 머리글을 쓰고 파이프라인은 빈 결과를 반환 | 빈 하늘, 작은 반경, 아카이브 장애 시 Stage 2가 `EmptyDataError`로 실패 | 빈 폴더에서 "0 objects" 결과 |
| 이름 해석 실패 시 버튼 복구(람다 대신 바운드 메서드 슬롯) | QRunnable의 신호 객체가 삭제된 뒤 람다 슬롯으로 가는 큐 호출이 버려져 "Set" 버튼이 영구 비활성화(20/20 재현) | — |
| 실행마다 만든 QProcess를 종료 시 삭제, 시작 실패 시 실행 종료 처리, 출력 줄 단위 버퍼링 | 장시간 사용 시 QProcess 객체 누적. 시작 실패 시 "Running…"에 멈춤. 줄·UTF-8이 잘려 진행률 누락 | — |
| 필터 프록시: 새 결과의 열 캐시를 먼저 갱신, 값이 바뀔 때만 다시 필터링 | 더 큰 결과를 불러올 때 이전 캐시로 IndexError. 검색창 한 글자마다 전체 필터링 4번 | — |
| 수집기 개수 1회 캐시(`sys.path`가 실행마다 늘던 문제), 읽을 수 없는 결과 파일 경고, 빈 결과 시 개수 표시 갱신 | 누수·예외 처리 | — |
| Qt 종료 충돌 수정: 테스트가 부모 없는 위젯을 삭제하고 세션 정리 fixture 추가, 앱은 QApplication 종료 전에 창 삭제 | 모든 테스트 통과 뒤 인터프리터 종료 단계에서 segfault/bus error(main 2.4.1에서도 발생) | 앱 테스트 12회 연속 실행: 충돌 10/12 → 0/12 |
| 10 이상의 분광 아형("M10", "Y10") 거부 | 글자 목록 범위를 넘는 IndexError 가능 | — |

## 2.5.1 — 인용 문헌 모음 (PR #12)
분류 결과는 같다(문서만 추가).

| 변경 | 이유 | 측정 |
|---|---|---|
| `v2/document/`: `README.md`(구성, 추가 규칙), `PAPERS.md`(분야별 표: 인용·학술지·bibcode·사용처·용도), `papers.csv` | 사용자 요청: 지금까지 쓴 논문을 종류별 목록으로 정리. 코드 주석·`LITERATURE*.md`·규칙표에 흩어진 인용을 한곳에서 확인 | 156편, 11개 분야(측성·Gaia 20, 탐사 22, 별 25, 은하 23, 퀘이사 14 등) |
| 학술지·bibcode는 **저장소에 적힌 경우만** 기록하고, 모호한 인용은 "(저장소 표기 그대로)"로 표시해 끝에 목록화 | 추측으로 서지를 채우면 근거 추적이 오히려 틀어짐 | 확인 필요 8건. 예: García-Zamora 2023이 두 학술지로 인용됨, ASAS-SN 초신성 목록이 두 논문으로 연결됨 |

## 2.5.0 — AGB 화학형 세부 분류 (PR #12)
| 변경 | 이유 | 측정 |
|---|---|---|
| `subclass.agb_chemistry()`: 탄소별(C-rich AGB), O-rich AGB(먼지가 있으면 "규산염 먼지"), S형 별, 극단(먼지에 싸인) 탄소별 | 사용자 요청: 탄소별과 규산염(O-rich) AGB 별은 AGB 별을 찾는 좋은 지표. 세 번째 드레지업 진행 정도를 보여 줌 | 단위 테스트 7개 사례 통과. 기존 세부 분류 벤치마크 결과는 바이트 단위로 동일(SDSS/DESI 별에는 AGB 게이트가 열리지 않음) |
| 근거 순서: SIMBAD 분광형·유형 → Suh 2021 목록 → Gaia DR3 LPV `is_cstar` → (AGB 후보만) Gaia–2MASS Wesenheit 차 ΔW ≥ 0.9(Lebzelter+2018; 은하계 경계 Mowlavi+2019, Abia+2020) → (Gaia/2MASS 없으면) AllWISE 직선(Lian+2014) | 분광·목록이 측광보다 직접적인 증거 | — |
| 측광 기준은 **AGB 후보에만** 적용(LPV/Mira 변광성, AGB 물리 축, SIMBAD C*/S*/Mi*/LP*/OH*/pA*) | 일반 별에서 같은 색은 의미가 없음: SDSS 벤치마크 별 중 J−Ks ≥ 1인 257개의 200개가 ΔW ≥ 0.9, L 왜성은 ΔW ≈ 3 | 게이트 없이 ΔW만 쓰면 오분류가 대량 발생함을 확인 |
| 앱 아이콘: 탄소별(빨강)·S형 색, AGB는 거성 크기, 범례 추가 | 새 세부 분류를 지도에서 구분 | — |
| 정답 세트 생성기 `benchmark/build_agb_chemistry_truth.py`와 워크플로 | 임계값을 Suh 2021 O-AGB(5,301)·C-AGB(3,576)로 검증·재보정하기 위함 | 검증 결과와 재보정은 2.5.3 참고(문헌 기준은 68.5 %/75.4 %로 교체됨) |

## 2.4.1 — 버전별 변경 이력 (PR #11)
분류 코드는 바뀌지 않았다(결과 동일).

| 변경 | 이유 |
|---|---|
| `v2/CHANGELOG.md`, `v2/VERSION`, CLAUDE.md 작업 규칙 7 | 사용자 요청: 보고서를 패치 버전별로 변경 사항과 이유를 적어 작성. 과거 이력(2.0.0–2.4.0)은 병합된 PR #3–#10에서 재구성 |
| 앱 제목 표시줄에 버전 표시(`app_paths.version()`) | 사용자가 실행 중인 앱의 버전을 확인할 수 있게 함 |
| 코드 단순화(in-memory 파이프라인, 공용 도우미, 서식 정리) 시도 후 되돌림 | 사용자 요청으로 중단. 되돌림 커밋으로 원래 코드와 동일하게 복원했으며, 병합 내용에는 포함되지 않음 |

## 2.4.0 — 단위 통일 · from paper · Gaia 운동 · 미분류 이유 (PR #10)
| 변경 | 이유 | 측정 |
|---|---|---|
| `Preprocess/units.py`: 같은 양을 표준 단위(`std_*` 열)로 추가. 대상: AB 등급, E(B−V), 전파 mJy와 1.4 GHz 환산값, 분광 z와 그 출처 | 카탈로그마다 nanomaggy/Vega/AB, mJy/Jy, z/cz가 달라 규칙마다 따로 변환하고 있었음. 원래 열은 그대로 두어 기존 결과를 보존 | LS−PS1(별) g/r/z: 0.003/−0.059/−0.030 mag. 실제 영역 W1/W2 LS−AllWISE: +0.03/+0.04 (245/+43), +0.002/+0.008 (COSMOS) |
| 결측값 표지(PS1 −999, SDSS −9999) 제거 | 첫 구현이 −999를 등급으로 복사함(진단 로그에서 발견) | 세부 분류: WISE 별 생성 라벨 1개 제거, 그 규칙의 정밀도 0.893 → 0.897 |
| Gaia 시차·고유운동 10σ 이상 → STAR | 은하와 퀘이사는 측정 가능한 운동이 없음(Lindegren+2021). 그런데 1020σ로 움직이는 별도 다른 증거와 충돌해 UNKNOWN이 되고 있었음 | SDSS test: 미분류율 2.56 → 2.21 %, 정확도 0.9372 → 0.9402. DESI faint: 7.92 → 7.80 %, 0.8488 → 0.8503. 바뀐 30개 중 28개가 정답 |
| `Classifier/literature.py`: UNKNOWN 천체에 `from paper: <분류>`와 논문 출처 표시. 앱에 ADS 링크 | 사용자 요청. 주 분류는 바꾸지 않아 분류기 정확도와 문헌 라벨을 섞지 않음 | COSMOS: SIMBAD 6942개 모두 논문 정보 수집, FROM_PAPER 330개 |
| `Classifier/unknown_reason.py`: UNKNOWN마다 이유 표시 | 진단해 보니 미분류의 대부분이 탐사 한계 근처의 단일 검출. 기준을 낮추면 정확도만 잃으므로, 분류 대신 이유를 보여줌 | COSMOS 677개 중 문헌만 211, PS1 1~2개 대역 153, LS S/N<10 88, 확률 겹침 183 |

## 2.3.0 — 세부 분류 속성 확장 (PR #9)
| 변경 | 이유 | 측정 |
|---|---|---|
| 별 속성 추가: 운동학 집단(얇은/두꺼운 원반, 헤일로), 준왜성, 쌍성, 변광, 근거리, 고유운동, 적색거성 덩어리, 적외선 초과, X선, 금속 결핍 | 사용자 요청("세부 분류 확대"). 서로 독립인 성질이라 주 분류 하나에 넣지 않고 태그로 분리 | 금속량 [M/H]: 얇은 원반 −0.52 → 두꺼운 원반 −0.69 → 헤일로 −1.35 (물리적으로 일관) |
| 은하 속성 추가: 녹색 계곡, AGN 1/2형, 왜소/밝은 은하, 환경, 경사(edge-on/face-on), 분광 z | 같음 | 은하 활동 정확도 0.79로 유지 |
| 퀘이사 속성 추가: 퀘이사/세이퍼트 광도, 블레이자, 가린 퀘이사, z ≥ 5 | 같음 | 분광 퀘이사의 87–93 %가 퀘이사 광도 |
| 광도 계산에는 분광 z만 사용, M_B > −10은 거부 | SIMBAD z(측광 z 포함) 때문에 M_B ≈ −5인 불가능한 "왜소은하" 30개가 생김 | 수정 후 비물리적 라벨 0개 |
| CLAUDE.md 규칙 6(보고서에 설계 이유) | 사용자 요청 | — |

## 2.2.0 — 큰 은하 통합 · 세부 분류기 · 하늘 지도 (PR #8)
| 변경 | 이유 | 측정 |
|---|---|---|
| `host_groups.py`: SGA 은하 타원 안의 조각(HII 영역, 핵 스펙트럼, 문헌 항목)을 은하 하나로 묶음 | 큰 은하 하나가 수십 개 천체로 보였음. 분류가 끝난 뒤에 묶어 기존 분류 결과는 그대로 둠 | NGC 4522: 88개 항목 → 상위 10개 |
| `Classifier/subclass.py`: 문헌 규칙 기반 세부 분류기 추가. 별: 분광형·광도 계급. 은하: 활동성·광도 분포. 퀘이사: 전파 세기·z | 세부 클래스는 정답 라벨이 부족해 학습 대신 문헌 규칙을 사용. 판정 근거를 그대로 보여줄 수 있음 | 별 분광형 ±1 등급 일치 94 %. 은하 활동 커버리지 42 %, 정확도 79 % |
| 앱: 천체 종류별 아이콘, 하늘 지도 확대·이동 | 사용자 요청 | — |
| Gaia VizieR 대체 경로의 소광 누락 수정. pandas 3에서 필터 오류 수정 | 오류 | — |

## 2.1.1 — 검색 영역 · 실제 이름 (PR #7)
| 변경 | 이유 | 측정 |
|---|---|---|
| 앱 검색 영역: 이름 또는 좌표(10진·60진), 반경 단위 선택, 지도에서 중심 지정 | 사용자 요청 | — |
| `designations.py`: 카탈로그 실제 이름 사용(SIMBAD > NED > SGA > Gaia …) | 실행마다 바뀌는 내부 번호(OBJ…)는 사용자에게 의미가 없음 | — |
| Stage 5: 분광 분류는 큰 은하 내부 판정의 예외로 둠 | 원자료 갱신 뒤 NGC 4522 핵 스펙트럼이 UNKNOWN으로 가려져 테스트가 실패함 | 벤치마크 결과가 바이트 단위로 동일 |

## 2.1.0 — 분류기 개선 · 첫 standalone 앱 (PR #6)
| 변경 | 이유 | 측정 |
|---|---|---|
| 코드 리뷰 버그 수정, 규칙↔카탈로그 열 명시 매핑, 04단계·축 벡터화 | 같은 이름의 열이 카탈로그끼리 섞이는 오류와 느린 행 단위 처리 | — |
| 백색왜성 HR 궤적 기준 개정(Gentile Fusillo+2021), 점광원 증거 → STAR 또는 QSO, LS 형태 규칙 | 문헌 기준으로 교체. 점광원 형태는 별과 퀘이사를 구분하지 못함 | — |
| 색 공간 kNN(Ball+2006), 결측 특징 보강으로 융합 가중치 재학습 | 어두운 은하가 STAR로 오분류됨 | DESI 실제 영역 정확도 73.4 → 96.1 % |
| 연관: 베이즈 사후확률(Budavári & Szalay 2008), DESI TARGETID → LS 연결 | 실제 영역에서 대응 실패로 커버리지 손실 | COSMOS 98.5 %, 35/−5 97.6 % |
| 수집기 시간 예산, Gaia VizieR 대체 경로, 재시도 | 서비스 장애 시 전체가 멈춤 | 영역당 수집 약 130 s → 45–50 s |
| PySide6 standalone 앱(사용자 허락 후 시작) | 규칙 5 | — |

## 2.0.2 / 2.0.1 / 2.0.0 (PR #3–#5 및 그 이전)
- 2.0.2 (#5): Gaia SOS 검증 질의를 진실 계열별 한 표로 줄임 → 공개 서비스 호출 2/3 감소, 결과 동일.
- 2.0.1 (#3, #4): 검증된 물리 상태가 없는 별 증거는 기권. Gaia SOS 변광 세부형(RR Lyrae, 세페이드, 장주기 변광성) 추가.
- 2.0.0: v2 파이프라인 기준선.
  - 데이터 수집(`Get_data`), 전처리 1–5단계(연관·통합·특징·증거·우도), 다축 분류기(`Classifier`).
  - 진실 세트 기반 검증 하네스.
