# SPDX-License-Identifier: NOASSERTION
"""부트로더·PMU 릴리스 산출물 중 현재(최신) 버전만 Release 에 모은다."""

from __future__ import annotations

import argparse
import filecmp
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent      # 이 스크립트는 <루트>/Release 에 있음
BOOTLOADER_RELEASE = REPO_ROOT / "ges_bootloader_STM32F405" / "Release"
APP_RELEASE = REPO_ROOT / "PMU" / "Release"
VERSION_PATTERN = re.compile(r"^\d+(?:\.\d+)+$")


@dataclass(frozen=True)
class ToolRelease:
    """exe 도구 하나의 릴리스 설정 (tools/build.py 산출물 위치와 복사 대상)."""

    name: str                   # Release 아래 폴더명이자 출력 문구
    project: str                # 저장소 루트 아래 프로젝트 폴더
    exes: tuple[str, ...]       # 복사 대상 exe (첫 번째는 필수, 나머지는 만들어져 있을 때만)
    version_rel: str = "out/work/build_version.txt"     # 프로젝트 기준 빌드 버전 파일 위치

    @property
    def dist(self) -> Path:
        """build.py 가 exe 를 만드는 폴더."""
        return REPO_ROOT / self.project / "out" / "dist"

    @property
    def version_file(self) -> Path:
        """build.py 가 쓴 이번 빌드 버전 파일."""
        return REPO_ROOT / self.project / self.version_rel

    @property
    def target(self) -> Path:
        """버전 폴더를 모으는 곳."""
        return SCRIPT_DIR / self.name


TOOLS = (
    ToolRelease("PMUFactoryTool", "PMUFactoryTool", ("PMUFactoryTool", "PMUFactoryTool_cli")),  # CLI 는 --cli 빌드 때만
    ToolRelease("PMUtool", "PMUtool", ("PMUtool",), "out/build_version.txt"),   # 시험·보정 도구 (build_exe.py 가 out/ 에 기록)
)


# PMUsetup 은 빌드가 PMUsetup/dist/<버전>/ 폴더에 4종을 만든다 (파일명 접두사 = 제품 이름). PMUsetupAI 는 제외.
#  - 배포(GitHub 수동 배포, 앱 자체 업데이트 대상): exe + apk -> Release/PMUsetup/<버전>/ (GitHub 저장소에 올리는 폴더)
#    두 제품이 같은 폴더를 쓴다. 앱 업데이트는 제품 구분 없이 그 폴더의 가장 높은 버전으로 교체하므로 가장 높은 버전만 올린다
#  - 보관(스토어 제출본): aab(Play) + msix(Microsoft Store) -> <루트>/store/PMUsetup/<버전>/ (저장소 밖, 앱 업데이트가 보지 않음)
SETUP_PRODUCTS = ("PMUsetup",)      # 프로젝트 폴더이자 파일명 접두사
SETUP_FILES = ("{product}_{version}_windows-x64.exe", "{product}_{version}_android.apk")
SETUP_STORE_FILES = ("{product}_{version}_play.aab", "{product}_{version}_store.msix")
SETUP_TARGET = SCRIPT_DIR / "PMUsetup"
SETUP_ARCHIVE = SCRIPT_DIR.parent / "store" / "PMUsetup"


def setup_dist(product: str) -> Path:
    """제품의 릴리스 빌드 산출 폴더 (<제품>/dist)."""
    return REPO_ROOT / product / "dist"


def is_stale(source: Path, destination: Path) -> bool:
    """대상에 파일이 없거나 내용이 다르면 True (같은 버전이라도 다시 빌드한 파일은 덮어쓴다)."""
    return not destination.is_file() or not filecmp.cmp(source, destination, shallow=False)


def version_key(version: str) -> tuple[int, ...]:
    """버전 문자열을 숫자 튜플로 변환한다."""
    return tuple(int(part) for part in version.split("."))


def version_directories(root: Path) -> list[Path]:
    """릴리스 루트에서 숫자 점 표기 버전 폴더만 반환한다."""
    if not root.is_dir():
        raise FileNotFoundError(f"릴리스 폴더가 없습니다: {root}")
    return sorted(
        (path for path in root.iterdir() if path.is_dir() and VERSION_PATTERN.fullmatch(path.name)),
        key=lambda path: version_key(path.name),
    )


def existing_versions(root: Path) -> list[str]:
    """패키지 대상 폴더에 이미 등록된 버전을 반환한다."""
    if not root.exists():
        return []
    return [path.name for path in version_directories(root)]


