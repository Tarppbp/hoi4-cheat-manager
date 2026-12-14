"""UI translations. Game IDs and player-entered values are stored as entered."""

import re
from string import Formatter


LANGUAGES = {"zh-CN": "简体中文", "en": "English"}
DEFAULT_LANGUAGE = "zh-CN"

# A tab is reserved as the separator, so UI titles may contain vertical bars.
_MESSAGES = r"""
语言	Language
请输入有效的按键组合，例如 Ctrl+Shift+F6。	Enter a valid shortcut, such as Ctrl+Shift+F6.
还原 F6	Reset to F6
显示详情	Show details
设置	Settings
按型号补充	Equipment
搜索中文名或型号，选中后填数量。	Search by name or model, select equipment and enter a quantity.
预览所选	Review selection
预览已选 · {0}	Preview · {0}
预览全部勾选 · {0}	Preview all · {0}
仅预览此条	Preview this
仅含当前可见的勾选项	Visible checked commands only
返回全部预览	Preview all
推荐	Discover
军备与补给	Supplies
重置筛选	Reset filters
选择一行查看详情，或单独执行这条指令。	Select a row to inspect or run just that command.
作弊管理器	Cheat Manager
搜索效果或指令	Search by effect or command
国家、阵营或 TAG	Country, faction or tag
撤销勾选	Undo checks
补充已解锁的常规飞机。	Replenish unlocked conventional aircraft.
查看新舰设计与生产队列。	Review new ship designs and production queues.
按缺口补充已解锁的陆军装备。	Fill stockpile gaps with unlocked ground equipment.
军备升级预览	Preview equipment upgrades
本次补充 {0} 单位燃油	Refill amount · {0} fuel
仅预览可见勾选项	Preview visible only
请先刷新游戏数据，读取本局国家和阵营。	Refresh to load the current countries and factions.
没有匹配的国家，请重置筛选。	No countries match. Reset the filters.
更名对象 {0} · 领导国 {1}	Renaming {0} · Leader {1}
选择目标阵营	Select a faction
成员管理	Members
改名	Rename
撤销上次勾选更改	Undo last checkbox change
选中一行查看指令详情，也可以单独执行。选中不会修改勾选状态。	Select a row to see its details or run it separately. Selecting a row keeps your checkboxes unchanged.
勾选状态	Selection
方案概览	Preset overview
取消筛选结果的勾选	Uncheck visible commands
勾选筛选结果	Check visible commands
搜索	Search
重置	Reset
更多	More
管理方案	Manage
{0} 国 · {1} 阵营 · {2}	{0} countries · {1} factions · {2}
投降	Surrender
退出	Leave
加入	Join
移出	Remove
增员	Add
详情与执行	Details & run
1 条指令	1 command
AI 退出规则	AI exit rule
解散	Disband
转移成员	Transfer
指定领导国	Set leader
更名所选阵营	Rename
新建	Create
作弊列表	Cheats
补给与军备	Supplies & equipment
HOI4 作弊管理器	HOI4 Cheat Manager
HOI4 Cheat Manager | 作弊管理器	HOI4 Cheat Manager
所有类型	All types
执行全部勾选 · {0}	Run checked · {0}
另有 {0} 条已勾选	{0} hidden checks
当前版本未适配此开关，执行时会跳过。	This switch will be skipped on this build.
上次结果 · {0}	Last result · {0}
仅执行此条	Run this only
含列表外 {0} 条指令	{0} commands outside the visible list
版本未适配，预计跳过 {0} 条	Unsupported on this build · {0} likely skipped
预计跳过	Likely skipped
{0} 项结果	{0} results
已保存。清除筛选可查看这条指令。	Saved. Reset filters to see this command.
执行已选作弊	Run selected
执行所选	Run selected
关闭持续作弊	Turn off
补充资源与装备	Refill supplies
补充资源、点数及装备	Refill resources and gear
增加将领经验	Leader XP
打开阵营管理	Open countries and factions
打开主界面	Open main window
陆军换装	Army equipment
海军升级	Navy upgrades
空军换装	Air equipment
槽位或 all	Slot or all
人力数量	Manpower
指挥点数	Command power
稳定度变化	Stability change
战争支持度变化	War support change
政治点数	Political power
陆海空军经验	Service XP
将领经验	Leader XP
每种装备数量	Amount per equipment model
数量和型号 ID	Amount and model ID
燃油数量	Fuel amount
省份 ID（留空用鼠标）	Province ID (blank for mouse)
保存	Save
勾选	Use
效果	Effect
作弊码 / 参数	Command
类型	Type
另存作弊方案	Save preset as
新方案名称	New preset name
快捷键设置	Shortcut settings
等待游戏回到前台并松开键鼠…	Waiting for the game and for keys to be released…
指定装备补充	Add specific gear
正在读取或核对三军装备…	Reading or checking current equipment…
正在连接控制台并确认游戏版本…	Connecting to the console and checking the game version…
执行中断 · 可查看执行记录	Interrupted · See activity log
即将切回游戏。若 Windows 阻止切换，请在 15 秒内手动返回游戏。	Returning to the game. If Windows blocks the switch, return within 15 seconds.
正在等待游戏回执。	Waiting for a game response.
已停用	Off
正在读取 Steam 安装信息。	Reading the Steam installation…
浅色	Light
深色	Dark
删除方案	Delete preset
清除筛选	Reset
编辑	Edit
删除	Delete
取消勾选	Clear
勾选结果	Select
删除作弊方案	Delete preset
双击编辑指令，按空格切换勾选。	Double-click to edit. Press Space to select or clear a command.
选择一条指令以查看效果、参数和适用条件。	Select a command to see its effect, arguments and conditions.
自定义指令	Custom command
请查看本机游戏文档确认指令效果和限制。	See your game documentation for effects and limitations.
编辑作弊码	Edit command
添加作弊码	Add command
参数	Arguments
请从 Windows 任务栏切回游戏。	Switch back to the game from the Windows taskbar.
请等待当前操作完成。	Wait for the current operation to finish.
当前方案没有符合此操作的已选指令。	This preset has no selected commands for that action.
当前方案没有可执行的已选指令。请在作弊列表勾选对应项目。	Select the relevant commands in the cheat list first.
预览模式。进入单人非铁人地图后，按 {0} 打开主界面，再执行。	Preview mode. Open a local non-Ironman single-player game, then press {0} to reopen the manager and run this plan.
键鼠监听未启动。重新打开管理器后再执行。	Input monitoring is unavailable. Reopen the manager before running commands.
已连接游戏窗口。执行前请暂停游戏。	Game window connected. Pause the game before running commands.
已找到 HOI4 {0}	Found HOI4 {0}
进入地图后使用	Enter the map to run commands
确认执行	Run
请先进入本地单人非铁人局并暂停，然后从游戏打开管理器。	Pause a local non-Ironman single-player game and open the manager in-game.
正在读取本局启用模组的装备和中文名称…	Reading equipment from the active mods…
搜索中文名称或型号 ID，选中装备后填写补充数量。	Search by Chinese name or model ID. Select a model, then enter the amount.
名称或型号 ID	Name or model ID
清除搜索	Clear search
没有匹配的装备	No matching equipment
匹配装备 · {0} / {1}	Matching models · {0} / {1}
数量须为 1 到 999,999,999 的整数。	Enter a whole number from 1 to 999,999,999.
中文型号	In-game model
型号 ID	Model ID
年代	Year
补充所选装备	Add selected gear
型号	Model
库存	Stockpile
已有操作正在执行。	An operation is already running.
请进入本地单人游戏，再从主界面重新打开阵营管理。	Enter a local single-player game and reopen Countries & factions.
收起记录	Hide log
执行记录	Activity log
本次执行结果	Last run results
查看结果	View results
执行并返回游戏	Run and return to game
已确认 {0}/{1}	Confirmed {0}/{1}
需查看 {0} 项	{0} to review
仅显示需查看	Only items to review
当前方案 {0}	Preset · {0}
指令	Command
结果	Result
未执行	Not run
本次尚无此指令的执行记录。	This command has no execution record in the current run.
正在执行…	Running…
批处理结束，单项效果待核验。	Batch finished. Individual effects remain unverified.
已尝试提交批处理，单项效果待核验。	Batch submission attempted. Individual effects remain unverified.
批处理显示游戏报错，无法定位单项。	The batch produced a game error that could not be matched to a command.
已尝试提交批处理，未看到结束回执。为避免重复发放，本次停止。	Batch submission attempted. Completion was unverified, so the run stopped to avoid duplicate effects.
游戏报错，请查看控制台：{0}	Game error: {0}
已尝试提交，回执中断。	Submission attempted. Response interrupted.
已尝试提交，回执中断。{0}	Submission attempted. Response interrupted. {0}
补给前读取失败，未发送。{0}	Supply check failed before submission. {0}
游戏拒绝读取：目标必须是本地非铁人局的玩家国。	The game rejected the read. The target must be the player country in a local non-Ironman game.
游戏回执缺少当前库存数值。	The game response lacked the current stockpile quantity.
游戏回执缺少燃油容量。	The game response lacked fuel capacity.
游戏返回重复库存数值。	The game returned duplicate stockpile values.
游戏返回无法识别的库存数值。	The game returned an unrecognized stockpile value.
当前玩家国的燃油容量为 0。	The player country's fuel capacity is zero.
安装文档未登记，跳过。	Skipped. The installed game documentation does not list this command.
未读到完成回执。	No completion response was read.
所选科技未确认完成，跳过装备补给。	Equipment refill skipped because the selected research was unconfirmed.
当前版本无法确认支持绝对设置，状态未知。	This build's explicit on/off support is unverified. The setting is unknown.
已发送一次，回读失败。{0}	Sent once. Readback failed. {0}
无法确认当前输入法能完整输入控制台指令，请切换到英文键盘再试。	Console input could not be verified with this input method. Switch to an English keyboard and try again.
游戏未返回输入校验回执。请确认已进入非铁人单人地图，并用英文键盘重试。	The game did not confirm console input. Load a non-Ironman single-player map and retry with an English keyboard.
确认当前会话	Confirm game session
保存失败	Save failed
无法保存方案	Cannot save preset
删除指令	Delete command
从下拉列表选择，或输入自定义作弊码。	Choose a command or type your own.
执行记录无法写入磁盘	Could not save the activity log
当前游戏会话已变更，或有操作正在执行。	The game session changed or another operation is running.
连接游戏	Connect to game
请确认已进入本地单人非铁人地图，且游戏已暂停。	Confirm that a local non-Ironman single-player game is open and paused.
游戏会话已变更，或有操作正在执行。	The game session changed or another operation is running.
读取当前军备	Read current equipment
现役	In service
目标库存	Stock target
排产	Queue
补入	Add
一键应用	Apply
请确认已进入本地单人非铁人存档，并先暂停游戏。	Confirm that a local non-Ironman single-player game is open and paused.
字号	Text size
一键补燃油	Refill fuel
当前方案	Preset
默认方案	Default preset
另存为…	Save as…
搜索作弊	Search
仅已勾选	Selected only
添加	Add
指令详情	Command details
详情	Details
阵营管理	Factions
未连接游戏	Offline
已找到游戏窗口	Game found
等待游戏回到前台 · {0}	Waiting for game · {0}
已收到核验结果 · {0}	Game results verified · {0}
执行已结束 · {0}	Run ended · {0}
复制本条结果	Copy this result
复制失败，请重试。	Could not copy. Try again.
已复制该条结果。	Result copied.
重新进入本地非铁人单人地图，再从游戏内打开管理器。	Re-enter a local non-Ironman single-player map, then open the manager from the game.
切回游戏并确认地图在前台，再打开管理器。先核对本轮已经发送的项目。	Return to the game map, then open the manager. Check the items already sent in this run first.
确认后松开键盘和鼠标，等游戏内进度提示结束。先核对本轮已经发送的项目。	After confirming, release the keyboard and mouse and wait for in-game progress to finish. Check the items already sent first.
先关闭游戏控制台，再到「快捷键设置」核对控制台键。	Close the game console, then check its key in Shortcut settings.
请进入本地非铁人单人地图并暂停，再打开管理器。	Enter and pause a local non-Ironman single-player map, then open the manager.
先在游戏中核对当前状态，再决定是否需要手动重复。	Check the current state in the game before deciding whether to repeat the command.
先在游戏里选中一名陆军将领，再点「增加将领经验」。	Select an army leader in the game, then choose Leader XP.
请在游戏里核对该开关效果。管理器需要读到状态才能切换。	Check the toggle in the game. The manager needs to read its current state before changing it.
先查看本次结果中的科研指令，再核对已解锁的装备。	Review the research commands from this run, then check which equipment is unlocked.
在地图调试信息中确认省份 ID，再编辑传送指令。	Check the province ID in the map debug information, then edit the teleport command.
根据游戏报错核对指令参数和目标。	Use the game error to check the command parameters and target.
返回游戏	Back to game
已勾选	Selected
未勾选	Not selected
没有匹配的指令	No matching commands
当前方案无指令	This preset is empty
取消	Cancel
作弊码	Command
勾选到当前方案	Enable in this preset
指令格式有误	Invalid command
游戏控制台键	Game console key
反引号 / ~	Backtick / ~
默认 F6，仅在游戏位于前台时打开主界面。	Default: F6. Opens the main window while the game is in front.
无效快捷键 {0}，示例 Ctrl+Shift+F6。	Invalid shortcut {0}. Example: Ctrl+Shift+F6.
快捷键有误	Invalid hotkey
未读取到可选装备型号。	No selectable equipment models found.
补充数量	Amount to add
请先选中一种装备型号。	Select one equipment model.
补充装备	Add equipment
未发送：游戏窗口未能稳定回到前台。	Not sent: the game did not stay in the foreground.
未发送：游戏窗口已经关闭。	Not sent: the game window closed.
连接超时，未发送命令。请从游戏前台重新连接。	Connection timed out. Return to the game and try again.
自定义	Custom
请清空下方参数框，或在作弊码框仅保留指令名称。	Clear the arguments box or leave only the command name in the command field.
请确认已进入本地单人非铁人存档，游戏已暂停。确认后会切回游戏，右下角显示执行进度。	Confirm that the local non-Ironman game is paused. The manager returns to the game and shows progress at the bottom right.
请确认已进入本地单人非铁人存档，游戏已暂停。	Confirm that the local non-Ironman game is paused.
确认后会切回游戏，右下角显示执行进度。	Execution returns to the game and shows progress at the bottom right.
关闭	Close
本次没有需要提交的项目。	Nothing to apply.
56 之路已安装	Road to 56 installed
未发送：等待松开键鼠超时。	Not sent: timed out waiting for keys and buttons to be released.
已读取本局军备。	Read current equipment.
已刷新本局国家、阵营和成员。	Countries, factions and members refreshed.
Windows 快捷键监听未启动	Windows hotkey listener could not start
无法建立键盘或鼠标监听。	Could not initialize keyboard or mouse monitoring.
军备状态已变化，请重新确认。	Equipment changed. Review the new figures.
未识别到游戏安装	Game installation not found
领导国	Leader
成员	Member
无阵营	Unaffiliated
国家	Country
阵营	Faction
阵营身份	Role
政体	Ideology
宗主国	Overlord
交战	At war
国家代码	Tag
Faction Manager | 阵营与国际组织管理器	Countries & Factions · HOI4 Cheat Manager
待核验	Unverified
主权独立	Sovereign
确认运行中修改	Confirm in-game change
保存阵营预设	Save faction preset
预设名称	Preset name
应用阵营预设	Apply faction preset
进入游戏后，从主界面打开阵营管理。	Once in the game, open Countries & factions from the main window.
全部身份	All roles
等待游戏数据	Waiting for game data
未连接	Not connected
编辑国家	Edit country
设置 AI 退出限制	AI exit restriction
允许自由创建阵营	Allow faction creation
允许自由加入阵营	Allow joining
允许自由退出阵营	Allow leaving
允许战争期间退出阵营	Allow leaving at war
已连接游戏，点击「刷新游戏数据」读取本局国家。	Game connected. Click Refresh to load countries.
刷新时会短暂切回游戏。请先暂停并关闭控制台。	Refresh briefly returns to the game. Pause and close the console first.
已识别规则子 Mod	Faction rules mod detected
可使用原生阵营操作	Native faction actions available
保留当前政体	Keep current ideology
确认修改国家	Confirm country changes
输入阵营名称（中文、日文或英文）	Enter a faction name in Chinese, Japanese or English
请先选择要保存的阵营。	Select a faction first.
请先连接游戏并保存一个阵营预设。	Connect to the game and save a faction preset first.
选择一个国家或目标阵营。	Select a country or target faction.
替换阵营预设	Replace faction preset
阵营与国际组织管理器	Countries & factions
阵营管理器	Faction Manager
刷新游戏数据	Refresh
搜索国家或阵营	Search
目标阵营	Target faction
保存当前阵营为预设	Save faction preset
选择并应用预设	Apply preset
是	Yes
否	No
AI 退出限制已启用	AI exit restriction on
AI 退出限制关闭	AI exit restriction off
自治点数增减	Autonomy point change
自定义国名	Custom country name
空项保留当前值。自定义国名使用独立国名 Mod，首次启用可能需要重开游戏。	Blank fields keep their values. Custom names use a local mod and may require a restart.
请核对国家设置	Check country settings
应用修改	Apply changes
启用	Enable
应用前将预览成员变动及交战风险。	Review proposed membership changes and wartime effects before applying.
AI 退出限制设置无效。	Invalid AI exit restriction.
预览并应用	Preview and apply
玩家	Player
阵营操作	Factions
规则与预设	Rules & presets
已选国家	Selected country
开关设置	Rule settings
管理国家	Countries
正在等待游戏回到前台…	Waiting for the game window…
执行结果 · 请查看	Check execution results
执行完成	Execution complete
执行中断	Execution interrupted
按 {0} 打开主界面，点「查看结果」	Press {0}, then choose View results
已处理 {0}/{1}	Processed {0}/{1}
已确认	Confirmed
已回读无变化	Verified unchanged
报错	Errors
无变化	No change
跳过	Skipped
确认	Confirmed
按 {0} 查看详情	Press {0} for details
{0}。点数未变，可能已到上限。	{0}. The readback was unchanged. The points may be capped.
无法回读唯一玩家国的点数。	Could not read points for the single player country.
前后回执的玩家国不同。	The player country changed between readings.
点数回读未完成。{0}	Point readback did not finish. {0}
已跳过	Skipped
已发送待核验	Sent, unverified
游戏报错	Game error
本次没有符合条件的指令。	No commands matched this action.
正在关闭控制台并整理结果…	Closing the console and collecting results…
正在批量提交 {0} 条指令	Submitting a batch of {0} commands
鼠标传送已开启，可在地图点目的地	Mouse teleport is on. Choose a destination on the map.
状态未知，跳过。	Unknown state. Skipped.
安装文档未登记，跳过。	Not documented by this installation. Skipped.
未读到完成回执。	No completion response was read.
游戏确认已完成。	Game confirmed completion.
当前版本或权限无法读取开关状态，跳过。	The switch state could not be read. Skipped.
游戏版本 {0} · {1} · 状态未知，本次未发送指令。	Game version {0} · {1} · State unknown. No command was sent.
游戏窗口已更换或关闭。	The game window changed or closed.
无法核对游戏程序的文件指纹。	Could not verify the game executable fingerprint.
此游戏构建尚未适配开关识别。	Switch detection is unavailable for this game build.
此游戏构建尚未适配这条指令的开关识别。	This switch is not supported on this game build.
Windows 拒绝读取游戏进程。请检查游戏与管理器是否以相同权限运行。	Windows denied read access. Check that the game and manager run at the same privilege level.
无法打开游戏进程读取状态。	Could not open the game process to read its state.
无法定位当前游戏进程的主模块。	Could not locate the main game module.
未读到有效的游戏提示状态。	Could not read a valid tooltip state.
未能完整读取游戏开关值。	Could not read the complete switch value.
游戏返回的开关值无效或不一致。	The switch values returned by the game are invalid or inconsistent.
开关状态读取器未连接。	The switch reader is unavailable.
状态未知，本次未发送指令。	State unknown. No command was sent.
持续开关使用原生无参数指令，跳过。	A toggle takes no arguments. Skipped.
无法确认游戏用户目录。	Could not confirm the game profile directory.
未读到设置回执，状态未知。	No confirmation. State unknown.
未验证到唯一有效的陆军将领，跳过。	No unique eligible army leader could be confirmed. Skipped.
所选科技未确认完成，跳过装备补给。	Research completion was unconfirmed. Equipment skipped.
已发送（效果待游戏确认）	Sent. Effect not yet verified.
游戏报错，请查看控制台	Game reported an error. Check the console.
检测到新的键盘输入。	New keyboard input detected.
检测到鼠标左键操作。	Left mouse click detected.
检测到鼠标右键操作。	Right mouse click detected.
检测到鼠标滚轮操作。	Mouse wheel activity detected.
管理器正在关闭。	The manager is closing.
一次性	One-time
补给	Refill
持续开关	Toggle
需要目标	Targeted
解锁常规科技	Unlock regular tech
放宽将领特质限制	Relax leader trait rules
增加人力	Add manpower
解除外交条件	Relax diplomacy
AI 同意外交请求	AI accepts diplomacy
鼠标瞬间移动	Mouse teleport
瞬间建造	Instant construction
瞬间训练	Instant training
放宽并加速国策	Fast and unrestricted focuses
瞬间取得战争目标	Instant war goals
点击科技即研究	Research on click
增加指挥点数	Add command power
增加稳定度	Add stability
增加战争支持度	Add war support
增加政治点数	Add political power
增加当前将领经验	Give selected leader XP
增加最新型号装备	Add latest equipment
增加陆海空军经验	Add service XP
解锁特别项目	Unlock special projects
补充燃油	Refill fuel
补充指定装备	Add specific equipment
布尔开关	Boolean switch
解锁后无法撤销	Unlocks are permanent.
已分配特质不会撤销	Assigned traits remain.
累计生效	Adds to the current total.
可能影响 AI；已执行外交行动不会撤销	May affect the AI. Completed diplomacy remains.
直接影响 AI；已执行外交行动不会撤销	Affects the AI. Completed diplomacy remains.
在游戏选择部队，再用鼠标指定目的地；也可填省份 ID	Select units, then click a destination or enter a province ID.
可能同时影响 AI；已完工项目不会撤销	May affect the AI. Completed projects remain.
AI 影响范围待实测；已完工项目不会撤销	AI effects still need testing. Completed projects remain.
可能同时影响 AI；已完成国策不会撤销	May affect the AI. Completed focuses remain.
AI 影响范围待实测；已取得目标不会撤销	AI effects still need testing. Existing war goals remain.
已研究科技不会撤销	Researched technology remains unlocked.
仍受游戏上限约束	Subject to the game's limits.
需有效陆军将领；已增加经验不会撤销	Requires an eligible army leader. Granted XP remains.
累计生效；仅取得当前可用装备	Adds currently available equipment.
解锁后无法撤销，可能创建科学家	Unlocks are permanent. May create scientists.
受燃油库容量限制	Limited by fuel storage capacity.
累计生效，填写数量和装备型号 ID	Additive. Enter an amount and model ID.
已发生的效果不会撤销	Completed effects remain.
创建阵营	Create faction
更名	Rename faction
发起内战	Start civil war
定向投降	Directed surrender
推荐指令	Recommended cheats
领土与控制	Territory
搜索地图	Search map
操作	Action
输入中文地名、英文地名或数字 ID	Enter a place name or numeric ID
地点	Location
所属州	Containing state
使用所选地点	Use selection
正在读取启动器启用的地图数据…	Reading map data from the enabled playset…
尚未读取本机游戏目录，请稍后重新打开地图搜索。	Game files are still being detected. Reopen Map search in a moment.
地图数据读取失败。{0}	Could not read map data. {0}
未命名	Unnamed
共有 {0} 项，显示前 400 项。可继续缩小搜索范围。	Show first 400 of {0}. Refine your search for more specific results.
找到 {0} 个地点	{0} locations found
未找到匹配地点。	No matching locations.
选择地点及接收国，再读取当前归属与控制权。	Choose a location and recipient, then preview current ownership and control.
正在读取当前归属与控制权…	Reading current ownership and control…
正在核对变更结果…	Verifying the outcome…
确认执行	Confirm change
州归属 {0}   ｜   控制方 {1}	State owner {0}   |   Controller {1}
计划变更 {0} → {1}	Proposed change {0} → {1}
改前 {0} → 改后 {1}	Before {0} → After {1}
改前 {0} → 执行后读数 {1}	Before {0} → Observed after attempt {1}
预览时 {0}   ｜   最新读数 {1}	At preview {0}   |   Latest observation {1}
接收国 {0}	Recipient {0}
州 ID {0}	State ID {0}
未读取	Unavailable
已拒绝	Rejected
上次和谈结果	Last peace result
投降国	Surrendering country
请求和谈点数比例	Requested score share
游戏返回的和谈总点数	Total score from game
未返回	No score returned
白和平 · 不适用	White peace · Not applicable
当前投降进度 {0}	Current surrender progress {0}
指定目标指令	Target commands
作用	Effect
加入当前方案	Add to current profile
没有新的推荐指令可加入。	No new recommended cheats to add.
已添加 {0} 条推荐指令。可在作弊列表勾选。	Added {0} recommended cheats. Select them in the cheat list to enable them.
瞬间改装军舰	Instant ship refits
已改装的军舰不会恢复原配置	Ships keep the refits they have already received.
增加学说熟练度	Add doctrine mastery
熟练度和可选路线 ID	Mastery and optional track ID
突破点数和可选专业 ID	Points and optional specialization ID
增加特别项目突破点	Add special project breakthrough points
每日结算完成已启动的特别项目	Finish started special projects at the daily tick
跳过原型迭代及其奖励	Skips prototype iterations and their rewards.
简化决议费用与计时	Simplify decision costs and timers
可能同时影响 AI	May affect the AI.
立即完成海军登陆准备	Finish naval invasion preparation
忽略海军登陆制海权检查	Bypass naval superiority checks for invasions
显示地图调试信息与 ID	Show map debug information and IDs
请从专用界面填写目标并确认。	Enter and confirm the target in the dedicated tool.
推荐指令的参数格式无效。	Invalid arguments for this recommended cheat.
更改州归属	Change state ownership
更改省份控制	Change province control
州 ID	State ID
省份 ID	Province ID
接收国	Recipient
读取并预览	Read and preview
请输入有效的数字 ID。	Enter a valid numeric ID.
在本局地图数据中找不到唯一的州或陆地省份。请核对 ID 类型。	No unique state or land province was found in the active map. Check the ID type.
地图归属回执不完整，请刷新或核对 ID。	The territory response is incomplete. Refresh or check the ID.
请先刷新游戏数据。	Refresh the game data first.
请选择唯一国家，或输入国家 TAG。	Select one country or enter its tag.
目标国家已变化，请刷新国家列表。	The target country changed. Refresh the country list.
已读取当前归属与控制权。	Current ownership and control read.
所选国家已经拥有这一归属或控制权。	The selected country already owns or controls this territory.
{0} · 州 ID {1}	{0} · State ID {1}
省份 ID {0}	Province ID {0}
当前州归属：{0}	Current state owner: {0}
当前控制方：{0}	Current controller: {0}
执行后：{0} → {1}	After applying: {0} → {1}
地图归属已变化，请重新预览。	Ownership or control changed. Preview the territory again.
地图操作已尝试提交，实际归属待核验。请重新预览。	Territory submission was attempted. Preview again to verify ownership or control.
已确认 {0} 的州归属为 {1}。	Confirmed {1} owns {0}.
已确认省份 {0} 由 {1} 控制。	Confirmed {1} controls province {0}.
完成限时任务	Finish timed mission
添加民族精神或顾问	Add national spirit or advisor
移除民族精神或顾问	Remove national spirit or advisor
白和平	White peace
强制投降	Force capitulation
目标国家	Target country
当前玩家国	Current player country
交战对手	Enemy country
决议 ID	Decision ID
理念 ID	Idea ID
确认所选操作	Confirm chosen action
请选择一个支持的目标操作。	Select a supported targeted action.
请输入单个有效的决议或理念 ID。	Enter a single valid decision or idea ID.
当前玩家国已变化，请重新选择。	The player country changed. Select again.
请选择两个不同的国家。	Select two different countries.
请选择正在交战的国家。	Select a country at war.
当前游戏文档未登记这条可用指令。	This command is not listed as available in the installed game documentation.
强制投降已提交，游戏会在下一次每日结算时处理。	Forced capitulation was submitted. The game processes it on the next daily tick.
游戏在下一次每日结算时处理。	The game processes this on the next daily tick.
限时任务指令已提交，请在决议界面核对结果。	Timed mission command submitted. Check the result in the decisions panel.
目标指令已尝试提交，游戏效果待核验。	Targeted command submission was attempted. Game effect unverified.
当前游戏状态不符合操作条件。	The current game state does not meet the conditions for this operation.
游戏已确认理念变更。	The game confirmed the idea change.
游戏已确认两国白和平。	The game confirmed white peace between the countries.
游戏已开启和平会议，请在游戏内处理和谈。	The game opened a peace conference. Complete the negotiations in-game.
确认定向投降	Confirm surrender
提交投降	Submit surrender
投降国：{0}	Surrendering country: {0}
当前投降进度：{0}	Current surrender progress: {0}
接收国（当前交战对手）	Recipient (current enemy)
胜方和谈点数比例（%）	Winner's peace conference score (%)
按游戏计算的和谈点数分配给胜方。100% 为全额，0% 为白和平。	Awards the winning side a share of the score calculated by the game. 100% awards the full score. 0% creates a white peace.
和谈点数比例须为 0–100 的整数。	The peace conference score percentage must be an integer between 0 and 100.
请选择接收投降的国家。	Select the country receiving the surrender.
所选国家没有可接收投降的交战对手。	The selected country has no current enemy to surrender to.
目标国已不存在或已投降，请核对本局战争状态。	The target no longer exists or has capitulated. Check the war in-game.
未能读到投降国，或当前存档不支持此操作。	The surrendering country could not be read, or the save does not support this action.
投降国和接收国必须不同。	The surrendering country and recipient must be different.
投降双方的信息发生变化，请刷新后重新选择。	One of the countries changed. Refresh and select again.
投降国与接收国必须正在交战。	The surrendering country and recipient must be at war.
目标国已投降。请先核对本局战争状态。	The target has already capitulated. Check the war in-game.
目标国已在和平会议中。	The target is already in a peace conference.
游戏返回了重复的投降进度，请刷新后重试。	The game returned duplicate progress readings. Refresh and try again.
未知	Unknown
{0} 向 {1} 投降。	{0} surrenders to {1}.
胜方和谈点数比例：{0}%	Winner's peace conference score: {0}%
点数比例为 0%，游戏将执行白和平。	A score percentage of 0% creates a white peace.
游戏将尝试开启有限和平会议，可能纳入双方的附属国。	The game will try to open a limited peace conference. Subjects on both sides may be included.
投降国是当前玩家国。此次操作可能结束当前战役。	The player country is surrendering. This may end the current campaign.
已读取最新投降进度和交战对手。	Current surrender progress and enemies loaded.
定向投降已尝试提交，请在游戏核对和平会议与战争状态。	Surrender submission attempted. Check the peace conference and war in-game.
定向投降已尝试提交，请在游戏核对和平会议与战争状态。 {0}	Surrender submission attempted. Check the peace conference and war in-game. {0}
交战或和平会议状态已变化，本次未提交。	The war or peace conference status changed before submission.
已确认 {0} 与 {1} 停止交战。	Confirmed that {0} and {1} are no longer at war.
已读取 {0} 的和谈总点数 {1}。	Read {0}'s total peace conference score of {1}.
内战	Civil war
叛军意识形态	Rebel ideology
叛军规模（%）	Rebel size (%)
确认发起内战	Confirm civil war
请选择叛军意识形态。	Choose a rebel ideology.
叛军规模须为 1–99 的整数。	Rebel size must be an integer from 1 to 99.
请选择政体已读到且当前没有内战的国家。	Select a country with a known government and no ongoing civil war.
当前政体：{0}	Current government: {0}
将在 {0} 发起内战。	Start a civil war in {0}.
叛军意识形态：{0}	Rebel ideology: {0}
叛军规模：{0}%	Rebel size: {0}%
游戏会划分领土和兵力。开战后可通过重载之前的存档恢复。	The game will split territory and forces. To undo the war, reload a save from before it began.
这个国家已处于内战中。	This country is already in a civil war.
还没有读到目标国家的政体，请先刷新。	The target country's government is unknown. Refresh the data first.
目标国信息已变化，请刷新后重新确认内战。	The target country changed. Refresh and confirm the civil war again.
内战指令已提交，效果待核验。请先刷新，确认双方状态。	Civil war command submitted. Refresh to verify the two sides.
内战指令已提交，效果待核验。请先刷新，确认双方状态。 {0}	Civil war command submitted. Refresh to verify the two sides. {0}
游戏条件已变化，本次未发起内战。	The game conditions changed before the civil war could start.
已确认内战：{0} ↔ {1}。	Civil war confirmed: {0} versus {1}.
已确认内战：{0} ↔ {1}。叛军领导人路线待核验。	Civil war confirmed: {0} versus {1}. The rebel leader's ideology subtype is unverified.
已确认叛军意识形态：{0}	Rebel ideology confirmed: {0}
请在国家列表选择所属阵营的成员或领导国。	Select a faction member or leader in the country list.
所选国家已不属于待更名阵营，请刷新后重新选择。	The selected country no longer belongs to the faction to be renamed. Refresh and select again.
阵营已经使用这个名称。	The faction already has this name.
阵营更名 · {0} → {1} · 领导国 {2}	Rename faction · {0} → {1} · Leader {2}
另一个阵营的名称也发生变化（领导国 {0}）。	Another faction's name also changed (leader {0}).
更换领导国	Change leader
添加成员	Add member
移除成员	Remove member
玩家加入	Join faction
玩家退出	Leave faction
转移国家	Transfer country
解散阵营	Disband faction
民主主义	Democratic
威权主义	Authoritarian
共产主义	Communist
法西斯主义	Fascist
自治领	Dominion
傀儡国	Puppet
殖民领	Colony
半吞并傀儡国	Integrated puppet
暂无读数	No reading
正在处理 {0}	Processing {0}
游戏内按 {0} 打开主界面	Press {0} in-game to open
{0} / {1} 已勾选	{0} / {1} selected
显示 {0} 条	{0} shown
{0} 条指令	{0} commands
请先进入本地单人非铁人地图，按 {0} 连接游戏。	Enter a local non-Ironman game and press {0} to connect.
等待游戏回到前台，准备{0}…	Waiting for the game to prepare {0}…
正在执行 · {0}	Running · {0}
游戏 {0} · 本地单人非铁人	Game {0} · Local non-Ironman
本次收到 {0} 项结果，请查看执行记录。	Received {0} results. See the activity log.
{0} 个国家  ·  {1} 个阵营  ·  玩家 {2}  ·  {3}	{0} countries · {1} factions · Player {2} · {3}
编辑国家 · {0}	Edit country · {0}
政体 · {0}	Ideology · {0}
宗主国 {0} · {1} · 自治比例 {2}	Overlord {0} · {1} · Autonomy {2}
已选 {0}	Selected {0}
目标 {0} · 领导国 {1} · {2} 国	Target {0} · Leader {1} · {2} countries
宗主国 {0}	Overlord {0}
自治点数 {0}，接近边界时请核对游戏结果	Autonomy points {0}. Check the in-game result near a threshold.
政体 {0} → {1}	Ideology {0} → {1}
国名 → {0}	Name → {0}
已确认政体 {0}	Ideology confirmed: {0}
已确认自治比例 {0} → {1}	Autonomy confirmed: {0} → {1}
已确认国名 {0}	Country name confirmed: {0}
游戏返回国名 {0}，请核对	Game returned {0}. Please check.
执行中断：{0}	Interrupted: {0}
未识别到控制台开合变化。请核对界面缩放、窗口模式及控制台按键。	The console did not open or close as expected. Check scaling, window mode and the console key.
无法从游戏控制台确认当前版本和本地会话。	Could not verify the game version and local session from the console.
执行中断：游戏失去了前台焦点。	Interrupted: the game lost focus.
未收到修改回执，请刷新核对实际结果。	No confirmation was received. Refresh to verify changes.
目标条件已变化，本次未应用。	The target conditions changed. Nothing was applied.
已是所需状态。	Already in the requested state.
请先在游戏中选中一名有效的陆军将领。	Select an eligible army leader in the game first.
请在游戏中先选中一名有效的陆军将领。	Select an eligible army leader in the game first.
部分指令会影响 AI，也可能产生无法撤销的效果。	Some commands affect the AI or make lasting changes.
鼠标传送安排在最后。请在控制台关闭后点选目的地。	Mouse teleport runs last. Choose a destination after the console closes.
输入阵营名称	Enter faction name
此入口只执行作弊指令。请在游戏中管理存档和会话。	This entry accepts cheat commands. Manage saves and sessions in the game.
未读取到库存。请确认已进入本地非铁人存档，并让游戏保持暂停。	Could not read the stockpile. Check that the local non-Ironman game is paused.
自定义名已写入本地国名 Mod。请启用「HOI4 Cheat Manager Country Names」并重启游戏，再打开同一存档，在编辑国家时重新应用同一国名。	The local name mod is prepared. Enable HOI4 Cheat Manager Country Names, restart the game, reload the same save and apply the same name again.
自治等级或宗主关系已变更。	Autonomy level or overlord changed.
未确认政体与选举设置	Ideology or election settings could not be confirmed
暂未核实自治比例变化，可能达到当前等级边界或等待游戏刷新	Autonomy change unverified. The value may be at a threshold or waiting for a game update.
宗主国或自治等级发生变化，请在游戏核对	The overlord or autonomy level changed. Check the game.
交战标志已变化，请在游戏核对	War status changed. Check the game.
请输入非零整数，可用 +200 或 -100 这样的格式。	Enter a nonzero integer, such as +200 or -100.
请填写要修改的项目。	Choose a change to apply.
目标国家已不存在，请刷新列表。	The target country no longer exists. Refresh the list.
仅已确认宗主国和自治资料的附属国可以调整点数。	Autonomy points require a subject with a confirmed overlord and autonomy details.
国名已变化或输入无效，请刷新后复核。	The country name changed or is invalid. Refresh and check again.
代码	Tag
身份	Role
北欧防务理事会成员国	Nordic Defence Council member
联合自治领	Associated dominion
北美自治领	North American dominion
奥匈藩属国	Austro-Hungarian subject
联合政府合作者	Coalition partner
合作政府	Collaboration government
欧盟成员国	EU member
自由市	Free city
支援装备	Support equipment
步兵装备	Infantry equipment
机械化装备	Mechanized equipment
反坦克炮	Anti-tank guns
防空炮	Anti-air guns
火炮	Artillery
轻型坦克	Light tanks
中型坦克	Medium tanks
重型坦克	Heavy tanks
战斗机	Fighters
近距支援机	Close air support
海军轰炸机	Naval bombers
战术轰炸机	Tactical bombers
战略轰炸机	Strategic bombers
运输机	Transport aircraft
潜艇	Submarines
驱逐舰	Destroyers
点击「刷新游戏数据」读取本局国家和阵营。	Click Refresh to load countries and factions.
请填写阵营名称。	Enter a name.
名称须为 1–80 字，可用中文、日文和英文。请移除控制字符及游戏脚本标记。	Use 1–80 characters. Chinese, Japanese and English are supported. Remove control characters and script markers.
国家 TAG 不符合游戏格式。	Invalid country tag.
未识别到本局玩家或所选操作。	Could not identify the player or selected action.
选择的国家已不在当前游戏。请刷新列表。	The selected country is no longer in the game. Refresh the list.
请选择一个有效阵营。	Select a valid faction.
请选择一个未加入任何阵营的创建国。	Select an unaffiliated country to found the faction.
新领导国必须是该阵营另一名现有成员。	Choose another current faction member as the new leader.
请选择要加入或转移的国家。	Select the country that will join or transfer.
该国已加入阵营。跨阵营操作请使用「转移国家」。	This country is already in a faction. Use Transfer country to change factions.
转移需要非领导国的现有成员。请先移交阵营领导权。	Only current non-leader members can transfer. Hand over leadership first.
请选择非领导国的实际成员。阵营领导国须先移交领导权。	Select a member that is not the leader. The leader must hand over leadership first.
请选择启用或关闭 AI 退出限制。	Choose whether to enable the AI exit restriction.
AI 退出限制已处于该状态。	The AI exit restriction already has that setting.
预设包含本局不存在的国家。	The preset contains countries not present in this game.
预设领导国必须未入盟，或已是当前阵营的领导国。	The preset leader must be unaffiliated or already lead the faction.
有预设成员已在其他阵营。请先核对并转移。	Some preset members belong to other factions. Review and transfer them first.
游戏已经符合该预设。	The game already matches this preset.
未收到修改回执。请刷新本局确认结果，系统不会重发。	No confirmation received. Refresh to verify changes; the operation will not be resent.
游戏状态已变更，已刷新。请重新确认操作。	The game state changed. Review the refreshed data and confirm again.
游戏拒绝操作。请检查阵营成员、交战状态和目标敌对关系。	The game rejected the action. Check membership, war status and hostile relations.
原生控制台未返回完整阵营快照。	The game did not return a complete faction snapshot.
无法确认处于本地单人地图，或本局数据未完整返回。	A local single-player map could not be verified, or the game returned incomplete data.
控制台未返回游戏日志探测。请确认已进入地图及当前游戏支持 eval_effect。	No game-log response. Check that the map is open and eval_effect is available.
当前玩家国没有船坞。	The player country has no dockyards.
未读到有现役需求且已解锁的受支持型号。	No supported, unlocked models with current demand were found.
同舰体改装在游戏舰队界面办理。此处为驱逐舰、潜艇预览新舰排产，每线申请 1 座船坞。同一设计每局自动提交一次。	Refit existing ships in the fleet view. This preview queues new destroyers or submarines with one dockyard per line. Each design is submitted once per session.
装备型号无法传给游戏。	The equipment model ID cannot be submitted.
指定装备需要填写数量和一个型号 ID。	Enter an amount and one equipment model ID.
未能读到本机 Steam 游戏资料。{0}	Could not read the local Steam game data. {0}
未能读取本局政体目录：{0}	Could not read the active ideologies: {0}
军备优化	Equipment upgrades
未读到目标开关状态。	The requested switch state was not confirmed.
关闭控制台后，使用游戏里的移动鼠标操作点目的地。	After the console closes, use the game's move input to pick a destination.
开关	Switch
游戏状态确认已开启。	Game confirmed the switch is on.
游戏状态确认已关闭。	Game confirmed the switch is off.
游戏确认已开启。	Game confirmed the setting is on.
游戏确认已关闭。	Game confirmed the setting is off.
已是开启状态。	Already on.
已是关闭状态。	Already off.
未确认	Unconfirmed
正在处理补给	Processing supplies
执行已选作弊 · {0}	Run selected · {0}
{0}已满（{1}），无需补充。	{0} is full ({1}). No refill needed.
{0}（增加 {1}）。	{0} (added {1}).
{0}。请在游戏核对实收数量与型号。	{0}. Check the actual quantity and model in-game.
游戏已确认：{0}	Game confirmed: {0}
政体或选举设置无法核验。	Could not verify ideology or election settings.
请先暂停。	Pause the game first.
关闭动作	Close
指令详述来自游戏版本日志，游戏内容保留原样。	Game-provided text remains in the game's language.
从当前方案删除「{0}」？	Remove “{0}” from this preset?
删除「{0}」并切回默认方案？	Delete “{0}” and switch back to the default preset?
用当前阵营配置替换「{0}」？	Replace “{0}” with the current faction setup?
已保存「{0}」，包含领导国及 {1} 个成员。	Saved “{0}” with its leader and {1} members.
已从本机文档识别 {0} / 19 条预设。游戏效果待实测。	Local documentation lists {0} of 19 presets. In-game effects require verification.
请确认已进入本地单人非铁人存档。	Confirm that this is a local non-Ironman single-player save.
"""
ENGLISH = dict(line.split("\t", 1) for line in _MESSAGES.strip().splitlines())


def format_pattern(template):
    chunks = []
    for literal, field, _, _ in Formatter().parse(template):
        chunks.append(re.escape(literal))
        if field is not None:
            chunks.append("(.+?)")
    return re.compile("".join(chunks), re.DOTALL)


TEMPLATES = tuple((format_pattern(source), target) for source, target in ENGLISH.items() if "{0}" in source)


def translate(message, language):
    if language != "en" or not message or not isinstance(message, str):
        return message
    if message in ENGLISH:
        return ENGLISH[message]
    for source, target in TEMPLATES:
        match = source.fullmatch(message)
        if match:
            return target.format(*(translate(value, language) for value in match.groups()))
    for delimiter in ("\n", "  ·  ", " · "):
        if delimiter in message:
            return delimiter.join(translate(part, language) for part in message.split(delimiter))
    for label in ("已确认", "已发送待核验", "已跳过", "游戏报错", "未执行", "已回读无变化"):
        if message.startswith(label + " ") and message[len(label) + 1:].isdigit():
            return ENGLISH[label] + " " + message[len(label) + 1:]
    return message
