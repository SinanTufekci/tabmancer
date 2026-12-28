#!/bin/sh
# tabmancer on macOS and Linux, for whoever would rather not set anything up first:
#
#   curl -LsSf https://github.com/SinanTufekci/tabmancer/releases/latest/download/install.sh | sh
#
# It needs no administrator and asks nothing. In this order it
#   1. takes the uv that is here, or fetches one by uv's own installer, checked against the SHA-256 below;
#   2. has uv install tabmancer with both dashboards, on a Python 3.13 (uv brings its own where there is none);
#   3. puts tabmancer into the menu (Linux) or into Applications in your home (macOS), and its command on your PATH.
# Run again, it brings the newest version. Take tabmancer away again with
#
#   curl -LsSf https://github.com/SinanTufekci/tabmancer/releases/latest/download/install.sh | sh -s -- --remove
#
# Your sessions, your teams and tabmancer's settings stay. For a try: TABMANCER_SETUP_FROM, what uv is asked for instead
# of the version on PyPI.
set -eu

UV=0.14.0  # as in packaging/windows/build.py
UV_SHA256=1cf969be5fcc047c827961e3d01261692caa370a456a3c422cdb1e8baed247f3  # of its uv-installer.sh, which holds each uv's own
UV_URL="https://github.com/astral-sh/uv/releases/download/$UV/uv-installer.sh"
PAGE="https://github.com/SinanTufekci/tabmancer"

say() { printf '%s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

fetch() {  # an address, a file
    if have curl; then curl -fsSL --retry 2 -o "$2" "$1"
    elif have wget; then wget -q -O "$2" "$1"
    else stop "Neither curl nor wget is here: install one of them, then run this again."
    fi
}

sha256() {
    if have sha256sum; then sha256sum "$1"; elif have shasum; then shasum -a 256 "$1"; else openssl dgst -sha256 -r "$1"; fi | cut -d' ' -f1
}

find_uv() {  # its path, or nothing
    command -v uv 2>/dev/null && return
    for at in "${XDG_BIN_HOME:-$HOME/.local/bin}/uv" "${XDG_DATA_HOME:-$HOME/.local/share}/../bin/uv" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv" /opt/homebrew/bin/uv /usr/local/bin/uv; do
        if [ -x "$at" ]; then say "$at"; return; fi
    done
}

get_uv() {
    say "Fetching uv $UV, which installs the rest..."
    aside=$(mktemp -d)
    trap 'rm -rf "$aside"' EXIT
    fetch "$UV_URL" "$aside/uv.sh" || stop "uv could not be fetched. Are you online? Nothing was changed."
    [ "$(sha256 "$aside/uv.sh")" = "$UV_SHA256" ] || stop "What came is not the uv $UV known here. Nothing was changed."
    # In a folder of ours: when its download is cut short, uv's installer leaves what it had. Its words only when it fails.
    if ! UV_NO_MODIFY_PATH=1 TMPDIR="$aside" sh "$aside/uv.sh" >"$aside/said" 2>&1; then
        cat "$aside/said" >&2
        stop "uv could not be installed: the lines above say why. You can run this again at any time."
    fi
    uv=$(find_uv)
    [ -n "$uv" ] || stop "uv is installed, but not where it was looked for. Open a new terminal and run this again."
}

agents() {  # is there anything for tabmancer to show?
    for one in claude codex agy; do have "$one" && return; done
    return 1
}

missing() {  # the system's libraries that Qt's window needs and this Linux does not have
    qt=$("$python" -c 'import importlib.util as i; print(i.find_spec("PySide6").submodule_search_locations[0])') || return 0
    have ldd || return 0
    for part in "$qt/QtWidgets.abi3.so" "$qt/Qt/plugins/platforms/libqxcb.so"; do ldd "$part" 2>/dev/null; done |
        awk '/not found/ && !seen[$1]++ { printf "%s%s", gap, $1; gap = ", " }'
}

how_to_get_them() {
    if have apt-get; then
        say "  sudo apt-get install libegl1 libgl1 libopengl0 libfontconfig1 libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 \\"
        say "    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-shape0 libxcb-xkb1"
    elif have dnf; then
        say "  sudo dnf install libglvnd-egl libglvnd-glx libglvnd-opengl fontconfig dbus-libs libxkbcommon-x11 \\"
        say "    xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil"
    elif have pacman; then
        say "  sudo pacman -S --needed libglvnd fontconfig dbus libxkbcommon-x11 \\"
        say "    xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil"
    else
        say "  Your system's packages have them (look for xcb-util-cursor and libxkbcommon-x11)."
    fi
}

with_pipx() { have pipx && pipx list --short 2>/dev/null | grep -q '^tabmancer '; }

leave_a_source() {  # a developer's: uv's folder of tools is $1
    if grep -q 'editable = ' "$1/tabmancer/uv-receipt.toml" 2>/dev/null; then
        stop "The tabmancer here runs from a folder of its source, so it was left as it is."
    fi
}

leave_another() {  # a command tabmancer that is no tool of uv's, where uv would put its own (pip install --user)
    if [ -n "$uv" ]; then
        tools=$("$uv" tool dir) bin=$("$uv" tool dir --bin)
    else  # where the uv fetched below will have them
        tools="${UV_TOOL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/uv/tools}" bin="${UV_TOOL_BIN_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}"
    fi
    if [ -e "$bin/tabmancer" ] && [ ! -d "$tools/tabmancer" ]; then
        stop "There is a tabmancer already at $bin/tabmancer, and neither uv nor pipx put it there (pip, perhaps). It was left as it is. Take it away first (pip uninstall tabmancer), then run this again."
    fi
}

install() {
    ! with_pipx || stop "tabmancer is here already, installed with pipx: 'pipx upgrade tabmancer' brings the newest. To come over to this one, 'pipx uninstall tabmancer' first."
    uv=$(find_uv)
    [ -z "$uv" ] || leave_a_source "$("$uv" tool dir)"
    leave_another
    [ -n "$uv" ] || get_uv
    bin=$("$uv" tool dir --bin)
    say "Installing tabmancer: about 130 MB, this can take a few minutes..."
    # With its folder on the PATH for this one call: else uv warns of what is set right below.
    PATH="$bin:$PATH" "$uv" tool install --python 3.13 --upgrade "${TABMANCER_SETUP_FROM:-tabmancer[desktop,terminal]}" ||
        stop "tabmancer could not be installed: the lines above say why. You can run this again at any time."
    python="$("$uv" tool dir)/tabmancer/bin/python"
    version=$("$python" -c 'import tabmancer; print(tabmancer.__version__)') || stop "tabmancer is there, but it does not start: $PAGE/issues"

    lacks=""
    [ "$(uname -s)" != Linux ] || lacks=$(missing)
    menu=yes
    "$bin/tabmancer" shortcut || menu=no

    say ""
    say "tabmancer $version is here."
    if [ -n "$lacks" ]; then
        say ""
        say "Its window needs a few libraries this system does not have yet ($lacks). This brings them:"
        how_to_get_them
        say "Until then, 'tabmancer --terminal' opens the dashboard in the terminal."
    fi
    say ""
    case ":$PATH:" in
        *":$bin:"*) type="Type tabmancer" ;;
        *)
            "$uv" tool update-shell >/dev/null 2>&1 || say "Add $bin to your PATH for the command."
            type="Type tabmancer in a new terminal" ;;
    esac
    case "$menu $(uname -s)" in
        "yes Darwin") say "$type, or open it from Applications in your home folder (Spotlight finds it)." ;;
        yes*) say "$type, or open it from your menu." ;;
        *) say "$type." ;;
    esac
    say "It says when a newer version is out, and one press updates it."
    agents || say "It shows the sessions of Claude Code, Codex and Antigravity: none of them was found here yet."
}

