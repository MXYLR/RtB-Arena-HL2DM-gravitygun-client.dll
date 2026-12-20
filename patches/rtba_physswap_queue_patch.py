#!/usr/bin/env python3
"""Give phys_swap HL2DM semantics using only client.dll.

Arena keeps `use` and `phys_swap` on the client (game/client/c_baseplayer.cpp).
phys_swap there is just a proxy for `use weapon_physcannon`, so a bind like
`+attack2;use weapon_physcannon;phys_swap;phys_swap` never performs the
HL2DM drop -> switch-away -> switch-back dance: CInput latches a single weapon
selection per usercmd (in_main.cpp), so both switches collapse.

This patch queues the selections instead of emitting them immediately:

  * c_baseplayer.cpp: on press, phys_swap queues [previous weapon] when the
    physcannon is active; the second call in the same bind queues
    [weapon_physcannon]. On the key-up rerun it arms a release drop instead.
  * shared/hl2mp/weapon_physcannon.cpp: CLIENT_DLL-only helpers that report
    whether the cannon holds an object (m_hAttachedObject is networked).
  * in_main.cpp: CInput::CreateMove emits at most one queued selection per
    usercmd, skipping the first CreateMove after arming so the drop/launch
    command goes out alone.

The switch-back deploys the physcannon, whose Deploy() clears the punt/drop
locks exactly like HL2DM's PhysCannonForceDrop + SelectLastItem + SelectItem.
If attack2 is still held at that moment, the server would immediately re-grab
the dropped object through the physcannon's (press-edge-free) grab branch, so
the switch-back frame of a *drop* keeps IN_ATTACK2 off the wire until the
physical key is released. Pairs queued while the cannon holds nothing are
left alone: their grab happens through that very held bit.

Release drop: HL2DM's phys_swap calls PhysCannonForceDrop every time it runs,
and the engine reruns the whole bind with the leading '+' turned into '-' on
key-up, so letting go of the key drops a held object. The client has no
ForceDrop, so CreateMove synthesizes the cannon's own attack2 drop branch
(the server derives presses from the buttons delta). A successful grab sets
m_flNextSecondaryAttack = curtime + 0.5 (weapon_physcannon.cpp), and
SecondaryAttack() bails while that lock is up, so the synthetic press is
re-sent (alternating the attack2 bit for a fresh edge each time) until the
server accepts it -- seen as m_hAttachedObject turning NULL -- and then the
usual switch-away/back dance clears the drop's own locks.

Only the client is changed: weaponselect and buttons are ordinary CUserCmd
fields, so any server accepts them.

Usage: python rtba_physswap_queue_patch.py [--apply|--check|--revert] [--src <src dir>]
Default --apply. Default src is ../src-repo/src relative to this script.
"""

import argparse
import os
import sys

CBASE_REL = os.path.join("game", "client", "c_baseplayer.cpp")
INMAIN_REL = os.path.join("game", "client", "in_main.cpp")
PHYSCANNON_REL = os.path.join("game", "shared", "hl2mp", "weapon_physcannon.cpp")

PHYS_BEGIN = "// RTBA-PHYS-SWAP-BEGIN"
PHYS_END = "// RTBA-PHYS-SWAP-END"
DEF_BEGIN = "// RTBA-PHYS-SWAP-DEF-BEGIN"
DEF_END = "// RTBA-PHYS-SWAP-DEF-END"
TICK_BEGIN = "// RTBA-PHYS-SWAP-TICK-BEGIN"
TICK_END = "// RTBA-PHYS-SWAP-TICK-END"
SUPPRESS_BEGIN = "// RTBA-PHYS-SWAP-SUPPRESS-BEGIN"
SUPPRESS_END = "// RTBA-PHYS-SWAP-SUPPRESS-END"
HOLD_BEGIN = "// RTBA-PHYS-SWAP-HOLD-BEGIN"
HOLD_END = "// RTBA-PHYS-SWAP-HOLD-END"

