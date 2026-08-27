from __future__ import annotations

import argparse
from pathlib import Path

from roughcut.db import ProfileStore
from roughcut.models import JobOptions, Profile
from roughcut.pipeline import run_job


def main() -> None:
    parser = argparse.ArgumentParser(description="Local VOD rough cut → NLE XML/SRT")
    parser.add_argument("video", help="다시보기 영상 경로")
    parser.add_argument("--profile", default="", help="저장된 프로필 이름")
    parser.add_argument("--mode", choices=("solo", "collab"), default="solo")
    parser.add_argument("--no-srt", action="store_true")
    parser.add_argument("--model", default="small")
    args = parser.parse_args()

    store = ProfileStore()
    profile = store.get(args.profile) if args.profile else None
    if profile is None:
        profile = Profile.preset("솔로 기본" if args.mode == "solo" else "합방 기본", args.mode)
    profile.mode = args.mode

    result = run_job(
        JobOptions(
            video_path=str(Path(args.video)),
            profile=profile,
            export_srt=not args.no_srt,
            whisper_model=args.model,
        ),
        progress=lambda _s, pct, msg: print(f"[{pct*100:5.1f}%] {msg}", flush=True),
    )
    print("outputs:")
    for path in result.outputs:
        print(" ", path)


if __name__ == "__main__":
    main()