remove() {
    uv=$(find_uv)
    if [ -z "$uv" ] || [ ! -d "$("$uv" tool dir)/tabmancer" ]; then
        say "There is no tabmancer here that this script put in place, so nothing was taken away."
        ! with_pipx || say "The one here is pipx's: pipx uninstall tabmancer"
        return
    fi
    leave_a_source "$("$uv" tool dir)"
    tabmancer="$("$uv" tool dir --bin)/tabmancer"
    for part in "shortcut off" "startup off" "codex-hooks remove" "agy-plugin remove" "agy-statusline remove"; do
        # shellcheck disable=SC2086
        "$tabmancer" $part >/dev/null 2>&1 || true  # one that is not there
    done
    "$uv" tool uninstall tabmancer || stop "uv could not take it away: the lines above say why."
    say "tabmancer is gone. Your sessions, your teams and its settings are still there. So is uv ($uv), which other tools may use, with its folder of commands on your PATH."
}

main() {
    case "$(uname -s)" in
        Darwin | Linux) ;;
        *) stop "This is for macOS and Linux. For Windows: $PAGE/releases/latest/download/tabmancer-setup.exe" ;;
    esac
    [ -z "${SUDO_USER:-}" ] || stop "Run it as yourself, without sudo: it installs for you alone."
    case "${1:-}" in
        "") install ;;
        --remove) remove ;;
        *) stop "Unknown: $1. Without a word it installs, --remove takes tabmancer away." ;;
    esac
}

main "$@"  # last, so that a download cut in the middle does nothing
