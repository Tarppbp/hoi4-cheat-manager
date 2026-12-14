<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo-dark.png">
  <img src="logo-default.png" alt="HOI4 Cheat Manager" width="76" height="76">
</picture>

# HOI4 Cheat Manager · Quick start

[Download Windows x64 · v1.1.0](https://github.com/Tarppbp/hoi4-cheat-manager/releases/download/v1.1.0/HOI4-Cheat-Manager-v1.1.0-Windows-x64.zip) · [Release notes](https://github.com/Tarppbp/hoi4-cheat-manager/releases/tag/v1.1.0) · [简体中文](../README.md)

Microsoft Defender scanned the v1.1.0 Windows x64 ZIP and its extracted contents. No threats were detected in that scan. The executable is unsigned. [Download scan report](https://github.com/Tarppbp/hoi4-cheat-manager/releases/download/v1.1.0/HOI4-Cheat-Manager-v1.1.0-Defender-scan.txt) · [SHA-256 checksum](https://github.com/Tarppbp/hoi4-cheat-manager/releases/download/v1.1.0/SHA256SUMS.txt)

**Upgrading from an older release?** Close the old app and extract the full ZIP into a fresh folder. Your saved presets and in-game hotkey carry over. If you use a desktop shortcut, point it to the new executable.

![English desktop interface](main-window-en.png)

## What's new in v1.1

- **Adaptive navigation.** Switch between Cheats, Supplies, Discover and Factions in the sidebar. Smaller windows use tabs and a Settings menu. Text size, theme and language are saved.
- **Check the scope.** Type a name or command to filter instantly. Use the × button to clear only the search text. Choose **Preview visible only** to review a smaller batch or **Preview all** to go back. Neither changes your preset.
- **Undo a checkbox change.** Use the footer arrow or **More → Undo last checkbox change**. This restores the last checkbox edit. It cannot reverse in-game actions.
- **Quick fuel amounts.** Choose 10,000, 100,000 or 500,000 to fill the field. Review the amount before pressing **Refill fuel**. You can still enter any supported quantity.

## Getting started

1. Extract the full ZIP. Run `HOI4 Cheat Manager.exe` from the extracted folder and keep `_internal` beside it.
2. Open and pause a local, single-player non-Ironman game. Press **F6** in-game to open the manager. Use the language selector at the top right to switch between English and 简体中文. The choice is saved. Game and mod names keep the language supplied by the game.
3. Select the cheats you want and press **Run selected**. Review the commands and their parameters, then choose **Run and return to game**. Progress appears at the bottom right of the game in windowed or borderless mode. The overlay distinguishes batch submission from individual commands. Results are visible for 8 seconds while the game is in the foreground, or 15 seconds if they need review. Results remain available in the overlay for at most 60 seconds.
4. Press **F6** again when the run finishes. The main panel summarizes confirmed results and items to review. Open **View results** for individual errors, skips, unverified results or commands that were not sent. Clear **Only items to review** to see every command.
   The results list puts items that need review first. Command power and political power show before and after values when the game returns both readings.
5. **F6** is the only manager shortcut and can be customized in **Shortcut settings**. Use the main panel's buttons to run selections, turn off confirmed toggles, refill supplies, give leader XP or open **Factions**.

You can open a read-only plan from **Preview** before launching the game. Connect to a local non-Ironman game to enable execution. The **Activity log** opens in a separate resizable window.

## Run a single command or the full preset

- **Just teleport**. Press Ctrl+F in the manager and search for `tp`. A single match is selected automatically. Click **Run this only** in the details panel. In a narrow window, open **Details & run** first. Verify that only `tp` is listed before confirming. This leaves the preset's checkboxes unchanged. Once enabled, select units in the game and click a destination.
- **All checked commands**. Filtering does not limit a batch. When some checked commands are hidden, the top button reads **Run checked** and the preview reports how many lie outside the list. The 19 defaults can produce 21 results because `ff` expands to three focus settings.
- **Check the preview**. Unsupported toggles are marked **Likely skipped**. The manager checks the state again during execution and skips toggles whose state it cannot determine.

Inside the search box, press ↓ for the first result or Esc to reset filters. In the list, press Space to toggle a checkbox or double-click to edit.

## Supplies and equipment

Open **Supplies** in the sidebar or **Supplies & equipment** in the tabs to refill fuel, select a specific equipment model, or preview the separate army, navy and air force actions. Search by model ID or Chinese in-game name. **View results** shows the stockpile before and after a verified refill. If the first read fails, the refill is skipped. A failed read after submission leaves the result unverified. The game determines which units receive supplies from the stockpile.

## Countries and factions

Open **Factions** in the sidebar or top toolbar, then click **Refresh**. Click a column header to sort. The role filter shows leaders, members or unaffiliated countries, and the Overlord column shows subject relationships.

Renaming affects the faction of the selected country. The country and target faction appear on separate lines. Filtering the selected country out clears the selection and disables actions that need it.

Select a country and open **Edit country** to change its current ruling ideology or adjust a subject's autonomy points. To apply a custom name, enable **HOI4 Cheat Manager Country Names** if prompted, restart the game, reload the same save and apply the same name again. A separate Road to 56 save retained the custom name, ideology and autonomy after reload. Immediate name refresh requires a game readback.

Use **Territory** to search for a state or land province by place name or ID, check the current owner or controller, and preview the recipient. The result shows what the game reported after the attempt. The country tools also provide civil-war and directed-surrender forms. Review the recipient and score share before submitting a surrender.

## Verification

The v1.1.0 public source passed 83 tests. We checked 216 layout combinations, 108 simulated overlay states and 168 sorting passes using sample countries. The extracted Windows build started and closed in both languages without changing the test profiles. This release did not repeat in-game tests. The following results come from earlier releases.

On HOI4 **1.20.2.0 (Steam build 27269202)**, the manager reads the current state of `yesman`, `nocb`, `tp`, `ic` and `it`. In a paused Road to 56 session, all five started off. Two consecutive clicks on **Run selected** enabled each toggle once on the first run and sent zero toggle commands on the second. Unrecognized builds, unsupported individual switches and read failures have separate result details.

The v1.0.0 public source passed 66 unit tests. Overlay layout checks covered both languages, both themes, and all three text sizes. The 1.0 RC public source passed 65 unit tests. The extracted Windows package started with Chinese and English profiles and retained all 19 defaults. In a separate Road to 56 save, faction refresh worked and `nocb` and `tp` stayed enabled across two runs. Earlier game tests checked territory, faction names and civil war after reloading, and opened a peace conference from the Windows form. Physical F6 input, each default's in-game effect, score shares from a war with earned points, and AI-initiated faction departures still await release testing.
