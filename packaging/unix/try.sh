#!/bin/sh
# Tries install.sh as somebody new: homes of its own, a PATH without uv, the script piped into sh as people run it. Then what
# goes wrong on the way: no curl, no network, a download or the script itself cut in the middle, a library missing.
#
#   try.sh [--wheel FILE] [--uv FILE] [--libs FOLDER] [--whole] [case...]      the cases: see CASES; none named, all of them
#
# --wheel  what is installed: this checkout's; else what PyPI has       --uv    a uv for "there already"; else PATH's
# --libs   Qt's system libraries, unpacked, for a machine without them (never installed); there the case "new" is the one with
#          a library missing
# --whole  this machine has all of Qt's libraries, and Linux an Xvfb: one that is missing is a fault, not a case
#
# It installs for real, so only in CI, or with TABMANCER_TRY_HOME, an empty folder under /tmp: all homes are made in there. It
# deletes nothing, not even that folder: its last line says where it is. Ends with 1 where anything was not as it should be.
set -u
CASES="half new again uvthere had foreign pipx source libs dash wget nofetch offline cut"

die() { echo "try.sh: $*" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd) || exit 2
script=${TABMANCER_TRY_SCRIPT:-$here/install.sh}
wheel='' uv='' libs='' whole='' cases=''
while [ $# -gt 0 ]; do
  case $1 in
    --wheel | --uv)
      [ -f "${2:-}" ] || die "$1 needs a file"
      file=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
      if [ "$1" = --uv ]; then uv=$file; else wheel=$file; fi
      shift 2 ;;
    --libs) [ -d "${2:-}" ] || die "$1 needs a folder"; libs=$(cd "$2" && pwd); shift 2 ;;
    --whole) whole=1; shift ;;
    -*) die "no such option: $1" ;;
    *) case " $CASES " in *" $1 "*) cases="$cases $1" ;; *) die "no such case: $1 (there are: $CASES)" ;; esac; shift ;;
  esac
done
[ -f "$script" ] || die "no $script"

# --- a place of its own ---------------------------------------------------------------------------------

if [ -n "${TABMANCER_TRY_HOME:-}" ]; then
  T=$(cd "$TABMANCER_TRY_HOME" 2>/dev/null && pwd -P) || die "TABMANCER_TRY_HOME is no folder"
  case $T in /tmp/?* | /private/tmp/?* | /private/var/folders/?*) ;; *) die "TABMANCER_TRY_HOME must be under /tmp, not $T" ;; esac
  [ -z "$(ls -A "$T")" ] || die "TABMANCER_TRY_HOME must be empty: $T"
elif [ -n "${CI:-}" ]; then
  T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 2
else
  die "it installs for real: only in CI, or with TABMANCER_TRY_HOME set to an empty folder under /tmp"
fi
mac=''
[ "$(uname -s)" != Darwin ] || mac=1
if [ -n "$mac" ]; then login=/bin/zsh tab=-lic; else login=/bin/bash tab=-ic; fi  # what a new terminal starts

commands() {  # a folder with every command of this machine but uv, pipx, tabmancer and those named
  folder=$T/$1; shift; mkdir "$folder"
  printf '%s\n' uv uvx pipx tabmancer "$@" > "$folder.without"
  for from in /usr/bin /bin /usr/sbin /sbin; do
    ls "$from" | grep -vxF -f "$folder.without" | sed "s|^|$from/|" | xargs sh -c 'to=$0; ln -s "$@" "$to/"' "$folder" 2>/dev/null
  done
}
commands path
[ -n "$uv" ] || uv=$(command -v uv) || uv=''
real_curl=$(command -v curl) || real_curl=''
real_wget=$(command -v wget) || real_wget=''

