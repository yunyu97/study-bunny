"""Builds Study Bunny into dist/:  python build.py   (see src/petkit/petbuild.py for what it needs)"""
import glob
import sys
sys.path.insert(0, "src/petkit")
from petbuild import build  # noqa: E402

build("StudyBunny", "src/bunny.c", [], "packaging/windows/StudyBunny.rc",
      glob.glob("sprites/*.png") + ["src/petkit/player.js", "src/petkit/youtube.html"])
