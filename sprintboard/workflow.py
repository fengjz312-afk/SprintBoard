"""业务规则：用户故事状态流转与“完成的定义”（Definition of Done）。

纯函数，不访问数据库，是白盒测试的主要对象之一。
"""
from .validators import STATUSES

# 规则编号 -> 提示信息
INVALID_STATUS = "INVALID_STATUS"
SAME_STATUS = "SAME_STATUS"
SPRINT_CLOSED = "SPRINT_CLOSED"
NOT_IN_ACTIVE_SPRINT = "NOT_IN_ACTIVE_SPRINT"
NOT_ESTIMATED = "NOT_ESTIMATED"
NO_ACCEPTANCE = "NO_ACCEPTANCE"

MESSAGES = {
    INVALID_STATUS: "目标状态不合法",
    SAME_STATUS: "故事已处于该状态",
    SPRINT_CLOSED: "所属迭代已关闭，不能再修改故事状态",
    NOT_IN_ACTIVE_SPRINT: "只有纳入进行中迭代的故事才能开始开发",
    NOT_ESTIMATED: "故事尚未估算故事点，不能标记为已上线",
    NO_ACCEPTANCE: "故事没有验收条件，不能标记为已上线",
}


def acceptance_items(text):
    """把多行验收条件拆成列表，忽略空行。"""
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def check_transition(story, to_status, sprint=None):
    """检查故事能否流转到 to_status。

    story  : 至少包含 status、points、acceptance 的映射
    sprint : 故事所属迭代（含 status），未纳入迭代时为 None
    返回 None 表示允许；否则返回规则编号。
    """
    if to_status not in STATUSES:                                         # 判定1
        return INVALID_STATUS
    if story["status"] == to_status:                                      # 判定2
        return SAME_STATUS
    if sprint is not None and sprint["status"] == "closed":               # 判定3、4
        return SPRINT_CLOSED
    if to_status != "todo" and (sprint is None or sprint["status"] != "active"):  # 判定5、6、7
        return NOT_IN_ACTIVE_SPRINT
    if to_status == "done":                                               # 判定8
        if story["points"] is None:                                       # 判定9
            return NOT_ESTIMATED
        if not acceptance_items(story["acceptance"]):                     # 判定10
            return NO_ACCEPTANCE
    return None
