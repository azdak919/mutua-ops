#!/bin/sh
# Relance le superviseur des runners s'il ne tourne pas (après un redémarrage du box). Idempotent, silencieux.
P=/home/box/gh-runners/.supervise.pid
if [ -f $P ] && kill -0 "$(cat $P)" 2>/dev/null && grep -q supervise.sh /proc/$(cat $P)/cmdline 2>/dev/null; then exit 0; fi
setsid -f /home/box/gh-runners/supervise.sh >/dev/null 2>&1 </dev/null
