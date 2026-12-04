#!/bin/bash
# The Neon Foundry lattice on Omarchy's boot splash, login screen, startup
# cover and shutdown screen, in place of the Omarchy logo, at half the size of
# the theme's unlock.png.
#
#   ./tools/login-logo.sh            put it in, and rebuild the boot images
#   ./tools/login-logo.sh --revert   take it out, and rebuild the boot images
#
# Since 4.6 Omarchy draws these screens itself with its logo built in, and no
# longer reads a theme's unlock.png. This leaves Omarchy's own files untouched:
#   boot splash    a mkinitcpio hook, run right after omarchy-splash, puts
#                  login/Logo.qml and the lattice into the image.
#   login screen   greetd runs login/greeter, which runs Omarchy's greeter on a
#                  copy of its screen with the same file swapped.
#   startup cover  shown between the boot splash and the desktop.
#                  /usr/local/bin/omarchy-launch-shell runs Omarchy's launcher
#                  with the cover pointed at login/Logo.qml. A marked block in
#                  ~/.config/hypr/autostart.lua puts /usr/local/bin ahead of
#                  Omarchy's bin on the session's PATH, so it is found first.
#   shutdown       /usr/local/bin/omarchy-theme-set-splash-icon writes the
#                  lattice where Omarchy writes its icon, shutdown.png.
# The first three swap only while Omarchy's files match login/upstream.sha256
# and login/cover.sha256; otherwise Omarchy's logo stays. `omarchy system
# login` rewrites greetd's configuration, which puts Omarchy's logo back on the
# login screen until this runs again.
#
# Needs root: it asks through sudo in a terminal, through polkit otherwise.

set -euo pipefail

SELF="$(realpath "${BASH_SOURCE[0]}")"
SOURCE_DIR="$(cd "$(dirname "$SELF")/.." && pwd)"
SHARE=/usr/local/share/neon-foundry/login
HOOK=/etc/initcpio/install/neon-foundry-splash
DROPIN=/etc/mkinitcpio.conf.d/zz-neon-foundry-splash.conf
GREETD=/etc/greetd/config.toml
SPLASH=/usr/share/omarchy/default/splash
BIN=/usr/local/bin
LOGIN_STATE=/var/lib/omarchy/login

say() { printf '\033[32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[33m==>\033[0m %s\n' "$*" >&2; }

# Omarchy's Hyprland config puts its own bin first on the PATH of everything
# the session starts, and that bin links to Omarchy's omarchy-launch-shell. The
# user's autostart.lua loads after it, so a block there can put /usr/local/bin
# back ahead. Nothing else in /usr/local/bin is also in Omarchy's bin.
HYPR_AUTOSTART=$HOME/.config/hypr/autostart.lua
BLOCK_BEGIN="-- neon-foundry begin"
BLOCK_END="-- neon-foundry end"

remove_path_block() {
  [[ -f $HYPR_AUTOSTART ]] && sed -i "/^$BLOCK_BEGIN/,/^$BLOCK_END\$/d" "$HYPR_AUTOSTART"
  return 0
}

add_path_block() {
  remove_path_block
  cat >>"$HYPR_AUTOSTART" <<LUA
$BLOCK_BEGIN: /usr/local/bin ahead of Omarchy's bin, so the session
-- starts the omarchy-launch-shell that puts the lattice on the startup cover.
-- Written and removed by neon-foundry-tools/tools/login-logo.sh.
do
  local omarchy_bin = (os.getenv("OMARCHY_PATH") or "/usr/share/omarchy") .. "/bin"
  local path = { "/usr/local/bin", omarchy_bin }
  for entry in (os.getenv("PATH") or "/usr/bin"):gmatch("[^:]+") do
    if entry ~= "/usr/local/bin" and entry ~= omarchy_bin then
      table.insert(path, entry)
    end
  end
  hl.env("PATH", table.concat(path, ":"))
end
$BLOCK_END
LUA
}

