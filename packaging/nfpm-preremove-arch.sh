echo ":: Ensure focus-guard.service is stopped and disabled:"
echo "     sudo systemctl disable --now focus-guard.service"

if [ -f /etc/hosts ] && grep -q "FOCUS-GUARD-BLOCK-START" /etc/hosts; then
    echo ":: Cleaning Focus-Guard markers from /etc/hosts..."
    sed -i '/### FOCUS-GUARD-BLOCK-START/,/### FOCUS-GUARD-BLOCK-END/d' /etc/hosts
fi
