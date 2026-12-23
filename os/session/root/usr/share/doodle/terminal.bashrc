# The Terminal's start file: everything bash does normally, plus the AI that writes commands.
[ -r /etc/bash.bashrc ] && . /etc/bash.bashrc
[ -r ~/.bashrc ] && . ~/.bashrc

# ask which files here are the biggest   → the command appears, ready to change. Enter runs it, Ctrl + C doesn't.
ask() {
  local c
  [ $# -gt 0 ] || { echo 'Say what you want in plain words, like:  ask which files here are the biggest'; return 1; }
  c=$(doodlectl command "$*") && [ -n "$c" ] || return 1
  IFS= read -r -e -i "$c" -p $'\001\e[33m\002run ›\001\e[0m\002 ' c || { echo; return 130; }
  [ -n "$c" ] || return 0
  history -s -- "$c"
  eval -- "$c"
}
# The other way: type plain words at the prompt and press Alt + Enter. They turn into the command.
__doodle_ask() {
  local c
  [ -n "$READLINE_LINE" ] || return
  c=$(doodlectl command "$READLINE_LINE") && [ -n "$c" ] && { READLINE_LINE=$c; READLINE_POINT=${#c}; }
}
bind -m emacs-standard -x '"\e\C-m": __doodle_ask' 2>/dev/null
if [ -z "$DOODLE_TERMINAL_HINT" ] && [ ! -e ~/.local/state/doodle/terminal-hint ]; then
  printf '\e[33mNew here?\e[0m Say it in plain words:  \e[1mask which files here are the biggest\e[0m\nOr type the words and press Alt + Enter. Nothing runs until you press Enter.\nCopy: just select the text. Paste: Ctrl + V. Stop a command: Ctrl + C.\n\n'
  mkdir -p ~/.local/state/doodle && : > ~/.local/state/doodle/terminal-hint
fi
