# Achievements and leaderboards (RecompLauncher)

Started from [RecompLauncher](https://recomplauncher.com), RE-Amped2 reports
achievements and leaderboard scores through Recomp Achievements. Started any
other way it does nothing: no thread, no files, no network.

- The game side is [`src/achievements.c`](../src/achievements.c).
- The list that maps events to achievements is
  [`content/recomplauncher/achievements.json`](../content/recomplauncher/achievements.json).
  RecompLauncher hosts lists, so this copy is what gets entered in the
  developer hub (recompstore.com/hub: PC recomps, Achievements). It is not
  read by the game.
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
not from game memory:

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
What a career already held when the game started is earlier progress: after
the first save of a session, new unlocks and records go out first, then
`rl_ach_save_loaded()`, then that earlier progress, which RecompLauncher
keeps as Casual (not Ranked). Each event is sent once a session.

## Events

| Event | When |
| --- | --- |
| `own_mountains_2`, `_5`, `_10` | that many mountains owned |
| `pro_challenges_10`, `_20`, `_30` | that many of the 30 pro challenges beaten |
| `photo_challenges_10`, `_20`, `_30` | that many of the 30 photo score challenges beaten |
| `legend_challenges_3`, `_5`, `_10` | that many of the 10 legendary challenges beaten |
| `event1_first` ... `event4_first` | 1st place in Event 1-4 |
| `world_rank_1` | world rank #1 |

## Leaderboards

| IDs | Board | Value |
| --- | --- | --- |
| 101-110 | high score, one per mountain in the order above | `<L>HighScore` |
| 201-210 | photo score, one per mountain | `<L>MediaScore` |
| 301-310 | best trick, one per mountain | reserved, not sent yet |

A score is sent when the career's record for that mountain goes up. The
best-trick boards need the run's own best trick: the save keeps only the
career's (`CareerBestTrick`), so they wait for a hook on the end-of-run
results.

## Testing

`AMPED2_ACH_TRACE=1` prints every event and score (`[ACH]` lines in
`amped2.log`), with or without the launcher. Test on a copy of a save
(`RECOMP_HDD_DIR`), never on a player's.

The SDK's `sdk/tests/fake_launcher.py` (in the RecompAchievements
repository) plays the launcher's side of the channel and prints every
message the game sends. Its own pass/fail check is for its sample game.
