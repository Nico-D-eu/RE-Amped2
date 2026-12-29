# Achievements and leaderboards (RecompLauncher)

Started from [RecompLauncher](https://recomplauncher.com), RE-Amped2 reports
achievements and leaderboard scores through Recomp Achievements. Started any
other way it does nothing: no thread, no files, no network.

- The game side is [`src/achievements.c`](../src/achievements.c).
- The list is
  [`content/recomplauncher/achievements.json`](../content/recomplauncher/achievements.json):
  17 achievements and 20 leaderboards as **memory rules**
  (RetroAchievements conditions), the kind RecompLauncher's developer hub
  takes for RE-Amped2 (recompstore.com/hub: PC recomps, Achievements).
  RecompLauncher hosts the list and sends it to the game; the copy here is
  what gets entered in the hub.
- The SDK (`rl_achievements`) is not in this repository: its licence (Recomp
  Achievements License 1.0) lets any game use and ship it, but it is not
  MIT. `python tools/fetch_rl_achievements.py` puts it in
  `third_party/rl-achievements` at a fixed commit, checked against a fixed
  hash; `installer/build.ps1` and `tools/linux/package.sh` do that and ship
  it with its licence. A build without it leaves achievements out
  (CMake says so).

## Where the game's progress comes from

Amped 2 saves the career as plain Lua tables in
`game/UDATA/4d530041/<profile>/`, and every achievement is read from there,
not from the game's memory:

| File | Field | Used for |
| --- | --- | --- |
| `<L>_Progress.lua` | `ProChal1`-`3` State | pro challenges |
| | `MediaScore1`-`3` State | photo score challenges |
| | `LegendChal` State | legendary challenges |
| | every `OwnTheMountain*` State `Complete` | the mountain is owned |
| `Career.progress` | `BestRankInEvent1`-`4` | 1st place in an event |
| `Career.records` | `<L>HighScore`, `<L>MediaScore` | the leaderboards |
| `Career.boarder` | `WorldRank` | rank #1 |

A challenge counts as beaten when its State is `Complete` or `Improve` (won,
and open to beat again). The ten mountains are ML1, BK1, BR2, HD2, LX1,
AU2, NZ1, ML2, BR4, LX2; the events are Event 1-4 (BR1, AU1, BR3, BK2).
A new career keeps the disc's compiled Progress files until its first save,
which read as no progress.

A thread checks the save folders' file times every two seconds and reads a
career again once the game has written it and the files have settled.

A custom run ([mountains.md](mountains.md)) saves to a copy of the career
elsewhere, so it earns no achievements and sends no scores.

## The table the rules read

The memory rules don't read the Xbox's memory. The SDK checks them about 60
times a second on the achievements thread, and its read callback answers
from a table of the game's own (`s_mem` in `src/achievements.c`), filled
from the save. Addresses as the rules give them, little-endian:

| Address | Holds | Rules |
| --- | --- | --- |
| `0x00` | mountains owned (0-10) | `0xH0000>=2`, `>=5`, `>=10` |
| `0x01` | pro challenges beaten (0-30) | `0xH0001>=10`, `>=20`, `>=30` |
| `0x02` | photo score challenges beaten (0-30) | `0xH0002>=10`, `>=20`, `>=30` |
| `0x03` | legendary challenges beaten (0-10) | `0xH0003>=3`, `>=5`, `>=10` |
| `0x04`-`0x07` | best rank in Event 1-4 (0 = not ridden) | `0xH0004=1` ... `0xH0007=1` |
| `0x08` | world rank (0 = not known yet) | `0xH0008=1` |
| `0x20`-`0x29` | 1 for three ticks: a new high-score record on mountain 1-10 | leaderboards 101-110 start and submit on it |
| `0x30`-`0x39` | the same for the photo score | leaderboards 201-210 |
| `0x100 + 4*i` | high score of mountain i+1 (32-bit) | the value of leaderboard 101+i (`0xX0100`...) |
| `0x140 + 4*i` | photo score of mountain i+1 (32-bit) | the value of leaderboard 201+i |

A leaderboard is `STA:<flag>=1::CAN:0=1::SUB:<flag>=1::VAL:<score>`: the
flag goes up when the save's record for that mountain is above the one the
table shows, so each new record is submitted once.

**Earlier progress.** What a career already held when the game started was
earned before the launcher saw it. On that career's first save of the
session the game sends `rl_ach_save_loaded()` and fills the table with the
career as it was at the start: those unlocks and records count as Casual
(not Ranked). A minute later it shows the career as it is now, so what was
earned in play isn't taken for part of the load. A career with no progress
yet (a new one) skips this.

The game also fires named events (`own_mountains_2`, `pro_challenges_30`,
`event1_first`, `world_rank_1`, ...) with `rl_ach_event`, for an events list
should the hub take one. With the memory list they change nothing.

## Leaderboards

| IDs | Board | Value |
| --- | --- | --- |
| 101-110 | high score, one per mountain in the order above | `<L>HighScore` |
| 201-210 | photo score, one per mountain | `<L>MediaScore` |

Best-trick boards need the run's own best trick: the save keeps only the
career's (`CareerBestTrick`), so they wait for a hook on the end-of-run
results.

## Cost

Next to nothing, and none of it on the game's threads: 17 conditions and 20
leaderboards read a 512-byte table about 60 times a second on the
achievements thread (microseconds), plus file times every two seconds.

## Testing

`AMPED2_ACH_TRACE=1` prints the table each time it changes and every event
(`[ACH]` lines in `amped2.log`), with or without the launcher. Test on a
copy of a save (`RECOMP_HDD_DIR`), never on a player's.

A stand-in launcher only has to listen on a Unix socket (Linux) or a named
pipe (Windows), start the game with `RL_SESSION` set to it, answer the
game's `hello` with `{"t": "list", "achievements": [...], "leaderboards":
[...]}` from `achievements.json`, and print the `unlock` and `lboard`
messages that come back. The SDK's own `sdk/tests/fake_launcher.py` (in the
RecompAchievements repository) does the same with its sample list.
