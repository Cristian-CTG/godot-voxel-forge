#!/bin/sh
# Runs shoot.gd in a virtual screen, without opening a window. From the folder of the Godot project:
#   sh voxel_forge/shoot.sh res://my_pieces.gd NAME
# The virtual KWin gets its own settings folder. Without it, on a KDE desktop, it writes its invented monitor in
# ~/.config/kwinoutputconfig.json and the real ones can lose their resolution, frequency and position.
set -eu
if [ "${FORGE_INSIDE:-}" = 1 ]; then
	status=0
	"${GODOT:-godot}" --path . --display-driver wayland --audio-driver Dummy --resolution 1200x900 -s voxel_forge/shoot.gd -- "$@" > "$FORGE_TMP/godot.log" 2>&1 || status=$?
	echo "$status" > "$FORGE_TMP/done"
	exit "$status"
fi
for need in kwin_wayland dbus-run-session setsid; do
	command -v "$need" > /dev/null || { echo "$need is missing. Use shoot.gd in a normal window, or xvfb-run if there is a Vulkan driver"; exit 1; }
done
FORGE_TMP=$(mktemp -d)
run=
clean() {
	if [ -n "$run" ]; then
		kill -- "-$run" 2> /dev/null || true
		n=0      # it writes its settings when closing: delete them afterwards
		while kill -0 -- "-$run" 2> /dev/null && [ "$n" -lt 15 ]; do sleep .1; n=$((n + 1)); done
		kill -9 -- "-$run" 2> /dev/null || true
	fi
	rm -rf "$FORGE_TMP"
}
trap clean EXIT
trap 'exit 130' INT TERM
mkdir "$FORGE_TMP/config" "$FORGE_TMP/data"
# KWin passes no arguments to its program: they travel in a small script
{
	echo '#!/bin/sh'
	printf 'exec sh voxel_forge/shoot.sh'
	for a in "$@"; do printf " '%s'" "$(printf %s "$a" | sed "s/'/'\\\\''/g")"; done
	echo
} > "$FORGE_TMP/go.sh"
chmod +x "$FORGE_TMP/go.sh"
export FORGE_TMP
FORGE_INSIDE=1 XDG_CONFIG_HOME="$FORGE_TMP/config" XDG_DATA_HOME="$FORGE_TMP/data" setsid dbus-run-session -- kwin_wayland --virtual --width 1200 --height 900 --no-lockscreen --socket "forge-$$" --exit-with-session "$FORGE_TMP/go.sh" > "$FORGE_TMP/kwin.log" 2>&1 < /dev/null &
run=$!
# Godot or KWin sometimes stay open when the work is already done: what counts is the answer
n=0
while [ ! -f "$FORGE_TMP/done" ] && ! grep -q "^SHOTS:" "$FORGE_TMP/godot.log" 2> /dev/null; do
	kill -0 "$run" 2> /dev/null || { [ -f "$FORGE_TMP/done" ] && break; tail -5 "$FORGE_TMP/kwin.log"; echo "The virtual screen could not start"; exit 1; }
	n=$((n + 1))
	[ "$n" -lt 1500 ] || { echo "No answer in 5 minutes"; exit 1; }
	sleep .2
done
cat "$FORGE_TMP/godot.log"
grep -q "^SHOTS: OK" "$FORGE_TMP/godot.log"
