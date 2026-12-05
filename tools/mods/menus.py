"""The menu mod: build its overrides from the original game data and repack.

    python tools/mods/menus.py

Game data is never committed, so this mod is kept as a recipe: decompile the
original scene (tools/assets), apply the edits below, write the result as
plain Lua source into mods/overrides/, then run the asset toolkit's repack.
The game's Lua loads source as readily as bytecode. The runtime reads
mods/build/game/ over game/ (RECOMP_OVERLAY_DIR, on by default in main.c;
ini [Game] Mods=0 turns it off), so nothing in game/ changes.

Edits:
  1. Main menu without "Multiplayer" (Shell.rui Scenes/Main.scene: the
     $MutltiPlayer entries -- the game's own spelling -- of the AButton and
     Start action lists, and their text and help IDs).
  2. A QUIT item at the end of the main menu. It runs a new action, Quit,
     added to Scenes/Main.actions (tools/assets/rui_actions.py): $FlyButton
     -- the select sound and button animation every item plays -- then
     QuitGame(), a shell command src/recomp_manual.c registers (wrapper of
     0x00218140), which closes the window as the close button does. Item
     lists only take $actions; a bare Name() there is ignored.
  3. Its own label and help text, MainMenu_Quit and MainMenu_Quit_Help,
     added to Base.rui's StringTables/<lang>/StringTable.dat for all three
     languages (tools/assets/string_table.py), in the fonts of the
     "Choose Boarder" item above it.
  4. Options -> Game Options gains WINDOW (windowed / full screen) and
     RESOLUTION (720p / 1080p / 1440p / 4K) rows, read from and written to amped2.ini by
     src/recomp_manual.c (wrappers of 0x001EE6A0, which shows the values,
     and 0x001EE7E0, GameOptions_ComboChanged). Base.rui
     Scenes/Options_Game.scene gets the rows and their value lists, and
     .sceneData binds the free item slots Item5 and Item6 to them.
  5. OPTIONS becomes OPTIONS AND MODS (the MainMenu_Options string, which
     is also the Options screen's title). Its list (Shell.rui
     Scenes/Options.scene) loses XBOX LIVE OPTIONS and CREDITS and gains
     MODS AND GRAPHICS at the end.
  6. MODS AND GRAPHICS opens the Xbox Live options screen, rewritten
     (Base.rui Scenes/Options_Online.scene, which already has Game
     Options' combo-row layout): rows MODS (OFF / MOD PACKS / HD TEXTURES /
     ALL) and SCREEN SHAPE (16:9 / 21:9 / 32:9 / WINDOW, after a restart)
     in its own two rows, then UPSCALING (STANDARD / FSR), SHARPENING (OFF to
     HIGH), SNOWMEN AND GAPS (NORMAL / FAR / VERY FAR, their draw
     distance) and FRAME RATE (60 / DISPLAY / 120 / 144 / UNLIMITED, after
     a restart), whose value lists are new controls bound to the free item
     slots 3 to 6 in .sceneData. The item keeps the old action,
     $Options_Online, so Options.actions stays as it is.
     src/recomp_manual.c shows and saves the values ([Game] ModPacks,
     TexturePack and MarkerDistance, [Display] AspectRatio, Upscale,
     Sharpen and FrameRate in amped2.ini; wrappers of 0x001ED950 and 0x001EDF30).
  7. The loading screen before a level shows the RE-Amped2 splash art from
     the texture pack, so its controller labels (the Loading_Controller_*,
     LoadingMenu_* and Loading_Control*_TextNormal strings) are blanked.
     "LOADING ..." stays. With the texture pack off, the original controller
     picture shows without its labels.
  8. The pause menu's Options (Game.rui Scenes/Options_InGame.scene) loses
     XBOX LIVE OPTIONS.
  9. The button legends ("A=Select  B=Back", "X=Xbox Live" ...; the button
     icons are glyphs in the same strings) lose their navigation, Xbox Live
     and Xbox demos items, in every language. Items for other actions
     (Delete, page turns, skill points, save replay ...) stay.
 10. Career gains DEVELOPER CHALLENGES as its second item, under RIDE!
     (Shell.rui Scenes/MainCareer.scene; PLAN Phase 25). Its action,
     DevChallenges in Scenes/MainCareer.actions, opens the list screen
     (Career's list layout with its own items). The game opens only screen
     names it registers natively, so the list takes the place of an unused
     Xbox Live screen, Base.rui Scenes/PlayerFeedback.* (see
     dev_challenge.SCENE_NAME). It says NO CHALLENGES YET until
     tools/mods/dev_challenge.py's pack lists its challenges there.

Run it with the Python that has the asset toolkit's packages (numpy,
pillow): `py -3.10 tools/mods/menus.py` here.
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "game"
sys.path.insert(0, str(ROOT / "tools" / "assets"))
import rui_actions  # noqa: E402
import string_table  # noqa: E402
ASSETS = ROOT / "tools" / "assets" / "amped_assets.py"
SOURCE = ROOT / "mods" / "source"
OVERRIDES = ROOT / "mods" / "overrides"

MAIN_SCENE = "GuiPackages/Shell.rui/Scenes/Main.scene"
DROP_FROM_MAIN = {'"$MutltiPlayer"', '"MainMenu_Mutliplayer"', '"MainMenu_Mutliplayer_Help"'}
# Appended after the last entry of each list (keyed by that entry).
QUIT_AFTER = {
    '"$ChangeBoarder"': '"$Quit"',                            # AButton, Start
    '"MainMenu_ChangeBoarder"': '"MainMenu_Quit"',
    '"MainMenu_ChangeBoarder_Help"': '"MainMenu_Quit_Help"',
}

# New strings: key -> (the entry whose font and scale it takes, text by language)
STRINGS = {
    "MainMenu_Quit": ("MainMenu_ChangeBoarder", {
        "eng": "QUIT GAME", "fre": "QUITTER LE JEU", "ger": "SPIEL BEENDEN"}),
    "MainMenu_Quit_Help": ("MainMenu_ChangeBoarder_Help", {
        "eng": "Close RE-Amped2.", "fre": "Fermer RE-Amped2.",
        "ger": "RE-Amped2 beenden."}),
    # Career -> DEVELOPER CHALLENGES (edit 10).
    "Career_DevChallenges": ("Career_ChangeGear", {
        "eng": "DEVELOPER CHALLENGES", "fre": "DÉFIS DES DÉVELOPPEURS",
        "ger": "ENTWICKLER-CHALLENGES"}),
    "Career_DevChallenges_Help": ("Career_ChangeGear_Help", {
        "eng": "Race the developers' runs. For every 3 challenges won, you will"
               " be awarded a stat point to add to your board stats.",
        "fre": "Affrontez les descentes des développeurs. Tous les 3 défis"
               " gagnés, vous recevez un point à ajouter aux stats de votre planche.",
        "ger": "Fahre gegen die Läufe der Entwickler. Für je 3 gewonnene"
               " Challenges bekommst du einen Punkt für deine Board-Werte."}),
    "DevChal_None": ("Career_ChangeGear", {
        "eng": "NO CHALLENGES YET", "fre": "AUCUN DÉFI POUR L'INSTANT",
        "ger": "NOCH KEINE CHALLENGES"}),
    "DevChal_None_Help": ("Career_ChangeGear_Help", {
        "eng": "No developer challenges are installed yet. For every 3 challenges won,"
               " you will be awarded a stat point to add to your board stats.",
        "fre": "Aucun défi des développeurs n'est encore installé. Tous les 3 défis"
               " gagnés, vous recevez un point à ajouter aux stats de votre planche.",
        "ger": "Noch keine Entwickler-Challenges installiert. Für je 3 gewonnene"
               " Challenges bekommst du einen Punkt für deine Board-Werte."}),
    # Options -> Game Options: the PC settings (edit 4).
    "GameOptions_Window": ("GameOptions_Vibration", {
        "eng": "WINDOW", "fre": "FENÊTRE", "ger": "FENSTER"}),
    "GameOptions_Window_Help": ("GameOptions_Vibration_Help", {
        "eng": "Play in a window or full screen (F11 also switches).",
        "fre": "Jouer en fenêtre ou en plein écran (aussi avec F11).",
        "ger": "Im Fenster oder im Vollbild spielen (auch mit F11)."}),
    "GameOptions_Window_Windowed": ("GameOptions_Vibration_On", {
        "eng": "Windowed", "fre": "Fenêtre", "ger": "Fenster"}),
    "GameOptions_Window_Full": ("GameOptions_Vibration_On", {
        "eng": "Full screen", "fre": "Plein écran", "ger": "Vollbild"}),
    "GameOptions_Resolution": ("GameOptions_Vibration", {
        "eng": "RESOLUTION", "fre": "RÉSOLUTION", "ger": "AUFLÖSUNG"}),
    "GameOptions_Resolution_Help": ("GameOptions_Vibration_Help", {
        "eng": "Higher is sharper. Takes effect after a restart.",
        "fre": "Plus haut, plus net. Effectif au prochain lancement.",
        "ger": "Höher ist schärfer. Wirkt nach einem Neustart."}),
    # By the height the picture is drawn at, written as RenderScale=720p /
    # 1080p / 1440p / 4k (src/recomp_manual.c): 1, 1.5, 2 and 3 times the
    # game's 1280x720 mode. The keys keep their old 1x-4x names.
    **{f"GameOptions_Resolution_{n}x": ("GameOptions_Vibration_On", {
        "eng": name, "fre": name, "ger": name})
       for n, name in ((1, "720p"), (2, "1080p"), (3, "1440p"), (4, "4K"))},
    # Options and Mods (edits 5 and 6).
    "MainMenu_Options": ("MainMenu_Options", {
        "eng": "OPTIONS AND MODS", "fre": "OPTIONS ET MODS",
        "ger": "OPTIONEN UND MODS"}),
    "MainMenu_Options_Help": ("MainMenu_Options_Help", {
        "eng": "Customize your game settings and mods.",
        "fre": "Personnaliser les paramètres et les mods.",
        "ger": "Spieleinstellungen und Mods anpassen."}),
    "Options_Mods": ("Options_Cheats", {
        "eng": "MODS AND GRAPHICS", "fre": "MODS ET GRAPHISMES",
        "ger": "MODS UND GRAFIK"}),
    "Options_Mods_Help": ("Options_Cheats_Help", {
        "eng": "Mod packs, the texture pack, upscaling and more.",
        "fre": "Packs de mods et de textures, mise à l'échelle et plus.",
        "ger": "Mod-Pakete, Texturpaket, Hochskalierung und mehr."}),
    "ModsOptions_Upscale": ("LiveOptions_LiveVoice", {
        "eng": "UPSCALING", "fre": "MISE À L'ÉCHELLE", "ger": "HOCHSKALIERUNG"}),
    "ModsOptions_Upscale_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "FSR: sharper scaling to a large window (AMD FSR 1).",
        "fre": "FSR : agrandissement plus net en grande fenêtre (AMD FSR 1).",
        "ger": "FSR: schärfere Skalierung in große Fenster (AMD FSR 1)."}),
    "ModsOptions_Upscale_Standard": ("LiveOptions_LiveVoice_None", {
        "eng": "Standard", "fre": "Standard", "ger": "Standard"}),
    "ModsOptions_Upscale_FSR": ("LiveOptions_LiveVoice_None", {
        "eng": "FSR", "fre": "FSR", "ger": "FSR"}),
    "ModsOptions_Sharpen": ("LiveOptions_LiveVoice", {
        "eng": "SHARPENING", "fre": "NETTETÉ", "ger": "SCHÄRFE"}),
    "ModsOptions_Sharpen_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "Sharpens the finished picture (AMD FSR 1 RCAS).",
        "fre": "Accentue la netteté de l'image (AMD FSR 1 RCAS).",
        "ger": "Schärft das fertige Bild (AMD FSR 1 RCAS)."}),
    "ModsOptions_Sharpen_Off": ("LiveOptions_LiveVoice_None", {
        "eng": "Off", "fre": "Non", "ger": "Aus"}),
    "ModsOptions_Sharpen_Low": ("LiveOptions_LiveVoice_None", {
        "eng": "Low", "fre": "Faible", "ger": "Niedrig"}),
    "ModsOptions_Sharpen_Medium": ("LiveOptions_LiveVoice_None", {
        "eng": "Medium", "fre": "Moyenne", "ger": "Mittel"}),
    "ModsOptions_Sharpen_High": ("LiveOptions_LiveVoice_None", {
        "eng": "High", "fre": "Forte", "ger": "Hoch"}),
    "ModsOptions_Markers": ("LiveOptions_LiveVoice", {
        "eng": "SNOWMEN AND GAPS", "fre": "HOMMES NEIGE, GAPS",
        "ger": "SCHNEEMÄNNER, GAPS"}),
    "ModsOptions_Markers_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "How far away snowmen and gap sparkles show.",
        "fre": "Distance d'affichage des hommes neige et des gaps.",
        "ger": "Sichtweite von Schneemännern und Gap-Funkeln."}),
    "ModsOptions_Markers_Normal": ("LiveOptions_LiveVoice_None", {
        "eng": "Normal", "fre": "Normale", "ger": "Normal"}),
    "ModsOptions_Markers_Far": ("LiveOptions_LiveVoice_None", {
        "eng": "Far", "fre": "Loin", "ger": "Weit"}),
    "ModsOptions_Markers_VeryFar": ("LiveOptions_LiveVoice_None", {
        "eng": "Very far", "fre": "Très loin", "ger": "Sehr weit"}),
    "ModsOptions_Markers_Always": ("LiveOptions_LiveVoice_None", {
        "eng": "Always", "fre": "Toujours", "ger": "Immer"}),
    "ModsOptions_FrameRate": ("LiveOptions_LiveVoice", {
        "eng": "FRAME RATE", "fre": "IMAGES/SECONDE", "ger": "BILDRATE"}),
    "ModsOptions_FrameRate_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "Frames per second. Takes effect after a restart.",
        "fre": "Images par seconde. Effectif au prochain lancement.",
        "ger": "Bilder pro Sekunde. Wirkt nach einem Neustart."}),
    "ModsOptions_FrameRate_60": ("LiveOptions_LiveVoice_None", {
        "eng": "60", "fre": "60", "ger": "60"}),
    "ModsOptions_FrameRate_Display": ("LiveOptions_LiveVoice_None", {
        "eng": "Display", "fre": "Écran", "ger": "Bildschirm"}),
    "ModsOptions_FrameRate_120": ("LiveOptions_LiveVoice_None", {
        "eng": "120", "fre": "120", "ger": "120"}),
    "ModsOptions_FrameRate_144": ("LiveOptions_LiveVoice_None", {
        "eng": "144", "fre": "144", "ger": "144"}),
    "ModsOptions_FrameRate_Unlimited": ("LiveOptions_LiveVoice_None", {
        "eng": "Unlimited", "fre": "Illimitée", "ger": "Unbegrenzt"}),
    # Row 0: mod packs (and loose files) and the HD texture pack in one row,
    # which left row 1 free for the screen shape.
    "ModsOptions_Mods": ("LiveOptions_LiveVoice", {
        "eng": "MODS", "fre": "MODS", "ger": "MODS"}),
    "ModsOptions_Mods_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "Mod packs and the HD texture pack. Takes effect after a restart.",
        "fre": "Packs de mods et textures HD. Effectif au prochain lancement.",
        "ger": "Mod-Pakete und HD-Texturen. Wirkt nach einem Neustart."}),
    "ModsOptions_Mods_Off": ("LiveOptions_LiveVoice_None", {
        "eng": "Off", "fre": "Non", "ger": "Aus"}),
    "ModsOptions_Mods_Packs": ("LiveOptions_LiveVoice_None", {
        "eng": "Mod packs", "fre": "Packs de mods", "ger": "Mod-Pakete"}),
    "ModsOptions_Mods_Textures": ("LiveOptions_LiveVoice_None", {
        "eng": "HD textures", "fre": "Textures HD", "ger": "HD-Texturen"}),
    "ModsOptions_Mods_All": ("LiveOptions_LiveVoice_None", {
        "eng": "All", "fre": "Tous", "ger": "Alle"}),
    "ModsOptions_Shape": ("LiveOptions_LiveVoice", {
        "eng": "SCREEN SHAPE", "fre": "FORMAT D'ÉCRAN", "ger": "BILDFORMAT"}),
    "ModsOptions_Shape_Help": ("LiveOptions_LiveVoice_Help", {
        "eng": "Wider shows more of the mountain. Takes effect after a restart.",
        "fre": "Plus large, plus de montagne. Effectif au prochain lancement.",
        "ger": "Breiter zeigt mehr vom Berg. Wirkt nach einem Neustart."}),
    **{f"ModsOptions_Shape_{k}": ("LiveOptions_LiveVoice_None", {
        "eng": v, "fre": v, "ger": v}) for k, v in (("16x9", "16:9"), ("21x9", "21:9"),
                                                   ("32x9", "32:9"))},
    "ModsOptions_Shape_Window": ("LiveOptions_LiveVoice_None", {
        "eng": "Window", "fre": "Fenêtre", "ger": "Fenster"}),
}

# The loading screen before a level (edit 7): the controller labels are
# blanked (one space, in their own font) because the texture pack draws the
# RE-Amped2 splash art there instead of the controller pictures
# (Loading_Background, LoadingScreen2, Loading_Controller, Loading_Controls).
# "LOADING ..." and the tip screens' text stay.
BLANK = [f"Loading_Controller_{n}" for n in (
    "Accelerate", "Butter", "FlipSpin", "Grabs", "JibGrind", "LipTrick", "Pause",
    "ResetBoarder", "Turn", "andJump")] + [
    "LoadingMenu_JibSlideRail", "LoadingMenu_LipTrick"] + [
    f"Loading_Control{n}_TextNormal" for n in (
        "A", "AA", "B", "Back", "Pad", "RightPad", "Start", "Stick", "Stick2",
        "White", "X", "Y")]

# Button legends (edit 9): each is a list of "<button glyph(s)>=<action>"
# items. The items for plain navigation, Xbox Live and the Xbox demos go;
# items for anything else (Delete, page turns, skill points...) stay. The
# English text decides which items go, by position, and the same positions
# go in every language (the translations keep the item order; some glyphs
# differ, e.g. the French page-turn buttons). A legend left empty is blanked.
LEGEND_ITEM = r"(?:[\x01-\x1f](?:&?[\x01-\x1f])*|BACK) ?="
LEGEND_DROP = {"select", "back", "continue", "cancel", "unpause", "quit session",
               "return to game", "xbox live", "xbox demos", "live options",
               "friends", "submit", "skip instructions"}

# The pause menu's Options list (edit 8): XBOX LIVE OPTIONS goes. Its
# $Options_Online scene is the Mods screen now (edit 6), which the pause
# menu doesn't offer.
OPTIONS_INGAME_SCENE = "GuiPackages/Game.rui/Scenes/Options_InGame.scene"
OPTIONS_INGAME_DROP = {"$Options_Online", "Options_Online", "Options_Online_Help"}

# Options list (edit 5): the items dropped, and the one added at the end,
# per list of Scenes/Options.scene.
OPTIONS_SCENE = "GuiPackages/Shell.rui/Scenes/Options.scene"
OPTIONS_DROP = {"$Options_Online", "$PlayCreditsMovie", "Options_Online",
                "Options_Online_Help", "Options_Credits", "Options_Credits_Help"}
OPTIONS_ADD = {
    "AButton": "$Options_Online",       # the Mods screen keeps the scene name
    "Start": "$Options_Online",
    "HelpTextIDs": "Options_Mods_Help",
    "TextIDs": "Options_Mods",
}

# The Mods screen (edit 6): its rows, each with its value list (Lua controls
# 1 and 2, bound to item slots 1 and 2 by the original .sceneData). The row
# order is the one src/recomp_manual.c handles.
MODS_SCENE = "GuiPackages/Base.rui/Scenes/Options_Online.scene"
MODS_ROWS = [
    ("ModsOptions_Mods", ["ModsOptions_Mods_Off", "ModsOptions_Mods_Packs",
                          "ModsOptions_Mods_Textures", "ModsOptions_Mods_All"]),
    ("ModsOptions_Shape", ["ModsOptions_Shape_16x9", "ModsOptions_Shape_21x9",
                           "ModsOptions_Shape_32x9", "ModsOptions_Shape_Window"]),
]
# Rows 2 to 5 of the Mods and Graphics screen: new value lists (controls 4
# to 7, after the list box, control 3) bound to the free item slots 3 to 6.
# That fills the six rows on screen (a seventh would scroll, see below).
MODS_ROWS_ADDED = [
    ("ModsOptions_Upscale", ["ModsOptions_Upscale_Standard", "ModsOptions_Upscale_FSR"]),
    ("ModsOptions_Sharpen", ["ModsOptions_Sharpen_Off", "ModsOptions_Sharpen_Low",
                             "ModsOptions_Sharpen_Medium", "ModsOptions_Sharpen_High"]),
    ("ModsOptions_Markers", ["ModsOptions_Markers_Normal", "ModsOptions_Markers_Far",
                             "ModsOptions_Markers_VeryFar", "ModsOptions_Markers_Always"]),
    ("ModsOptions_FrameRate", ["ModsOptions_FrameRate_60", "ModsOptions_FrameRate_Display",
                               "ModsOptions_FrameRate_120", "ModsOptions_FrameRate_144",
                               "ModsOptions_FrameRate_Unlimited"]),
]
MODS_SLOTS = ["Item3", "Item4", "Item5", "Item6"]

# The rows added to Game Options, in order (rows 4 and 5 -- recomp_manual.c
# handles them), each with its value list. They take the two free item slots
# that are on screen, Item5 and Item6. A seventh row would scroll the list,
# and the value boxes stay with their slots when it scrolls (the game's own
# lists never scroll combo rows), so every value would show a row off. The
# picture format stays in amped2.ini (VideoModes).
GAME_OPTIONS_ROWS = [
    ("GameOptions_Window", ["GameOptions_Window_Windowed",
                            "GameOptions_Window_Full"]),
    ("GameOptions_Resolution", [f"GameOptions_Resolution_{n}x"
                                for n in (1, 2, 3, 4)]),
]
GAME_OPTIONS_SLOTS = ["Item5", "Item6"]


def run(*args):
    r = subprocess.run([sys.executable, str(ASSETS), *args])
    if r.returncode:
        sys.exit(f"amped_assets {' '.join(args)} failed")


def source_of(entry):
    """The decompiled original of an archive entry (decompiled on demand)."""
    path = SOURCE / entry
    if not path.exists():
        run("decompile", "--filter", entry)
    if not path.exists():
        sys.exit(f"could not decompile {entry}")
    return path.read_text(encoding="latin-1")


def write_override(entry, text, what):
    path = OVERRIDES / entry
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f"-- Amped 2 menu mod (tools/mods/menus.py): {what}\r\n" + text
    path.write_text(body, encoding="latin-1", newline="")
    print(f"wrote {path.relative_to(ROOT)}")


def main_menu():
    src = source_of(MAIN_SCENE)
    kept, dropped, added = [], 0, 0
    for line in src.splitlines():
        item = line.strip().rstrip(",")
        if item in DROP_FROM_MAIN:
            dropped += 1
            continue
        if item in QUIT_AFTER and not line.rstrip().endswith(","):
            indent = line[:len(line) - len(line.lstrip())]
            kept.append(line.rstrip() + ",")
            kept.append(indent + QUIT_AFTER[item])
            added += 1
            continue
        kept.append(line)
    if dropped != 4 or added != 4:
        sys.exit(f"{MAIN_SCENE}: expected 4 Multiplayer lines and 4 list ends,"
                 f" found {dropped} and {added}")
    write_override(MAIN_SCENE, "\r\n".join(kept) + "\r\n",
                   "main menu without Multiplayer, with QUIT at the end")


def main_actions():
    """Scenes/Main.actions plus the Quit action ($FlyButton; QuitGame())."""
    entry = "GuiPackages/Shell.rui/Scenes/Main.actions"
    with zipfile.ZipFile(GAME / "GuiPackages" / "Shell.rui") as z:
        f = rui_actions.read(z.read("Scenes/Main.actions"))
    if f.find("Quit"):
        sys.exit(f"{entry}: already has a Quit action")
    stmts = [b"$" + f.ref("FlyButton"), f.ref("QuitGame") + b"()"]
    # Sorted by name, as every shipped file is: appended at the end, the
    # game's lookup (a binary search, by the look of it) never found it.
    f.actions.append(rui_actions.Action("Quit", [], [(b"", stmts)]))
    f.actions.sort(key=lambda a: a.name)
    path = OVERRIDES / entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(rui_actions.write(f))
    print(f"wrote {path.relative_to(ROOT)}")


CAREER_SCENE = "GuiPackages/Shell.rui/Scenes/MainCareer.scene"
# Inserted after the first entry of each list (keyed by that entry).
DEV_AFTER = {
    '"$SelectLevel"': '"$DevChallenges"',                    # AButton, Start
    '"Career_PlayLevel"': '"Career_DevChallenges"',
    '"Career_PlayLevel_Help"': '"Career_DevChallenges_Help"',
}


def career_menu():
    """Career with DEVELOPER CHALLENGES second, under RIDE! (edit 10)."""
    src = source_of(CAREER_SCENE)
    kept, added = [], 0
    for line in src.splitlines():
        kept.append(line)
        item = line.strip().rstrip(",")
        if item in DEV_AFTER and line.rstrip().endswith(","):
            indent = line[:len(line) - len(line.lstrip())]
            kept.append(indent + DEV_AFTER[item] + ",")
            added += 1
    if added != 4:
        sys.exit(f"{CAREER_SCENE}: expected 4 lists starting with RIDE!, found {added}")
    write_override(CAREER_SCENE, "\r\n".join(kept) + "\r\n",
                   "Career with DEVELOPER CHALLENGES under RIDE!")


def career_actions():
    """Scenes/MainCareer.actions plus DevChallenges: $FlyButton, then
    PushMenu of the list screen, as the other items open their screens
    ($FlyButton flies the chosen button up to be the new screen's title)."""
    entry = "GuiPackages/Shell.rui/Scenes/MainCareer.actions"
    with zipfile.ZipFile(GAME / "GuiPackages" / "Shell.rui") as z:
        f = rui_actions.read(z.read("Scenes/MainCareer.actions"))
    if f.find("DevChallenges"):
        sys.exit(f"{entry}: already has a DevChallenges action")
    import dev_challenge
    stmts = [b"$" + f.ref("FlyButton"),
             f.ref("PushMenu") + b'("' + f.ref(dev_challenge.SCENE_NAME) + b'")']
    f.actions.append(rui_actions.Action("DevChallenges", [], [(b"", stmts)]))
    f.actions.sort(key=lambda a: a.name)      # the game looks them up sorted
    path = OVERRIDES / entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(rui_actions.write(f))
    print(f"wrote {path.relative_to(ROOT)}")


def dev_challenges_scene():
    """The DEVELOPER CHALLENGES screen with nothing installed (edit 10).
    tools/mods/dev_challenge.py's pack replaces it with its challenges."""
    import dev_challenge
    files = dev_challenge.scene_files(GAME, [(
        "$DevChal_None", "DevChal_None", "DevChal_None_Help",
        ["PlayMenuItemSelectSound()"])])
    for entry, data in files.items():
        path = OVERRIDES / dev_challenge.SCENE_ARCHIVE / entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"wrote {path.relative_to(ROOT)}")


