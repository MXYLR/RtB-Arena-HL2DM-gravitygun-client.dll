# RtB: Arena HL2DM gravitygun client.dll

[简体中文](README.md) | **English**

A client patch that brings the **Half-Life 2: Deathmatch** gravity gun feel back to **Raising The Bar: Arena**.

- Touches `client.dll` only: no protocol changes, no new network fields — the **stock (release) `server.dll` works as-is**.
- Two parts:
  - a compiled `client.dll` (drop it in and it works);
  - source-level patch scripts plus the 3 modified source files, so upstream developers or other builds can reproduce it.
- Includes a **porting guide for upstream developers**: where Arena's gravity gun differs from HL2DM and how to make the feel **fully** match HL2DM.

---

## Repository contents

| Path | Description |
| --- | --- |
| `client.dll` | Compiled patched client (x64, `Release\|win64`, `client_win64_rtbmp`), md5 `c03b37220727a828dca759482db0f5cc` (9,484,800 bytes) |
| `src/game/client/c_baseplayer.cpp` | Full modified file (`phys_swap` rewritten + new `usecycle`) |
| `src/game/client/in_main.cpp` | Full modified file (`phys_swap` queue / release-drop state machine) |
| `src/game/shared/hl2mp/weapon_physcannon.cpp` | Full modified file (+15 lines, client-side holding query) |
| `patches/rtba_physswap_queue_patch.py` | Applies the 5 `phys_swap` changes to a clean Arena source tree (`--apply/--check/--revert --src <arena>/src`) |
| `patches/rtba_usecycle_patch.py` | Applies the `usecycle` command to a clean Arena source tree |
| `patches/rtba_changes.diff` | Unified diff of our changes against pristine Arena source (for review; also works with `git apply -p1` inside `<arena>/src`) |
| `patches/rtba_deploy.sh` | Small local deploy/revert/status helper (Windows + default Steam path) |
| `patches/texttoarray.py` | Build helper: the RtB Arena source release is missing `src/devtools/bin/texttoarray.py`; copy it in before building |
| `docs/hl2dm_vs_arena_physcannon.diff` | Full diff of HL2DM stock → Arena stock `weapon_physcannon.cpp` (+1780/−297, reference) |
| `docs/hl2dm_vs_arena_physcannon.h.diff` | Same for the header (+88/−4) |
| `README.md` / `README_EN.md` | Chinese / English docs (linked to each other at the top) |
| `LICENSE` | Source 1 SDK License (copied verbatim from upstream `src-repo/LICENSE`) |

> `src/` holds full snapshots of **only the 3 modified files** (at their paths relative to the `RaisingTheBarArena` source tree). The complete tree is RtB: Arena's public `rtbr-open-source-release` source; this repository does not redistribute it.
> The stock `server.dll` matching the shipped `client.dll` is md5 `1e32bf1e29d54a9b800c1617da04b441` and is **not replaced**; stock `client.dll` md5 is `13b491b5421fad21be4a2c6380ba05f5`.

---

## Installation

1. Quit the game (replacing a loaded DLL will fail while `hl2.exe` holds it).
2. Back up `<Steam>/steamapps/sourcemods/RaisingTheBarArena/bin/x64/client.dll` (stock md5 `13b491b5…`).
3. Overwrite it with this repo's `client.dll`.
4. Or use the helper script (default Steam path):

```bash
./patches/rtba_deploy.sh status   # show installed md5 and whether usecycle is present
./patches/rtba_deploy.sh apply    # back up stock to client.dll.orig, then deploy
./patches/rtba_deploy.sh revert   # restore stock
```

### Example binds (same macro as HL2DM; not defaults — bind them yourself)

> The `bind "e"` / `bind "9"` lines below are the **author's local custom binds**, not Arena or HL2DM defaults. Other machines do not have them; bind them yourself in the console or `autoexec.cfg`. Stock Arena only ships `bind "g" "phys_swap"` at `cfg/config_default.cfg:39`.

```
bind "e" "+attack2;use weapon_physcannon;phys_swap;phys_swap"
bind "9" "+attack;use weapon_physcannon;phys_swap;phys_swap"
```

