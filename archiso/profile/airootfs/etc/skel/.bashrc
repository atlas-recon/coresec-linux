# CoreSec Linux terminal customization
clear

# CoreSec logo
echo -e "\033[1;36m"
echo "  ██████╗ ██████╗ ██████╗ ███████╗███████╗███████╗ ██████╗"
echo " ██╔════╝██╔═══██╗██╔══██╗██╔════╝██╔════╝██╔════╝██╔════╝"
echo " ██║     ██║   ██║██████╔╝█████╗  ███████╗█████╗  ██║     "
echo " ██║     ██║   ██║██╔══██╗██╔══╝  ╚════██║██╔══╝  ██║     "
echo " ╚██████╗╚██████╔╝██║  ██║███████╗███████║███████╗╚██████╗"
echo "  ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚══════╝╚══════╝ ╚═════╝"
echo -e "\033[0m"
echo -e "\033[1;32m  Hack • Secure • Innovate\033[0m"
echo ""

# Matrix rain animation (brief)
matrix_rain() {
    local cols=$(tput cols)
    local rows=$(tput lines)
    local duration=2
    local end_time=$(($(date +%s) + duration))
    tput civis
    while [ $(date +%s) -lt $end_time ]; do
        for i in $(seq 1 5); do
            local col=$((RANDOM % cols))
            local row=$((RANDOM % rows))
            local char=$(printf "\\$(printf '%03o' $((33 + RANDOM % 94)))")
            tput cup $row $col
            echo -ne "\033[32m$char\033[0m"
        done
        sleep 0.05
    done
    tput cnorm
    clear
}
# matrix_rain  # Uncomment to enable on startup

# Remove coresec commands alias
unalias coresec 2>/dev/null