def tool_build_version(tool: ToolRelease) -> str:
    """tools/build.py 가 기록한 이번 빌드 버전(예: 0.10.0.90)을 읽는다. 없거나 형식이 다르면 빈 문자열."""
    try:
        text = tool.version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return text if VERSION_PATTERN.fullmatch(text) else ""


def copy_changed(pairs: list[tuple[Path, Path]], version: str, same_version: bool, dry_run: bool) -> str:
    """(원본, 대상) 쌍 중 새 버전이면 전부, 같은 버전이면 내용이 다른 것만 복사하고 결과 문구를 돌려준다."""
    todo = [(src, dst) for src, dst in pairs if not same_version or is_stale(src, dst)]
    if not todo:
        return "새 버전 없음 (같은 버전, 변경 없음)"
    if not dry_run:
        for src, dst in todo:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return f"{version} (같은 버전 갱신: {', '.join(dst.name for _, dst in todo)})" if same_version else version


def sync_tool(tool: ToolRelease, dry_run: bool) -> str:
    """빌드한 exe 를 새 버전이거나 같은 버전에서 내용이 바뀌었을 때 [도구명]/[버전]/ 으로 복사하고 결과 문구를 돌려준다.

    첫 번째 exe 는 필수, 나머지(CLI 등)는 만들어져 있을 때만 복사한다.
    버전은 build.py 가 기록한 값이며, 기존 최신 버전보다 낮거나 exe 가 없으면 건너뛴다. 같은 버전은 내용이 다른 파일만 덮어쓴다.
    """
    exes = [name for name in tool.exes if (tool.dist / f"{name}.exe").is_file()]
    if tool.exes[0] not in exes:
        return f"exe 없음 (먼저 {tool.project}/tools/build.py 실행): {tool.dist / (tool.exes[0] + '.exe')}"
    version = tool_build_version(tool)
    if not version:
        return f"빌드 버전을 읽지 못함 (build.py 를 다시 실행): {tool.version_file}"
    newest = max((version_key(item) for item in existing_versions(tool.target)), default=())
    if newest and version_key(version) < newest:
        return "새 버전 없음"
    destination = tool.target / version
    pairs = [(tool.dist / f"{name}.exe", destination / f"{name}_{version}.exe") for name in exes]
    return copy_changed(pairs, version, newest and version_key(version) == newest, dry_run)


def setup_latest(product: str) -> tuple[str, str]:
    """제품의 dist 최신 버전과 사유를 (버전, 사유) 로 돌려준다. 버전이 빈 문자열이면 사유가 건너뛴 이유.

    dist 는 가장 높은 버전만 대상 (이전 빌드 잔재는 무시).
    """
    dist = setup_dist(product)
    if not dist.is_dir():
        return "", f"dist 없음 (먼저 {product} 빌드 실행)"
    dirs = version_directories(dist)
    if not dirs:
        return "", "빌드된 버전 폴더 없음"
    return dirs[-1].name, ""


def sync_setup(dry_run: bool) -> str:
    """PMUsetup 의 dist 최신 버전 파일을 Release/PMUsetup/[버전]/ 으로 복사하고 결과 문구를 돌려준다.

    앱 업데이트 확인은 AI 있음·없음 구분 없이 이 폴더의 가장 높은 버전으로 교체하고, 그 폴더에 현재 플랫폼용 파일이
    없으면 업데이트를 제공하지 않는다. 따라서 다음 규칙으로 올린다.
    - 제품별로 Windows·Android 파일이 모두 있을 때만 후보 (둘 다 필요)
    - 기존 최신 버전과 후보 중 가장 높은 버전만 올린다. 그보다 낮은 제품 빌드는 건너뜀 (앱이 어차피 가장 높은 버전만 봄)
    - 같은 버전을 두 제품이 모두 만들었으면 같은 폴더에 둘 다 올림 (앱은 같은 제품 파일을 우선 받음)
    - 같은 버전이 이미 올라가 있으면 내용이 다른 파일만 덮어쓴다
    """
    notes: list[str] = []
    ready: dict[str, str] = {}          # 제품 -> 올릴 수 있는 최신 버전
    for product in SETUP_PRODUCTS:
        latest, reason = setup_latest(product)
        if not latest:
            notes.append(f"{product}: {reason}")
            continue
        missing = [name.format(product=product, version=latest) for name in SETUP_FILES
                   if not (setup_dist(product) / latest / name.format(product=product, version=latest)).is_file()]
        if missing:
            notes.append(f"{product}: {latest} 파일 부족 (둘 다 필요): {', '.join(missing)}")
            continue
        ready[product] = latest
    newest = max((version_key(item) for item in existing_versions(SETUP_TARGET)), default=())
    top = max([newest, *(version_key(v) for v in ready.values())], default=())     # 이번에 올릴 가장 높은 버전
    for product, latest in ready.items():
        if version_key(latest) < top:
            notes.append(f"{product}: 새 버전 없음 ({'.'.join(map(str, top))} 이 더 높음)")
            continue
        pairs = [(setup_dist(product) / latest / name.format(product=product, version=latest),
                  SETUP_TARGET / latest / name.format(product=product, version=latest)) for name in SETUP_FILES]
        notes.append(f"{product}: {copy_changed(pairs, latest, bool(newest) and version_key(latest) == newest, dry_run)}")
    return "; ".join(notes)


