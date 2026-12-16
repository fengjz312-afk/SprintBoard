"""输入校验规则（纯函数，便于黑盒等价类测试）。

每个校验函数在输入合法时返回 None，不合法时返回中文错误信息。
"""
import re
from datetime import date

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,19}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
PASSWORD_ALLOWED_RE = re.compile(r"^[A-Za-z0-9!?\-+*/.^]+$")
PROJECT_CODE_RE = re.compile(r"^[A-Z]{2,6}$")

PASSWORD_MIN, PASSWORD_MAX = 8, 25
STORY_POINTS = (0, 1, 2, 3, 5, 8, 13, 21)  # 修正斐波那契数列
PRIORITIES = ("High", "Medium", "Low")
STATUSES = ("todo", "doing", "testing", "done")
STATUS_LABELS = {"todo": "待办", "doing": "进行中", "testing": "测试中", "done": "已上线"}
PRIORITY_LABELS = {"High": "高", "Medium": "中", "Low": "低"}
TITLE_MAX = 100


def validate_username(value):
    if not isinstance(value, str) or not value:
        return "用户名不能为空"
    if not USERNAME_RE.match(value):
        return "用户名须以字母开头，由字母、数字、下划线组成，长度 3~20"
    return None


def validate_email(value):
    if not isinstance(value, str) or not value:
        return "邮箱不能为空"
    if len(value) > 100 or not EMAIL_RE.match(value):
        return "邮箱格式错误"
    return None


def validate_password(value):
    """密码规则（沿用课程模板中的示例需求）：
    长度 8~25；只能由数字、大小写字母和 ! ? - + * / . ^ 组成；至少包含一个字母和一个数字。
    """
    if not isinstance(value, str) or not value:
        return "密码不能为空"
    if len(value) < PASSWORD_MIN or len(value) > PASSWORD_MAX:
        return f"密码长度须为 {PASSWORD_MIN}~{PASSWORD_MAX} 位"
    if not PASSWORD_ALLOWED_RE.match(value):
        return "密码只能包含字母、数字和 ! ? - + * / . ^"
    if not re.search(r"[A-Za-z]", value) or not re.search(r"[0-9]", value):
        return "密码须同时包含字母和数字"
    return None


def validate_nickname(value):
    if not isinstance(value, str) or not value.strip():
        return "称呼不能为空"
    if len(value.strip()) > 20:
        return "称呼不能超过 20 个字符"
    return None


def validate_project_code(value):
    if not isinstance(value, str) or not PROJECT_CODE_RE.match(value):
        return "项目代号须为 2~6 位大写字母"
    return None


def validate_story_points(value):
    """故事点：None 表示未估算；否则必须是修正斐波那契数列中的整数。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return "故事点必须是整数"
    if value not in STORY_POINTS:
        return "故事点只能取 " + "/".join(str(p) for p in STORY_POINTS)
    return None


def validate_title(value):
    if not isinstance(value, str) or not value.strip():
        return "标题不能为空"
    if len(value.strip()) > TITLE_MAX:
        return f"标题不能超过 {TITLE_MAX} 个字符"
    return None


def validate_choice(value, choices, field):
    if value not in choices:
        return f"{field}只能取 {'/'.join(choices)}"
    return None


def parse_date(value):
    """解析 YYYY-MM-DD，失败返回 None。"""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None


def validate_date_range(start, end, allow_empty=False):
    if allow_empty and not start and not end:
        return None
    d1, d2 = parse_date(start), parse_date(end)
    if d1 is None or d2 is None:
        return "日期格式应为 YYYY-MM-DD"
    if d2 < d1:
        return "结束日期不能早于开始日期"
    return None
