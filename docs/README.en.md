# HOI4 Cheat Manager · Quick start

[Stable Windows x64 download](https://github.com/Tarppbp/hoi4-cheat-manager/releases/latest) · [简体中文](../README.md)

Microsoft Defender scanned the v1.0.3 Windows x64 ZIP and its extracted contents. No threats were detected in that scan. [Download scan report](https://github.com/Tarppbp/hoi4-cheat-manager/releases/download/v1.0.3/HOI4-Cheat-Manager-v1.0.3-Defender-scan.txt) · [SHA-256 checksum](https://github.com/Tarppbp/hoi4-cheat-manager/releases/download/v1.0.3/SHA256SUMS.txt)

The updated light and dark themes use roomier rows and adapt to larger text. In wide windows, select or clear a command from its details panel. In the search box, press ↓ to focus the first result or Esc to reset filters. In the list, press Space to toggle a selection or double-click to edit. Filtering changes visibility only. Review the full selection before running it.

![English desktop interface](main-window-en.png)

1. Extract the full ZIP. Run `HOI4 Cheat Manager.exe` from the extracted folder and keep `_internal` beside it.
2. Open and pause a local, single-player non-Ironman game. Press **F6** in-game to open the manager. Use **Language** at the top right to switch between English and 简体中文. The choice is saved. Game and mod names keep the language supplied by the game.
3. Select the cheats you want and press **Run selected**. Review the commands and their parameters, then choose **Run and return to game**. Progress appears at the bottom right of the game in windowed or borderless mode. The overlay distinguishes batch submission from individual commands. Results are visible for 8 seconds while the game is in the foreground, or 15 seconds if they need review. Results remain available in the overlay for at most 60 seconds.
4. Press **F6** again when the run finishes. The main panel summarizes confirmed results and items to review. Open **View results** for individual errors, skips, unverified results or commands that were not sent. Clear **Only items to review** to see every command.
   The results list puts items that need review first. Command power and political power show before and after values when the game returns both readings.
5. **F6** is the only manager shortcut and can be customized in **Shortcut settings**. Use the main panel's buttons to run selections, turn off confirmed toggles, refill supplies, give leader XP or open **Factions**.

You can open a read-only plan from **Run selected** before launching the game. Connect to a local non-Ironman game to enable execution. On a narrow window, select a command and choose **Details** to see its parameters and effect.

## Supplies and equipment

Open **Supplies & equipment** to refill fuel, select a specific equipment model, or preview the separate army, navy and air force actions. Search by model ID or Chinese in-game name. **View results** shows the stockpile before and after a verified refill. If the first read fails, the refill is skipped. A failed read after submission leaves the result unverified. The game determines which units receive supplies from the stockpile.

## Countries and factions

Open **Factions** from the main panel, then click **Refresh**. Click a column header to sort. The role filter shows leaders, members or unaffiliated countries, and the Overlord column shows subject relationships.

Select a country and open **Edit country** to change its current ruling ideology or adjust a subject's autonomy points. To apply a custom name, enable **HOI4 Cheat Manager Country Names** if prompted, restart the game, reload the same save and apply the same name again. A separate Road to 56 save retained the custom name, ideology and autonomy after reload. Immediate name refresh requires a game readback.

Use **Territory** to search for a state or land province by place name or ID, check the current owner or controller, and preview the recipient. The result shows what the game reported after the attempt. The country tools also provide civil-war and directed-surrender forms. Review the recipient and score share before submitting a surrender.

On HOI4 **1.20.2.0 (Steam build 27269202)**, the manager reads the current state of `yesman`, `nocb`, `tp`, `ic` and `it`. In a paused Road to 56 session, all five started off. Two consecutive clicks on **Run selected cheats** enabled each toggle once on the first run and sent zero toggle commands on the second. Unrecognized builds, unsupported individual switches and read failures have separate result details.

The v1.0.0 public source passed 66 unit tests. Overlay layout checks covered both languages, both themes, and all three text sizes. The 1.0 RC public source passed 65 unit tests. The extracted Windows package started with Chinese and English profiles and retained all 19 defaults. In a separate Road to 56 save, faction refresh worked and `nocb` and `tp` stayed enabled across two runs. Earlier game tests checked territory, faction names and civil war after reloading, and opened a peace conference from the Windows form. Physical F6 input, each default's in-game effect, score shares from a war with earned points, and AI-initiated faction departures still await release testing.
