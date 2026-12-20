# RtB: Arena HL2DM gravitygun client.dll

把 **Half-Life 2: Deathmatch** 的重力枪手感搬回 **Raising The Bar: Arena** 的客户端补丁。

- 只改 `client.dll`：不改协议、不加网络字段，**原版（发布版）`server.dll` 可直接使用**。
- 内容分两部分：
  - 已编译的 `client.dll`（直接替换即可生效）；
  - 源码级补丁脚本 + 修改后的 3 个源文件，方便上游开发者或其他构建自行复现。
- 附带 **给原版开发者的移植指南**：说明 Arena 的重力枪跟 HL2DM 差在哪、怎样才能把手感**完全**改成 HL2DM。

---

## 仓库内容

| 路径 | 说明 |
| --- | --- |
| `client.dll` | 已编译补丁版（x64，`Release\|win64`，`client_win64_rtbmp`），md5 `c03b37220727a828dca759482db0f5cc`（9,484,800 字节） |
| `src/game/client/c_baseplayer.cpp` | 修改后的完整文件（`phys_swap` 重写 + 新增 `usecycle`） |
| `src/game/client/in_main.cpp` | 修改后的完整文件（`phys_swap` 队列 / 释放放下状态机） |
| `src/game/shared/hl2mp/weapon_physcannon.cpp` | 修改后的完整文件（+15 行，客户端持有查询） |
| `patches/rtba_physswap_queue_patch.py` | 把上面的 5 处 `phys_swap` 改动应用到干净 Arena 源码树的脚本（`--apply/--check/--revert --src <arena>/src`） |
| `patches/rtba_usecycle_patch.py` | 把 `usecycle` 命令应用到干净 Arena 源码树的脚本 |
| `patches/rtba_changes.diff` | 我们相对 Arena 原版源码的统一 diff（仅供审阅，`git apply -p1` 亦可用于 `<arena>/src`） |
| `patches/rtba_deploy.sh` | 本地部署/还原/查看状态的小脚本（Windows + Steam 默认路径） |
| `patches/texttoarray.py` | 构建辅助：RtB Arena 源码发布包缺 `src/devtools/bin/texttoarray.py`，编译前补进去 |
| `docs/hl2dm_vs_arena_physcannon.diff` | 原版 HL2DM → Arena 原版 `weapon_physcannon.cpp` 全量 diff（+1780/−297，参考用） |
| `docs/hl2dm_vs_arena_physcannon.h.diff` | 同上头文件 diff（+88/−4） |
| `LICENSE` | Source 1 SDK License（上游 `src-repo/LICENSE` 原样拷贝） |

> `src/` 下只是**被修改的 3 个文件**的完整快照（相对 `RaisingTheBarArena` 源码树的路径）。完整源码树是 RtB: Arena 的公开源码 `rtbr-open-source-release`，本仓库不重复分发。
> 发布的 `client.dll` 对应的 `server.dll` 是原版发布构建 md5 `1e32bf1e29d54a9b800c1617da04b441`，**未被替换**；原版 `client.dll` md5 `13b491b5421fad21be4a2c6380ba05f5`。

---

## 安装

1. 退出游戏（`hl2.exe` 占用 DLL 时替换会失败）。
2. 备份 `<Steam>/steamapps/sourcemods/RaisingTheBarArena/bin/x64/client.dll`（原版 md5 `13b491b5…`）。
3. 用本仓库 `client.dll` 覆盖它。
4. 或使用脚本（默认 Steam 路径）：

```bash
./patches/rtba_deploy.sh status   # 查看当前安装的 md5、是否含 usecycle
./patches/rtba_deploy.sh apply    # 备份原版到 client.dll.orig 并部署
./patches/rtba_deploy.sh revert   # 还原
```

### 推荐键位（与 HL2DM 同样的宏）

```
bind "e" "+attack2;use weapon_physcannon;phys_swap;phys_swap"
bind "9" "+attack;use weapon_physcannon;phys_swap;phys_swap"
```

`usecycle` 示例（从当前武器起向后找下一把已拥有、可部署的武器）：

