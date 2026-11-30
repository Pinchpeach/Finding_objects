# 예측 (측정 전에 씀): 고친 `T(O)` 규칙으로 다시 센 연관 지표 (2.62.10 검토 뒤의 재측정)

**상황**: 28f의 모든 값은 옛 `T(O)`(해상 행에 정답 id가 없는 객체는 **앵커 위치**에서 가장 가까운 정답 원천 0.6″)로 쟀다. 검토 세션이 이것이 앵커에 의존함을 찾았고, 고친 규칙(`measure_association.py`, 2.62.10)은 구성원 하나를 고정 규칙으로 고른다: **해상 행이 먼저, 그다음 PSF가 좁은 순 2MASS → GALEX → AllWISE, 같으면 detection id 순**. 같은 1단계 출력(`ro26`의 7개 변형, `ok26`의 순서 키·eeMaj 변형 7개) 위에서 고친 `measure_association.py`로 다시 잰다. 아직 새 요약을 열지 않았다. 옛 값은 이미 알고 있다(맹검 아님): `floored` AllWISE right_object −179 / displaced +173 / unidentified +256 / shared +31; 2.61.0 순서 `file` 대 기본값 right_object −31 / shared +409; `same_nearest` AllWISE right_object −1 / shared −58, GALEX +32 / displaced −32; `allwise` eeMaj −21.

**기제**: 옛 규칙은 `T(O)`를 앵커의 위치에서 찾았다. 앵커가 같은 객체의 어느 행이냐에 따라 값이 달라지는 것은 (a) 해상 행이 **없는** 객체(저해상도 행만: AllWISE·GALEX·2MASS)와 (b) 해상 행은 있으나 **정답에 안 닿는** 객체다. 고친 규칙에서 (a)는 앵커와 무관해지고, (b)는 해상 행의 위치(안 닿음 → `T` 비어 있음)로 고정된다. 그러므로 **앵커를 바꾸는 변형일수록 옛 값과 많이 달라진다**. 앵커를 안 바꾸고 안 붙던 행을 붙이는 `same`/`nearest`는 거의 안 달라진다. 변형이 아닌 **기본값의 절대값**도 바뀐다: (b) 객체에서 앵커가 AllWISE이던 것이 AllWISE 위치로 정답을 찾던 것이 이제 해상 행 위치로 못 찾는다.

| # | 예측 | 틀리는 조건 |
|---|---|---|
| M1 | **`floored`**: AllWISE Δunidentified는 +256에서 \|Δ\| ≤ 60으로, Δdisplaced는 +173에서 \|Δ\| ≤ 60으로, Δright_object는 −179에서 [−80, +80]으로 줄어든다(구간이 0을 포함하거나 훨씬 좁다). 이유: 단독 AllWISE·GALEX 객체에서 앵커가 AllWISE → GALEX로 바뀐 것이 옛 변화의 주성분이었다 | 어느 하나라도 옛 값의 절반을 넘게 남음 |
| M2 | `floored` AllWISE의 Δcorrect(+2,233)와 Δalone_identified(−2,412)는 거의 그대로다(±10 %): 이 이동은 붙음/앵커 재라벨이고 `T`가 아니라 구성원 쪽 | ±10 % 밖 |
| M3 | **`file`/`position` 대 기본값**: Δshared는 +409 → 300 이상으로 남는다(조각 줄이기는 광학 행의 일), Δright_object는 −31에서 ±25 안 | Δshared < 300 또는 부호가 바뀜 |
| M4 | **`same_nearest`**: AllWISE Δright_object는 −1 ± 6(확인 17: 0 ± 4), Δshared는 −58 ± 15; GALEX Δright_object는 +32 ± 10, Δdisplaced −32 ± 10 | 범위 밖 |
| M5 | **`allwise`(eeMaj)**: Δright_object는 −21의 ±20 안(부호 −/0), 우연 연결률 Δshifted_any_pct = +0.63 그대로(`T`와 무관) | 범위 밖 |
| M6 | **우연 연결률 `shifted_any_pct`의 모든 변형 값은 옛 값과 소수 둘째 자리까지 같다**(이 지표는 `T`를 안 쓴다) | 한 값이라도 다름 |
| M7 | **기본값의 절대값**: AllWISE `unidentified`는 1,321에서 늘고(+30 ~ +600), `right_object`는 10,023에서 줄고(−600 ~ −30); GALEX는 ±100 안 | 반대 방향 |
| M8 | 옛 28f의 결론 중 **살아남는 것**: `same,nearest`의 AllWISE 이득은 조각 합침(shared −58 ± 15, right_object 0 ± 6), 2.61.0 순서의 이득은 조각 줄이기(shared +300 이상) | 둘 중 하나가 사라짐 |
| M9 | **뒤집히는 것**: `floored`는 AllWISE에서 `right_object` −179가 아니라 0에 가깝다(M1). 그러면 "floored는 연관을 나쁘게 한다"는 28f의 결론은 **지표의 앵커 의존에서 나온 인공물**이다 | −100 이하로 남으면 인공물이 아님 |

판정 방식: 숫자를 연 뒤 이 표를 그대로 두고 보고서에서 맞음/틀림을 적는다.
