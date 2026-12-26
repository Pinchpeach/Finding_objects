# 작업 보고서 2026-12-26: 데스크톱 앱 빌드가 멈추던 원인과 고침

## 1. 무슨 일이 있었나
2.73.0 시험용 앱 빌드(배포 없음, Actions 실행 51939101399, main `ba37a323`)가 Linux와 Windows에서 "Build" 단계에 실패했다. macOS는 시작 전이었고 같은 단계에서 실패할 것이라 실행을 멈췄다. 앱 코드와는 관련이 없다.

## 2. 원인
- 2.69.1에서 컴파일 모듈의 시험을 세 운영체제에서 돌리려고 "Build" 앞에 `pip install pytest` 단계를 넣었다(`8d7a3950`).
- astropy의 `visualization/wcsaxes/__init__.py`는 불러올 때 `pytest`가 있으면 `pytest.importorskip("matplotlib")`를 부른다. `matplotlib`이 없으면 pytest의 `Skipped`가 난다.
- `Skipped`는 `Exception`이 아니라 `BaseException`의 하위라, 모듈을 하나씩 불러 보는 PyInstaller의 `collect_submodules`가 넘기지 못하고 빌드가 멈춘다.
- 앱 빌드는 2.65.1부터 수동으로만 돈다. 2.69.1 뒤의 첫 빌드가 이번이어서 지금까지 드러나지 않았다.

확인: 같은 소스, 같은 패키지 판의 Python 3.11 환경 두 개에서 앱을 묶었다. `pytest`가 있으면 같은 오류로 멈추고, 없으면 끝까지 묶이며 `smoke_test.py`도 통과한다(86개 천체가 원본 실행과 같음, 표시 확인 53개 선과 5개 색이 같음).

## 3. 고친 것
- `.github/workflows/build-app.yml`: 컴파일 모듈의 시험을 "Build"와 "Smoke test" 뒤로 옮겼다. 압축과 올리기보다는 앞이라, 시험에 실패한 빌드는 여전히 올라가지 않는다.
- `test_build_app_triggers.py`: 시험 2개를 더했다. "Build" 앞의 어떤 단계도 `pytest`를 설치하지 않는지, 확인을 모두 지난 뒤에만 올리는지 본다. 첫째 시험은 고치기 전 순서에서 실패한다.

## 4. 왜 이렇게 고쳤나
- **순서만 바꿨다.** 묶는 환경에는 앱이 쓰는 것만 있어야 한다. 시험 도구를 넣었다 지우는 방법은 지워지지 않은 의존 패키지가 남을 수 있다.
- **버린 대안**: `matplotlib`을 함께 설치하기(앱이 쓰지 않는 큰 패키지이고, spec이 제외하는 것이다), 시험만 따로 가상환경에서 돌리기(컴파일 모듈을 두 번 설치해야 한다), astropy의 모듈을 spec에서 빼기(예외는 spec이 아니라 PyInstaller의 astropy 훅에서 난다).
- **대가**: 컴파일 모듈의 시험이 실패하면 앱을 묶은 뒤에야 알게 된다.
