#!/bin/bash
cd "$(dirname "$0")"
if [ ! -f .env ]; then cp .env.example .env; fi
chmod +x run_neura.command
echo "Setup complete. Edit .env with your board IPs, then double-click run_neura.command."
read -n 1 -s -r -p "Press any key to close..."