```
bind "MWHEELUP"   "usecycle weapon_crowbar weapon_physcannon"
bind "MWHEELDOWN" "usecycle weapon_pistol weapon_smg1 weapon_ar2 weapon_shotgun"
bind "1" "usecycle weapon_pistol weapon_alyxgun"
bind "3" "usecycle weapon_smg1 weapon_smg2 weapon_akm"
```

---

## 我们改了什么（Arena 原版 → 本仓库）

对照干净源码（`arena-src.tar.gz` 解包）做全树 `diff -rq`：**只有 3 个源文件不同**，全部是 `client` 侧代码，`weapon_physcannon.h` 完全未动，**没有任何 DT / 网络表 / 协议变化**。合计 +321/−2 行（`c_baseplayer.cpp` +112/−2，`in_main.cpp` +194，`weapon_physcannon.cpp` +15），由两个补丁脚本管理，代码块都用 `RTBA-*` 注释标记。

### 1. `c_baseplayer.cpp` — 重写 `CON_COMMAND(phys_swap)`（`RTBA-PHYS-SWAP-BEGIN`，3670 行）

原版是纯代理：

```cpp
CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
	// this command is basically just a proxy
	engine->ClientCmd_Unrestricted( "use weapon_physcannon" );
}
```

改后复刻 HL2DM `phys_swap` 的三分支语义：

- 本地玩家不存在 / 没有 `weapon_physcannon` → 直接返回；
- 当前不是重力枪 → `input->MakeWeaponSelection(pCannon)`（切到重力枪）；
- 当前是重力枪且**攻击键/右键都已松开**（即键位宏松键后的重放：`+attack2` 变 `-attack2`，整条 bind 会再跑一遍）→ 选回重力枪并 `RTBA_PhysSwapArmReleaseDrop()`，进入"释放放下"状态机；
- 当前是重力枪且按住攻击/右键 → 取消释放放下，查询 `RTBA_PhysCannonHolding(pCannon)`（网络同步的 `m_hAttachedObject != NULL`），把 `[上一把武器 idx, 回选重力枪 0]` 入队（同一次 bind 里第二次 `phys_swap` 追加回选 0）。

### 2. `c_baseplayer.cpp` — 新增 `CON_COMMAND(usecycle)`（`RTBA-USECYCLE-BEGIN`，3716 行）

与原版 `use`（3759 行，**保持原样**）并列。`usecycle <武器> [武器...]`：从当前武器在列表中的位置起向后循环，跳过 空/当前武器/无弹药且非 `ITEM_FLAG_SELECTONEMPTY`/`!CanDeploy()`；当前武器 `!CanHolster()` 时直接放弃；找到后 `cancelselect` + `MakeWeaponSelection(pWeapon)`。没有其他可切武器时原地不动（不回退 `SelectLastItem`）。

### 3. `in_main.cpp` — 3 块（+194 行）

