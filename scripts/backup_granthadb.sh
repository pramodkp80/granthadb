#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname -- "$SCRIPT_DIR")
SOURCE_DB=${GRANTHADB_PATH:-"$PROJECT_DIR/granthadb.sqlite"}
BACKUP_DIR=${BACKUP_DIR:-"$PROJECT_DIR/Backup/nightly"}
RETENTION_DAYS=${RETENTION_DAYS:-30}
SQLITE_BIN=${SQLITE_BIN:-sqlite3}

if [ ! -f "$SOURCE_DB" ]; then
    printf '%s\n' "Backup failed: database not found: $SOURCE_DB" >&2
    exit 1
fi

case "$RETENTION_DAYS" in
    ''|*[!0-9]*)
        printf '%s\n' "Backup failed: RETENTION_DAYS must be a non-negative integer" >&2
        exit 1
        ;;
esac

mkdir -p "$BACKUP_DIR"
LOCK_DIR="$BACKUP_DIR/.backup.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
    printf '%s\n' "Backup skipped: another backup is already running" >&2
    exit 2
fi
trap 'rmdir "$LOCK_DIR"' EXIT HUP INT TERM

TIMESTAMP=$(date -u '+%Y-%m-%d_%H-%M-%S')
BACKUP_PATH="$BACKUP_DIR/GranthaDB-$TIMESTAMP.sqlite"
TEMP_PATH="$BACKUP_PATH.tmp"
CHECKSUM_PATH="$BACKUP_PATH.sha256"
trap 'rm -f "$TEMP_PATH" "$CHECKSUM_PATH"; rmdir "$LOCK_DIR"' EXIT HUP INT TERM

cleanup() {
    exit_code=$?
    if [ "$exit_code" -ne 0 ]; then
        rm -f "$TEMP_PATH" "$CHECKSUM_PATH"
    fi
    rmdir "$LOCK_DIR"
    exit "$exit_code"
}
trap cleanup EXIT HUP INT TERM

printf '%s\n' "Creating backup: $BACKUP_PATH"
"$SQLITE_BIN" "$SOURCE_DB" ".backup '$TEMP_PATH'"

INTEGRITY_RESULT=$("$SQLITE_BIN" "$TEMP_PATH" 'PRAGMA integrity_check;')
if [ "$INTEGRITY_RESULT" != "ok" ]; then
    printf '%s\n' "Backup failed: integrity check returned: $INTEGRITY_RESULT" >&2
    exit 1
fi

mv "$TEMP_PATH" "$BACKUP_PATH"
shasum -a 256 "$BACKUP_PATH" > "$CHECKSUM_PATH"

find "$BACKUP_DIR" -type f -name 'GranthaDB-*.sqlite' -mtime "+$RETENTION_DAYS" -delete
find "$BACKUP_DIR" -type f -name 'GranthaDB-*.sqlite.sha256' -mtime "+$RETENTION_DAYS" -delete

printf '%s\n' "Backup complete: $BACKUP_PATH"
printf '%s\n' "Checksum: $CHECKSUM_PATH"