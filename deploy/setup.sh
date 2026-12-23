#!/usr/bin/env bash
# Puts SocraCode online on a fresh Ubuntu server, and updates it when run again.
#   sudo bash deploy/setup.sh socracode.example.org
set -euo pipefail
cd "$(dirname "$0")/.."

fail() { echo "Error: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "Start this with sudo."
command -v apt-get >/dev/null || fail "This script is made for Ubuntu."

setting() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 || true; }
site="${1:-$(setting SITE_ADDRESS)}"
[[ "$site" =~ ^[a-zA-Z0-9.-]+\.[a-zA-Z]+$ ]] || fail "Give the public name of the site, for example: sudo bash deploy/setup.sh socracode.duckdns.org"

echo "1/5 Installing Docker"
if ! docker compose version >/dev/null 2>&1; then
  apt-get update -q
  apt-get install -y -q docker.io docker-compose-v2 docker-buildx
fi
systemctl enable --now docker cron

echo "2/5 Preparing memory and the folder for running programs"
memory_mb=$(( $(sed -n 's/^MemTotal: *\([0-9]*\).*/\1/p' /proc/meminfo) / 1024 ))
if [ "$memory_mb" -lt 3500 ] && [ -z "$(swapon --noheadings)" ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
# In memory and limited, so that a student's program cannot fill the disk. Account 1000 is the one inside the containers.
mkdir -p /srv/socracode/work
grep -q ' /srv/socracode/work ' /etc/fstab || echo 'tmpfs /srv/socracode/work tmpfs size=256m,mode=0700,uid=1000,gid=1000,nosuid,nodev 0 0' >> /etc/fstab
mountpoint -q /srv/socracode/work || mount /srv/socracode/work

# Copes better with long and unreliable connections. Containers take it over when they start.
if modprobe tcp_bbr 2>/dev/null; then
  echo tcp_bbr > /etc/modules-load.d/socracode.conf
  printf 'net.core.default_qdisc=fq\nnet.ipv4.tcp_congestion_control=bbr\n' > /etc/sysctl.d/90-socracode.conf
  sysctl -q -p /etc/sysctl.d/90-socracode.conf
fi

echo "3/5 Writing the settings"
secret="$(setting SOCRA_AUTH_SECRET)"
programs="$(setting SOCRA_MAX_PROGRAMS)"
umask 077
cat > .env.new <<SETTINGS
SITE_ADDRESS=$site
SOCRA_AUTH_SECRET=${secret:-$(openssl rand -hex 32)}
SOCRA_INSTRUCTOR_CODE=$(setting SOCRA_INSTRUCTOR_CODE)
SOCRA_MAX_PROGRAMS=${programs:-$(( memory_mb < 1500 ? 2 : memory_mb < 6000 ? 5 : 12 ))}
DOCKER_GROUP=$(stat -c %g /var/run/docker.sock)
SETTINGS
mv .env.new .env

echo "4/5 Building and starting (the first time takes several minutes)"
docker build -q -t socracode-sandbox:latest sandbox
docker compose up -d --build --wait --wait-timeout 180 || { docker compose logs --tail 30; fail "SocraCode did not start. The messages above say why."; }
docker image prune -f >/dev/null

echo "5/5 Daily backup"
echo "15 3 * * * root cd $(pwd) && docker compose exec -T backend python -m app.admin backup >/dev/null" > /etc/cron.d/socracode
chmod 644 /etc/cron.d/socracode

if curl -fsS --retry 12 --retry-delay 5 --retry-all-errors -m 10 "https://$site/api/health" 2>/dev/null; then
  echo; echo "Online: https://$site"
else
  fail "SocraCode runs, but https://$site does not answer yet. Check that the name points to this server and that ports 80 and 443 are open."
fi
