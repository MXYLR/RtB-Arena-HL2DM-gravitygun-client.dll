#!/usr/bin/env python3
"""Add the `usecycle` console command to RaisingTheBarArena (client side).

Port of the usecycle command already present in the other RtB/Swelter/DI2
builds. Arena resolves `use weapon_x` on the client (game/client/c_baseplayer.cpp),
so usecycle lives next to it and drives input->MakeWeaponSelection, which the
engine forwards as CUserCmd.weaponselect and both client prediction and the
server turn into SelectItem().

Usage: python rtba_usecycle_patch.py [--apply|--check|--revert] [--src <src dir>]
Default --apply. Default src is ../src-repo/src relative to this script.
"""

import argparse
import os
import sys

REL_PATH = os.path.join("game", "client", "c_baseplayer.cpp")
BEGIN = "// RTBA-USECYCLE-BEGIN"
END = "// RTBA-USECYCLE-END"

ANCHOR = 'CON_COMMAND( use, "Use a particular weapon'

BLOCK = """//-----------------------------------------------------------------------------
// RTBA-USECYCLE-BEGIN
// Cycle to the next weapon in the argument list that the player owns and can
// deploy. Starts from the active weapon when it is listed, walks forward, and
// skips empty weapons unless they are flagged ITEM_FLAG_SELECTONEMPTY. When no
// other listed weapon is selectable, stay put instead of falling back.
//-----------------------------------------------------------------------------
CON_COMMAND( usecycle, "Cycle to the next owned weapon among the listed ones\\t\\nArguments: <weapon_name> [weapon_name ...]" )
{
\tC_BasePlayer *pPlayer = C_BasePlayer::GetLocalPlayer();
\tif ( !pPlayer || args.ArgC() < 2 )
\t\treturn;

\tif ( pPlayer->GetObserverMode() != OBS_MODE_NONE )
\t\treturn;

\tC_BaseCombatWeapon *pActive = pPlayer->GetActiveWeapon();
\tconst int nCount = args.ArgC() - 1;

\tint iStart = -1;
\tfor ( int i = 0; i < nCount; ++i )
\t{
\t\tif ( pActive && FStrEq( pActive->GetName(), args[i + 1] ) )
\t\t{
\t\t\tiStart = i;
\t\t\tbreak;
\t\t}
\t}

\tfor ( int k = 1; k <= nCount; ++k )
\t{
\t\tconst char *pszName = args[((iStart + k) % nCount) + 1];
\t\tC_BaseCombatWeapon *pWeapon = pPlayer->Weapon_OwnsThisType( pszName );
\t\tif ( !pWeapon || pWeapon == pActive )
\t\t\tcontinue;
\t\tif ( !pWeapon->HasAnyAmmo() && !pPlayer->GetAmmoCount( pWeapon->GetPrimaryAmmoType() ) &&
\t\t\t!( pWeapon->GetWeaponFlags() & ITEM_FLAG_SELECTONEMPTY ) )
\t\t\tcontinue;
\t\tif ( !pWeapon->CanDeploy() )
\t\t\tcontinue;
\t\tif ( pActive && !pActive->CanHolster() )
\t\t\treturn;

\t\tengine->ClientCmd_Unrestricted( "cancelselect" );
\t\tinput->MakeWeaponSelection( pWeapon );
\t\treturn;
\t}
}
// RTBA-USECYCLE-END

"""


def read_text(path):
    with open(path, "rb") as f:
        data = f.read()
    return data, data.decode("utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--src", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src-repo", "src"))
    a = ap.parse_args()
    if sum([a.apply, a.check, a.revert]) > 1:
        sys.exit("pick one of --apply/--check/--revert")

    path = os.path.join(a.src, REL_PATH)
    raw, text = read_text(path)
    applied = BEGIN in text

    if a.check:
        print(("applied" if applied else "not applied") + ": " + path)
        return 0 if applied else 1

    if a.revert:
        if not applied:
            print("not applied, nothing to revert: " + path)
            return 1
        start = text.index(BEGIN)
        stop = text.index(END, start) + len(END)
        while stop < len(text) and text[stop] in "\r\n":
            stop += 1
        text = text[:start] + text[stop:]
        with open(path, "wb") as f:
            f.write(text.encode("utf-8"))
        print("reverted: " + path)
        return 0

    if applied:
        print("already applied: " + path)
        return 0

    idx = text.find(ANCHOR)
    if idx < 0:
        sys.exit("anchor not found in " + path + " (source layout changed?)")
    text = text[:idx] + BLOCK + text[idx:]
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))
    print("applied: " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