- **`RTBA-PHYS-SWAP-DEF-BEGIN`（990–1073）**：`phys_swap` 跨帧选择队列与释放放下状态机的静态变量和辅助函数。`RTBA_PhysSwapQueueSelect()` 用 `gpGlobals->framecount` 判断"同一次 bind 的第二次调用"：首次入队 `nWeaponEntIndex > 0 ? nWeaponEntIndex : -1` 并置 `s_bPhysSwapHoldNextSelect = true`；同帧再调用则追加 `0`（回选 `weapon_physcannon`）。`RTBA_PhysSwapAttackHeld()` 为 `(in_attack.state & 1) || (in_attack2.state & 1)`。`RTBA_PhysSwapArmReleaseDrop()` 把状态置 0、等待截止 `realtime + 0.4f`。
- **`RTBA-PHYS-SWAP-TICK-BEGIN`（1259–1299，在 `// Latch and clear weapon selection` 之前）**：`CInput::CreateMove` 把原版每 usercmd 只读一次的 `m_hSelectedWeapon` 改成跨帧队列：武装后的第一个 CreateMove 不发（让放下/发射指令单独走一帧），此后每 cmd 弹一条；`nSelect > 0` 解析实体（失败回退 `GetLastWeapon()`），`nSelect == 0` 取 `Weapon_OwnsThisType("weapon_physcannon")`；若 `nSelect == 0 && bCannonHeld && (in_attack2.state & 1)` 置 `s_bPhysSwapSuppressAttack2 = true`（回切到"持物炮"的那一帧抑制 attack2 按沿，避免误 punt 刚放下的物体）。
- **`RTBA-PHYS-SWAP-SUPPRESS-BEGIN`（1329–1394，在 `cmd->buttons = GetButtonBits(1)` 之后）**：
  - 释放放下状态 0：等 `bDropCannonActive && bDropHolding` → 转状态 1、`EmitOn = true`、`FireUntil = realtime + 0.8f`；超过 0.4 s 或炮非激活 → 放弃（−1）。
  - 状态 1：若炮不再激活 → 停止；若服务器已放掉（`!bDropHolding`）→ `RTBA_PhysSwapQueueBackAndForth(last)` 让武器回到上一把并结束；超 0.8 s → 放弃；否则**每个 usercmd 交替置/清 `cmd->buttons` 的 `IN_ATTACK2`**（1→0→1…），制造新的 attack2 按沿提交给服务器的 `SecondaryAttack()` 放下分支。
  - `s_bPhysSwapSuppressAttack2` 期间 `cmd->buttons &= ~IN_ATTACK2`，直到物理 `in_attack2.state & 1 == 0` 才解除。

### 4. `weapon_physcannon.cpp` — `RTBA-PHYS-SWAP-HOLD-BEGIN`（4817 行，+15）

```cpp
#ifdef CLIENT_DLL
bool RTBA_PhysCannonHolding( CBaseCombatWeapon *pWeapon )
{ return pWeapon && (static_cast<CWeaponPhysCannon*>(pWeapon)->m_hAttachedObject.Get() != NULL); }
#endif
```

### 行为效果与已知局限

- 按住 E（或宏里的 `+attack2`）吸气/持物，**松开 E 即放下**；左键同宏（`+attack`）可做 HL2DM 式"抓取→左键发射→回切"。
- 回切那一帧抑制仍按着的 attack2，不会把刚放下的物体重新吸回来。
- **与 HL2DM 不完全等价的点**（纯客户端方案的固有限制）：
  - `m_hAttachedObject` 是网络同步字段，持有判定有约 1 RTT 延迟；
  - 放下不是服务器的 `PhysCannonForceDrop` 原子操作，而是合成 attack2 按沿走 `SecondaryAttack()` 的放下分支（`DetachObject` + `DoEffect(EFFECT_READY)` + `ACT_VM_PRIMARYATTACK` 动画）；抓取后有 `m_flNextSecondaryAttack = curtime + 0.5` 的锁，锁内按沿会被丢弃，因此会交替重发直到服务器接受，**放下最多晚约 0.4–0.5 s**；
  - 状态机 0.8 s 超时后放弃（服务器一直拒绝放下时才发生）。
- 无协议变化，任何使用原版 `server.dll` 的 Arena 服务器都接受这份客户端。

---

## 重新编译

环境：RtB: Arena 源码（`rtbr-open-source-release`）+ Visual Studio 2022（MSVC v145 工具集、Windows SDK）+ Python 3。

```bash
# 1) 源码树打补丁（默认 --src ../src-repo/src，可显式指定）
python patches/rtba_usecycle_patch.py --apply --src <arena>/src
python patches/rtba_physswap_queue_patch.py --apply --src <arena>/src
python patches/rtba_usecycle_patch.py --check --src <arena>/src
python patches/rtba_physswap_queue_patch.py --check --src <arena>/src

# 2) 发布包缺少的构建辅助文件（生成 server 侧 *_nut.h 用，client 构建的依赖工程需要）
cp patches/texttoarray.py <arena>/src/devtools/bin/texttoarray.py

# 3) 生成工程（在 <arena>/src 下）
creatertbmpprojects.bat

# 4) 只编客户端（Release|win64）
MSBuild.exe rtbmp.sln /p:Configuration=Release /p:Platform=win64 /t:client_win64_rtbmp /m
# 产物：src/game/client/Release_rtbmp/client.dll
```

