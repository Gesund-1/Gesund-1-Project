#!/data/data/com.termux/files/usr/bin/bash
# ====================================================================
# LocalSearch Engine - Menu Launcher
# ====================================================================

B="\033[1m"; D="\033[2m"; G="\033[92m"; Y="\033[93m"; R="\033[91m"; C="\033[96m"; N="\033[0m"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR" || exit 1

DOCS="./docs"
CACHE="core/database/.keyword"
SUBDOMAIN="lenternet"

pause() { echo ""; read -p "${D}Tekan Enter untuk kembali...${N}" _; }
clear_screen() { clear; }

check_python() {
    if ! command -v python >/dev/null 2>&1; then
        echo -e "${R}[!] Python belum terpasang.${N}"
        exit 1
    fi
}

# Fungsi pembersih proses (Sangat Agresif, Tanpa Output)
cleanup_processes() {
    : # Tidak membunuh proses lain milik pengguna.
}

# ====================================================================
# FUNGSI AKSI
# ====================================================================

do_index() {
    clear_screen
    if [ ! -d "$DOCS" ]; then mkdir -p "$DOCS"; fi
    echo -e "${B}MEMBANGUN INDEX${N}"
    python main.py --index "$DOCS" --reindex
    pause
}

do_search() {
    clear_screen
    echo -e "${B}PENCARIAN${N}"
    echo -e "${D}Tips: tag:anekdot, \"kata kunci\"~3, re:[0-9]{4}${N}\n"
    read -p "Query: " q
    if [ -n "$q" ]; then
        echo ""
        python main.py "$q"
        pause
    fi
}

do_web() {
    clear_screen
    read -p "Port web [8080]: " port
    port="${port:-8080}"
    clear_screen
    
    cleanup_processes
    
    local_ip=$(ip route get 1.1.1.1 2>/dev/null | awk '{print $7; exit}')
    [ -z "$local_ip" ] && local_ip="127.0.0.1"

    echo -e "${G}${B}Web Server Dimulai!${N}\n"
    echo -e "Akses dari HP ini : ${C}http://localhost:$port${N}"
    if [ "$local_ip" != "127.0.0.1" ]; then
        echo -e "Akses dari HP lain: ${C}http://$local_ip:$port${N} (Pastikan 1 WiFi)"
    fi
    echo -e "${D}Tekan Ctrl+C untuk mematikan server.${N}"
    echo -e "--------------------------------------------------"
    
    python main.py --web --port "$port"
    
    echo -e "--------------------------------------------------"
    pause
}

do_web_serveo() {
    clear_screen
    
    if ! command -v ssh >/dev/null 2>&1; then
        echo -e "${R}[!] SSH tidak terpasang. Jalankan: pkg install openssh -y${N}"
        pause; return
    fi

    clear_screen
    
    # Trap senyap (tanpa output teks)
    trap 'kill -TERM $SERVER_PID 2>/dev/null; \
          kill -TERM $TUNNEL_PID 2>/dev/null; \
          cleanup_processes; \
          exit 0' SIGINT SIGTERM EXIT

    cleanup_processes

    echo -e "${G}${B}Web Server + Serveo Tunnel${N}\n"
    echo -e "Menjalankan server lokal di port 5000..."
    echo -e "Membuat tunnel publik via Serveo (Subdomain: ${C}${SUBDOMAIN}${N})..."
    echo -e "${D}Tekan Ctrl+C untuk mematikan server dan tunnel.${N}"
    echo -e "--------------------------------------------------"
    
    python main.py --web --port 5000 &
    SERVER_PID=$!
    
    ssh -o StrictHostKeyChecking=no -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -R ${SUBDOMAIN}:80:localhost:5000 serveo.net &
    TUNNEL_PID=$!
    
    echo -e "\n${B}URL Publik:${N} ${C}https://${SUBDOMAIN}.serveousercontent.com${N}\n"
    echo -e "${D}Silakan lihat teks 'Forwarding HTTP traffic from...' di atas.${N}"
    echo -e "${D}--------------------------------------------------${N}"
    
    wait $SERVER_PID
    wait $TUNNEL_PID
}

