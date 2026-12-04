#!/bin/bash
# The Neon Foundry lattice on Omarchy's boot splash and login screen, in place
# of the Omarchy logo.
#
#   ./tools/login-logo.sh            put it in, and rebuild the boot images
#   ./tools/login-logo.sh --revert   take it out, and rebuild the boot images
#
# Since 4.6 Omarchy draws both screens itself (default/splash/ui) with its logo
# built in, and no longer reads a theme's unlock.png. This swaps that one file,
# Logo.qml, without touching Omarchy's own files:
#   boot splash   a mkinitcpio hook, run right after omarchy-splash, puts
#                 login/Logo.qml and the theme's unlock.png into the image.
#   login screen  greetd runs login/greeter, which runs Omarchy's greeter on a
#                 copy of its screen with the same file swapped.
# Both swap only while Omarchy's files match login/upstream.sha256; otherwise
# Omarchy's logo stays. `omarchy system login` rewrites greetd's configuration,
# which puts Omarchy's logo back on the login screen until this runs again.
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

say() { printf '\033[32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[33m==>\033[0m %s\n' "$*" >&2; }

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
    install -Dm644 "$logo" "$SHARE/logo.png"
    install -Dm644 "$SOURCE_DIR/login/upstream.sha256" "$SHARE/upstream.sha256"
    install -Dm755 "$SOURCE_DIR/login/greeter" "$SHARE/greeter"
    install -Dm644 "$SOURCE_DIR/login/neon-foundry-splash" "$HOOK"
    install -Dm644 "$SOURCE_DIR/login/zz-neon-foundry-splash.conf" "$DROPIN"
    say "Installed the logo, the boot hook and the login wrapper"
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
    rm -f "$HOOK" "$DROPIN"
    rm -rf "$SHARE"
    rmdir "${SHARE%/*}" 2>/dev/null || true
    say "Removed the logo, the boot hook and the login wrapper"
    ;;
  *)
    warn "login-logo.sh: unknown mode '$mode'"
    exit 1
    ;;
  esac
  say "Rebuilding the boot images"
  omarchy-update-boot-splash
  say "Done. The boot splash changes at the next boot."
  exit 0
fi

# --- the user's half ------------------------------------------------------------
mode=install
case ${1:-} in
"") ;;
--revert) mode=revert ;;
-h | --help)
  sed -n '2,19p' "$SELF" | sed 's/^# \?//'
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
  args+=("$logo")
fi

if [[ -t 0 ]]; then
  exec sudo "$SELF" "${args[@]}"
else
  omarchy-shell -q omarchy.polkit expect "$SELF ${args[*]}" \
    "Neon Foundry needs to change the boot and login screen logo" 2>/dev/null || true
  exec pkexec "$SELF" "${args[@]}"
fi