def lua_list_append(src, name, items, start=0, indent=None):
    """Append quoted items to the list `name = { ... }` found after start."""
    import re
    pat = rf"^({indent if indent is not None else '[ ]*'}){name} = \{{[ ]*\r?$"
    m = re.compile(pat, re.M).search(src, start)
    if not m:
        sys.exit(f"list {name} not found")
    ind = m.group(1)
    close = re.compile(rf"^{ind}\}}", re.M).search(src, m.end())
    body_end = src.rfind("\n", 0, close.start())       # end of the last entry
    last = src[:body_end].rstrip("\r")
    add = "".join(f',\r\n{ind}  "{it}"' for it in items)
    return last + add + src[body_end:], m.start()


def game_options_scene():
    """Options_Game.scene: two more rows in the main list, and their value
    lists as controls 6 and 7 (Lua indices; the item slots bind to them)."""
    entry = "GuiPackages/Base.rui/Scenes/Options_Game.scene"
    src = source_of(entry)
    if "GameOptions_Window" in src:
        sys.exit(f"{entry}: already modded")
    key = src.index("HelpTextIDs = {")
    at = src.rfind("\n", 0, key) + 1          # its line, where the lists start
    ind = src[at:key]
    names = [r for r, _ in GAME_OPTIONS_ROWS]
    src, _ = lua_list_append(src, "HelpTextIDs", [n + "_Help" for n in names], at, ind)
    src, _ = lua_list_append(src, "Left", ["$ListComboLeft"] * len(names), at, ind)
    src, _ = lua_list_append(src, "Right", ["$ListComboRight"] * len(names), at, ind)
    states = src[src.index("States = {", at):]
    have = states[:states.index("}")].count('"Grid"')
    src, _ = lua_list_append(src, "States", ["Grid"] * max(0, len(names) + 4 - have), at, ind)
    src, _ = lua_list_append(src, "TextIDs", names, at, ind)
    # Value lists, appended to Controls (closing "  }," before DefaultAction).
    end = src.index("\n  },", src.index("Controls = {"))
    lists = "".join(
        ",\r\n    {\r\n      Items = {\r\n        TextIDs = {\r\n"
        + ",\r\n".join(f'          "{v}"' for v in values)
        + "\r\n        }\r\n      }\r\n    }"
        for _, values in GAME_OPTIONS_ROWS)
    src = src[:end].rstrip("\r") + lists + src[end:]
    write_override(entry, src, "Game Options: Window and Resolution rows")


