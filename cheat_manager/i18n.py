"""UI translations. Game IDs and player-entered values are stored as entered."""

import re
from string import Formatter


LANGUAGES = {"zh-CN": "简体中文", "en": "English"}
DEFAULT_LANGUAGE = "zh-CN"

# A tab is reserved as the separator, so UI titles may contain vertical bars.
_MESSAGES = r"""
语言	Language
作弊列表	Cheats
补给与军备	Supplies & equipment
HOI4 作弊管理器	HOI4 Cheat Manager
HOI4 Cheat Manager | 作弊管理器	HOI4 Cheat Manager
所有类型	All types
执行已选作弊	Run selected
执行所选	Run selected
关闭持续作弊	Turn off
补充资源与装备	Refill supplies
补充资源、点数及装备	Refill resources and gear
增加将领经验	Give leader XP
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
快捷键设置	Hotkeys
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
清除筛选	Clear filters
编辑	Edit
删除	Delete
取消勾选	Clear
勾选结果	Select
停用执行快捷键	Disable hotkeys
启用执行快捷键	Enable hotkeys
执行快捷键已停用。	Action hotkeys disabled.
快捷键已停用	Hotkeys disabled
删除作弊方案	Delete preset
选择一条指令以查看效果、参数和适用条件。	Select a command to see its effect, arguments and conditions.
自定义指令	Custom command
请查看本机游戏文档确认指令效果和限制。	See your game documentation for effects and limitations.
编辑作弊码	Edit command
添加作弊码	Add command
参数	Arguments
请从 Windows 任务栏切回游戏。	Switch back to the game from the Windows taskbar.
请等待当前操作完成。	Wait for the current operation to finish.
当前方案没有符合此操作的已选指令。	This preset has no selected commands for that action.
确认执行	Run
请先进入本地单人非铁人局并暂停，然后从游戏打开管理器。	Pause a local non-Ironman single-player game and open the manager in-game.
正在读取本局启用模组的装备和中文名称…	Reading equipment from the active mods…
搜索中文名称或型号 ID，选中装备后填写补充数量。	Search by Chinese name or model ID. Select a model, then enter the amount.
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
快捷键暂不可用	Hotkeys are unavailable
请检查本机游戏识别与执行记录。	Check game detection and the activity log.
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
搜索作弊	Search cheats
仅已勾选	Selected only
添加	Add
指令详情	Command details
详情	Details
阵营管理	Countries & factions
返回游戏	Back to game
已启用，仅响应前台游戏	Enabled while the game is in front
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
示例  Ctrl+Shift+F8。支持 F1–F24、字母、数字及方向键。	Example: Ctrl+Shift+F8. F1–F24, letters, digits and arrow keys are supported.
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
从游戏前台按阵营快捷键连接。	Use the faction hotkey while the game is in front.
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
请在游戏前台按阵营快捷键，建立本局连接。	Use the faction hotkey with the game in front to connect.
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
阵营操作	Faction actions
规则与预设	Rules & presets
已选国家	Selected country
开关设置	Rule settings
管理国家	Countries
F7 阵营管理	F7 Countries & factions
正在等待游戏回到前台…	Waiting for the game window…
执行结果 · 请查看	Check execution results
执行完成	Execution complete
已确认	Confirmed
已跳过	Skipped
已发送待核验	Sent, unverified
游戏报错	Game error
本次没有符合条件的指令。	No commands matched this action.
正在关闭控制台并整理结果…	Closing the console and collecting results…
鼠标传送已开启，可在地图点目的地	Mouse teleport is on. Choose a destination on the map.
状态未知，跳过。	Unknown state. Skipped.
安装文档未登记，跳过。	Not documented by this installation. Skipped.
未读到完成回执。	No completion response was read.
游戏确认已完成。	Game confirmed completion.
当前版本或权限无法读取开关状态，跳过。	The switch state could not be read. Skipped.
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
不可用 F9 撤销	F9 cannot reverse this result.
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
不可用 F9 撤销，可能创建科学家	F9 cannot reverse this result. May create scientists.
受燃油库容量限制	Limited by fuel storage capacity.
累计生效，填写数量和装备型号 ID	Additive. Enter an amount and model ID.
已发生的效果不会撤销	Completed effects remain.
创建阵营	Create faction
更名	Rename faction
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
快捷键冲突	Shortcut conflict
请先暂停。	Pause the game first.
关闭动作	Close
指令详述来自游戏版本日志，游戏内容保留原样。	Game-provided text remains in the game's language.
从当前方案删除「{0}」？	Remove “{0}” from this preset?
删除「{0}」并切回默认方案？	Delete “{0}” and switch back to the default preset?
用当前阵营配置替换「{0}」？	Replace “{0}” with the current faction setup?
已保存「{0}」，包含领导国及 {1} 个成员。	Saved “{0}” with its leader and {1} members.
已从本机文档识别 {0} / 19 条预设。游戏效果待实测。	Local documentation lists {0} of 19 presets. In-game effects require verification.
请确认已进入本地单人非铁人存档。	Confirm that this is a local non-Ironman single-player save.
建议先暂停。F8 可解锁科技并增加库存，部分效果会影响 AI。	Pause first. F8 may unlock technology and add stockpiles. Some effects also affect the AI.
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
    for label in ("已确认", "已发送待核验", "已跳过", "游戏报错"):
        if message.startswith(label + " ") and message[len(label) + 1:].isdigit():
            return ENGLISH[label] + " " + message[len(label) + 1:]
    return message
