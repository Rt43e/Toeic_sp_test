from __future__ import annotations

import argparse
from pathlib import Path

from ui.app import ToeicSpeakingApp


def main() -> None:
    parser = argparse.ArgumentParser(description="TOEIC Speaking Mock Test")
    parser.add_argument(
        "--debug",
        "-d",
        action="store_true",
        help="디버그 모드 활성화 (실전 모드에서도 다음 단계로 건너뛰기 버튼 표시)",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    app = ToeicSpeakingApp(project_root=project_root, debug=args.debug)
    app.mainloop()


if __name__ == "__main__":
    main()
