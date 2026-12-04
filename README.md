# Neon Foundry — tools

Everything that runs for the [Neon Foundry](https://github.com/egulay/neon-foundry)
Omarchy theme: four animated unlock screens, the generators behind the
wallpapers and the boot screen, and the scripts that put GTK apps and browsers
on the theme's colours.

It lives apart from the theme because Omarchy's gallery lists only
repositories that carry no code — a theme is a palette and the files that
dress Omarchy in it. None of this is run by Omarchy. It is here so the extras
are reproducible rather than hand-assembled, and `install.sh` puts the two
repositories together.

![Unlock](https://raw.githubusercontent.com/egulay/neon-foundry/main/preview-lock.png)

## Install

```bash
git clone https://github.com/egulay/neon-foundry-tools
cd neon-foundry-tools
./install.sh
```

In order, it:

1. **Installs the theme if it is missing.** A checkout beside this one, or
   one given with `--theme-dir DIR`, is linked into
   `~/.config/omarchy/themes/neon-foundry`, which Omarchy treats as your own
   theme. Otherwise it runs `omarchy theme install`.
2. **Enables the focused-window glow** — on a linked theme only. It is
   `hyprland.lua` in this repository, copied into the theme. The theme
   repository cannot carry it: it is Lua that Hyprland runs at login, and
   Omarchy drops every `*.lua` from a theme it cloned from git. A linked theme
   is yours and does load it. The gradient border itself comes from
   `colors.toml` and works either way.
3. **Installs the unlock screens** by cloning Omarchy's `omarchy.lock`
   plugin to `<user>.lock` and replacing one file in it, then restarting the
   shell so the new view is picked up.

`--no-apply` installs without switching to the theme. `./uninstall.sh`
restores the stock unlock screen and removes the theme link;
`--keep-theme` and `--remove-lock-clone` adjust that.

## Unlock screens

Four scenes, one drawn at random each time the screen locks. No logo, no
clock, no user card: the password field, with the same gradient glow a
focused window has, and the characters moving behind it.

| | Scene |
|---|---|
| 0 | **Crew** — the crew hauling blocks along a lane near the foot of the screen |
| 1 | **Abduction** — the saucer crossing with its beam down, beetles bolting below |
| 2 | **Menagerie** — the cat crossing and settling, the lamb grazing, the devil ambling |
| 3 | **Patrol** — the snake crawling out of a wormhole and away along the bottom |

To pin one, set `variant` on the `FoundryScene` in
`~/.config/omarchy/plugins/<user>.lock/LockView.qml`:

```qml
FoundryScene {
    anchors.fill: parent
    variant: 2          // always the menagerie
    active: root.loadBackground
}
```

### How it works, and what is deliberately untouched

Omarchy's lock screen is not hyprlock. It is the Quickshell plugin
`omarchy.lock`, and `install.sh` clones it and replaces one file,
`lock/LockView.qml`, between two marked comment blocks.

`Service.qml` — the PAM flows, the password and fingerprint handling — is
left byte-identical to Omarchy's. Authentication is not somewhere to be clever
for the sake of a wallpaper. The scene loader also swallows its own errors: if
a scene ever fails to load, the lock screen still comes up with its field.

The field's glow is drawn in `LockView.qml` as a rim: Hyprland's shadow
cannot reach a Quickshell surface, and a blurred *filled* rectangle would show
through the field's 80% background as a pale box, so the field's own
footprint is masked back out of the blur.

The scene is built only while the lock is up. It does **not** stop when the
display blanks: Omarchy turns the backlight off five seconds after locking,
but the compositor carries on, and so do these animations. A few dozen
animated rectangles, not a repainting canvas, so the cost is small; it is
not zero.

If you edit a scene by hand, run `omarchy restart shell` afterwards. Saving a
file under `~/.config/omarchy/plugins/` reloads the plugin's service code,
but the `LockView` the shell already built stays cached: the lock screen goes
on rendering the previous view and reports no error at all.

If Omarchy's own `LockView.qml` gains features, re-clone it and re-apply
that one block rather than keeping this copy frozen.

## Wallpapers

The theme's six wallpapers are generated, not hand-drawn:

```bash
python3 -I tools/gen_backgrounds.py                 # all six, native size
python3 -I tools/gen_backgrounds.py --size 3840x2160 --seed 7
python3 -I tools/gen_backgrounds.py --only 04-lattice
```

They go straight into the installed theme's `backgrounds/` when the theme is
on this machine, else into `dist/backgrounds/`; `--out` overrides. `--seed`
changes the snowflake and the scatter; every flake is a fresh draw — one arm,
mirrored through the eight symmetries of the square.

No third-party dependencies: `tools/canvas.py` is a small RGB buffer and a
PNG writer, since Pillow is not on a stock Omarchy box and every shape here is
an axis-aligned fill. ImageMagick, which Omarchy ships, lays the captions on
afterwards. `tools/sprites.py` holds every sprite matrix; `lock/FoundrySprites.js`
is the same data for the unlock screens.

After regenerating, re-apply the theme — `omarchy theme set neon-foundry`.
Omarchy copies the theme into `~/.local/state/omarchy/current/theme/` and the
desktop reads from that copy, so a regenerated image sits unseen until then.
Note that `omarchy theme set` also steps to the next wallpaper every time it
runs.

### Intros

```bash
python3 -I tools/gen_intros.py                     # all four, into the theme
python3 -I tools/gen_intros.py --only 05-patrol
```

Omarchy plays `backgrounds/intros/<name>.mp4` once when the session starts,
and again when the theme or that wallpaper is chosen, then hands over to the
still. Four of the wallpapers have one, each the matching unlock scene played
out on it: the saucer drifting in over the abduction, the crew walking to
their posts, the snake coming out of the wormhole, and the cat, the lamb and
the devil on the off-shift wallpaper. Six seconds at 60 frames a second,
H.264, no sound.

Every character finishes where its wallpaper has it, so the hand-over shows
no jump. The renderer draws each scene again from the same `--size` and
`--seed` as `gen_backgrounds.py`: after regenerating the wallpapers with other
values, give the same ones here. Frames are drawn in Python on every core;
ffmpeg lays the vignette and the caption on top and encodes.
`omarchy theme bg intro toggle` turns intros off.

## Boot and login screen

```bash
./tools/login-logo.sh            # the lattice in place of the Omarchy logo
./tools/login-logo.sh --revert
```

Since 4.6 Omarchy draws the boot splash, where the disk password is typed,
and the login screen itself, in Quickshell. It takes the four colours from
`colors.toml` and draws its own logo, so a theme's `unlock.png` is no longer
read. `login-logo.sh` swaps that one file, `Logo.qml`, for `login/Logo.qml`,
which draws the theme's `unlock.png` at half its size above Omarchy's lock and
password field, never recoloured. Omarchy's files stay untouched:

- **Boot splash:** a mkinitcpio hook, `/etc/initcpio/install/neon-foundry-splash`,
  runs right after `omarchy-splash` and puts the two files into the boot
  image. The script rebuilds the images.
- **Login screen:** greetd starts `login/greeter`, which runs Omarchy's greeter
  on a copy of its screen with the same file swapped. With autologin, this
  screen shows only after logging out. `omarchy system login` rewrites
  greetd's configuration, which brings Omarchy's logo back until the script
  runs again.
- **Startup cover:** after the disk password, Omarchy shows the boot splash's
  look again while the desktop loads, with its logo read from
  `/usr/share/omarchy`. `/usr/local/bin/omarchy-launch-shell` runs Omarchy's
  launcher with that cover pointed at `login/Logo.qml`. Omarchy's Hyprland
  config puts its own bin first on the session's PATH, so the script also
  adds a marked block to `~/.config/hypr/autostart.lua` that puts
  `/usr/local/bin` back ahead of it.
- **Shutdown and reboot:** Plymouth still draws this screen, from
  `/var/lib/omarchy/login/shutdown.png`, an Omarchy icon that Omarchy paints
  in the theme's accent whenever the theme's colours change. It renders it
  with `omarchy-theme-set-splash-icon`, and
  `/usr/local/bin/omarchy-theme-set-splash-icon`, found first, writes the
  lattice instead.

The first three swap only while Omarchy's files match `login/upstream.sha256`
and `login/cover.sha256`. On the boot splash a logo file that no longer fits
would not crash it, which would fall back to a text prompt: it would leave a
black screen with nowhere to type the password. The launcher also starts the
bar and the lock screen. So after an Omarchy update that changes these files,
Omarchy's own logo shows until the hashes are checked and updated. The
install script warns when that is the case.

```bash
python3 -I tools/gen_logo.py
```

draws `unlock.png`, the lattice, into the theme, and `preview-unlock.png`, a
1920×1080 mock of the screen. The mock borrows the lock and entry images from
Omarchy's SDDM theme, which 4.6 no longer ships; without them it comes out
with the lattice alone.

## Matching GTK apps to the bar

Omarchy themes the bar and the terminals from `colors.toml`, but not GTK:
`omarchy-theme-set-gnome` sets only `color-scheme` and the icon theme, and
`omarchy font set` is the *monospace* font. So Nautilus stays on Adwaita grey
in Adwaita Sans while the bar is on the theme's background in JetBrains Mono.

```bash
./tools/gtk-match-bar.sh            # the bar's font, one size down, smaller icons
./tools/gtk-match-bar.sh --revert

./tools/gtk-theme-colors.sh --install   # the theme's colours, following every theme change
./tools/gtk-theme-colors.sh --revert
```

The first goes through `gsettings` only. The second writes libadwaita's named
colours into `~/.config/gtk-4.0/gtk.css` between markers of its own, and with
`--install` registers itself as a `theme-set` hook, so switching to Tokyo
Night turns Nautilus Tokyo Night. Omarchy's Glassy windows option writes to
the same file but only between `/* omarchy-glass begin */` and its end
marker, and removes just that range, so the two coexist.

## Browsers

```bash
./tools/browser-theme.sh            # does what each installed browser needs
./tools/browser-theme.sh --revert
```

**Chromium, Chrome, Brave — nothing to do.** Omarchy themes them itself from
the theme's `chromium.theme`, through browser policy, on every theme change.

**Firefox, LibreWolf, Floorp, Waterfox** get a static theme,
`tools/firefox-theme.sh` → `dist/<theme>-firefox.xpi`, built from the active
theme's `colors.toml`. `theme.colors` is a documented WebExtension API that
names surfaces rather than overriding internal CSS, so an update cannot
quietly break it. Gecko installs an unsigned theme permanently only when
signed: once, free, at
[addons.mozilla.org/developers](https://addons.mozilla.org/developers/) under
"On your own" distribution. To look first: `about:debugging` → Load Temporary
Add-on.

**Zen** turns static themes off (`zen.theme.disable-lightweight = true`) and
paints its own chrome, so its colours are set in Zen. The script writes two
prefs into the profile's `user.js` — `zen.theme.gradient.show-custom-colors`,
which unlocks a hex field in the picker, and `zen.theme.accent-color` — and
prints the background to enter. Open the picker from the URL bar: type
`theme`, choose **Open Theme Picker**. It will not open on an unsynced window
(`zen.window-sync.prefer-unsynced-windows = true`): the Browser Console then
shows `panelNode is undefined`, because `ZenGradientGenerator` returns before
defining its panel. Set the colour on a synced window; it persists on the
workspace.

## Layout

```
install.sh           theme if missing, glow, unlock screens, boot/login logo
uninstall.sh         reverse it
hyprland.lua         the focused-window glow, copied into a linked theme
login/
  Logo.qml           the lattice, in place of Omarchy's splash logo
  neon-foundry-splash  mkinitcpio hook that puts it into the boot image
  zz-neon-foundry-splash.conf  places that hook after omarchy-splash
  greeter            greetd's login screen, with the same swap
  upstream.sha256    the Omarchy files the swap was made for
  omarchy-launch-shell  Omarchy's launcher, with the lattice on its startup cover
  cover.sha256       the Omarchy files that one was made for
  omarchy-theme-set-splash-icon  the lattice on the shutdown screen
lock/
  LockView.qml       Omarchy's view + one Neon Foundry block
  FoundryScene.qml   picks a scene at random
  FoundryPixel.qml   one pixel-art character
  FoundryGrid.qml    the grid they move on
  FoundrySprites.js  every sprite matrix, and the curve helpers
  Scene*.qml         the four scenes
tools/
  gen_backgrounds.py wallpapers
  gen_intros.py      the wallpapers' intro videos
  gen_logo.py        boot/login assets
  login-logo.sh      puts the lattice on the boot and login screens
  sprites.py         sprite data        canvas.py  RGB buffer + PNG writer
  gtk-match-bar.sh   gtk-theme-colors.sh
  browser-theme.sh   firefox-theme.sh
```

## Licence

MIT — see [LICENSE](LICENSE).

`lock/LockView.qml` is a derivative of the `LockView.qml` that ships with
[Omarchy](https://github.com/basecamp/omarchy) (MIT, Copyright (c) David
Heinemeier Hansson). Most of that one file is Omarchy's; the Neon Foundry
change is the block marked inside it. Its licence is reproduced in `LICENSE`
under THIRD-PARTY NOTICES. Everything else here is this repository's own.