本项目在 Windows 11 + MSBuild 18.9.1（VS 2022 v145）下编出 `client.dll` md5 `c03b37220727a828dca759482db0f5cc`；`server.dll` 无需重编。

---

## 给 RtB: Arena 原版开发者的完整 HL2DM 手感移植指南

> 目标读者：维护 Raising The Bar: Arena（Mapbase MP / RTBMP 分支）的开发者。
> 结论先行：**Arena 的重力枪核心逻辑（共享文件）跟 HL2DM 几乎逐字一致；不像 HL2DM 的原因几乎全在命令层。** 想"完全"还原，最干净的做法是把 `phys_swap` 按 HL2DM 原样放回服务器端（方案 A）；只改客户端可用本仓库的方案 B 做近似（无需重编 `server.dll`）。

### 0. 哪些已经是 HL2DM 原样（不需要动）

`src/game/shared/hl2mp/weapon_physcannon.cpp` 中以下函数与 HL2DM（`source-sdk-2013` `game/shared/hl2mp/weapon_physcannon.cpp`）**逐字相同**（Arena 行号 / HL2DM 行号）：

| 函数 | Arena 行 | HL2DM 行 | 作用 |
| --- | --- | --- | --- |
| `Deploy` | 1593 | 1061 | 零帧切枪；清空 `m_flNextPrimaryAttack / m_flNextSecondaryAttack` |
| `CanHolster` | 1684 | 1138 | 持物时 `m_bActive` 为真 → 不可收起/切换 |
| `Holster` | 1697 | 1151 | 持物不可收；收起时 `ForceDrop()` |
| `SecondaryAttack` 主体 | 2376 | 1552 | 抓取/放下的核心（`m_flNextSecondaryAttack` 0.5 s 锁、`m_nAttack2Debounce`） |
| `PhysCannonForceDrop` | 4646 | 3205 | 服务器强制放下（`CloseElements + DetachObject + StopEffects`） |

`SelectItem` / `SelectLastItem`（`shared/baseplayer_shared.cpp`）、`MakeWeaponSelection` / `m_hSelectedWeapon` / CreateMove 的 `weaponselect` 消费（`client/in_main.cpp`）两边也相同。

### 1. 根因：命令层不在同一层

**HL2DM（服务器端，`game/server/client.cpp`）**

```cpp
// 1045 行 CC_Player_PhysSwap / 1072 行 ConCommand phys_swap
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

// 1108 行 CC_Player_Use / 1116 行 ConCommand use
void CC_Player_Use( const CCommand &args )
{
	CBasePlayer *pPlayer = ToBasePlayer( UTIL_GetCommandClient() );
	if ( pPlayer )
		pPlayer->SelectItem( (char *)args[1] );
}
```

**Arena（客户端代理，`game/client/c_baseplayer.cpp:3643`）**

```cpp
CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
	// this command is basically just a proxy
	engine->ClientCmd_Unrestricted( "use weapon_physcannon" );
}
```

`CON_COMMAND( use, ... )`（3649 行）则多了 `<should_swap_back>`（默认 1）：`bSwapBack && 当前武器 == 目标` 时 `MakeWeaponSelection(GetLastWeapon())`，否则 `MakeWeaponSelection(pWeapon)`。

由此产生 3 个可感知的差异：

