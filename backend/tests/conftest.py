"""pytest 公共配置：确保测试可以直接导入 app 包。"""

import sys
from pathlib import Path

BACKEND_DIR: Path = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
