"""
统一日志工具
- 控制台输出 + 可选文件轮转
- RotatingFileHandler: 50MB 切割，保留 5 个备份
- setup_file_logging() 加到 root logger，所有子 logger 自动继承
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler

_FORMAT = "[%(asctime)s] [%(name)s] %(levelname)s - %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_file_handler = None


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """获取统一格式的 logger。"""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(level)
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    formatter = logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT)
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def setup_file_logging(log_file: str, max_bytes: int = 50 * 1024 * 1024, backup_count: int = 5):
    """为 root logger 添加 RotatingFileHandler。

    调用一次即可，所有通过 get_logger 创建的子 logger 都会继承。
    """
    global _file_handler
    if _file_handler is not None:
        return

    os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
    _file_handler = RotatingFileHandler(
        log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    _file_handler.setLevel(logging.INFO)
    _file_handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT))

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(_file_handler)