1. **没有 ForceDrop**：HL2DM 每次执行 `phys_swap` 且当前是重力枪时都会 `PhysCannonForceDrop()`——按住 E 时引擎反复/逐帧执行 bind，**松开 E 时整条 bind 会以 `-attack2` 重放一遍**，于是 `phys_swap` 在松键瞬间触发 ForceDrop + `SelectLastItem`，这就是"松开即放下"。Arena 的代理只是选武器；而 `CanHolster` 在持物时返回 false，`Holster` 也不会放，光靠切换命令放不下东西。
2. **`use` 语义不同**：HL2DM 的 `use <weapon>` 走 `SelectItem`，当前已是该武器时 `Weapon_ShouldSelectItem()`（`pWeapon != GetActiveWeapon()`）直接失败 → **no-op**。Arena 的 `use` 默认 `should_swap_back=1`，同武器时切到上一把。
3. **客户端一次 usercmd 只能消化一个武器选择**：`CInput::MakeWeaponSelection` 只写一个 `m_hSelectedWeapon`，`CreateMove` 每帧取走一次；同一条 bind 里 `cancelselect; use A; use B` 的两三次选择会互相覆盖/折叠。HL2DM 的 `phys_swap;phys_swap` 是服务器按序执行两条命令，所以 HL2DM 的 yo-yo 切换（第一下切走、第二下切回触发 `Deploy()` 清锁）天然成立，而客户端代理要么只切一次，要么丢选择。

### 2. 方案 A（推荐合并进上游）：把 `phys_swap` 按 HL2DM 原样放回服务器端

1. **删除** `game/client/c_baseplayer.cpp` 里的 `CON_COMMAND( phys_swap, "quickly switch to gravgun" )`（不删的话客户端会拦截同名命令，永远不会送到服务器）。
2. 在 `game/server/hl2mp/hl2mp_player.cpp`（或任意编进 `server_hl2mp.vpc` 的 server TU，放在 `#ifdef HL2MP`/`#ifdef HL2_DLL` 之外的 `GAME_DLL` 区域即可）原样加入 HL2DM 的 `CC_Player_PhysSwap` + `ConCommand phys_swap`（代码如上）。
   - 需要的头/符号在 Arena server 里都已存在：`UTIL_GetCommandClient()`（`server/player.h` / `player.cpp`）、`PhysCannonForceDrop()`（`shared/hl2mp/weapon_physcannon.cpp`，服务器侧 `CWeaponPhysCannon::ForceDrop`）、`SelectItem/SelectLastItem`（`shared/baseplayer_shared.cpp` + `hl2mp_player` 继承的 `CHL2MP_Player`）。
   - `PhysCannonForceDrop` 已是全局函数并导出给 server（`weapon_physcannon.cpp` 文件尾部实现与 HL2DM 相同），不需要额外包装。
3. 默认键位 `cfg/config_default.cfg:39` 已有 `bind "g" "phys_swap"`；用户键位 `bind "e" "+attack2;use weapon_physcannon;phys_swap;phys_swap"` 不用改，此时 `phys_swap` 走服务器，语义与 HL2DM 完全一致（按下：切走/切回；松开：`-attack2` 重放 → ForceDrop + SelectLastItem）。
4. `cancelselect` 服务器下发给客户端（`engine->ClientCommand(edict, "cancelselect")`）沿用 HL2DM 写法即可。
5. 注意事项（需要实测的点）：
   - Arena 的服务器/客户端带 Mapbase 预测（`CPlayerPickupController` 预测、`m_hAttachedObject` 网络表）。服务器直接 `SelectItem/SelectLastItem` 改变武器与 HL2DM 相同，但客户端 `MakeWeaponSelection` 预测路径不再参与这次切换，观察 viewmodel/持物预测是否有一帧抖动。
   - `usecycle`（若上游采纳）仍依赖客户端 `use` 和 `MakeWeaponSelection`，可以保留客户端 `use`；只把 `phys_swap` 迁到服务器。
   - 不要同时注册客户端与服务器同名 `phys_swap`。

### 3. 方案 B（本仓库，纯客户端，不改 `server.dll`）

适合不方便重编/分发 `server.dll` 的情况。全部改动就是本仓库 `patches/rtba_physswap_queue_patch.py` 的 5 个块 + `rtba_usecycle_patch.py` 的 1 个块（见上文"我们改了什么"）：

