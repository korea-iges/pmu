# PMU 펌웨어 업그레이드 파일

- 이 디렉터리에는 업그레이드에 사용하는 펌웨어 파일만 보관

## 디렉터리

- `app/[버전]/`: PMU 앱 업그레이드 파일
- `bootloader/[버전]/`: 부트로더 업그레이드 파일
- `PMUtool/[버전]/`: PMU 설정·관리 도구 exe
- `PMUsetup/[버전]/`: PMUsetup·PMUsetupAI 앱 업데이트 파일 (Windows exe + Android apk 쌍, 앱이 이 경로로 새 버전 조회)
  - 파일명 접두사로 제품 구분: `PMUsetup_<버전>_...` (AI 없음), `PMUsetupAI_<버전>_...` (AI 포함)
  - 앱 업데이트는 AI 유무와 관계없이 이 폴더의 가장 높은 버전으로 교체. 같은 버전에 두 제품 파일이 모두 있으면 설치된 앱과 같은 제품 파일을 받음
  - `sync_version.py` 는 두 제품 중 가장 높은 버전만 올림
- `PMUFactoryTool/[버전]/`: 생산 도구 exe
- `docs/privacy/`: PMUsetup 개인정보처리방침 웹페이지 (GitHub Pages 게시, 스토어 등록정보에 주소 입력. 주소가 바뀌지 않도록 폴더 이름 유지)
