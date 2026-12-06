# Records demo/demo.gif for the README.  From the repo root:
#   pip install -e .        (so `devjanitor` is on PATH, e.g. inside .venv)
#   vhs demo/demo.tape
# Uses a throwaway fake ~/code (demo/make_demo.py), never your real projects.

Output demo/demo.gif

Set Shell "bash"
Set FontSize 18
Set Width 1180
Set Height 460
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 55ms
Set WindowBar Colorful

Hide
Type `export PATH="$PWD/.venv/bin:$PATH" DEMO="${TMPDIR:-/tmp}/devjanitor-demo"`
Enter
Type `python3 demo/make_demo.py "$DEMO/code" && export HOME="$DEMO" PS1='\[\e[1;36m\]$ \[\e[0m\]' && cd ~ && clear`
Enter
Sleep 4s
Show

Sleep 600ms
Type "devjanitor ~/code --older-than 90"
Sleep 600ms
Enter
Sleep 3.5s

Type "all"
Sleep 700ms
Enter
Sleep 900ms
Type "y"
Sleep 500ms
Enter
Sleep 4.5s

Hide
Type `rm -rf "$DEMO"`
Enter
Sleep 500ms
