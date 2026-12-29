# Finds Python 3 and runs the hook with it. hooks.json sources this file, in sh or in Git Bash on Windows,
# before and after every tool call, so it avoids starting extra processes.
hook="$CLAUDE_PLUGIN_ROOT/scripts/hook.py"

if [ "$OS" = Windows_NT ]; then
    # python.exe can be an alias that only opens the Microsoft Store. Those live in WindowsApps, so they go last.
    IFS=:
    for folder in $PATH; do
        case "$folder" in */WindowsApps*) continue ;; esac
        [ -f "$folder/python.exe" ] && exec "$folder/python.exe" -E -S "$hook"
    done
    command -v py >/dev/null 2>&1 && exec py -3 -E -S "$hook"
    python -c "" >/dev/null 2>&1 && exec python -E -S "$hook"
else
    for python in python3 python; do
        command -v "$python" >/dev/null 2>&1 && exec "$python" -E -S "$hook"
    done
fi

# Without Python nothing is checked. Say so once per message instead of on every tool call.
[ "$event" = prompt ] && echo '{"systemMessage": "workspace: Python 3 was not found, so approvals, blocks and reminders are off."}'
exit 0
