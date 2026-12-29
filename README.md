# ![FoC Co-op](docs/header.svg)

**English** · [Русский](README.ru.md)　 /　 [Changes](CHANGELOG.md#english) · [Playtest guide](docs/testing.md#english) · [Build from source](docs/development.md#english)

Play the *Transformers: Fall of Cybertron* campaign with up to three friends. Create a private lobby in the campaign menu, choose a chapter and difficulty, and wait for everyone to be ready.

| Version | Players | Game | Status |
| --- | --- | --- | --- |
| **1.1.0** | 1–4 | Steam build 12831 on Windows | Two-PC playtest pending |

> [!IMPORTANT]
> This branch contains source code. The single Windows manager is `FoCCoop-1.1.0.exe`. No binary release of this version has been published. Offline checks cover the mod and installer. The story fuse after **Restart Checkpoint** and the host crash after **Restart Level** still need a paired run in *The Exodus*.

## Get the squad together

1. **Everyone** needs their own copy of the game, Steam running and the same manager file. Close the game, open the manager, select the game folder and click **Install / repair**. Launch from Steam.
2. **Host** — open **Co-op → Create Lobby**. Select a free slot to invite a friend. Choose an unlocked chapter and difficulty, then click **Confirm**.
3. **Guests** — accept the invitation, check the selected chapter and click **Ready**. The host can select **Play** when everyone is ready.

For solo play, start with one occupied slot. To restore the original menu, close the game and run **Remove mod** in the same manager. If it reports unknown files, keep the originals and backups.

## Report a problem

Open **Diagnostics** in the manager on each PC. The archive is saved locally. Record the chapter, checkpoint, action, time zone and what each player saw. Share both archives privately. **Dev Stats** is optional and requires consent.

[How to reproduce a restart and compare logs](docs/testing.md#english) · [Offline tests and repository map](docs/development.md#english)

---

Unofficial fan project. No affiliation with Hasbro, High Moon Studios or Activision. The repository includes [Dear ImGui](third_party/imgui/LICENSE.txt). The game and the Steam redistributable are separate requirements.
