# -*- coding: utf-8 -*-
"""
확장 프로그램 배포용 zip 을 만듭니다.

  python tools/release.py

 - manifest.json 의 version 을 읽어 dist/설문지-구글폼-v<버전>.zip 을 만든다.
 - CHANGELOG.md 에 그 버전의 항목(## v<버전>)이 없으면 경고한다.
 - 같은 버전의 Git 태그(v<버전>)가 아직 없으면 태그 만드는 방법을 알려 준다.
 - zip 안의 파일 이름은 UTF-8 로 저장되어 한글 파일명(양식 .xlsx)이 깨지지 않는다.
"""
import json
import os
import subprocess
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.path.join(ROOT, "chrome-extension")
DIST = os.path.join(ROOT, "dist")


def main():
    with open(os.path.join(EXT, "manifest.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]

    with open(os.path.join(EXT, "CHANGELOG.md"), encoding="utf-8") as f:
        if "## v%s" % version not in f.read():
            print("경고: CHANGELOG.md 에 v%s 항목이 없습니다." % version)

    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "설문지-구글폼-v%s.zip" % version)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, _, files in os.walk(EXT):
            for name in sorted(files):
                full = os.path.join(folder, name)
                z.write(full, os.path.relpath(full, EXT).replace(os.sep, "/"))
    print("만들었습니다:", out)

    tags = subprocess.run(["git", "tag"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.split()
    if "v%s" % version not in tags:
        print('Git 태그가 아직 없습니다: git tag -a v%s -m "설명"' % version)


if __name__ == "__main__":
    main()