do_status() {
    clear_screen
    echo -e "${B}STATUS SISTEM${N}\n"
    if command -v python >/dev/null 2>&1; then
        echo -e "Python       : ${G}OK${N} ($(python --version 2>&1))"
    else
        echo -e "Python       : ${R}Belum terpasang${N}"
    fi
    python -c "import pypdf" 2>/dev/null && echo -e "pypdf        : ${G}OK${N}" || echo -e "pypdf        : ${Y}Opsional (PDF skip)${N}"
    python -c "import docx" 2>/dev/null && echo -e "python-docx  : ${G}OK${N}" || echo -e "python-docx  : ${Y}Opsional (DOCX skip)${N}"
    python -c "import rapidfuzz" 2>/dev/null && echo -e "rapidfuzz    : ${G}OK${N}" || echo -e "rapidfuzz    : ${Y}Fallback difflib${N}"
    echo ""
    if [ -f "$CACHE" ]; then
        echo -e "Index Cache  : ${G}Ada${N} ($(du -h "$CACHE" | cut -f1))"
    else
        echo -e "Index Cache  : ${R}Belum dibuat${N}"
    fi
    echo -e "File di docs : $(find "$DOCS" -type f 2>/dev/null | wc -l) file"
    pause
}

do_clear() {
    clear_screen
    read -p "Hapus index cache? (y/N): " confirm
    if [[ "$confirm" =~ ^[Yy]$ ]]; then
        rm -f "$CACHE"
        echo -e "\n${G}Index cache berhasil dihapus.${N}"
    else
        echo -e "\nDibatalkan."
    fi
    pause
}

do_clear_recent() {
    clear_screen
    local recent="log/rencent/search.log"
    if [ -f "$recent" ]; then
        read -p "Hapus riwayat pencarian (termasuk IP yang tercatat)? (y/N): " confirm
        if [[ "$confirm" =~ ^[Yy]$ ]]; then
            rm -f "$recent"
            echo -e "\n${G}Riwayat pencarian dihapus.${N}"
        else
            echo -e "\nDibatalkan."
        fi
    else
        echo "Belum ada riwayat pencarian."
    fi
    pause
}

# ====================================================================
# MENU UTAMA
# ====================================================================
menu() {
    while true; do
        trap - SIGINT SIGTERM EXIT
        
        clear_screen
        echo -e "${C}${B}"
        echo "  ============================================"
        echo "          Lenternet Search Launcher        "
        echo "  ============================================"
        echo -e "${N}"
        
        if [ -f "$CACHE" ]; then
            echo -e "  Status: ${G}Ready${N} ($(find "$DOCS" -type f 2>/dev/null | wc -l) file)"
        else
            echo -e "  Status: ${R}Belum di-index${N}"
        fi
        echo ""
        echo -e "  ${B}1.${N} Index Dokumen"
        echo -e "  ${B}2.${N} Cari Dokumen (CLI)"
        echo -e "  ${B}3.${N} Jalankan Web Server (Lokal)"
        echo -e "  ${B}4.${N} Jalankan Web + Serveo (lentern)"
        echo -e "  ${B}5.${N} Cek Status & Dependensi"
        echo -e "  ${B}6.${N} Hapus Index Cache"
        echo -e "  ${B}7.${N} Hapus Recent Log"
        echo -e "  ${B}0.${N} Keluar"
        echo ""
        read -p "  Pilih menu [0-7]: " choice
        echo ""
        
        case "$choice" in
            1) do_index ;;
            2) do_search ;;
            3) do_web ;;
            4) do_web_serveo ;;
            5) do_status ;;
            6) do_clear ;;
            7) do_clear_recent ;;
            0|q|Q) echo -e "${G}Sampai jumpa!${N}"; exit 0 ;;
            *) echo -e "${R}Pilihan tidak valid.${N}"; sleep 1 ;;
        esac
    done
}

check_python
menu
