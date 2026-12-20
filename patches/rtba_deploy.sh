#!/bin/bash
# 把带 usecycle 的 client.dll 部署进 RaisingTheBarArena，或还原。
#
#   ./rtba_deploy.sh status   # 看当前装的是原版还是补丁版
#   ./rtba_deploy.sh apply    # 首次：备份原版到 bin/x64/client.dll.orig，再放入补丁版
#   ./rtba_deploy.sh revert   # 用备份还原
#
# 只动 client.dll：usecycle 是客户端命令（game/client/c_baseplayer.cpp），
# server.dll 保持游戏自带的发布版不动。
# 游戏开着（hl2.exe）时 client.dll 被占用，apply/revert 会失败并提示先退游戏。
# 补丁版来自仓库根目录的 client.dll
# （MSBuild 产物；构建结束会自动复制一份到 src-repo/src/game/rtbmp/bin/x64/）。
# 原版 md5：13b491b5421fad21be4a2c6380ba05f5（2026-11-16 的发布构建）。
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
MOD="/c/Program Files (x86)/Steam/steamapps/sourcemods/RaisingTheBarArena/bin/x64"
TARGET="$MOD/client.dll"
BACKUP="$MOD/client.dll.orig"
SRC="$ROOT/client.dll"
STOCK_MD5="13b491b5421fad21be4a2c6380ba05f5"

md5() { md5sum "$1" 2>/dev/null | cut -d' ' -f1; }

case "${1:-status}" in
  status)
    [ -f "$TARGET" ] || { echo "找不到 $TARGET"; exit 1; }
    echo "当前  $(md5 "$TARGET")  $TARGET"
    [ -f "$BACKUP" ] && echo "备份  $(md5 "$BACKUP")  $BACKUP" || echo "备份  无"
    [ -f "$SRC" ] && echo "补丁  $(md5 "$SRC")  $SRC" || echo "补丁  无（先编译）"
    if grep -aq "usecycle" "$TARGET" 2>/dev/null; then echo "命令  usecycle 已在当前 DLL 中"; else echo "命令  当前 DLL 无 usecycle"; fi
    ;;
  apply)
    [ -f "$SRC" ] || { echo "补丁版不存在：$SRC"; exit 1; }
    [ -f "$BACKUP" ] || cp -p "$TARGET" "$BACKUP" || exit 1
    [ "$(md5 "$BACKUP")" = "$STOCK_MD5" ] || echo "注意：备份 md5 不是发布版原版，可能之前已动过"
    cp "$SRC" "$TARGET" || {
      echo "写不进去——先退出游戏（hl2.exe）再跑"; exit 1; }
    echo "已部署 $(md5 "$TARGET")"
    ;;
  revert)
    [ -f "$BACKUP" ] || { echo "没有备份 $BACKUP"; exit 1; }
    cp "$BACKUP" "$TARGET" || { echo "写不进去——先退出游戏"; exit 1; }
    echo "已还原 $(md5 "$TARGET")"
    ;;
  *)
    sed -n '2,15p' "$0"; exit 2
    ;;
esac