PHYS_ORIG = """CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
\t// this command is basically just a proxy
\tengine->ClientCmd_Unrestricted( "use weapon_physcannon" );
}
"""

PHYS_BLOCK = """// RTBA-PHYS-SWAP-BEGIN
// phys_swap with HL2DM semantics, implemented entirely on the client. While
// the physcannon is active, queue a switch to the previous weapon; a second
// call in the same bind (phys_swap;phys_swap) queues the switch back, whose
// Deploy() clears the punt/drop locks. CInput::CreateMove emits one queued
// selection per usercmd because the client latches only one per command.
//
// The engine reruns the whole binding with its leading '+' turned into '-'
// when the key goes up, so phys_swap also runs on release. HL2DM's phys_swap
// ForceDrops whatever the cannon holds each time it runs, so the release rerun
// must drop a held object; the client cannot do that directly, only by
// synthesizing the cannon's attack2 drop press (in_main.cpp, DEF/TICK/
// SUPPRESS blocks).
//
// Each queued pair records whether the physcannon was holding an object when
// the bind ran. Only a drop dance needs the switch-back frame to ignore a
// still-held attack2; otherwise its grab branch would pick the object right
// back up.
extern void RTBA_PhysSwapQueueSelect( int nWeaponEntIndex, bool bCannonHolding );
extern bool RTBA_PhysSwapAttackHeld( void );
extern void RTBA_PhysSwapArmReleaseDrop( void );
extern void RTBA_PhysSwapCancelReleaseDrop( void );
// Defined in game/shared/hl2mp/weapon_physcannon.cpp (CLIENT_DLL): there the
// class is in scope; including its header here would drag in hl2mp player
// types that this translation unit never defines.
extern bool RTBA_PhysCannonHolding( C_BaseCombatWeapon *pWeapon );

CON_COMMAND( phys_swap, "quickly switch to gravgun" )
{
\tC_BasePlayer *pPlayer = C_BasePlayer::GetLocalPlayer();
\tif ( !pPlayer )
\t\treturn;

\tC_BaseCombatWeapon *pCannon = pPlayer->Weapon_OwnsThisType( "weapon_physcannon" );
\tif ( !pCannon )
\t\treturn;

\t// Not the active weapon: same as the old proxy, just select it.
\tif ( pPlayer->GetActiveWeapon() != pCannon )
\t{
\t\tinput->MakeWeaponSelection( pCannon );
\t\treturn;
\t}

\tif ( !RTBA_PhysSwapAttackHeld() )
\t{
\t\t// Key-up rerun of the binding. Cancel the swap-back `use` picked and
\t\t// arm the release drop; CreateMove re-sends the cannon's own attack2
\t\t// drop press until the server accepts it. With nothing held the state
\t\t// machine finds no handle and does nothing.
\t\tinput->MakeWeaponSelection( pCannon );
\t\tRTBA_PhysSwapArmReleaseDrop();
\t\treturn;
\t}

\t// A real press cancels any release drop still being retried.
\tRTBA_PhysSwapCancelReleaseDrop();

\t// m_hAttachedObject is networked; NULL means the cannon holds nothing.
\tbool bHolding = RTBA_PhysCannonHolding( pCannon );

\tC_BaseCombatWeapon *pLast = pPlayer->GetLastWeapon();
\tRTBA_PhysSwapQueueSelect( ( pLast && pLast != pCannon ) ? pLast->entindex() : 0, bHolding );
}
// RTBA-PHYS-SWAP-END
"""

DEF_ANCHOR = "// Input  : *weapon -"