`usecycle` examples (also not default binds — assign your own keys; from the active weapon, cycle forward to the next owned, deployable weapon):

```
bind "MWHEELUP"   "usecycle weapon_crowbar weapon_physcannon"
bind "MWHEELDOWN" "usecycle weapon_pistol weapon_smg1 weapon_ar2 weapon_shotgun"
bind "1" "usecycle weapon_pistol weapon_alyxgun"
bind "3" "usecycle weapon_smg1 weapon_smg2 weapon_akm"
```

---

## What we changed (stock Arena → this repo)

A full-tree `diff -rq` against the clean source (`arena-src.tar.gz` extract) shows **only 3 source files differ**, all on the `client` side; `weapon_physcannon.h` is untouched and there are **no DT / network-table / protocol changes**. Total +321/−2 lines (`c_baseplayer.cpp` +112/−2, `in_main.cpp` +194, `weapon_physcannon.cpp` +15), managed by two patch scripts; every block is tagged with `RTBA-*` comments.

### 1. `c_baseplayer.cpp` — rewrite `CON_COMMAND(phys_swap)` (`RTBA-PHYS-SWAP-BEGIN`, line 3670)

Stock is a bare proxy:

```cpp
CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
	// this command is basically just a proxy
	engine->ClientCmd_Unrestricted( "use weapon_physcannon" );
}
```

The rewrite reproduces HL2DM `phys_swap`'s three-branch semantics:

- no local player / no `weapon_physcannon` owned → return;
- active weapon is not the cannon → `input->MakeWeaponSelection(pCannon)`;
- active weapon is the cannon and **neither attack nor attack2 is held** (i.e. the key-up replay of the bind: `+attack2` becomes `-attack2` and the whole bind runs again) → select the cannon again and call `RTBA_PhysSwapArmReleaseDrop()` to enter the "release drop" state machine;
- active weapon is the cannon and attack/attack2 is held → cancel any pending release drop, query `RTBA_PhysCannonHolding(pCannon)` (networked `m_hAttachedObject != NULL`), and enqueue `[last weapon idx, reselect cannon 0]` (the second `phys_swap` in the same bind appends reselect 0).

### 2. `c_baseplayer.cpp` — add `CON_COMMAND(usecycle)` (`RTBA-USECYCLE-BEGIN`, line 3716)

Sits next to stock `use` (line 3759, **left untouched**). `usecycle <weapon> [weapon...]`: starting from the active weapon's position in the list, walk forward cyclically, skipping empty / active / zero-ammo-and-not-`ITEM_FLAG_SELECTONEMPTY` / `!CanDeploy()` weapons; give up if the active weapon is `!CanHolster()`; once found, `cancelselect` + `MakeWeaponSelection(pWeapon)`. If nothing else is selectable, stay put (do **not** fall back to `SelectLastItem`).

### 3. `in_main.cpp` — 3 blocks (+194 lines)

