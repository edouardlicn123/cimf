import contextlib
import csv
import logging
import re
from pathlib import Path

from django.http import HttpResponse, JsonResponse

try:  # Pillow 可选：未安装时图片校验降级为仅扩展名校验
    from PIL import Image
except ImportError:
    Image = None

logger = logging.getLogger(__name__)

# 图片扩展名 → PIL 识别的格式名，用于校验文件内容与扩展名一致
_IMAGE_FORMAT_BY_EXT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".gif": "GIF",
    ".webp": "WEBP",
    ".bmp": "BMP",
}


def csv_response(headers: list[str], rows: list[list], filename: str, sanitize: bool = True) -> HttpResponse:
    safe_filename = re.sub(r'[\\/:"*?<>|]', "_", filename)
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="{safe_filename}"'

    writer = csv.writer(response)
    writer.writerow(headers)

    for row in rows:
        out_row = [_sanitize_csv_cell(cell) for cell in row] if sanitize else row
        writer.writerow(out_row)

    return response


def validate_upload(file_obj, allowed_mimes=None, max_size=None, allowed_exts=None) -> tuple[bool, str]:
    """验证上传文件，返回 (是否合法, 错误消息)"""
    if allowed_mimes is not None and file_obj.content_type not in allowed_mimes:
        return False, f"文件类型不合法，仅支持 {', '.join(allowed_mimes)}"

    if max_size is not None and file_obj.size > max_size:
        return False, f"文件大小不能超过 {max_size // (1024 * 1024)}MB"

    if allowed_exts is not None:
        ext = Path(file_obj.name).suffix.lower()
        if ext not in allowed_exts:
            return False, f"文件扩展名不合法，仅支持 {', '.join(allowed_exts)}"
        # 图片类额外校验文件内容（魔数/格式），防止把脚本伪装成图片上传
        if ext in _IMAGE_FORMAT_BY_EXT:
            ok, msg = _verify_image_content(file_obj, _IMAGE_FORMAT_BY_EXT[ext])
            if not ok:
                return False, msg

    return True, ""


def _verify_image_content(file_obj, expected_format: str) -> tuple[bool, str]:
    """用 Pillow 校验文件确实是图片且格式与扩展名一致，校验后复位文件指针"""
    if Image is None:
        return True, ""  # 未安装 Pillow 时降级为仅扩展名校验
    try:
        file_obj.seek(0)
        with Image.open(file_obj) as im:
            im.verify()  # 校验结构完整性，不加载像素
            actual = (im.format or "").upper()
        if actual != expected_format:
            return False, "图片内容与扩展名不符"
        return True, ""
    except Exception:
        logger.warning("图片校验失败: %s", getattr(file_obj, "name", "?"), exc_info=True)
        return False, "图片内容损坏或格式无法识别"
    finally:
        with contextlib.suppress(Exception):
            file_obj.seek(0)


def _sanitize_csv_cell(value) -> str:
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@"):
        return "\t" + s
    return s


def json_success(data=None, message=None, status=200, extra=None):
    resp = {"success": True}
    if data is not None:
        resp["data"] = data
    if message is not None:
        resp["message"] = message
    if extra is not None:
        resp.update(extra)
    return JsonResponse(resp, status=status)


def json_error(message, status=400, data=None):
    resp = {"success": False, "error": message}
    if data is not None:
        resp["data"] = data
    return JsonResponse(resp, status=status)


def no_cache_json_response(data, status=200):
    response = JsonResponse(data, status=status)
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response
