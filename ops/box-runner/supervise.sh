#!/bin/bash
# Supervise les runners auto-hébergés Mutua : relance chaque runner s'il meurt.
cd /home/box/gh-runners
P=/home/box/gh-runners/.supervise.pid
if [ -f $P ] && kill -0 "$(cat $P)" 2>/dev/null && grep -q supervise.sh /proc/$(cat $P)/cmdline 2>/dev/null; then exit 0; fi
echo $$ > $P
while true; do
  for d in */.runner; do r=${d%/.runner}
    if ! pgrep -f "/home/box/gh-runners/$r/bin/Runner.Listener" >/dev/null; then
      (cd $r && setsid -f nohup ./run.sh >> ../$r.log 2>&1 9>&-)
      echo "$(date -Is) start $r" >> supervise.log
    fi
  done
  [ -x ./detector.sh ] && ./detector.sh >> detector.log 2>&1
  sleep 60
done
