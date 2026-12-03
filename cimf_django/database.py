"""
数据库配置模块

根据 config.env 配置返回 Django DATABASES 格式的数据库配置
支持 SQLite 和 MySQL 两种数据库
"""

import re
from pathlib import Path

try:
    import pymysql
except ImportError:
    pymysql = None

# 合法数据库标识符：字母、数字、下划线、美元符、连字符（连字符仅在反引号内合法）
# DDL 语句无法用参数化绑定标识符，故先做白名单校验，再用反引号转义，杜绝注入
_VALID_DB_IDENT = re.compile(r"^[A-Za-z0-9_$\-]+$")


def _validate_db_identifier(name: str, what: str = "数据库名") -> str:
    if not isinstance(name, str) or not name or not _VALID_DB_IDENT.fullmatch(name):
        raise ValueError(f"非法的{what}: {name!r}")
    return name

BASE_DIR = Path(__file__).resolve().parent.parent


def get_database_config():
    """
    根据配置获取数据库配置

    读取 config.env 中的 DB_TYPE、DB_NAME、DB_USER 等配置
    返回 Django DATABASES 格式的配置字典

    Returns:
        dict: Django DATABASES 配置
    """

    config_path = BASE_DIR / "config.env"
    db_config = _load_config(config_path)

    db_type = db_config.get("DJANGO_DB_TYPE", "sqlite").lower().strip()

    if db_type == "mysql":
        return _get_mysql_config(db_config)
    else:
        return _get_sqlite_config(db_config)


def _load_config(config_path: Path) -> dict:
    """
    读取配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        dict: 配置字典
    """
    config = {}

    if not config_path.exists():
        return config

    with config_path.open(encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if "=" in line:
                key, value = line.split("=", 1)
                config[key.strip()] = value.strip().strip("\"'")

    return config


def _get_sqlite_config(config: dict | None = None) -> dict:
    """获取 SQLite 配置"""
    db_name = config.get("DJANGO_DB_NAME", "django.db") if config else "django.db"
    db_path = BASE_DIR / "instance" / db_name
    # 确保 instance 目录存在
    db_path.parent.mkdir(parents=True, exist_ok=True)

    return {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": db_path,
        "OPTIONS": {
            "timeout": 30,
        },
    }


def _get_mysql_config(config: dict) -> dict:
    """获取 MySQL 配置"""
    return {
        "ENGINE": "django.db.backends.mysql",
        "NAME": config.get("DJANGO_DB_NAME", "cimf"),
        "USER": config.get("DJANGO_DB_USER", "root"),
        "PASSWORD": config.get("DJANGO_DB_PASSWORD", ""),
        "HOST": config.get("DJANGO_DB_HOST", "localhost"),
        "PORT": config.get("DJANGO_DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
        },
    }


def drop_database():
    """
    删除数据库

    SQLite: 删除数据库文件
    MySQL: DROP DATABASE + CREATE DATABASE
    """
    db_config = get_database_config()
    engine = db_config.get("ENGINE", "")

    if "sqlite3" in engine:
        db_path = Path(db_config["NAME"])
        if db_path.exists():
            db_path.unlink()
            print(f"已删除 SQLite 数据库文件: {db_path}")
    elif "mysql" in engine:
        if pymysql is None:
            raise ImportError("使用 MySQL 需要安装 pymysql: pip install pymysql")
        # MySQL: DROP + CREATE DATABASE
        db_name = _validate_db_identifier(db_config.get("NAME", "cimf"))
        conn = pymysql.connect(
            host=db_config.get("HOST", "localhost"),
            port=int(db_config.get("PORT", 3306)),
            user=db_config.get("USER", "root"),
            password=db_config.get("PASSWORD", ""),
        )
        with conn.cursor() as cursor:
            # 标识符不能参数化，先白名单校验 + 反引号转义，双重防注入
            cursor.execute("DROP DATABASE IF EXISTS `{}`".format(db_name.replace("`", "``")))
            cursor.execute(
                "CREATE DATABASE `{}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci".format(
                    db_name.replace("`", "``")
                )
            )
        conn.commit()
        conn.close()
        print(f"已重建 MySQL 数据库: {db_name}")


def database_exists() -> bool:
    """
    检查数据库是否存在

    Returns:
        bool: 数据库是否存在
    """
    db_config = get_database_config()
    engine = db_config.get("ENGINE", "")

    if "sqlite3" in engine:
        db_path = Path(db_config["NAME"])
        return db_path.exists()
    elif "mysql" in engine:
        if pymysql is None:
            return False
        try:
            conn = pymysql.connect(
                host=db_config.get("HOST", "localhost"),
                port=int(db_config.get("PORT", 3306)),
                user=db_config.get("USER", "root"),
                password=db_config.get("PASSWORD", ""),
            )
            db_name = db_config.get("NAME", "cimf")
            with conn.cursor() as cursor:
                cursor.execute("SHOW DATABASES LIKE %s", (db_name,))
                result = cursor.fetchone()
            conn.close()
            return result is not None
        except Exception:
            return False

    return False