DEF_BLOCK = """// RTBA-PHYS-SWAP-DEF-BEGIN
// phys_swap (c_baseplayer.cpp) cannot switch away and back inside one usercmd:
// CInput stores a single pending weapon selection and CreateMove clears it.
// Queue the selections instead and emit one per command, after the usercmd
// that carried the drop/launch button has gone out.
static CUtlVector<int> s_PhysSwapQueue;
// 1 if the physcannon was holding an object when that selection was queued.
static CUtlVector<int> s_PhysSwapQueueHolding;
static bool s_bPhysSwapHoldNextSelect = false;
// Set when the switch-back of a drop dance is emitted while attack2 is still
// held: keep the held bit out of cmd->buttons until the physical key goes up.
static bool s_bPhysSwapSuppressAttack2 = false;
static int s_nPhysSwapPairFrame = -1;

// Release drop. The client has no ForceDrop, so CreateMove synthesizes the
// cannon's attack2 drop press. A grab sets m_flNextSecondaryAttack for 0.5 s
// and SecondaryAttack() bails until it expires, so the press has to be re-sent.
// State: -1 idle, 0 waiting for the networked m_hAttachedObject to confirm a
// grab, 1 firing alternating attack2 presses until the handle clears.
static int s_nPhysSwapDropState = -1;
static bool s_bPhysSwapDropEmitOn = false;
static float s_flPhysSwapDropWaitUntil = 0.0f;
static float s_flPhysSwapDropFireUntil = 0.0f;

extern bool RTBA_PhysCannonHolding( C_BaseCombatWeapon *pWeapon );

// True while the calling bind still has its +attack/+attack2 key down. The
// engine reruns the whole bind with a leading '-' on release, so this tells a
// real press from that rerun.
bool RTBA_PhysSwapAttackHeld( void )
{
\treturn ( ( in_attack.state & 1 ) || ( in_attack2.state & 1 ) ) != 0;
}

// Key-up rerun: ask CreateMove to drop whatever the cannon holds. Arming even
// before m_hAttachedObject has arrived client-side; the waiting state sends no
// press, so an empty cannon never fires one.
void RTBA_PhysSwapArmReleaseDrop( void )
{
\tif ( s_nPhysSwapDropState >= 0 )
\t\treturn;
\ts_nPhysSwapDropState = 0;
\ts_bPhysSwapDropEmitOn = false;
\ts_flPhysSwapDropWaitUntil = gpGlobals->realtime + 0.4f;
}

void RTBA_PhysSwapCancelReleaseDrop( void )
{
\ts_nPhysSwapDropState = -1;
}

void RTBA_PhysSwapQueueSelect( int nWeaponEntIndex, bool bCannonHolding )
{
\t// Same bind, second phys_swap: come back to the physcannon. A press on a
\t// later frame starts a fresh pair even if the previous one is still queued.
\tbool bSameBind = ( s_PhysSwapQueue.Count() > 0 && s_PhysSwapQueue.Tail() != 0 &&
\t\ts_nPhysSwapPairFrame == gpGlobals->framecount );

\tif ( !bSameBind )
\t{
\t\t// First call: go to the previous weapon ( -1 if there is none ).
\t\ts_PhysSwapQueue.AddToTail( nWeaponEntIndex > 0 ? nWeaponEntIndex : -1 );
\t\ts_nPhysSwapPairFrame = gpGlobals->framecount;
\t\ts_bPhysSwapHoldNextSelect = true;
\t}
\telse
\t{
\t\ts_PhysSwapQueue.AddToTail( 0 );
\t}
\ts_PhysSwapQueueHolding.AddToTail( bCannonHolding ? 1 : 0 );
}

// Queue a complete switch-away/switch-back pair. Its deploy clears the locks
// the drop press just set, so an immediate re-grab works like HL2DM's
// ForceDrop, which leaves no lock behind.
void RTBA_PhysSwapQueueBackAndForth( int nWeaponEntIndex )
{
\ts_PhysSwapQueue.AddToTail( nWeaponEntIndex > 0 ? nWeaponEntIndex : -1 );
\ts_PhysSwapQueueHolding.AddToTail( 0 );
\ts_PhysSwapQueue.AddToTail( 0 );
\ts_PhysSwapQueueHolding.AddToTail( 0 );
\ts_bPhysSwapHoldNextSelect = true;
}
// RTBA-PHYS-SWAP-DEF-END

"""

