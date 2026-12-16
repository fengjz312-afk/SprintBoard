"""黑盒测试：等价类划分与边界值分析（编号与《白盒黑盒测试文档》对应）。"""
import pytest

from sprintboard import validators as v

# ---------- 密码：有效等价类 V1~V3，无效等价类 I1~I7 ----------
PASSWORD_CASES = [
    ("BB-PWD-01", "abc12345", True),            # V1 最短长度 8，字母+数字
    ("BB-PWD-02", "Ab1!?-+*/.^xyz", True),      # V2 含全部允许的特殊符号
    ("BB-PWD-03", "a1" + "b" * 23, True),       # V3 最长长度 25
    ("BB-PWD-04", "", False),                   # I1 空串
    ("BB-PWD-05", "abc1234", False),            # I2 长度 7（下边界-1）
    ("BB-PWD-06", "a1" + "b" * 24, False),      # I3 长度 26（上边界+1）
    ("BB-PWD-07", "abc 12345", False),          # I4 含空格（非法字符）
    ("BB-PWD-08", "abc12345@", False),          # I5 含不允许的符号 @
    ("BB-PWD-09", "abcdefgh", False),           # I6 只有字母
    ("BB-PWD-10", "12345678", False),           # I7 只有数字
    ("BB-PWD-11", None, False),                 # I8 非字符串
]


@pytest.mark.parametrize("case_id,value,valid", PASSWORD_CASES, ids=[c[0] for c in PASSWORD_CASES])
def test_password(case_id, value, valid):
    assert (v.validate_password(value) is None) == valid


USERNAME_CASES = [
    ("BB-USR-01", "abc", True),                 # 最短 3
    ("BB-USR-02", "a" + "1" * 19, True),        # 最长 20
    ("BB-USR-03", "zhang_san2", True),
    ("BB-USR-04", "ab", False),                 # 长度 2
    ("BB-USR-05", "a" * 21, False),             # 长度 21
    ("BB-USR-06", "1abc", False),               # 数字开头
    ("BB-USR-07", "ab-c", False),               # 非法字符
    ("BB-USR-08", "张三三", False),             # 中文
    ("BB-USR-09", "", False),
]


@pytest.mark.parametrize("case_id,value,valid", USERNAME_CASES, ids=[c[0] for c in USERNAME_CASES])
def test_username(case_id, value, valid):
    assert (v.validate_username(value) is None) == valid


EMAIL_CASES = [
    ("BB-EML-01", "student" + "@" + "sztu.edu.cn", True),
    ("BB-EML-02", "a.b_c+tag" + "@" + "mail.example.org", True),
    ("BB-EML-03", "a.b-c@x.io", True),
    ("BB-EML-04", "abc.example.com", False),    # 缺少 @
    ("BB-EML-05", "abc@", False),               # 缺少域名
    ("BB-EML-06", "abc@example", False),        # 缺少顶级域名
    ("BB-EML-07", "a b@example.com", False),    # 含空格
    ("BB-EML-08", "", False),
    ("BB-EML-09", "a" * 95 + "@x.com", False),  # 超过 100 字符
]


@pytest.mark.parametrize("case_id,value,valid", EMAIL_CASES, ids=[c[0] for c in EMAIL_CASES])
def test_email(case_id, value, valid):
    assert (v.validate_email(value) is None) == valid


POINT_CASES = [
    ("BB-PTS-01", None, True),     # 未估算
    ("BB-PTS-02", 0, True),        # 下边界
    ("BB-PTS-03", 5, True),
    ("BB-PTS-04", 21, True),       # 上边界
    ("BB-PTS-05", 4, False),       # 非斐波那契整数
    ("BB-PTS-06", -1, False),      # 负数
    ("BB-PTS-07", 34, False),      # 超出上界
    ("BB-PTS-08", 3.0, False),     # 浮点数
    ("BB-PTS-09", "3", False),     # 字符串
    ("BB-PTS-10", True, False),    # 布尔值（Python 中 bool 是 int 的子类，需单独排除）
]


@pytest.mark.parametrize("case_id,value,valid", POINT_CASES, ids=[c[0] for c in POINT_CASES])
def test_story_points(case_id, value, valid):
    assert (v.validate_story_points(value) is None) == valid


@pytest.mark.parametrize("start,end,valid", [
    ("2026-12-01", "2026-12-14", True),
    ("2026-12-01", "2026-12-01", True),       # 同一天
    ("2026-12-02", "2026-12-01", False),      # 结束早于开始
    ("2026-13-01", "2026-12-01", False),      # 非法月份
    ("2026/12/01", "2026-12-14", False),      # 格式错误
    ("2026-12-1", "2026-12-14", False),       # 位数不足
    (None, "2026-12-14", False),
])
def test_date_range(start, end, valid):
    assert (v.validate_date_range(start, end) is None) == valid


def test_date_range_allow_empty():
    assert v.validate_date_range(None, None, allow_empty=True) is None


@pytest.mark.parametrize("code,valid", [("SB", True), ("ABCDEF", True), ("A", False),
                                        ("ABCDEFG", False), ("sb", False), ("S1", False)])
def test_project_code(code, valid):
    assert (v.validate_project_code(code) is None) == valid


@pytest.mark.parametrize("title,valid", [("登录", True), ("x" * 100, True), ("x" * 101, False),
                                         ("   ", False), (None, False)])
def test_title(title, valid):
    assert (v.validate_title(title) is None) == valid


@pytest.mark.parametrize("nick,valid", [("小明", True), ("x" * 20, True), ("x" * 21, False), ("  ", False)])
def test_nickname(nick, valid):
    assert (v.validate_nickname(nick) is None) == valid