def sync_setup_store(dry_run: bool) -> str:
    """PMUsetup dist 최신 버전의 스토어 제출본(aab·msix)을 <루트>/store/PMUsetup/[버전]/ 에 보관하고 결과 문구를 돌려준다.

    GitHub 저장소(Release)에는 올리지 않는다. aab 와 msix 는 따로 빌드할 수 있으므로 있는 파일만 복사하고,
    이미 보관된 파일은 덮어쓰지 않는다 (제출본은 변경 불가로 보관). 제품별 파일명 접두사가 달라 같은 폴더에 함께 보관한다.
    """
    notes: list[str] = []
    for product in SETUP_PRODUCTS:
        latest, reason = setup_latest(product)
        if not latest:
            notes.append(f"{product}: {reason}")
            continue
        names = [name.format(product=product, version=latest) for name in SETUP_STORE_FILES]
        present = [name for name in names if (setup_dist(product) / latest / name).is_file()]
        if not present:
            notes.append(f"{product}: {latest} 스토어 파일 없음 (빌드: -Only aab,msix)")
            continue
        fresh = [name for name in present if not (SETUP_ARCHIVE / latest / name).exists()]
        if not fresh:
            notes.append(f"{product}: 새 파일 없음 (이미 보관됨)")
            continue
        if not dry_run:
            destination = SETUP_ARCHIVE / latest
            destination.mkdir(parents=True, exist_ok=True)
            for name in fresh:
                shutil.copy2(setup_dist(product) / latest / name, destination / name)
        notes.append(f"{product}: {latest} ({', '.join(fresh)})")
    return "; ".join(notes)


def main() -> int:
    """신규 버전 릴리스 파일을 앱·부트로더·각 도구(PMUsetup 포함) 폴더로 동기화한다."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="복사 예정 버전만 출력")
    args = parser.parse_args()

    targets = (
        (
            "bootloader", BOOTLOADER_RELEASE, SCRIPT_DIR / "bootloader",
            (
                "ges_bootloader_STM32F405_{version}.bin",
                "ges_bootloader_STM32F405_{version}.hex",
                "GES_Factory_Tool_{version}.exe",
            ),
        ),
        ("app", APP_RELEASE, SCRIPT_DIR / "app", ("pmu_{version}.bin", "pmu_{version}.ges")),
    )

    try:
        for label, source_root, target_root, patterns in targets:
            newest = max((version_key(item) for item in existing_versions(target_root)), default=())
            result = "새 버전 없음"
            # 현재(가장 높은) 버전 하나만 대상 - 중간·시험 버전은 올리지 않는다
            for source_dir in reversed(version_directories(source_root)):
                pairs = [(source_dir / pattern.format(version=source_dir.name),
                          target_root / source_dir.name / pattern.format(version=source_dir.name)) for pattern in patterns]
                pairs = [(src, dst) for src, dst in pairs if src.is_file()]
                if pairs:
                    if not newest or version_key(source_dir.name) >= newest:
                        result = copy_changed(pairs, source_dir.name, newest and version_key(source_dir.name) == newest,
                                              args.dry_run)
                    break
            print(f"{label}: {result}")
        for tool in TOOLS:
            print(f"{tool.name}: {sync_tool(tool, args.dry_run)}")
        print(f"PMUsetup 배포(exe·apk): {sync_setup(args.dry_run)}")
        print(f"PMUsetup 보관(aab·msix): {sync_setup_store(args.dry_run)}")
    except OSError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
