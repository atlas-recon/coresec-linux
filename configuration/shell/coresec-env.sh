# CoreSec Linux shell environment
export CORESEC_LINUX=1
export CORESEC_VERSION="1.0"
export CORESEC_CODENAME="Aurora"
export EDITOR="${EDITOR:-nano}"
export VISUAL="${VISUAL:-$EDITOR}"
export PATH="$HOME/.local/bin:$PATH"
case ":$PATH:" in *":/usr/local/bin:"*) ;; *) export PATH="/usr/local/bin:$PATH" ;; esac
export LESS="-R"
export MANPAGER="less -R --use-color -Dd+r$Du+b$"
export COLORTERM="${COLORTERM:-truecolor}"
export TERM="${TERM:-xterm-256color}"

# Friendly one-time first-login notice (installed systems only)
if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" && ! -e "${HOME}/.config/coresec/.welcomed" && ! -e /etc/coresec/live ]]; then
  mkdir -p "${HOME}/.config/coresec" 2>/dev/null && : > "${HOME}/.config/coresec/.welcomed" 2>/dev/null
fi
