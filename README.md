# HOI4 Cheat Manager

适用于 Windows 上《钢铁雄心 IV》的中文工具。支持本地非铁人单人游戏，用 Windows 本机 OCR 识别控制台，无需启动 Codex 或调用 AI API。

## 启动

在 [Releases](https://github.com/Tarppbp/hoi4-cheat-manager/releases) 下载 Windows ZIP，完整解压后双击 `HOI4 Cheat Manager.exe`。保留同目录的 `_internal` 文件夹。进入单人地图并暂停，在游戏前台按 **F6** 打开管理器。默认显示大字界面，可在右上角调节字号或切换主题。

- 主界面可勾选、编辑、添加和删除指令，包含 19 条默认预设。方案和快捷键自动保存。
- 启用执行快捷键后，**F7** 打开阵营管理，**F8** 执行所选，**F9** 关闭可确认的持续作弊，**F10** 补充资源和装备，**F11** 给选中的有效将领加经验。快捷键均可修改。持续作弊状态无法确认时跳过。
- 「陆军换装」「海军升级」「空军换装」分别预览并执行。陆军和空军补入符合条件的先进装备，由游戏配发。海军为受支持的驱逐舰和潜艇生成新舰排产方案，现役舰改装在游戏界面办理。
- 阵营管理可创建、更名、修改成员和领导、解散及保存预设。战时退出默认关闭。可选的 AI 退出限制需要规则子 Mod，脚本退盟复测尚未确认自动恢复成员资格。

## 从源码构建及测试

在 Windows 安装 Python（包含 tkinter），然后在仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File ./cheat_manager/build.ps1
python -X utf8 -m unittest discover -s tests
```

构建产物位于 `deliverables/cheat-manager/app/`。可在构建命令后加 `-CreateDesktopShortcut` 创建桌面快捷方式。需要可选阵营规则时，运行 `python -m cheat_manager.install_faction_rules`，然后在启动器把该子 Mod 放在《56 之路》之后。

原生开关状态识别已在 Windows 游戏 **1.20.1.0 / Steam Build 26921304** 的《56 之路》中文隔离局验证。持续开关识别依赖游戏构建，未登记时管理器会提示并跳过。编译和单元测试可在未启动游戏时运行。
