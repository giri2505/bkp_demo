#!/usr/bin/env bash
# install.sh — run as root: sudo bash install.sh
set -euo pipefail

echo "=== Service Monitor Install ==="

install -d /opt/service-monitor
install -m 755 monitor.py /opt/service-monitor/monitor.py

install -d /etc/service-monitor
if [ ! -f /etc/service-monitor/config.env ]; then
    install -m 640 config.env /etc/service-monitor/config.env
    echo ">>> Edit /etc/service-monitor/config.env to set your services"
else
    echo ">>> Config already exists — skipping"
fi

install -d /var/log/service-monitor

install -m 644 service-monitor.service /etc/systemd/system/
install -m 644 service-monitor.timer   /etc/systemd/system/

# Allow passwordless restart for listed services only
cat > /etc/sudoers.d/service-monitor << 'EOF'
root ALL=(ALL) NOPASSWD: /bin/systemctl restart backup
EOF
chmod 440 /etc/sudoers.d/service-monitor

systemctl daemon-reload
systemctl enable --now service-monitor.timer

echo ""
echo "=== Done ==="
echo "Check timer:   systemctl status service-monitor.timer"
echo "Live logs:     journalctl -u service-monitor -f"
echo "Manual test:   python3 /opt/service-monitor/monitor.py"
