import os
from pathlib import Path


def load_local_env():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        normalized_key = key.strip()
        normalized_value = value.strip()
        if not os.environ.get(normalized_key):
            os.environ[normalized_key] = normalized_value


load_local_env()


class Config:
    BASE_DIR = Path(__file__).resolve().parents[2]
    TESTING = os.getenv("TESTING", "0") == "1"
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DATABASE_URL = os.getenv("DATABASE_URL")

    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL 未设置，请配置 mysql+pymysql 连接串。")
    if not DATABASE_URL.startswith("mysql+pymysql://"):
        raise RuntimeError("当前后端仅支持 MySQL，请使用 mysql+pymysql:// 连接串。")

    SQLALCHEMY_DATABASE_URI = DATABASE_URL

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_AS_ASCII = False

    KNOWLEDGE_ROOT = str((BASE_DIR / "knowledge").resolve()) if not os.getenv("KNOWLEDGE_ROOT") else str(
        (Path(os.getenv("KNOWLEDGE_ROOT")) if Path(os.getenv("KNOWLEDGE_ROOT")).is_absolute() else (BASE_DIR / os.getenv("KNOWLEDGE_ROOT"))).resolve()
    )
    STORAGE_ROOT = str((BASE_DIR / "storage").resolve()) if not os.getenv("STORAGE_ROOT") else str(
        (Path(os.getenv("STORAGE_ROOT")) if Path(os.getenv("STORAGE_ROOT")).is_absolute() else (BASE_DIR / os.getenv("STORAGE_ROOT"))).resolve()
    )
    DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
    DASHSCOPE_BASE_URL = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    DASHSCOPE_MODEL = os.getenv("DASHSCOPE_MODEL", "deepseek-v4-flash")
    DASHSCOPE_ENABLE_THINKING = os.getenv("DASHSCOPE_ENABLE_THINKING", "1") == "1"
    DASHSCOPE_TIMEOUT = int(os.getenv("DASHSCOPE_TIMEOUT", "60"))

    LINAPI_API_KEY = os.getenv("LINAPI_API_KEY", "")
    LINAPI_BASE_URL = os.getenv("LINAPI_BASE_URL", "https://api.linapi.net")
    LINAPI_IMAGE_MODEL = os.getenv("LINAPI_IMAGE_MODEL", "gpt-image-2")
    LINAPI_TIMEOUT = int(os.getenv("LINAPI_TIMEOUT", "120"))
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
    TAVILY_BASE_URL = os.getenv("TAVILY_BASE_URL", "https://api.tavily.com")
    TAVILY_TIMEOUT = int(os.getenv("TAVILY_TIMEOUT", "30"))
    TAVILY_MAX_RESULTS = int(os.getenv("TAVILY_MAX_RESULTS", "5"))
    PRIMARY_TEACHER_ACCOUNT = (os.getenv("DEMO_TEACHER_ACCOUNT") or "").strip()
