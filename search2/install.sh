#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
echo "[1/3] Memastikan Python tersedia..."
if ! command -v python >/dev/null 2>&1; then
  pkg update -y
  pkg install -y python
fi
echo "[2/3] Menginstal dependensi Python..."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo "[3/3] Menyiapkan folder dan izin..."
mkdir -p core/database log/error log/rencent media/webm media/webp
[ -f core/database/.keyword ] || printf '{}\n' > core/database/.keyword
chmod +x run.sh install.sh
echo "Instalasi selesai. Jalankan: ./run.sh"
