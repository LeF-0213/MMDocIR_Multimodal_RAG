# 컨테이너를 다시 시작하면 apt로 설치한 시스템 라이브러리가 사라짐

- ID: E-03
- 상태: 미해결. 재시작할 때마다 다시 설치한다.
- 관련 실행: 2026-11-11 컨테이너 재시작 뒤의 모든 실행
- 출처: `docs/parsing_log/PARSING_ROOT_CAUSES.md` 1·6·8절(커밋 `1655543`)과 루트 README 실행 준비 절을 옮겨 다시 구성했다.

## 1. 문제가 어디서 보였나

2026-11-11 컨테이너가 다시 시작된 직후([컨테이너 종료](2026-11-11_container-termination.md)) `ldconfig -p`에서
`libGL.so.1`이 0건이었다. 2026-11-08에 설치한 시스템 라이브러리가 없어진 것이다. 이 라이브러리가 없으면
`import cv2`가 실패한다(2026-11-08 처음 설치할 때 확인).

## 2. 원인을 어떻게 찾았나 (사실)

- Coder는 워크스페이스를 시작할 때마다 같은 이미지(`workspace-base@sha256:fc0b37e1…`)에서 새 Docker 컨테이너를 만든다
  (빌드 #9·#11 기록).
- 홈 폴더(저장소·`.venv`·모델)는 남는다. 하지만 `sudo apt-get`으로 설치한 `libgl1`·`libglib2.0-0t64`는 이전 컨테이너의
  쓰기 계층에 있었으므로 함께 사라진다.
- 다시 설치하자 `cv2` 4.10.0을 불러왔다.

## 3. 왜 이 해결책을 골랐나

- 당시 후보(원인 조사 8절): 이미지나 시작 스크립트에 시스템 패키지를 넣는다. Coder 템플릿 관리자 권한이 필요하다.
- 현재: 권한이 없어 미적용. 재시작할 때마다 `sudo apt-get install libgl1 libglib2.0-0t64`로 다시 설치한다(루트 README 실행 준비).

## 4. 결과

미적용.

## 5. 남은 문제와 다음 단계

- Coder 템플릿 관리자에게 이미지·시작 스크립트에 두 패키지를 넣도록 요청해야 한다.

후속(2026-11-13): 원인을 더 구체적으로 확인했다(사실, `findmnt`와 `sudo -n` 결과).
- 루트 파일 시스템은 컨테이너마다 새로 만들어지는 overlay이고, 홈 폴더만 호스트 볼륨(`/data/coder/workspaces/…/home`)에 연결돼 남는다.
  `apt`로 설치한 파일은 루트 쪽에 들어가므로 재시작하면 사라진다. 비밀번호 없는 `sudo`는 동작한다.
- 템플릿 권한 없이 할 수 있는 대응 후보: `apt-get download`와 `dpkg -x`로 패키지를 홈 폴더 아래에 풀고 가상환경의 `LD_LIBRARY_PATH`로 연결한다.
  2026-11-12에 그림 검사 도구(헤드리스 브라우저)의 시스템 라이브러리를 이 방식으로 scratchpad에 풀어 실행했다. 홈 폴더에 두면 재시작해도 남는다(미적용).

후속(2026-11-16): 홈 폴더 방식을 적용했다. 재시작 뒤에도 남는지는 아직 확인하지 않았다.
- 2026-11-15에 다시 `libGL.so.1`이 없어 `import cv2`가 실패했다. 이번에는 `apt-get`도 동작하지 않았다.
  `/proc/sys/crypto/fips_enabled`를 읽으면 `Transport endpoint is not connected`가 나오고(sysbox가 연결한 `/proc/sys` FUSE가 끊김),
  apt의 libgcrypt가 이 파일을 읽다 멈춘다(사실, 같은 명령으로 확인).
- 대응: Ubuntu noble 저장소 색인(`Packages.gz`)에서 필요한 .deb의 경로와 SHA-256을 찾아 받고, 해시를 맞춘 뒤 `dpkg -x`로
  `~/.local/syslibs/`에 풀었다. 받은 패키지는 `libgl1`, `libglvnd0`, `libglx0`, `libx11-6`, `libx11-data`, `libxcb1`, `libxau6`,
  `libxdmcp6`, `libglib2.0-0t64`다. 실행할 때 `LD_LIBRARY_PATH=$HOME/.local/syslibs/usr/lib/x86_64-linux-gnu`를 준다(루트 README 실행 준비).
- 결과: 이 설정으로 VL·Structure 27페이지 재파싱(2026-11-15~16)과 재인식·표 재분할이 끝났다.
- 같은 원인으로 루트 쪽에 설치했던 GitHub CLI(`gh`)도 사라졌다. 공식 릴리스 2.62.0을 체크섬 확인 뒤 `~/.local/bin/gh`에 두었다.
- 남은 문제: 컨테이너를 다시 시작한 뒤 이 라이브러리와 `gh`가 그대로 동작하는지 확인해야 한다. 이미지에 넣는 근본 대응은 여전히 템플릿 권한이 필요하다.
