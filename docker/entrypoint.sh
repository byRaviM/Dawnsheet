#!/bin/sh
# Prepare /data at the first start, then run as an ordinary user who owns it.
set -eu
PUID=${PUID:-1000}
PGID=${PGID:-1000}
if [ "$(id -u)" = 0 ]; then
  if [ "$PUID" = 0 ]; then echo "PUID may not be 0" >&2; exit 1; fi
  [ "$(stat -c %u:%g /data)" = "$PUID:$PGID" ] || chown "$PUID:$PGID" /data
  export HOME=/data
  exec setpriv --reuid "$PUID" --regid "$PGID" --clear-groups --no-new-privs "$0" "$@"
fi
[ -e /data/config.json ] || cp docker/config.json /data/config.json
[ -e /data/mix.json ] || cp mix.json /data/mix.json
exec "$@"