- `c_baseplayer.cpp`：`phys_swap` 按"非炮→切炮 / 炮+松键→释放放下状态机 / 炮+按住→入队 [last, cannon]"重写；新增 `usecycle`。
- `in_main.cpp`：`CreateMove` 队列每 cmd 弹一条 `m_hSelectedWeapon`（绕开单槽）；`cmd->buttons` 交替 `IN_ATTACK2` 合成按沿，走服务器 `SecondaryAttack()` 的放下分支（因为 `pOwner->m_afButtonPressed & IN_ATTACK2` 是边沿触发，且抓取后有 0.5 s `m_flNextSecondaryAttack` 锁，需要重发直到 `m_hAttachedObject` 变为 NULL）；回切帧抑制 attack2 防误吸。
- `weapon_physcannon.cpp`（CLIENT_DLL）：`RTBA_PhysCannonHolding()` 读 `m_hAttachedObject`。

与方案 A 的差距：放下不是原子 ForceDrop（最多晚 ~0.4–0.5 s 且播放下分支动画）、持有判定有 ~1 RTT 网络延迟、状态机 0.8 s 超时。若要"完全"一致，用方案 A。

### 4. 其他影响"完全一致"的差异（可选）

| 项目 | HL2DM | Arena 原版 | 要完全一致怎么做 |
| --- | --- | --- | --- |
| `hl2mp_allow_pickup` 默认 | `0`（`server/hl2mp/hl2mp_player.cpp:407`） | `1`（`server/hl2mp/hl2mp_player.cpp:515`） | 默认改回 `"0"`（或服务器 cfg 设 0） |
| `CHL2MP_Player::PickupObject` | `if(!hl2mp_allow_pickup) return; return BaseClass::PickupObject(...)`（409–414） | 物理枪激活时直接 `pPhysgun->ForceAttachObject(pObject, pObject->WorldSpaceCenter()); return;`（517–532） | 恢复 HL2DM 原版实现（E/+use 的拾取手感随之一致） |
| `use` 命令 | 服务器 `SelectItem(args[1])`，同武器 no-op，无 swap-back | 客户端 `use <name> <should_swap_back>`，默认 1，同武器切走 | 迁回服务器端（注意会与客户端 `usecycle` 内部使用的 `ClientCmd_Unrestricted("cancelselect") + MakeWeaponSelection` 不冲突——`usecycle` 不用 `use`），或把客户端 `use` 的 `bSwapBack` 默认改为 0 |
| 出生保护 | 无 | `PrimaryAttack`/`SecondaryAttack` 里 `CRTBMP_Player::DisableSpawnProtection()`（`#ifdef RTBMP`） | 这是 Arena 玩法特性，与重力枪手感无关；要逐字 parity 可条件关闭 |
| 超级重力枪 (`MegaPhyscannonActive`) | 桩（恒 false） | 完整 mega 代码，但 `shared/hl2mp/hl2mp_gamerules.h:282` 恒 `false` → 多人里是死代码 | 不需要动 |
| 客户端特效 | HL2DM sprite/beam 代码 | 改写为粒子（`ClientThink` / `StartParticles` 等）；纯视觉 | 不影响手感 |
| 其他共享文件改动 | — | `Physgun_OnPhysGunPickup` 的 Alyx 交互（episodic 且 mass>250）、ragdoll punt（`PuntRagdoll`）、`EntityAllowsPunts`、`FindObject` 拆分/Mega cone、`GetCarryDistanceOffset`、`PropPhysics` 抓取点等 | 多数是 Mapbase/Ep2 继承，不改变非 mega 的基础抓取/发射；需要逐字 parity 时参考 `docs/hl2dm_vs_arena_physcannon.diff` 逐项评估 |

### 5. 对照速查

