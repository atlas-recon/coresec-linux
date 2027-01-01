# CoreSec Console – interactive bash configuration
if [[ $- != *i* ]]; then return; fi
[[ -r /etc/coresec/shell/aliases.sh ]] && source /etc/coresec/shell/aliases.sh
[[ -r /usr/share/bash-completion/bash_completion ]] && source /usr/share/bash-completion/bash_completion

_coresec_git_branch() {
  command -v git >/dev/null 2>&1 || return 0
  local b
  b=$(git symbolic-ref --quiet --short HEAD 2>/dev/null || git rev-parse --short HEAD 2>/dev/null) || return 0
  printf ' \033[38;5;141mgit:(%s)\033[0m' "$b"
}

_coresec_bash_precmd() {
  local exit_code=$?
  local arrow='\033[38;5;141m❯\033[0m'
  (( exit_code != 0 )) && arrow='\033[38;5;196m❯\033[0m'
  local branch
  branch=$(_coresec_git_branch)
  PS1="\033[38;5;141m╭─\033[0m \[\033[1;38;5;141m\]\u@\h\[\033[0m\] \033[2min\033[0m \[\033[1;38;5;118m\]\w\[\033[0m\]${branch} \033[2m\A\033[0m\n\033[38;5;118m╰─\033[0m ${arrow} "
  printf '\033]0;%s — CoreSec Terminal\007' "${PWD/#$HOME/\~}"
  return $exit_code
}
PROMPT_COMMAND="_coresec_bash_precmd${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
shopt -s checkwinsize histappend 2>/dev/null || true
HISTSIZE=10000
HISTFILESIZE=20000
HISTCONTROL=ignoreboth:erasedups
export HISTTIMEFORMAT="%F %T  "

if [[ -r /etc/coresec/shell/coresec-welcome && -z "${CORESEC_NO_WELCOME:-}" ]]; then
  /etc/coresec/shell/coresec-welcome
fi