TICK_ANCHOR = "\t// Latch and clear weapon selection"

TICK_BLOCK = """\t// RTBA-PHYS-SWAP-TICK-BEGIN
\t// Emit at most one queued phys_swap selection per usercmd. The first
\t// CreateMove after arming is skipped so the drop/launch command goes out
\t// alone; the switch-away and switch-back then follow on later commands.
\tif ( s_bPhysSwapHoldNextSelect )
\t{
\t\ts_bPhysSwapHoldNextSelect = false;
\t}
\telse if ( s_PhysSwapQueue.Count() > 0 )
\t{
\t\tint nSelect = s_PhysSwapQueue[0];
\t\tbool bCannonHeld = ( s_PhysSwapQueueHolding.Count() > 0 && s_PhysSwapQueueHolding[0] != 0 );
\t\ts_PhysSwapQueue.Remove( 0 );
\t\tif ( s_PhysSwapQueueHolding.Count() > 0 )
\t\t\ts_PhysSwapQueueHolding.Remove( 0 );

\t\tC_BaseCombatWeapon *pWeapon = NULL;
\t\tC_BasePlayer *pPlayer = C_BasePlayer::GetLocalPlayer();
\t\tif ( nSelect > 0 )
\t\t{
\t\t\tpWeapon = dynamic_cast<C_BaseCombatWeapon *>( C_BaseEntity::Instance( nSelect ) );
\t\t\tif ( !pWeapon && pPlayer )
\t\t\t\tpWeapon = pPlayer->GetLastWeapon();
\t\t}
\t\telse if ( nSelect == 0 && pPlayer )
\t\t{
\t\t\tpWeapon = pPlayer->Weapon_OwnsThisType( "weapon_physcannon" );
\t\t}

\t\tif ( pWeapon )
\t\t{
\t\t\tm_hSelectedWeapon = pWeapon;

\t\t\t// Switch-back of a drop dance with attack2 still held: Deploy()
\t\t\t// cleared the drop locks and the held button would grab the
\t\t\t// object again. Hide it until the key is actually released.
\t\t\tif ( nSelect == 0 && bCannonHeld && ( in_attack2.state & 1 ) )
\t\t\t\ts_bPhysSwapSuppressAttack2 = true;
\t\t}
\t}
\t// RTBA-PHYS-SWAP-TICK-END

"""

SUPPRESS_ANCHOR = "\t// Using joystick?"

HOLD_BLOCK = """// RTBA-PHYS-SWAP-HOLD-BEGIN
// Client-side query used by phys_swap (game/client/c_baseplayer.cpp): does the
// physcannon currently hold an object? m_hAttachedObject is networked, so the
// client knows. It lives here because this file has the class in scope.
#ifdef CLIENT_DLL
bool RTBA_PhysCannonHolding( CBaseCombatWeapon *pWeapon )
{
\treturn pWeapon && ( static_cast<CWeaponPhysCannon *>( pWeapon )->m_hAttachedObject.Get() != NULL );
}
#endif
// RTBA-PHYS-SWAP-HOLD-END
"""