- **`RTBA-PHYS-SWAP-DEF-BEGIN` (990–1073)**: static state and helpers for the cross-usercmd `phys_swap` selection queue and the release-drop state machine. `RTBA_PhysSwapQueueSelect()` uses `gpGlobals->framecount` to detect "second call in the same bind": first call enqueues `nWeaponEntIndex > 0 ? nWeaponEntIndex : -1` and sets `s_bPhysSwapHoldNextSelect = true`; another call in the same frame appends `0` (reselect `weapon_physcannon`). `RTBA_PhysSwapAttackHeld()` returns `(in_attack.state & 1) || (in_attack2.state & 1)`. `RTBA_PhysSwapArmReleaseDrop()` sets state 0 and the deadline `realtime + 0.4f`.
- **`RTBA-PHYS-SWAP-TICK-BEGIN` (1259–1299, before `// Latch and clear weapon selection`)**: `CInput::CreateMove` turns the stock single-slot `m_hSelectedWeapon` into a cross-frame queue: the first CreateMove after arming emits nothing (so the drop/launch command goes out alone), then one entry is popped per cmd; `nSelect > 0` resolves the entity (falling back to `GetLastWeapon()`), `nSelect == 0` resolves `Weapon_OwnsThisType("weapon_physcannon")`; if `nSelect == 0 && bCannonHeld && (in_attack2.state & 1)`, sets `s_bPhysSwapSuppressAttack2 = true` (suppress the attack2 press edge on the frame that switches back to a holding cannon, so the just-dropped object isn't wrongly punted/re-grabbed).
- **`RTBA-PHYS-SWAP-SUPPRESS-BEGIN` (1329–1394, after `cmd->buttons = GetButtonBits(1)`)**:
  - release-drop state 0: wait for `bDropCannonActive && bDropHolding` → state 1, `EmitOn = true`, `FireUntil = realtime + 0.8f`; after 0.4 s or if the cannon is not active → give up (−1).
  - state 1: stop if the cannon is no longer active; if the server has dropped it (`!bDropHolding`) → `RTBA_PhysSwapQueueBackAndForth(last)` to switch back to the previous weapon and finish; after 0.8 s → give up; otherwise **alternate `IN_ATTACK2` in `cmd->buttons` every usercmd** (1→0→1…), creating fresh attack2 press edges for the server's `SecondaryAttack()` drop branch.
  - while `s_bPhysSwapSuppressAttack2` is set, `cmd->buttons &= ~IN_ATTACK2` until the physical `in_attack2.state & 1 == 0`.

### 4. `weapon_physcannon.cpp` — `RTBA-PHYS-SWAP-HOLD-BEGIN` (line 4817, +15)

```cpp
#ifdef CLIENT_DLL
bool RTBA_PhysCannonHolding( CBaseCombatWeapon *pWeapon )
{ return pWeapon && (static_cast<CWeaponPhysCannon*>(pWeapon)->m_hAttachedObject.Get() != NULL); }
#endif
```

### Behaviour and known limitations

- Hold the bound key (the author binds E; the macro is `+attack2`) to keep an object held; **release it to drop**. The left-click variant of the macro (`+attack`) gives the HL2DM-style grab → launch → switch-back.
- On the switch-back frame a still-held attack2 is suppressed, so the just-dropped object is not grabbed again.
- **Where it is not exactly HL2DM** (inherent to a client-only patch):
  - `m_hAttachedObject` is a networked field, so the holding check lags by about 1 RTT;
  - the drop is not the server's atomic `PhysCannonForceDrop`; it synthesizes attack2 press edges to drive `SecondaryAttack()`'s drop branch (`DetachObject` + `DoEffect(EFFECT_READY)` + `ACT_VM_PRIMARYATTACK` anim). A successful grab sets `m_flNextSecondaryAttack = curtime + 0.5`, and edges during that lock are discarded, so edges are re-sent alternately until the server accepts — **the drop can land up to ~0.4–0.5 s late**;
  - the state machine gives up after a 0.8 s timeout (only if the server keeps refusing the drop).
- No protocol changes: any Arena server running the stock `server.dll` accepts this client.

---

## Rebuilding

Requirements: RtB: Arena source (`rtbr-open-source-release`) + Visual Studio 2022 (MSVC v145 toolset, Windows SDK) + Python 3.

```bash
# 1) Patch the source tree (default --src is ../src-repo/src; pass it explicitly)
python patches/rtba_usecycle_patch.py --apply --src <arena>/src
python patches/rtba_physswap_queue_patch.py --apply --src <arena>/src
python patches/rtba_usecycle_patch.py --check --src <arena>/src
python patches/rtba_physswap_queue_patch.py --check --src <arena>/src

# 2) Build helper missing from the source release (generates server-side *_nut.h; needed by client deps)
cp patches/texttoarray.py <arena>/src/devtools/bin/texttoarray.py

# 3) Generate projects (inside <arena>/src)
creatertbmpprojects.bat

# 4) Build the client only (Release|win64)
MSBuild.exe rtbmp.sln /p:Configuration=Release /p:Platform=win64 /t:client_win64_rtbmp /m
# Output: src/game/client/Release_rtbmp/client.dll
```

Built here on Windows 11 with MSBuild 18.9.1 (VS 2022 v145); resulting `client.dll` md5 `c03b37220727a828dca759482db0f5cc`. `server.dll` needs no rebuild.

---

## Complete HL2DM feel porting guide for upstream RtB: Arena developers

> Audience: developers maintaining Raising The Bar: Arena (Mapbase MP / RTBMP branch).
> TL;DR: **Arena's gravity gun core logic (shared file) is nearly byte-identical to HL2DM; the reason it doesn't feel like HL2DM is almost entirely the command layer.** For a *fully* identical feel, the cleanest fix is to put `phys_swap` back on the server exactly as in HL2DM (Option A). A client-only approximation is available in Option B (this repo; no `server.dll` rebuild needed).

### 0. What is already identical to HL2DM (do not touch)

In `src/game/shared/hl2mp/weapon_physcannon.cpp`, these functions are **byte-identical** to HL2DM (`source-sdk-2013` `game/shared/hl2mp/weapon_physcannon.cpp`) (Arena line / HL2DM line):

| Function | Arena line | HL2DM line | Role |
| --- | --- | --- | --- |
| `Deploy` | 1593 | 1061 | Zero-frame weapon switch; zeroes `m_flNextPrimaryAttack / m_flNextSecondaryAttack` |
| `CanHolster` | 1684 | 1138 | While holding (`m_bActive`), refuses holster/switch |
| `Holster` | 1697 | 1151 | Refuses while holding; `ForceDrop()` on holster |
| `SecondaryAttack` body | 2376 | 1552 | Core grab/drop (`m_flNextSecondaryAttack` 0.5 s lock, `m_nAttack2Debounce`) |
| `PhysCannonForceDrop` | 4646 | 3205 | Server-side force drop (`CloseElements + DetachObject + StopEffects`) |

`SelectItem` / `SelectLastItem` (`shared/baseplayer_shared.cpp`), and `MakeWeaponSelection` / `m_hSelectedWeapon` / CreateMove's `weaponselect` consumption (`client/in_main.cpp`) are identical on both sides too.

### 1. Root cause: the command layer lives on different sides

**HL2DM (server side, `game/server/client.cpp`)**

```cpp
// line 1045 CC_Player_PhysSwap / line 1072 ConCommand phys_swap
void CC_Player_PhysSwap( void )
{
	CBasePlayer *pPlayer = ToBasePlayer( UTIL_GetCommandClient() );
	if ( pPlayer )
	{
		CBaseCombatWeapon *pWeapon = pPlayer->GetActiveWeapon();
		if ( pWeapon )
		{
			engine->ClientCommand( UTIL_GetCommandClient()->edict(), "cancelselect" );
			const char *strWeaponName = pWeapon->GetName();
			if ( !Q_stricmp( strWeaponName, "weapon_physcannon" ) )
			{
				PhysCannonForceDrop( pWeapon, NULL );
				pPlayer->SelectLastItem();
			}
			else
			{
				pPlayer->SelectItem( "weapon_physcannon" );
			}
		}
	}
}
static ConCommand physswap( "phys_swap", CC_Player_PhysSwap, "Automatically swaps the current weapon for the physcannon and back again." );

// line 1108 CC_Player_Use / line 1116 ConCommand use
void CC_Player_Use( const CCommand &args )
{
	CBasePlayer *pPlayer = ToBasePlayer( UTIL_GetCommandClient() );
	if ( pPlayer )
		pPlayer->SelectItem( (char *)args[1] );
}
```

**Arena (client proxy, `game/client/c_baseplayer.cpp:3643`)**

```cpp
CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
	// this command is basically just a proxy
	engine->ClientCmd_Unrestricted( "use weapon_physcannon" );
}
```

`CON_COMMAND( use, ... )` (line 3649) adds `<should_swap_back>` (default 1): if `bSwapBack && active == target`, `MakeWeaponSelection(GetLastWeapon())`; otherwise `MakeWeaponSelection(pWeapon)`.

This yields 3 observable differences:

1. **No ForceDrop**: in HL2DM every `phys_swap` while the cannon is active calls `PhysCannonForceDrop()`. When the bound key is released the whole bind is replayed with `-attack2`, so `phys_swap` fires at key-up → ForceDrop + `SelectLastItem` — that is the "release to drop". Arena's proxy only selects a weapon; `CanHolster` returns false while holding and `Holster` refuses too, so selection commands alone cannot drop the object.
2. **Different `use` semantics**: HL2DM's `use <weapon>` goes through `SelectItem`; when it is already the active weapon, `Weapon_ShouldSelectItem()` (`pWeapon != GetActiveWeapon()`) fails → **no-op**. Arena's `use` defaults to `should_swap_back=1` and switches to the last weapon when the target is active.
3. **The client consumes only one weapon selection per usercmd**: `CInput::MakeWeaponSelection` writes a single `m_hSelectedWeapon` which `CreateMove` takes once per frame; two or three selections in one bind (`cancelselect; use A; use B`) overwrite/collapse. In HL2DM `phys_swap;phys_swap` runs as two server commands in order, so HL2DM's yo-yo switch (first switches away, second switches back and triggers `Deploy()` to clear the locks) works naturally; the client proxy either switches once or drops a selection.

### 2. Option A (recommended upstream): move `phys_swap` back to the server exactly as HL2DM

1. **Delete** `CON_COMMAND( phys_swap, "quickly switch to gravgun" )` from `game/client/c_baseplayer.cpp` (otherwise the client intercepts the command and it never reaches the server).
2. Add HL2DM's `CC_Player_PhysSwap` + `ConCommand phys_swap` verbatim (code above) to `game/server/hl2mp/hl2mp_player.cpp` (or any server TU compiled into `server_hl2mp.vpc`, in the `GAME_DLL` area).
   - All required symbols exist in the Arena server: `UTIL_GetCommandClient()` (`server/player.h` / `player.cpp`), `PhysCannonForceDrop()` (`shared/hl2mp/weapon_physcannon.cpp`, server side `CWeaponPhysCannon::ForceDrop`), `SelectItem/SelectLastItem` (`shared/baseplayer_shared.cpp` + `CHL2MP_Player` inherited from `hl2mp_player`).
3. The default bind `cfg/config_default.cfg:39` already has `bind "g" "phys_swap"`; the author's bind `bind "e" "+attack2;use weapon_physcannon;phys_swap;phys_swap"` is a **local custom bind (not a default)** — the macro itself needs no change, but each player must bind it themselves. With `phys_swap` on the server the semantics match HL2DM exactly (press: switch away/back; release: `-attack2` replay → ForceDrop + SelectLastItem).
4. `cancelselect` sent from the server to the client (`engine->ClientCommand(edict, "cancelselect")`) works exactly as in HL2DM.
5. Things to test:
   - Arena ships Mapbase prediction (`CPlayerPickupController` prediction, networked `m_hAttachedObject`). Server-side `SelectItem/SelectLastItem` changes the weapon exactly like HL2DM, but the client `MakeWeaponSelection` prediction path no longer takes part in that switch — check for a one-frame viewmodel/holding prediction hitch.
   - `usecycle` (if adopted upstream) still relies on client `use`/`MakeWeaponSelection`; keeping the client `use` while moving only `phys_swap` to the server is fine.
   - Never register `phys_swap` on both client and server.

### 3. Option B (this repo, client-only, no `server.dll` change)

For cases where rebuilding/distributing `server.dll` is impractical. It consists of the 5 blocks in `patches/rtba_physswap_queue_patch.py` + 1 block in `rtba_usecycle_patch.py` (see "What we changed" above):

- `c_baseplayer.cpp`: `phys_swap` rewritten as "not cannon → select cannon / cannon + keys released → release-drop state machine / cannon + held → enqueue [last, cannon]"; new `usecycle`.
- `in_main.cpp`: `CreateMove` pops one `m_hSelectedWeapon` per cmd (bypassing the single slot); `cmd->buttons` alternates `IN_ATTACK2` to synthesize press edges for the server's `SecondaryAttack()` drop branch (because `pOwner->m_afButtonPressed & IN_ATTACK2` is edge-triggered and grabs set a 0.5 s `m_flNextSecondaryAttack` lock, edges are re-sent until `m_hAttachedObject` becomes NULL); attack2 is suppressed on the switch-back frame to avoid re-grabbing.
- `weapon_physcannon.cpp` (CLIENT_DLL): `RTBA_PhysCannonHolding()` reads `m_hAttachedObject`.

Differences from Option A: the drop is not an atomic ForceDrop (up to ~0.4–0.5 s late and plays the drop-branch anim), the holding check has ~1 RTT network lag, and the state machine times out after 0.8 s. For a *fully* identical feel, use Option A.

### 4. Other differences that matter for "fully identical" (optional)

| Item | HL2DM | Stock Arena | How to match HL2DM exactly |
| --- | --- | --- | --- |
| `hl2mp_allow_pickup` default | `0` (`server/hl2mp/hl2mp_player.cpp:407`) | `1` (`server/hl2mp/hl2mp_player.cpp:515`) | Change default back to `"0"` (or set it in server cfg) |
| `CHL2MP_Player::PickupObject` | `if(!hl2mp_allow_pickup) return; return BaseClass::PickupObject(...)` (409–414) | When the physcannon is active: `pPhysgun->ForceAttachObject(pObject, pObject->WorldSpaceCenter()); return;` (517–532) | Restore HL2DM's original implementation (`+use` pickup feel follows; `+use` is not necessarily on E) |
| `use` command | Server `SelectItem(args[1])`, no-op on the active weapon, no swap-back | Client `use <name> <should_swap_back>`, default 1, switches away when target is active | Move back to the server (`usecycle` does not depend on `use`; it only calls `cancelselect` + `MakeWeaponSelection`, so no conflict), or change client `use`'s `bSwapBack` default to 0 |
| Spawn protection | None | `CRTBMP_Player::DisableSpawnProtection()` in `PrimaryAttack`/`SecondaryAttack` (`#ifdef RTBMP`) | Arena gameplay feature unrelated to gravity gun feel; conditionally disable if you want literal parity |
| Mega physcannon (`MegaPhyscannonActive`) | Stubs (always false) | Full mega code, but `shared/hl2mp/hl2mp_gamerules.h:282` returns `false` → dead code in MP | No change needed |
| Client effects | HL2DM sprite/beam code | Rewritten as particles (`ClientThink` / `StartParticles` etc.); purely visual | Does not affect feel |
| Other shared-file changes | — | Alyx interaction in `Physgun_OnPhysGunPickup` (episodic and mass>250), ragdoll punt (`PuntRagdoll`), `EntityAllowsPunts`, `FindObject` split / Mega cone, `GetCarryDistanceOffset`, `PropPhysics` grab point, etc. | Mostly inherited from Mapbase/Ep2 and do not change non-mega basic grab/launch; for literal parity evaluate item by item against `docs/hl2dm_vs_arena_physcannon.diff` |

### 5. Quick reference

| Behaviour | Stock HL2DM | Stock Arena | This repo (Option B, client) | Option A (server port) |
| --- | --- | --- | --- | --- |
| `phys_swap` | server `client.cpp:1045`: ForceDrop + SelectLastItem / SelectItem | client `c_baseplayer.cpp:3643`: `use weapon_physcannon` | client `c_baseplayer.cpp:3670`: queue + release drop | server + remove client version |
| Switching away while holding | `CanHolster` refuses (same on both sides) | same | same | same |
| Release the bound key to drop | `phys_swap` replay → `PhysCannonForceDrop` immediately | none (`use` same-weapon switch refused by `CanHolster`) | synthesized attack2 edges → `SecondaryAttack()` drop branch (up to ~0.4–0.5 s late) | identical to HL2DM |
| `use <weapon>` on active weapon | no-op | switches to last weapon (swap-back default 1) | same as Arena | consider moving back to server `SelectItem` too |
| `usecycle` | none | none | yes | optional |
| Protocol / DT | — | — | unchanged | unchanged |

---

Chinese version: [README.md](README.md)

## License

The modified source files come from Rising The Bar: Arena / Mapbase / Source SDK 2013 and are distributed under the [LICENSE](LICENSE) in this repository (SOURCE 1 SDK LICENSE); the patch scripts and documents are part of the same derivative work.