def game_options_scene_data():
    """Options_Game.sceneData: bind the free item slots' grids to the new
    value lists. Item1-4 show controls 4, 2, 1, 5; Item5, Item6 and ItemLast
    none."""
    bind_slots("GuiPackages/Base.rui/Scenes/Options_Game.sceneData",
               GAME_OPTIONS_SLOTS, 6,
               "Game Options: item slots 5 and 6 bound to the new rows")


def mods_scene_data():
    """Options_Online.sceneData: Item1 and Item2 show controls 1 and 2, the
    old Live rows; Item3-6 none. Bind Item3 to Item6 to the added rows'
    value lists, controls 4 to 7."""
    bind_slots(MODS_SCENE + "Data", MODS_SLOTS, 4,
               "Mods and Graphics: item slots 3 to 6 bound to the new rows")


def bind_slots(entry, slots, first_control, what):
    """Bind each slot's free grid to a control, first_control upwards.
    ControlData is binary in a Lua string: per node a u16 name length, the
    name, the u16 control it shows (0xFFFF = none), a u16 node id, a u16
    child count."""
    src = source_of(entry)
    cd = src.index("ControlData = ")
    cd_end = src.index("\n", cd)
    data = src[cd:cd_end]
    markers = ["Item1\\", "Item2\\", "Item3\\", "Item4\\", "Item5\\",
               "Item6\\", "ItemLast\\", "TMP_Options_EntireListBox\\"]
    for i, slot in enumerate(slots):
        start = data.index(slot + "\\255\\255")
        end = min(p for p in (data.find(m, start + 1) for m in markers) if p > start)
        part = data[start:end]
        if part.count("grid\\255\\255") != 1:
            sys.exit(f"{entry}: {slot} has no free grid")
        part = part.replace("grid\\255\\255", f"grid\\{first_control + i:03d}\\000")
        data = data[:start] + part + data[end:]
    src = src[:cd] + data + src[cd_end:]
    write_override(entry, src, what)