SUPPRESS_BLOCK = """\t// RTBA-PHYS-SWAP-SUPPRESS-BEGIN
\t// Release drop: re-send the attack2 press edge until the server's
\t// post-grab lock (m_flNextSecondaryAttack, 0.5 s) has expired and the
\t// cannon's drop branch ran. A grab is only acted on once the networked
\t// m_hAttachedObject says something is actually held, so an empty cannon
\t// never fires a press.
\tif ( s_nPhysSwapDropState >= 0 )
\t{
\t\tC_BasePlayer *pDropPlayer = C_BasePlayer::GetLocalPlayer();
\t\tC_BaseCombatWeapon *pDropCannon = pDropPlayer ? pDropPlayer->Weapon_OwnsThisType( "weapon_physcannon" ) : NULL;
\t\tbool bDropCannonActive = ( pDropPlayer && pDropCannon && pDropPlayer->GetActiveWeapon() == pDropCannon );
\t\tbool bDropHolding = ( pDropCannon && RTBA_PhysCannonHolding( pDropCannon ) );
\t\tfloat flDropNow = gpGlobals->realtime;

\t\tif ( s_nPhysSwapDropState == 0 )
\t\t{
\t\t\tif ( bDropCannonActive && bDropHolding )
\t\t\t{
\t\t\t\ts_nPhysSwapDropState = 1;
\t\t\t\ts_bPhysSwapDropEmitOn = true;
\t\t\t\ts_flPhysSwapDropFireUntil = flDropNow + 0.8f;
\t\t\t}
\t\t\telse if ( !bDropCannonActive || flDropNow >= s_flPhysSwapDropWaitUntil )
\t\t\t{
\t\t\t\ts_nPhysSwapDropState = -1;
\t\t\t}
\t\t}
\t\telse if ( !bDropCannonActive )
\t\t{
\t\t\ts_nPhysSwapDropState = -1;
\t\t}
\t\telse if ( !bDropHolding )
\t\t{
\t\t\t// The server took a drop press. Clear the locks it set with the
\t\t\t// usual switch-away/back so an immediate re-grab works.
\t\t\tC_BaseCombatWeapon *pDropLast = pDropPlayer->GetLastWeapon();
\t\t\tRTBA_PhysSwapQueueBackAndForth( ( pDropLast && pDropLast != pDropCannon ) ? pDropLast->entindex() : 0 );
\t\t\ts_nPhysSwapDropState = -1;
\t\t}
\t\telse if ( flDropNow >= s_flPhysSwapDropFireUntil )
\t\t{
\t\t\ts_nPhysSwapDropState = -1;
\t\t}
\t\telse
\t\t{
\t\t\t// Alternate 1/0: each 1 after a 0 is a fresh press edge, and the
\t\t\t// 0 clears the server's attack2 debounce. Presses during the lock
\t\t\t// are ignored by SecondaryAttack()'s early return.
\t\t\tif ( s_bPhysSwapDropEmitOn )
\t\t\t\tcmd->buttons |= IN_ATTACK2;
\t\t\telse
\t\t\t\tcmd->buttons &= ~IN_ATTACK2;
\t\t\ts_bPhysSwapDropEmitOn = !s_bPhysSwapDropEmitOn;
\t\t}
\t}
\t// The switch-back Deploy() clears the physcannon attack locks; if attack2
\t// is still held the server would re-grab the object that was just dropped
\t// (the grab branch needs no press edge). Keep the held bit off the wire
\t// until the physical key goes up, so releasing the key ends the press.
\tif ( s_bPhysSwapSuppressAttack2 )
\t{
\t\tcmd->buttons &= ~IN_ATTACK2;
\t\tif ( ( in_attack2.state & 1 ) == 0 )
\t\t\ts_bPhysSwapSuppressAttack2 = false;
\t}
\t// RTBA-PHYS-SWAP-SUPPRESS-END

"""