# --- the privileged half --------------------------------------------------------
if [[ ${1:-} == --as-root ]]; then
  (( EUID == 0 )) || { warn "login-logo.sh: --as-root is for the script's own use"; exit 1; }
  export PATH=/usr/local/sbin:/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin
  mode=${2:-}
  case $mode in
  install)
    logo=${3:-}
    [[ -f $logo ]] || { warn "login-logo.sh: no logo at '$logo'"; exit 1; }
    install -Dm644 "$SOURCE_DIR/login/Logo.qml" "$SHARE/Logo.qml"
    # Half the size of unlock.png. Its cells start on odd pixels; rolled one
    # pixel up and to the left, they all start on even ones, so halving drops
    # nothing. The row and column that wrap round are empty.
    magick "$logo" -roll -1-1 -sample 50% "$SHARE/logo.png"
    chmod 644 "$SHARE/logo.png"
    install -Dm644 "$SOURCE_DIR/login/upstream.sha256" "$SHARE/upstream.sha256"
    install -Dm644 "$SOURCE_DIR/login/cover.sha256" "$SHARE/cover.sha256"
    install -Dm755 "$SOURCE_DIR/login/greeter" "$SHARE/greeter"
    install -Dm755 "$SOURCE_DIR/login/omarchy-launch-shell" "$BIN/omarchy-launch-shell"
    install -Dm755 "$SOURCE_DIR/login/omarchy-theme-set-splash-icon" "$BIN/omarchy-theme-set-splash-icon"
    install -Dm644 "$SOURCE_DIR/login/neon-foundry-splash" "$HOOK"
    install -Dm644 "$SOURCE_DIR/login/zz-neon-foundry-splash.conf" "$DROPIN"
    say "Installed the logo, the boot hook, the login wrapper and the startup cover"
    if [[ -d $LOGIN_STATE ]]; then
      install -m644 "$SHARE/logo.png" "$LOGIN_STATE/shutdown.png"
      say "The shutdown and reboot screen shows the lattice"
    fi
    if [[ -f $GREETD ]] && grep -Eq "^command = \"$SPLASH/greeter[ \"]" "$GREETD"; then
      sed -Ei "s|^command = \"$SPLASH/greeter([ \"])|command = \"$SHARE/greeter\\1|" "$GREETD"
      say "greetd now starts the login screen through $SHARE/greeter"
    elif [[ -f $GREETD ]] && grep -q "^command = \"$SHARE/greeter" "$GREETD"; then
      say "greetd already starts the login screen through $SHARE/greeter"
    else
      warn "greetd does not start Omarchy's login screen here; the login screen is left as it is"
    fi
    ;;
  revert)
    if [[ -f $GREETD ]] && grep -q "^command = \"$SHARE/greeter" "$GREETD"; then
      sed -i "s|^command = \"$SHARE/greeter|command = \"$SPLASH/greeter|" "$GREETD"
      say "greetd starts Omarchy's login screen again"
    fi
    rm -f "$HOOK" "$DROPIN" "$BIN/omarchy-launch-shell" "$BIN/omarchy-theme-set-splash-icon"
    rm -rf "$SHARE"
    rmdir "${SHARE%/*}" 2>/dev/null || true
    say "Removed the logo, the boot hook, the login wrapper and the startup cover"
    # Omarchy's icon back on the shutdown screen, in the accent it last wrote.
    accent=$(sed -n 's/^accent=#//p' "$LOGIN_STATE/colors" 2>/dev/null || true)
    if [[ $accent =~ ^[0-9a-f]{6}$ ]]; then
      /usr/bin/omarchy-theme-set-splash-icon "$accent" "$LOGIN_STATE/shutdown.png"
      say "The shutdown and reboot screen shows Omarchy's icon again"
    fi
    ;;
  *)
    warn "login-logo.sh: unknown mode '$mode'"
    exit 1
    ;;
  esac
  say "Rebuilding the boot images"
  omarchy-update-boot-splash
  say "Done. The boot splash and the startup cover change at the next boot."
  exit 0
fi

# --- the user's half ------------------------------------------------------------
mode=install
case ${1:-} in
"") ;;
--revert) mode=revert ;;
-h | --help)
  sed -n '2,27p' "$SELF" | sed 's/^# \?//'
  exit 0
  ;;
*)
  warn "login-logo.sh: unknown option: $1"
  exit 1
  ;;
esac

args=(--as-root "$mode")
if [[ $mode == install ]]; then
  if [[ ! -f $SPLASH/ui/Logo.qml ]]; then
    say "This Omarchy draws its boot and login screens with Plymouth and SDDM."
    say "Set the logo there with: omarchy plymouth switcher"
    exit 0
  fi
  logo=""
  for cand in "$HOME/.config/omarchy/themes/neon-foundry" "$SOURCE_DIR/../neon-foundry" \
    "$SOURCE_DIR/../gulay-omarchy-theme"; do
    if [[ -f $cand/unlock.png ]]; then
      logo="$(realpath "$cand/unlock.png")"
      break
    fi
  done
  [[ -n $logo ]] || { warn "No unlock.png found: install the theme first"; exit 1; }
  if ! (cd "$SPLASH" && sha256sum --quiet --check "$SOURCE_DIR/login/upstream.sha256") >/dev/null 2>&1; then
    warn "Omarchy's boot and login screens have changed since this logo was made."
    warn "It installs, but Omarchy's own logo stays until login/upstream.sha256 is updated."
  fi
  if ! sha256sum --quiet --check "$SOURCE_DIR/login/cover.sha256" >/dev/null 2>&1; then
    warn "Omarchy's startup cover has changed since this logo was made."
    warn "It installs, but the cover shows Omarchy's logo until login/cover.sha256 is updated."
  fi
  args+=("$logo")
  if [[ -f $HYPR_AUTOSTART ]]; then
    add_path_block
    say "$HYPR_AUTOSTART puts /usr/local/bin first on the session's PATH"
  else
    warn "No $HYPR_AUTOSTART: the startup cover keeps Omarchy's logo"
  fi
else
  remove_path_block
fi

if [[ -t 0 ]]; then
  exec sudo "$SELF" "${args[@]}"
else
  omarchy-shell -q omarchy.polkit expect "$SELF ${args[*]}" \
    "Neon Foundry needs to change the boot and login screen logo" 2>/dev/null || true
  exec pkexec "$SELF" "${args[@]}"
fi
