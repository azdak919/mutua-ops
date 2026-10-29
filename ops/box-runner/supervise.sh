#!/bin/bash
# Supervise les runners auto-hébergés Mutua : relance chaque runner s'il meurt.
cd /home/box/gh-runners
[ "$(pgrep -fc "/home/box/gh-runners/supervise.sh")" -gt 1 ] && exit 0
while true; do
  for d in */.runner; do r=${d%/.runner}
    if ! pgrep -f "/home/box/gh-runners/$r/bin/Runner.Listener" >/dev/null; then
      (cd $r && setsid nohup ./run.sh >> ../$r.log 2>&1 9>&- &)
      echo "$(date -Is) start $r" >> supervise.log
    fi
  done
  [ -x ./detector.sh ] && ./detector.sh >> detector.log 2>&1
  sleep 60
done