# A curl and a wget that fetch as ever, and lose half of what they brought. CUT_FROM: only of what has at least so many bytes.
# CUT_SAYS: how they end: 18 as curl does when it notices, 0 when nobody does (a proxy that closed the line).
mkdir "$T/cutting" "$T/noting" "$T/brought"
cat > "$T/cutting/curl" <<'END'
#!/bin/sh
me=$(basename "$0"); file='' next=''
for one in "$@"; do
  if [ -n "$next" ]; then file=$one; next=''; continue; fi
  case $me:$one in
    curl:--output | wget:--output-document) next=1 ;;
    curl:--output=* | wget:--output-document=*) file=${one#*=} ;;
    curl:--* | wget:--*) ;;
    curl:-*o | wget:-*O) next=1 ;;
    wget:-*O-) file=- ;;
    curl:-o* | wget:-O*) file=${one#-?} ;;
  esac
done
eval "real=\$REAL_$me"
half() {
  size=$(($(wc -c < "$1")))
  [ "$size" -ge "${CUT_FROM:-1}" ] || { cat "$1"; return 0; }
  echo "$me $size" >> "$CUT_LOG"; head -c $((size / 2)) "$1"; return 1
}
whole=$BROUGHT/$$
if [ -n "$file" ] && [ "$file" != - ]; then
  "$real" "$@" || exit
  cp "$file" "$whole"; half "$whole" > "$file"; cut=$?
else
  "$real" "$@" > "$whole" || exit
  half "$whole"; cut=$?
fi
[ $cut = 0 ] || exit "${CUT_SAYS:-18}"
END
cp "$T/cutting/curl" "$T/cutting/wget"
# And those that fetch nothing and note that they were called.
printf '#!/bin/sh\necho "$0 $*" >> "$NOTE"\nexit 7\n' > "$T/noting/curl"
cp "$T/noting/curl" "$T/noting/wget"
chmod +x "$T/cutting/curl" "$T/cutting/wget" "$T/noting/curl" "$T/noting/wget"

# --- one run ----------------------------------------------------------------------------------------------

bad=0; tried=0; said=$T/said; : > "$said"
is() {  # what should be so, then the command that tells
  what=$1; shift; tried=$((tried + 1))
  if "$@" > "$T/why" 2>&1; then echo "  ok    $what"; return; fi
  bad=$((bad + 1)); echo "  FAULT $what"
  tail -n 12 "$T/why" | sed 's/^/        why: /'; tail -n 15 "$said" | sed 's/^/        said: /'
}
skip() { echo "  --    $*"; }
not() { ! "$@"; }

newhome() {  # a new account's home, and a TMPDIR of its own
  H=$T/$1; mkdir "$H" "$H.tmp"; [ ! -d /etc/skel ] || cp -R /etc/skel/. "$H/"
  P=$T/path; shell=sh; more=''; cache=$T/cache; libpath=''
  ls -A "$H" > "$H.was"; touch "$T/began"; sleep 1
}
clean() {  # a command in a new account's environment: only what is named here
  from=''; [ -z "$wheel" ] || from="tabmancer[desktop,terminal] @ file://$wheel"
  env -i HOME="$H" PATH="$P" TMPDIR="$H.tmp" SHELL="$login" USER=new LOGNAME=new LANG=C.UTF-8 TERM=dumb \
    UV_CACHE_DIR="$cache" UV_NO_PROGRESS=1 ${from:+"TABMANCER_SETUP_FROM=$from"} ${libpath:+"LD_LIBRARY_PATH=$libpath"} \
    REAL_curl="$real_curl" REAL_wget="$real_wget" CUT_LOG="$T/cuts" BROUGHT="$T/brought" NOTE="$T/notes" "$@"
}
run() {  # more: further environment, VAR=x ...
  # shellcheck disable=SC2086
  (cd "$H" && clean $more "$shell" -s -- "$@" < "$script") > "$said" 2>&1; code=$?
}
uv_there() { mkdir -p "$H/.local/bin" && cp "$uv" "$H/.local/bin/uv" && P=$H/.local/bin:$P; }

dots() {
  (cd "$H" && for one in .profile .bashrc .bash_profile .bash_login .zshrc .zshenv .zprofile .config/fish/conf.d/*; do
    [ ! -f "$one" ] || cksum "$one"; done)
}
py() { clean QT_QPA_PLATFORM=offscreen "$H/.local/share/uv/tools/tabmancer/bin/python" "$@"; }
version() { py -c 'from importlib.metadata import version; print(version("tabmancer"))'; }
version_is() { now=$(version); echo "it is $now, not $1"; [ "$now" = "$1" ]; }
words() { grep -qiE -- "$1" "$said"; }
nothing_in_tmp() { left=$(ls -A "$H.tmp"); echo "there is: $left"; [ -z "$left" ]; }
same_dots() { dots > "$T/dots"; diff "$1" "$T/dots"; }
# A command in a session of its own, with no terminal: an interactive shell would wait for this one's, and tabmancer would see it.
apart='fork and do { wait; exit $? >> 8 }; setsid; alarm 60; exec @ARGV'
new_terminal() {
  clean perl -MPOSIX -e "$apart" "$login" "$tab" 'command -v tabmancer' 2>/dev/null |
    grep -x "$H/.local/bin/tabmancer"
}
lacking() {  # the system's libraries that Qt's window and its way to the screen miss here
  [ -z "$mac" ] || return 0
  qt=$(py -c 'import importlib.util as i; print(i.find_spec("PySide6").submodule_search_locations[0])') || return 0
  for part in QtWidgets.abi3.so Qt/plugins/platforms/libqxcb.so; do clean ldd "$qt/$part"; done 2>/dev/null |
    awk '/not found/ && !seen[$1]++ { print $1 }'
}
lacks_none() { echo "missing: $lacks"; [ -z "$lacks" ]; }
named() { for one in $lacks; do grep -qF -- "$one" "$said" || { echo "not named: $one"; return 1; }; done; }

there() {  # tabmancer is, whole and of the right version, and a new terminal finds it
  is "it ends well" test "$code" = 0
  is "its command runs" clean "$H/.local/bin/tabmancer" team --help
  number=${wheel##*/tabmancer-}
  [ -z "$wheel" ] || is "of the version given" version_is "${number%%-*}"
  is "the terminal dashboard's code" py -c 'import tabmancer.app'
  lacks=$(lacking)
  [ -z "$whole" ] || is "no library is missing here" lacks_none
  if [ -n "$lacks" ]; then
    is "Qt lacks $(echo "$lacks" | grep -c .) libraries here: each is named" named
    is "...and what brings them" words 'sudo (apt-get|dnf|pacman) .*lib|your system.s packages'
  else
    is "its window's code" py -c 'import tabmancer.desktop.main'
    is "no word of missing libraries, as none is" not words 'does not have yet'
  fi
  is "a new terminal finds it" new_terminal
  is "it is in the menu, as the installer says" menu
  is "nothing left in TMPDIR" nothing_in_tmp
  is "no traceback" not words 'Traceback \(most recent'
}
show() { sed 's/^/        | /' "$said"; }
entry() { sed -n "s/^$1=//p" "$H/.local/share/applications/tabmancer.desktop"; }
menu() {
  if [ -n "$mac" ]; then
    app=$H/Applications/tabmancer.app/Contents
    words 'open it from Applications' && [ -x "$app/MacOS/tabmancer" ] && plutil -lint "$app/Info.plist" &&
      iconutil -c iconset -o "$H.tmp/bit.iconset" "$app/Resources/tabmancer.icns" && ls "$H.tmp/bit.iconset" && mv "$H.tmp/bit.iconset" "$H.iconset"
    return
  fi
  words 'open it from your menu' && [ -x "$(entry TryExec)" ] && [ "$(entry Exec)" = "$(entry TryExec)" ] || return
  [ -s "$H/.local/share/icons/hicolor/256x256/apps/$(entry Icon).png" ] || { echo "no icon"; return 1; }
  if command -v desktop-file-validate > /dev/null; then desktop-file-validate "$H/.local/share/applications/tabmancer.desktop"; fi
}
ours() { ps -axo pid=,args= | grep -F "$H/" | grep -v grep | awk '{ print $1 }'; }  # what runs from this home
opened() {  # the window as the menu starts it, no shell behind it: up after some seconds, and claude found by .bashrc's PATH
  if [ -n "$mac" ]; then program=$H/Applications/tabmancer.app/Contents/MacOS/tabmancer rc=.zshrc; else program=$(entry Exec) rc=.bashrc; fi
  mkdir -p "$H/bin of mine" "$H.window"; printf '#!/bin/sh\nexit 1\n' > "$H/bin of mine/claude"; chmod +x "$H/bin of mine/claude"
  printf 'export PATH="$HOME/bin of mine:$PATH"\n' > "$H/rc"; [ ! -f "$H/$rc" ] || cat "$H/$rc" >> "$H/rc"; cp "$H/rc" "$H/$rc"
  is "from the menu it finds a claude that only $rc knows" finds_claude
  if [ -z "$whole" ] && ! py -c 'import PySide6.QtGui' 2> /dev/null; then skip "its window: Qt cannot start without the libraries missing here"; return; fi
  lacks=$(lacking); screen=''
  if [ -z "$mac$lacks" ] && command -v Xvfb > /dev/null && command -v xwininfo > /dev/null; then
    screen=:$((90 + $$ % 900)); Xvfb "$screen" -screen 0 1600x1000x24 > "$T/xvfb" 2>&1 & xvfb=$!; sleep 3
  fi
  [ -z "$whole" ] || [ -n "$mac" ] || is "there is a screen to show it on" test -n "$screen"
  (cd / && if [ -n "$screen" ]; then from_menu DISPLAY="$screen" "$program"; else from_menu QT_QPA_PLATFORM=offscreen "$program"; fi) > "$T/window" 2>&1 &
  sleep 15; cp "$T/window" "$said"
  is "its window is up after 15 seconds (${screen:-offscreen})" up
  if [ -n "$screen" ]; then
    is "...and the dock knows it by the entry's name" known
    clean kill "$xvfb"
  else skip "whether the dock knows it by the entry: no Xvfb and xwininfo here"; fi
  pids=$(ours); [ -z "$pids" ] || kill $pids 2>/dev/null; sleep 2
  is "...and it ends when told" test -z "$(ours)"
}
from_menu() {  # what a desktop hands a program: no TERM, a short PATH, no uv, no tabmancer
  env -i HOME="$H" PATH=/usr/bin:/bin SHELL="$login" USER=new LOGNAME=new LANG=C.UTF-8 TMPDIR="$H.window" \
    ${libpath:+"LD_LIBRARY_PATH=$libpath"} perl -MPOSIX -e "$apart" env "$@"
}
finds_claude() {
  from_menu "$H/.local/share/uv/tools/tabmancer/bin/python" -c 'import os, shutil, time
from tabmancer import loginshell
print("before:", shutil.which("claude")); began = time.monotonic(); asked = loginshell.ask(); loginshell.take(asked)
print("asked:", asked and asked.shell and asked.shell.args[0], round(time.monotonic() - began, 1), "s; PATH", os.environ["PATH"])
print(shutil.which("claude"))' > "$T/found"
  cat "$T/found"; echo "a new home has: $(ls -A /etc/skel 2>/dev/null | tr '\n' ' ')"; (cd "$H" && grep -n bashrc .bash_profile .bash_login .profile)
  [ "$(tail -n 1 "$T/found")" = "$H/bin of mine/claude" ]
}
up() { ours; [ -n "$(ours)" ] && ls "$H/.config/tabmancer" && ! grep -E 'Traceback|could not|Error' "$T/window"; }
known() {
  xwininfo -display "$screen" -root -tree | grep -F tabmancer > "$T/tree"; cat "$T/tree"
  grep -qF "\"$(entry StartupWMClass)\")" "$T/tree"
}
fails() {  # it says so, and leaves nothing half done
  show
  is "it ends with an error" test "$code" != 0
  is "it says something" test -s "$said"
  is "no traceback" not words 'Traceback \(most recent'
  is "nothing left in TMPDIR" nothing_in_tmp
  is "no tabmancer half there" not ls -d "$H/.local/bin/tabmancer" "$H/.local/share/uv/tools/tabmancer"
}
only_in_home() {  # nothing of it anywhere else: this account's real home, and what all accounts share
  if [ -n "${CI:-}" ]; then  # a runner writes in its home all along
    find "$HOME" -iname '*tabmancer*' -newer "$T/began"
  else
    find "$HOME" -type f -newer "$T/began"
  fi > "$T/else" 2>/dev/null
  find /usr/local /etc /opt /Applications /Library -iname '*tabmancer*' -newer "$T/began" >> "$T/else" 2>/dev/null
  grep -v "^$T" "$T/else" && return 1
  return 0
}
of_it() { (cd "$H" && find . \( -path ./.config/tabmancer -o -path ./.cache \) -prune -o -iname '*tabmancer*' -print -prune); }
nothing_of_it() { left=$(of_it); echo "left: $left"; [ -z "$left" ]; }
take_away() {  # uv and its line on the PATH stay, and so do settings and sessions
  dots > "$H.dots"; run --remove
  is "--remove ends well" test "$code" = 0
  is "...nothing of tabmancer is left" nothing_of_it
  is "...it says that uv stays, and it does" words 'uv \('
  is "...the shell's files are left alone" same_dots "$H.dots"
  is "...nothing left in TMPDIR" nothing_in_tmp
  run --remove
  is "--remove with nothing there ends well, with a word" words 'no tabmancer here'
  is "...and with 0" test "$code" = 0
}

# --- the cases ----------------------------------------------------------------------------------------------

try_half() {  # the script itself cut: at every line's end, nothing of it may have run
  newhome half; P=$T/noting:$P; : > "$T/notes"
  all=$(($(wc -l < "$script"))); n=0; did=''
  while n=$((n + 1)); [ "$n" -lt "$all" ]; do
    (cd "$H" && head -n "$n" "$script" | clean sh -s) > "$said" 2>&1
    ls -A "$H" > "$T/now"
    if ! cmp -s "$T/now" "$H.was" || [ -s "$T/notes" ] || [ -n "$(ls -A "$H.tmp")" ]; then did="$did $n"; : > "$T/notes"; fi
  done
  is "cut after any of its $all lines it does nothing${did:+ (it did after:$did)}" test -z "$did"
}
try_new() {  # nobody has been here
  newhome new; run; there
  is "nothing of it outside the home" only_in_home
  echo "        in the home: $(of_it | tr '\n' ' ')"; show; opened
  take_away
}
try_again() {
  newhome again; run; dots > "$H.first"; run; there
  is "a second run leaves the shell's files alone" same_dots "$H.first"
}
try_uvthere() {
  [ -n "$uv" ] || { skip "no uv given (--uv)"; return; }
  newhome uvthere; uv_there; before=$(cksum < "$uv"); run; there
  is "the uv that was there is as it was" test "$(cksum < "$H/.local/bin/uv")" = "$before"
}
try_had() {  # an older one without the window; first an update that fails
  [ -n "$uv" ] || { skip "no uv given (--uv)"; return; }
  newhome had; uv_there; clean "$uv" tool install tabmancer==0.5.0 > "$said" 2>&1
  is "(0.5.0 is there first)" version_is 0.5.0
  more=$dead; cache=$T/none; run
  is "no network: it ends with an error" test "$code" != 0
  is "...and the one that was there still runs" clean "$H/.local/bin/tabmancer" team --help
  is "...of its own version" version_is 0.5.0
  more=''; cache=$T/cache; run; there
}
try_foreign() {  # a tabmancer in the way that is not uv's (pip install --user)
  newhome foreign; mkdir -p "$H/.local/bin"
  printf '#!/bin/sh\necho mine\n' > "$H/.local/bin/tabmancer"; chmod +x "$H/.local/bin/tabmancer"; run
  show; if [ "$code" = 0 ]; then there; return; fi
  is "it says what stands in the way" words 'bin/tabmancer, and neither uv nor pipx'
  is "...and leaves it as it was" test "$("$H/.local/bin/tabmancer")" = mine
  is "...with no half of ours beside it" not ls -d "$H/.local/share/uv/tools/tabmancer"
  is "...and nothing was fetched for it" not ls "$H/.local/bin/uv"
}
try_pipx() {  # pipx's is left to pipx
  pipx=$(command -v pipx) || { skip "no pipx here"; return; }
  newhome pipx; commands withpipx; ln -s "$pipx" "$T/withpipx/pipx"; P=$T/withpipx
  clean pipx install tabmancer==0.5.0 > "$said" 2>&1; before=$(clean pipx list --short 2>/dev/null)
  is "(pipx has it)" test "$before" = "tabmancer 0.5.0"
  for way in '' --remove; do
    run ${way:+"$way"}; show
    is "${way:-installing}: it names pipx" words 'pipx (upgrade|uninstall) tabmancer'
    is "...and leaves pipx's as it was" test "$(clean pipx list --short 2>/dev/null)" = "$before"
  done
  is "...no uv was brought for it" not ls "$H/.local/bin/uv"
}
try_source() {  # a developer's, run from its source
  top=$here/../..; [ -n "$uv" ] && [ -f "$top/pyproject.toml" ] || { skip "no uv given, or not in a checkout"; return; }
  newhome source; uv_there; clean "$uv" tool install --editable "$top" > "$said" 2>&1
  receipt=$H/.local/share/uv/tools/tabmancer/uv-receipt.toml; is "(it is there)" test -f "$receipt"; before=$(cksum < "$receipt")
  for way in '' --remove; do
    run ${way:+"$way"}; show
    is "${way:-installing}: it says that it is left" words 'its source'
    is "...and it is" test "$(cksum < "$receipt")" = "$before"
  done
}
try_libs() {  # with Qt's libraries there
  [ -n "$libs" ] || { skip "none given (--libs)"; return; }
  newhome libs; libpath=$(find "$libs" -name '*.so.*' -exec dirname {} \; | sort -u | paste -sd: -); run; there; opened
}
try_dash() {
  dash=$(command -v dash) || { skip "no dash here"; return; }
  is "dash reads it" "$dash" -n "$script"
  case $(readlink -f "$(command -v sh)" 2>/dev/null) in */dash) skip "sh is dash here: every case ran in it"; return ;; esac
  newhome dash; shell=$dash; run; there; take_away
}
try_wget() {
  [ -n "$real_wget" ] || { skip "no wget here"; return; }
  commands nocurl curl; newhome wget; P=$T/nocurl; [ -e "$P/wget" ] || ln -s "$real_wget" "$P/wget"; run; there
}
try_nofetch() {
  commands neither curl wget; newhome nofetch; P=$T/neither; run; fails
  is "it names what is missing" words 'curl'
}
dead="http_proxy=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 ALL_PROXY=http://127.0.0.1:9"
try_offline() {
  newhome offline; dots > "$H.dots"; more=$dead; cache=$T/none; run; fails
  is "it asks whether you are online" words 'online'
  is "...the shell's files are as before" same_dots "$H.dots"
  [ -n "$uv" ] || return 0
  echo "  (uv there)"; newhome offline-uv; uv_there; more=$dead; cache=$T/none; run; fails
}
try_cut() {
  for how in all:1:18 unnoticed:1:0 big:1000000:0; do
    rest=${how#*:}; from=${rest%:*}; ends=${rest#*:}
    echo "  (of what has $from bytes or more, half is lost; curl ends with $ends)"
    newhome "cut-${how%%:*}"; P=$T/cutting:$P; more="CUT_FROM=$from CUT_SAYS=$ends"; : > "$T/cuts"; run
    if [ -s "$T/cuts" ]; then fails; echo "        cut: $(tr '\n' ' ' < "$T/cuts")"; else skip "nothing of that size came by curl or wget"; fi
    P=$T/path; more=''; run
    is "...and a run after it, on a line that holds, does it" test "$code" = 0
    is "...whole" version
  done
}

echo "$(uname -sm); sh: $(readlink -f "$(command -v sh)" 2>/dev/null || command -v sh); curl: ${real_curl:-none}; wget: ${real_wget:-none}; uv to give: ${uv:-none}"
is "sh reads it" sh -n "$script"
for one in ${cases:-$CASES}; do echo "$one"; "try_$one"; done
echo "$tried looked at, $bad not as it should be. All of it was in $T"
[ "$bad" = 0 ]
