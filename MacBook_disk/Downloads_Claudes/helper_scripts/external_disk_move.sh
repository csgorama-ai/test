#!/bin/bash
# Move ONE Claudes project at a time to the external disk, leaving a symlink at the
# old path so every hardcoded /Users/sandeepjain/Downloads/Claudes/... path still works.
#
# Usage:
#   bash helper_scripts/external_disk_move.sh status
#   bash helper_scripts/external_disk_move.sh move     <folder>   # copy + verify + symlink (original kept as backup)
#   bash helper_scripts/external_disk_move.sh undo     <folder>   # put the original back, remove symlink
#   bash helper_scripts/external_disk_move.sh finalize <folder>   # delete the internal backup (frees space)
#
# <folder> is relative to Claudes, e.g.  Whatsapp   or   Jobs/GovData_US_H1B
# Overrides (for testing): CLAUDES_ROOT, EXT_VOLUME, BACKUP_DIR

ROOT="${CLAUDES_ROOT:-/Users/sandeepjain/Downloads/Claudes}"
EXT_VOLUME="${EXT_VOLUME:-/Volumes/ClaudesArchive}"
EXT_ROOT="$EXT_VOLUME/Claudes"
BACKUP_DIR="${BACKUP_DIR:-$HOME/.claudes_move_backups}"
LOG="$ROOT/logs/external_disk_move.log"

# Projects in daily/regular use or shared by campaigns -- never move these.
PROTECTED=(
  "Firefox LinkedIn_JobsAutomation_Sandeep_79" ".venv" "elasticmail" "CRM" "Jobs"
  "ntfy" "nvidia_keys" "keysai" "EmailJson" "investment" "IASGovt"
  "CollegePhoneNumbers" "Brevo" "helper_scripts" "gmail_jainsandeep729"
  "ATS_JobApply_Sandeep" "logs"
)

mkdir -p "$ROOT/logs"
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }
die() { log "ERROR: $*"; exit 1; }

backup_path() { echo "$BACKUP_DIR/${1//\//__}"; }

require_disk() {
  [ -d "$EXT_VOLUME" ] || die "External disk not mounted at $EXT_VOLUME"
  [ -w "$EXT_VOLUME" ] || die "External disk at $EXT_VOLUME is not writable"
}

check_folder_arg() {
  [ -n "$1" ] || die "Folder name missing"
  case "$1" in /*|*..*) die "Use a path relative to Claudes, without '..'" ;; esac
}

cmd_status() {
  echo "Claudes root : $ROOT"
  if [ -d "$EXT_VOLUME" ]; then echo "External disk: MOUNTED at $EXT_VOLUME"; else echo "External disk: NOT mounted ($EXT_VOLUME)"; fi
  echo
  echo "Moved folders (symlinks in Claudes):"
  find "$ROOT" -maxdepth 2 -type l 2>/dev/null | while read -r l; do
    t=$(readlink "$l")
    case "$t" in "$EXT_ROOT"/*)
      if [ -e "$l" ]; then s="ok"; else s="TARGET MISSING (disk unplugged?)"; fi
      rel="${l#$ROOT/}"
      if [ -e "$(backup_path "$rel")" ]; then b="backup kept -> run finalize when happy"; else b="finalized"; fi
      echo "  $rel  ->  $t   [$s, $b]"
    esac
  done
}

cmd_move() {
  local rel="$1" src="$ROOT/$1" dst="$EXT_ROOT/$1" bak
  bak=$(backup_path "$rel")
  check_folder_arg "$rel"
  for p in "${PROTECTED[@]}"; do
    [ "$rel" = "$p" ] && die "'$rel' is protected (in regular use / shared). Not moving."
  done
  require_disk
  [ -L "$src" ] && die "'$rel' is already a symlink (already moved?)"
  [ -e "$src" ] || die "'$src' does not exist"
  [ -e "$bak" ] && die "Backup already exists at $bak -- finalize or undo first"
  [ -e "$dst" ] && die "'$dst' already exists on the external disk -- remove or rename it first"
  if pgrep -f "$src" >/dev/null 2>&1; then
    die "A running process references '$src'. Stop it before moving."
  fi

  local size; size=$(du -sh "$src" 2>/dev/null | cut -f1)
  log "MOVE START: $rel ($size) -> $dst"
  mkdir -p "$(dirname "$dst")" || die "Cannot create $(dirname "$dst")"
  rsync -a "$src/" "$dst/" || die "Copy failed. Original untouched at $src"

  log "Verifying copy ..."
  # exFAT disks get macOS "._*" metadata files; ignore those when comparing.
  local diffs
  diffs=$(diff -rq "$src" "$dst" 2>&1 | grep -v "^Only in $dst.*: \._")
  if [ -n "$diffs" ]; then
    echo "$diffs" | head -10 | tee -a "$LOG"
    die "Copy differs from original. Original untouched at $src (copy left at $dst)"
  fi
  local n1 n2
  n1=$(find "$src" -not -name '._*' | wc -l | tr -d ' '); n2=$(find "$dst" -not -name '._*' | wc -l | tr -d ' ')
  [ "$n1" = "$n2" ] || die "File count mismatch ($n1 vs $n2). Original untouched at $src"
  log "Verified: $n1 entries identical"

  mkdir -p "$(dirname "$bak")"
  mv "$src" "$bak" || die "Could not move original to backup $bak"
  if ! ln -s "$dst" "$src"; then
    mv "$bak" "$src"
    die "Could not create symlink; original restored"
  fi
  log "MOVE DONE: $rel now -> $dst (original kept at $bak)"
  echo
  echo "Next: run something from '$rel' to confirm it works, then:"
  echo "  bash \"$ROOT/helper_scripts/external_disk_move.sh\" finalize \"$rel\""
  echo "If anything is wrong:"
  echo "  bash \"$ROOT/helper_scripts/external_disk_move.sh\" undo \"$rel\""
}

cmd_undo() {
  local rel="$1" src="$ROOT/$1" bak
  bak=$(backup_path "$rel")
  check_folder_arg "$rel"
  [ -L "$src" ] || die "'$rel' is not a symlink -- nothing to undo"
  [ -d "$bak" ] || die "No backup at $bak (already finalized). Copy back manually from $(readlink "$src")"
  rm "$src" || die "Could not remove symlink $src"
  mv "$bak" "$src" || die "Could not restore $bak to $src"
  log "UNDO: $rel restored to internal disk (external copy left at $EXT_ROOT/$rel)"
}

cmd_finalize() {
  local rel="$1" src="$ROOT/$1" bak
  bak=$(backup_path "$rel")
  check_folder_arg "$rel"
  [ -L "$src" ] || die "'$rel' is not a symlink -- move it first"
  [ -d "$src/" ] || die "Symlink target missing -- is the disk mounted? Not deleting backup."
  [ -d "$bak" ] || die "No backup at $bak (already finalized?)"
  diff -rq "$bak" "$src/" >/dev/null 2>&1 || log "NOTE: external copy differs from backup (normal if you ran the project since moving)"
  local size; size=$(du -sh "$bak" 2>/dev/null | cut -f1)
  read -r -p "Delete internal backup of '$rel' ($size) at $bak? Type YES: " ans
  [ "$ans" = "YES" ] || { echo "Cancelled."; exit 0; }
  rm -rf -- "$bak" || die "Could not delete $bak"
  log "FINALIZE: $rel internal backup deleted ($size freed)"
}

case "$1" in
  status)   cmd_status ;;
  move)     cmd_move "$2" ;;
  undo)     cmd_undo "$2" ;;
  finalize) cmd_finalize "$2" ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
