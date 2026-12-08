"""Recovery guidance for the execution result window."""


def run_recovery(outcome):
    if "窗口已经关闭" in outcome or "退出了游戏" in outcome:
        return "重新进入本地非铁人单人地图，再从游戏内打开管理器。"
    if any(token in outcome for token in ("前台", "失去焦点")):
        return "切回游戏并确认地图在前台，再打开管理器。先核对本轮已经发送的项目。"
    if any(token in outcome for token in ("松开键鼠", "键盘输入", "鼠标", "修饰键")) and (
        outcome.startswith(("未发送", "执行中断")) or "已中断" in outcome
    ):
        return "确认后松开键盘和鼠标，等游戏内进度提示结束。先核对本轮已经发送的项目。"
    if "控制台开合变化" in outcome or "已打开控制台" in outcome:
        return "先关闭游戏控制台，再到「快捷键设置」核对控制台键。"
    if "版本和本地会话" in outcome:
        return "请进入本地非铁人单人地图并暂停，再打开管理器。"
    return ""


def result_recovery(result, outcome):
    if result.status == "未执行":
        return run_recovery(outcome)
    if result.status == "已发送待核验":
        return "先在游戏中核对当前状态，再决定是否需要手动重复。"
    if result.status == "已跳过":
        if "唯一有效的陆军将领" in result.detail:
            return "先在游戏里选中一名陆军将领，再点「增加将领经验」。"
        if "状态未知" in result.detail or "无法读取开关状态" in result.detail:
            return "请在游戏里核对该开关效果。管理器需要读到状态才能切换。"
        if "未确认完成" in result.detail and "装备" in result.detail:
            return "先查看本次结果中的科研指令，再核对已解锁的装备。"
        if "省份 ID 无效" in result.detail:
            return "在地图调试信息中确认省份 ID，再编辑传送指令。"
    if result.status == "游戏报错":
        return "根据游戏报错核对指令参数和目标。"
    return ""
