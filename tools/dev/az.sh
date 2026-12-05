#!/bin/sh
# PetWings 3DS in an isolated, headless Azahar (own XDG dirs, own Xvfb :94). Never touches other Azahar instances.
# usage: az.sh start | stop | shot <png> | key <keys...> | tap <x> <y> (bottom-screen pixels) | down <x> <y> | up
# Azahar keys: a=A s=B z=X x=Y m=START n=SELECT, t/g/f/h = d-pad up/down/left/right
AZ=$HOME/.cache/petwings-3ds/az; D=:94; PROJ=$(dirname "$(dirname "$(dirname "$(readlink -f "$0")")")")
ours() { pgrep -f "azahar $AZ/petwings.3dsx"; }
bot() { echo $((350 + 40 + $1)) $((224 + 240 + $2)); }
case "${1:-start}" in
  stop) for p in $(ours); do kill -9 $p; done ;;
  start)
    for p in $(ours); do kill -9 $p; done
    cp "$PROJ/3ds/PetWings-3DS.3dsx" "$AZ/petwings.3dsx"
    pgrep -f "Xvfb $D " >/dev/null || { setsid Xvfb $D -screen 0 1100x900x24 -nolisten tcp >/dev/null 2>&1 & sleep 1; }
    DISPLAY=$D WAYLAND_DISPLAY= setsid flatpak run --nosocket=wayland --socket=x11 --filesystem="$AZ" --command=sh org.azahar_emu.Azahar -c \
      "export XDG_CONFIG_HOME=$AZ/config XDG_DATA_HOME=$AZ/data QT_QPA_PLATFORM=xcb SDL_JOYSTICK_HIDAPI=0 SDL_AUDIODRIVER=dummy; exec azahar $AZ/petwings.3dsx" > "$AZ/azahar.log" 2>&1 & ;;
  shot) DISPLAY=$D xdotool mousemove 5 5; DISPLAY=$D xwd -root -silent > "$AZ/shot.xwd" && ffmpeg -y -loglevel error -i "$AZ/shot.xwd" -vf 'crop=400:480:350:224' "$2" ;;
  key) shift; for k in "$@"; do DISPLAY=$D xdotool keydown $k; sleep 0.12; DISPLAY=$D xdotool keyup $k; sleep 0.25; done ;;
  tap) DISPLAY=$D xdotool mousemove $(bot $2 $3) mousedown 1; sleep 0.15; DISPLAY=$D xdotool mouseup 1 ;;
  down) DISPLAY=$D xdotool mousemove $(bot $2 $3) mousedown 1 ;;
  up) DISPLAY=$D xdotool mouseup 1 ;;
esac