def edit_lists(src, edit):
    """Rewrite the one-line quoted items of every list `name = { ... }`:
    edit(name, items) returns the new items (or None to keep the list)."""
    import re
    lines, out, i = src.splitlines(), [], 0
    while i < len(lines):
        m = re.match(r"^( *)(\w+) = \{$", lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        ind, name = m.groups()
        j = i + 1
        while lines[j].strip().startswith('"'):
            j += 1
        if lines[j] not in (ind + "}", ind + "},"):
            out.append(lines[i])            # a list of tables, not of items
            i += 1
            continue
        items = [ln.strip().rstrip(",")[1:-1] for ln in lines[i + 1:j]]
        new = edit(name, items)
        if new is None:
            out.extend(lines[i:j + 1])
        else:
            out.append(lines[i])
            out.extend(f'{ind}  "{it}"' + ("," if k < len(new) - 1 else "")
                       for k, it in enumerate(new))
            out.append(lines[j])
        i = j + 1
    return "\r\n".join(out) + "\r\n"


def options_scene():
    """Options: without XBOX LIVE OPTIONS and CREDITS, MODS at the end."""
    src = source_of(OPTIONS_SCENE)
    done = []

    def edit(name, items):
        if name not in OPTIONS_ADD:
            return None
        kept = [it for it in items if it not in OPTIONS_DROP]
        if len(kept) != len(items) - 2:
            sys.exit(f"{OPTIONS_SCENE}: {name} lacks the Live or Credits item")
        done.append(name)
        return kept + [OPTIONS_ADD[name]]

    src = edit_lists(src, edit)
    if sorted(done) != sorted(OPTIONS_ADD):
        sys.exit(f"{OPTIONS_SCENE}: lists edited: {done}")
    write_override(OPTIONS_SCENE, src,
                   "Options without Xbox Live and Credits, with Mods")


def options_ingame_scene():
    """The pause menu's Options: without XBOX LIVE OPTIONS."""
    src = source_of(OPTIONS_INGAME_SCENE)
    done = []

    def edit(name, items):
        kept = [it for it in items if it not in OPTIONS_INGAME_DROP]
        if len(kept) == len(items):
            return None
        done.append(name)
        return kept

    src = edit_lists(src, edit)
    if sorted(done) != ["AButton", "HelpTextIDs", "Start", "TextIDs"]:
        sys.exit(f"{OPTIONS_INGAME_SCENE}: lists edited: {done}")
    write_override(OPTIONS_INGAME_SCENE, src, "pause Options without Xbox Live")


def legend_items(text, loose=False):
    """Split a legend into its items: [(start, end)] spans of the text.
    loose: an item is any button glyph run after a space or at the start
    (some translations leave out the "=")."""
    import re
    pat = r"(?:^|(?<= ))[-](?:&?[-])*" if loose else LEGEND_ITEM
    starts = [m.start() for m in re.finditer(pat, text)]
    return [(s, starts[k + 1] if k + 1 < len(starts) else len(text))
            for k, s in enumerate(starts)]


def legend_drops(eng):
    """Positions of the items to drop, from the English legend."""
    import re
    drops = set()
    for k, (s, e) in enumerate(legend_items(eng)):
        action = re.sub(LEGEND_ITEM, "", eng[s:e], count=1).strip(" ").lower()
        if action in LEGEND_DROP:
            drops.add(k)
    return drops


def legends(tables):
    """Edit 9 on every language's table; tables = {lang: StringTable}."""
    eng = tables["eng"]
    n = 0
    for e in eng.entries:
        items = legend_items(e.text)
        if not items or items[0][0] > 1:
            continue                        # not a legend (text before the first button)
        drops = legend_drops(e.text)
        if not drops:
            continue
        for lang, table in tables.items():
            t = table.get(e.key)
            spans = legend_items(t.text) if t else []
            if t and len(spans) != len(items):
                spans = legend_items(t.text, loose=True)
            if len(spans) != len(items):
                if t:
                    print(f"  legend {e.key} ({lang}): item count differs, left as is")
                continue
            kept = "  ".join(t.text[s:e2].strip(" ") for k, (s, e2) in enumerate(spans) if k not in drops)
            table.set(e.key, kept or " ", e.key)
        n += 1
    print(f"legends: {n} edited")


def mods_scene():
    """The Xbox Live options scene as the Mods and Graphics screen: its two
    rows and their value lists replaced, rows added (MODS_ROWS_ADDED,
    their value lists appended to Controls), and the title."""
    src = source_of(MODS_SCENE)
    names = [r for r, _ in MODS_ROWS + MODS_ROWS_ADDED]
    value_lists = iter([v for _, v in MODS_ROWS])
    done = []

    def edit(name, items):
        if name == "TextIDs" and items and items[0].startswith("LiveOptions_LiveVoice_"):
            done.append("voice")
            return next(value_lists)
        if name == "TextIDs" and items and items[0].startswith("LiveOptions_Appear_"):
            done.append("appear")
            return next(value_lists)
        if name == "TextIDs" and items == ["LiveOptions_LiveVoice", "LiveOptions_Appear"]:
            done.append("rows")
            return names
        if name == "HelpTextIDs":
            done.append("help")
            return [n + "_Help" for n in names]
        return None

    src = edit_lists(src, edit)
    if sorted(done) != ["appear", "help", "rows", "voice"]:
        sys.exit(f"{MODS_SCENE}: lists edited: {done}")
    # The list box has one more Left/Right/State than rows; keep it so.
    added = len(MODS_ROWS_ADDED)
    for name, item in (("Left", "$ListComboLeft"), ("Right", "$ListComboRight"),
                       ("States", "Grid")):
        src, _ = lua_list_append(src, name, [item] * added)
    end = src.index("\n  },", src.index("Controls = {"))
    lists = "".join(
        ",\r\n    {\r\n      Items = {\r\n        TextIDs = {\r\n"
        + ",\r\n".join(f'          "{v}"' for v in values)
        + "\r\n        }\r\n      }\r\n    }"
        for _, values in MODS_ROWS_ADDED)
    src = src[:end].rstrip("\r") + lists + src[end:]
    if src.count('TitleID = "Options_Online"') != 1:
        sys.exit(f"{MODS_SCENE}: no Options_Online title")
    src = src.replace('TitleID = "Options_Online"', 'TitleID = "Options_Mods"')
    write_override(MODS_SCENE, src, "the Xbox Live options as the Mods screen")


def strings():
    """The new keys in every language's StringTable.dat, and edits 7 and 9."""
    with zipfile.ZipFile(GAME / "GuiPackages" / "Base.rui") as z:
        tables = {lang: string_table.read(z.read(f"StringTables/{lang}/StringTable.dat"))
                  for lang in ("eng", "fre", "ger")}
    legends(tables)
    for lang, table in tables.items():
        for key, (like, texts) in STRINGS.items():
            table.set(key, texts[lang], like)
        for key in BLANK:
            table.set(key, " ", key)
        path = OVERRIDES / "GuiPackages" / "Base.rui" / f"StringTables/{lang}/StringTable.dat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(string_table.write(table))
        print(f"wrote {path.relative_to(ROOT)}")

if __name__ == "__main__":
    main_menu()
    main_actions()
    career_menu()
    career_actions()
    dev_challenges_scene()
    game_options_scene()
    game_options_scene_data()
    options_scene()
    options_ingame_scene()
    mods_scene()
    mods_scene_data()
    strings()
    run("repack")
