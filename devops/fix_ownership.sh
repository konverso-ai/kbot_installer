#!/bin/bash
#
# Repairs a work area after kbot was run as root: httpd then drops to "User daemon" (conf/httpd.conf) and
# root/daemon leave processes and files the work area owner can neither stop nor write.
#
# Run as root. Without --apply it only reports. With --apply it stops the foreign processes, gives back to
# the owner every root/daemon file of the work area and installer, and restarts kbot as the owner when
# something was stopped.
#
# Usage: sudo <installer>/kbot_installer/devops/fix_ownership.sh [--apply] <work_area>
# Env:   FOREIGN_USERS (default: "root daemon")
#
# The installer is the directory holding this kbot_installer checkout. Does not source the work area's
# env.sh: env.sh refuses to run as another user than the owner.

set -u

KBOT_INSTALLER="$( cd "$( dirname "${BASH_SOURCE[0]}" )/../.." && pwd )"
APPLY=false
KBOT_HOME=
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=true ;;
    *) KBOT_HOME=$arg ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "Error: run as root (sudo $0 $*)." >&2
  exit 1
fi
if [ -z "$KBOT_HOME" ] || [ ! -e "$KBOT_HOME/bin/kbot.sh" ]; then
  echo "Usage: sudo $0 [--apply] <work_area>   (the directory holding bin/kbot.sh)" >&2
  exit 1
fi
KBOT_HOME=$(cd "$KBOT_HOME" && pwd)

KUSER=$(stat -c %U "$KBOT_HOME")
KGROUP=$(id -gn "$KUSER")
FOREIGN_USERS=${FOREIGN_USERS:-root daemon}
if [ "$KUSER" = "root" ]; then
  echo "Error: $KBOT_HOME itself belongs to root; give it back first: chown <owner>:<group> $KBOT_HOME" >&2
  exit 1
fi
echo "Work area: $KBOT_HOME   installer: $KBOT_INSTALLER   owner: $KUSER:$KGROUP   foreign: $FOREIGN_USERS"

foreign_find_expr=()
for u in $FOREIGN_USERS; do
  id "$u" >/dev/null 2>&1 || continue
  [ ${#foreign_find_expr[@]} -gt 0 ] && foreign_find_expr+=(-o)
  foreign_find_expr+=(-user "$u")
done

# kbot services (httpd, python RunBot, valkey, pgbouncer) run 3rdparty binaries of the installer, possibly
# through $KBOT_HOME/products/3rdparty: "pid user cmd" of those not running as the owner.
# shortcut: an installer shared by several work areas gets all its foreign services stopped, fine while
# one installer serves one work area.
foreign_processes() {
  ps -eo pid=,user:32=,args= | awk -v home="$KBOT_HOME/" -v inst="$KBOT_INSTALLER/" -v owner="$KUSER" \
    '$2 != owner && (index($3, home) == 1 || index($3, inst) == 1)'
}

# Files of the work area and installer that do not belong to the owner: "user:group path"
foreign_files() {
  find "$KBOT_HOME" "$KBOT_INSTALLER" -xdev ! -user "$KUSER" -printf '%u:%g %p\n' 2>/dev/null
}

report() {
  local procs files
  procs=$(foreign_processes)
  files=$(foreign_files)
  echo "--- Processes not running as $KUSER: $(printf '%s' "$procs" | grep -c .)"
  [ -n "$procs" ] && echo "$procs"
  echo "--- Files not owned by $KUSER: $(printf '%s' "$files" | grep -c .)"
  if [ -n "$files" ]; then
    echo "$files" | awk '{print "  " $1}' | sort | uniq -c
    echo "$files" | awk '{print $2}' | sed -E "s#^($KBOT_HOME|$KBOT_INSTALLER)/(([^/]+/){0,2}).*#\1/\2#" \
      | sort | uniq -c | sort -rn | head -20
  fi
  [ -z "$procs" ] && [ -z "$files" ]
}

if ! $APPLY; then
  report && echo "Clean." && exit 0
  echo "Re-run with --apply to fix."
  exit 2
fi

# Abort before stopping anything if a foreign httpd listens on a port the owner cannot bind.
low_ports=$(ss -Hltnp 2>/dev/null | awk '/"httpd"/ {n = split($4, a, ":"); if (a[n] < 1024) print a[n]}' | sort -u)
if [ -n "$low_ports" ]; then
  echo "Error: httpd listens on port(s) $(echo $low_ports) < 1024; $KUSER cannot bind them." >&2
  echo "Change http_port/https_port, or allow it: setcap cap_net_bind_service=+ep <installer>/3rdparty/httpd*/bin/httpd" >&2
  exit 1
fi

report
stopped=false
pids=$(foreign_processes | awk '{print $1}')
if [ -n "$pids" ]; then
  echo "--- Stopping: $(echo $pids)"
  kill -TERM $pids 2>/dev/null
  for _ in $(seq 120); do
    pids=$(foreign_processes | awk '{print $1}')
    [ -z "$pids" ] && break
    sleep 1
  done
  if [ -n "$pids" ]; then
    echo "Still running after 120 s, killing: $(echo $pids)"
    kill -KILL $pids 2>/dev/null
    sleep 1
  fi
  stopped=true
fi

if [ ${#foreign_find_expr[@]} -gt 0 ]; then
  echo "--- chown $KUSER:$KGROUP of files owned by: $FOREIGN_USERS"
  find "$KBOT_HOME" "$KBOT_INSTALLER" -xdev \( "${foreign_find_expr[@]}" \) -exec chown -h "$KUSER:$KGROUP" {} +
fi

if $stopped; then
  echo "--- Starting kbot as $KUSER"
  su - "$KUSER" -c "$KBOT_HOME/bin/kbot.sh start"
fi

echo "=== After"
if report; then
  echo "Clean."
  exit 0
fi
echo "Not clean: owners other than $FOREIGN_USERS are left as they are; check them by hand."
exit 2