| 行为 | 原版 HL2DM | Arena 原版 | 本仓库（方案 B 客户端） | 方案 A（服务器移植） |
| --- | --- | --- | --- | --- |
| `phys_swap` | server `client.cpp:1045`：ForceDrop + SelectLastItem / SelectItem | client `c_baseplayer.cpp:3643`：`use weapon_physcannon` | client `c_baseplayer.cpp:3670`：队列 + 释放放下 | server + 删 client 版本 |
| 持物切走 | `CanHolster` 拒绝（两边一致） | 同左 | 同左 | 同左 |
| 松开 E 放下 | `phys_swap` 重放 → `PhysCannonForceDrop` 立即 | 无（`use` 同武器切走被 `CanHolster` 拒） | 合成 attack2 按沿 → `SecondaryAttack()` 放下分支（最多晚 ~0.4–0.5 s） | 与 HL2DM 相同 |
| `use <weapon>` 同武器 | no-op | 切到上一把（swap-back 默认 1） | 同 Arena | 建议一并迁回服务器 `SelectItem` |
| `usecycle` | 无 | 无 | 有 | 可选保留 |
| 协议/DT | — | — | 无变化 | 无变化 |

---

## For upstream developers (English summary)

**Why Arena's gravity gun doesn't feel like HL2DM — and how to make it identical.**

The shared `weapon_physcannon.cpp` in Arena is byte-identical to HL2DM for every function that defines the feel (`Deploy`, `CanHolster`, `Holster`, `SecondaryAttack`, `PhysCannonForceDrop`). The difference is the **command layer**:

- HL2DM registers `phys_swap` **on the server** (`game/server/client.cpp:1045`, `ConCommand` at `:1072`): it sends `cancelselect` to the client and then either calls `PhysCannonForceDrop(pWeapon, NULL); SelectLastItem();` (when the physcannon is active) or `SelectItem("weapon_physcannon")`. Because the engine re-runs the whole bind with `+` turned into `-` on key release, `phys_swap` fires again on release → ForceDrop → "hold to grab, release to drop". HL2DM's `use` (`:1108/:1116`) is simply `SelectItem(args[1])`, so `use` on the already-active weapon is a no-op.
- Arena registers both **on the client** (`game/client/c_baseplayer.cpp:3643` and `:3649`). `phys_swap` is just `ClientCmd_Unrestricted("use weapon_physcannon")`; `use` defaults to `should_swap_back=1` (same weapon → select last). There is no ForceDrop, `CanHolster()` refuses to switch away while holding, and `CInput::MakeWeaponSelection` latches only **one** selection per usercmd (`in_main.cpp`), so multi-select binds collapse.

**Recommended upstream fix (exact HL2DM feel):** delete the client `CON_COMMAND(phys_swap)` and add HL2DM's `CC_Player_PhysSwap` + `ConCommand phys_swap` to the server (it compiles into `server_hl2mp.vpc` as-is; `UTIL_GetCommandClient`, `PhysCannonForceDrop`, `SelectItem/SelectLastItem` all exist in Arena). Optionally also move `use` back to the server or make client `use` no-op on the active weapon; if you want exact pickup behaviour, restore `hl2mp_allow_pickup` default to `0` and `CHL2MP_Player::PickupObject` to HL2DM's plain `BaseClass::PickupObject` call (Arena currently defaults it to `1` and force-attaches via `ForceAttachObject` when the physcannon is active). Watch for prediction hitches from the networked `m_hAttachedObject`/`CPlayerPickupController` path and test.

**Client-only alternative (this repo, no `server.dll` change):** `patches/rtba_physswap_queue_patch.py` rewrites `phys_swap` on the client, queues `[last, cannon]` across usercmds in `in_main.cpp::CreateMove`, synthesizes `IN_ATTACK2` press edges to drive the server's own drop branch on key release, and suppresses `IN_ATTACK2` on the switch-back frame so a dropped object isn't re-grabbed. `patches/rtba_usecycle_patch.py` adds `usecycle`. It approximates HL2DM (release-drop lands up to ~0.4–0.5 s late because `m_flNextSecondaryAttack` has a 0.5 s lock after a grab and `m_hAttachedObject` is networked), requires no protocol changes, and works against the stock `server.dll`.

---

## 许可

修改后的源文件来自 Rising The Bar: Arena / Mapbase / Source SDK 2013，按仓库内 [LICENSE](LICENSE)（SOURCE 1 SDK LICENSE）分发；补丁脚本与文档同属该衍生作品的修改部分。
