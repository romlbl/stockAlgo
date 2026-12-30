#!/bin/sh
# Usage : sh planifier.sh          lance le bot chaque jour à 18 h
#         sh planifier.sh retirer  supprime la planification
units="$HOME/.config/systemd/user"
dir=$(cd "$(dirname "$0")" && pwd)

if [ "$1" = "retirer" ]; then
    systemctl --user disable --now stockbot.timer
    rm -f "$units/stockbot.service" "$units/stockbot.timer"
    systemctl --user daemon-reload
    exit 0
fi

mkdir -p "$units"
cat > "$units/stockbot.service" <<UNIT
[Unit]
Description=Passage quotidien de stockbot

[Service]
Type=oneshot
ExecStart=/bin/sh "$dir/lancer.sh"
UNIT
cat > "$units/stockbot.timer" <<UNIT
[Unit]
Description=Lance stockbot chaque jour

[Timer]
OnCalendar=*-*-* 18:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now stockbot.timer
systemctl --user list-timers stockbot.timer
