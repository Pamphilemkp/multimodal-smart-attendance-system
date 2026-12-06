#!/usr/bin/env bash
# Nightly backup for the SQLite deployment. Run from cron or a systemd timer as the service user.
#   0 2 * * *  /opt/attendance/deploy/backup.sh >> /var/log/attendance-backup.log 2>&1
# Configure through the environment (never put keys in this file):
#   ATTENDANCE_BACKEND   path to the backend folder        (default /opt/attendance/backend)
#   ATTENDANCE_PYTHON    python of the backend virtualenv  (default $ATTENDANCE_BACKEND/.venv/bin/python)
#   BACKUP_DIR           local backup folder               (default $ATTENDANCE_BACKEND/data/backups)
#   KEEP_DAYS            local retention in days           (default 14)
#   OFFSITE_RCLONE_REMOTE e.g. "s3crypt:attendance-backups"  (optional but strongly recommended)
# The off-host copy should go to an ENCRYPTED remote (rclone crypt, restic, or an encrypted bucket):
# the database holds personal data and encrypted face templates, and the encryption key
# (FACE_EMBEDDING_KEY) must be stored SEPARATELY from the backups or the templates are lost.
set -euo pipefail
BACKEND="${ATTENDANCE_BACKEND:-/opt/attendance/backend}"
PYTHON="${ATTENDANCE_PYTHON:-$BACKEND/.venv/bin/python}"
DEST_DIR="${BACKUP_DIR:-$BACKEND/data/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$DEST_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="$DEST_DIR/attendance-$STAMP.db"
cd "$BACKEND"
"$PYTHON" -m app.scripts.backup_db backup "$FILE"        # online backup + integrity_check inside
"$PYTHON" -m app.scripts.backup_db verify "$FILE"        # independent read-only verification
if [[ -n "${OFFSITE_RCLONE_REMOTE:-}" ]]; then
  rclone copy "$FILE" "$OFFSITE_RCLONE_REMOTE" --immutable
  echo "off-host copy sent to $OFFSITE_RCLONE_REMOTE"
else
  echo "WARNING: OFFSITE_RCLONE_REMOTE is not set. This backup exists only on this machine." >&2
fi
find "$DEST_DIR" -name 'attendance-*.db' -mtime +"$KEEP_DAYS" -delete
echo "backup $FILE ok"