def load(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def save(path, text):
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def ensure_trailing_newline(block):
    return block if block.endswith("\n") else block + "\n"


def eol_of(line):
    return "\r\n" if line.endswith("\r\n") else "\n"


def insert_before_anchor(path, anchor, block, marker):
    text = load(path)
    if marker in text:
        return False
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if anchor in line:
            lines[i:i] = [ensure_trailing_newline(block).replace("\n", eol_of(line))]
            save(path, "".join(lines))
            return True
    raise SystemExit("anchor not found: " + anchor)


def remove_marked(path, begin, end):
    text = load(path)
    if begin not in text:
        return False
    lines = text.splitlines(keepends=True)
    i = next((k for k, l in enumerate(lines) if begin in l), None)
    if i is None:
        return False
    j = i
    while j < len(lines) and end not in lines[j]:
        j += 1
    if j >= len(lines):
        raise SystemExit("unterminated block " + begin)
    # also drop the blank line that follows the block, if any
    stop = j + 1
    if stop < len(lines) and lines[stop].strip() == "":
        stop += 1
    del lines[i:stop]
    save(path, "".join(lines))
    return True


def append_marked(path, block, marker):
    text = load(path)
    if marker in text:
        return False
    eol = eol_of(text.splitlines(keepends=True)[0]) if text else "\n"
    if not text.endswith("\n"):
        text += eol
    save(path, text + eol + ensure_trailing_newline(block).replace("\n", eol))
    return True


def apply_phys_swap(path):
    text = load(path)
    if PHYS_BEGIN in text:
        return False
    lines = text.splitlines(keepends=True)
    i = next((k for k, l in enumerate(lines)
              if l.startswith('CON_COMMAND( phys_swap,')), None)
    if i is None:
        raise SystemExit("phys_swap CON_COMMAND not found")
    j = i
    while j < len(lines) and lines[j].strip() != "}":
        j += 1
    if j >= len(lines):
        raise SystemExit("phys_swap body not found")
    lines[i:j + 1] = [ensure_trailing_newline(PHYS_BLOCK).replace("\n", eol_of(lines[i]))]
    save(path, "".join(lines))
    return True


def revert_phys_swap(path):
    text = load(path)
    if PHYS_BEGIN not in text:
        return False
    lines = text.splitlines(keepends=True)
    i = next(k for k, l in enumerate(lines) if PHYS_BEGIN in l)
    eol = eol_of(lines[i])
    j = i
    while j < len(lines) and PHYS_END not in lines[j]:
        j += 1
    if j >= len(lines):
        raise SystemExit("unterminated block " + PHYS_BEGIN)
    lines[i:j + 1] = [ensure_trailing_newline(PHYS_ORIG).replace("\n", eol)]
    save(path, "".join(lines))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--src", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "..", "src-repo", "src"))
    a = ap.parse_args()
    if sum([a.apply, a.check, a.revert]) > 1:
        sys.exit("pick one of --apply/--check/--revert")

    cbase = os.path.join(a.src, CBASE_REL)
    inmain = os.path.join(a.src, INMAIN_REL)
    physcannon = os.path.join(a.src, PHYSCANNON_REL)

    if a.check:
        c = load(cbase)
        m = load(inmain)
        p = load(physcannon)
        states = [
            ("c_baseplayer.cpp phys_swap", PHYS_BEGIN in c),
            ("weapon_physcannon.cpp holding query", HOLD_BEGIN in p),
            ("in_main.cpp queue def", DEF_BEGIN in m),
            ("in_main.cpp CreateMove pop", TICK_BEGIN in m),
            ("in_main.cpp release-drop retry", SUPPRESS_BEGIN in m),
        ]
        for name, ok in states:
            print(("applied    " if ok else "not applied") + ": " + name)
        return 0 if all(ok for _, ok in states) else 1

    if a.revert:
        changed = [
            revert_phys_swap(cbase),
            remove_marked(physcannon, HOLD_BEGIN, HOLD_END),
            remove_marked(inmain, DEF_BEGIN, DEF_END),
            remove_marked(inmain, TICK_BEGIN, TICK_END),
            remove_marked(inmain, SUPPRESS_BEGIN, SUPPRESS_END),
        ]
        print("reverted {} of 5 blocks".format(sum(changed)))
        return 0

    changed = [
        apply_phys_swap(cbase),
        append_marked(physcannon, HOLD_BLOCK, HOLD_BEGIN),
        insert_before_anchor(inmain, DEF_ANCHOR, DEF_BLOCK, DEF_BEGIN),
        insert_before_anchor(inmain, TICK_ANCHOR, TICK_BLOCK, TICK_BEGIN),
        insert_before_anchor(inmain, SUPPRESS_ANCHOR, SUPPRESS_BLOCK, SUPPRESS_BEGIN),
    ]
    if not any(changed):
        print("already applied")
    else:
        print("applied {} of 5 blocks".format(sum(changed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
