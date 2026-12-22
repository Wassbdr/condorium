# Replays one recorded run (no API key, no LLM call now).
# Rendered by showcase/make_showcase.sh; do not edit outputs by hand.
Output showcase/demo.gif
Output showcase/demo.mp4

Require panel

Set Shell "bash"
Set FontSize 15
Set Width 1280
Set Height 880
Set Padding 18
Set Theme "Catppuccin Mocha"
Set Framerate 12

# the command starts off screen, so that the first frame already has content
Hide
Type "export COLUMNS=118 PS1='$ '; clear"
Enter
Sleep 1s
Type "panel demo $DEMO_TRACE --pause 6"
Enter
Sleep 8s
Show

Sleep 30s
