# CoreSec Linux shared aliases & helpers (bash and zsh)
# Only interactive shells should source this file.

if command -v ls >/dev/null 2>&1; then
  alias ls='ls --color=auto --group-directories-first'
  alias ll='ls -lah'
  alias la='ls -A'
  alias l='ls -CF'
fi
alias grep='grep --color=auto'
alias df='df -h'
alias free='free -h'

# Arch Linux package management (real pacman; nothing is wrapped or faked)
alias update='sudo pacman -Syu'
alias install='sudo pacman -S'
alias remove='sudo pacman -Rns'
alias search='pacman -Ss'
alias info='pacman -Si'
alias clean='sudo pacman -Sc'
alias pclean='sudo paccache -r'
alias mirror-rank='sudo reflector --latest 20 --protocol https --sort rate --save /etc/pacman.d/mirrorlist'

# Navigation & git
alias ..='cd ..'
alias ...='cd ../..'
alias ....='cd ../../..'
alias gs='git status -sb'
alias ga='git add'
alias gc='git commit'
alias gp='git push'
alias gl='git log --oneline --graph --decorate -n 20'

# Diagnostics
alias ports='ss -tulpn'
alias myip='ip -brief addr show scope global'
alias listening='ss -tuln'
alias temp='sensors 2>/dev/null || true'

# CoreSec Linux tools
alias coresec='coresec-info'
alias monitor='coresec-monitor'
alias netmon='coresec-network'
alias updater='coresec-update'
alias theme='coresec-theme'
alias effects='coresec-effects'
alias sysmon='coresec-monitor'
alias welcome='coresec-welcome'
alias csec-update='coresec-update'
