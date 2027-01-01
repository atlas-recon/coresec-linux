# CoreSec Console – interactive zsh configuration
[[ -o interactive ]] || return 0

HISTFILE="$HOME/.zsh_history"
HISTSIZE=20000
SAVEHIST=20000
setopt APPEND_HISTORY SHARE_HISTORY HIST_IGNORE_ALL_DUPS HIST_IGNORE_SPACE HIST_REDUCE_BLANKS \
       AUTO_CD AUTO_PUSHD PUSHD_IGNORE_DUPS EXTENDED_GLOB INTERACTIVE_COMMENTS PROMPT_SUBST

autoload -Uz colors && colors
autoload -Uz add-zsh-hook vcs_info
autoload -Uz compinit
compinit -d "$HOME/.cache/zsh/zcompdump-${ZSH_VERSION}" 2>/dev/null || true

zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}' 'r:|[._-]=* r:|=*'
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' use-cache on
zstyle ':completion:*' cache-path "$HOME/.cache/zsh/zcompcache"
zstyle ':vcs_info:git:*' check-for-changes true
zstyle ':vcs_info:git:*' stagedstr '%F{118}+%f'
zstyle ':vcs_info:git:*' unstagedstr '%F{196}*%f'
zstyle ':vcs_info:git:*' formats ' %F{141}git:(%b)%f%u%c'
zstyle ':vcs_info:git:*' actionformats ' %F{141}git:(%b|%a)%f%u%c'

_coresec_precmd() {
  local exit_code=$?
  vcs_info
  local gitpart=""
  [[ -n "${vcs_info_msg_0_:-}" ]] && gitpart="${vcs_info_msg_0_}"
  local arrow='%F{141}❯%f'
  (( exit_code != 0 )) && arrow='%F{196}❯%f'
  PROMPT="%F{141}╭─%f %B%F{141}%n@%m%f%b %F{240}in%f %B%F{118}%~%f%b${gitpart} %F{240}%T%f
%F{118}╰─%f ${arrow} "
  print -Pn '\e]0;%~ — CoreSec Terminal\a'
  return $exit_code
}
add-zsh-hook precmd _coresec_precmd

# Aliases & helper commands
[[ -r /etc/coresec/shell/aliases.sh ]] && source /etc/coresec/shell/aliases.sh

# Syntax highlighting & autosuggestions (purple / neon-green palette)
if [[ -r /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]]; then
  typeset -A ZSH_HIGHLIGHT_STYLES
  ZSH_HIGHLIGHT_STYLES[command]='fg=141,bold'
  ZSH_HIGHLIGHT_STYLES[builtin]='fg=141,bold'
  ZSH_HIGHLIGHT_STYLES[alias]='fg=141,bold'
  ZSH_HIGHLIGHT_STYLES[reserved-word]='fg=141,bold'
  ZSH_HIGHLIGHT_STYLES[function]='fg=141,bold'
  ZSH_HIGHLIGHT_STYLES[precommand]='fg=141,underline'
  ZSH_HIGHLIGHT_STYLES[path]='fg=118'
  ZSH_HIGHLIGHT_STYLES[path_prefix]='fg=118'
  ZSH_HIGHLIGHT_STYLES[globbing]='fg=141'
  ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=118'
  ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=118'
  ZSH_HIGHLIGHT_STYLES[dollar-quoted-argument]='fg=118'
  ZSH_HIGHLIGHT_STYLES[single-hyphen-option]='fg=177'
  ZSH_HIGHLIGHT_STYLES[double-hyphen-option]='fg=177'
  ZSH_HIGHLIGHT_STYLES[comment]='fg=244'
  ZSH_HIGHLIGHT_STYLES[unknown-token]='fg=196,bold'
  ZSH_HIGHLIGHT_STYLES[command-substitution-delimiter]='fg=141'
  ZSH_HIGHLIGHT_STYLES[assign]='fg=183'
  ZSH_HIGHLIGHT_STYLES[redirection]='fg=183'
  source /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi
if [[ -r /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh ]]; then
  ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=240'
  ZSH_AUTOSUGGEST_STRATEGY=(history completion)
  source /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh
fi

# Matrix rain animation
matrix_rain() {
  local cols=$(tput cols 2>/dev/null || echo 80)
  local rows=$(tput lines 2>/dev/null || echo 24)
  local duration=3
  local end_time=$(($(date +%s) + duration))
  tput civis 2>/dev/null
  while [ $(date +%s) -lt $end_time ]; do
    for i in $(seq 1 8); do
      local col=$((RANDOM % cols))
      local row=$((RANDOM % rows))
      local char=$(printf "\$(printf '%03o' $((33 + RANDOM % 94)))")
      tput cup $row $col 2>/dev/null
      echo -ne "[32m$char[0m"
    done
    sleep 0.03
  done
  tput cnorm 2>/dev/null
  clear
}

# CoreSec logo
coresec_logo() {
  echo -e "[1;36m"
  echo "  ██████╗ ██████╗ ██████╗ ███████╗███████╗███████╗ ██████╗"
  echo " ██╔════╝██╔═══██╗██╔══██╗██╔════╝██╔════╝██╔════╝██╔════╝"
  echo " ██║     ██║   ██║██████╔╝█████╗  ███████╗█████╗  ██║     "
  echo " ██║     ██║   ██║██╔══██╗██╔══╝  ╚════██║██╔══╝  ██║     "
  echo " ╚██████╗╚██████╔╝██║  ██║███████╗███████║███████╗╚██████╗"
  echo "  ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚══════╝╚══════╝ ╚═════╝"
  echo -e "[0m"
  echo -e "[1;32m  Hack • Secure • Innovate[0m"
  echo ""
}

# CoreSec shell helpers
coresec-help() {
  print -P "%F{141}CoreSec Linux — command quick reference%f"
  print ""
  print "  %F{118}coresec-info%f       System information & CoreSec Linux details"
  print "  %F{118}coresec-launcher%f   CoreSec Command Center (application menu)"
  print "  %F{118}coresec-monitor%f    Live system monitor"
  print "  %F{118}coresec-network%f    Network monitor"
  print "  %F{118}coresec-update%f     Pacman update manager"
  print "  %F{118}coresec-theme%f      Theme & wallpaper manager"
  print "  %F{118}coresec-effects%f    Visual effects manager / performance profiles"
  print "  %F{118}coresec-settings%f   CoreSec Settings"
  print "  %F{118}coresec-welcome%f    Show this welcome screen again (--fast to skip typing)"
  print "  %F{118}coresec_logo%f       Print the CoreSec banner again"
  print "  %F{118}matrix_rain%f        Matrix digital-rain animation in the terminal"
  print ""
  print "  %F{141}Aliases%f  update install remove search clean ll ports myip gs gl"
  print "  %F{141}Shell%f    Type a command and press Tab; history search with Ctrl+R"
  print ""
}
_rehash 2>/dev/null || true

# CoreSec logo on every new terminal
coresec_logo

# CoreSec welcome screen (logo already printed above)
if [[ -r /etc/coresec/shell/coresec-welcome && -z "${CORESEC_NO_WELCOME:-}" ]]; then
  /etc/coresec/shell/coresec-welcome --no-logo
fi
