#!/bin/bash

# Lucius Universal Installer
# This script installs Lucius on any Linux system (Ubuntu, Debian, Raspberry Pi OS, etc.)

set -e

# Configuration
INSTALL_DIR="/opt/lucius"
REPO_URL="https://github.com/ar3ac/lucius.git"

if [ "$EUID" -ne 0 ]; then
  echo "Please run as root (e.g. sudo ./install.sh)"
  exit 1
fi

echo "🚀 Starting Lucius Installation..."

# Install dependencies based on package manager
if command -v apt-get >/dev/null; then
    echo "📦 Installing system dependencies (apt)..."
    apt-get update
    apt-get install -y python3 python3-venv git curl
elif command -v dnf >/dev/null; then
    echo "📦 Installing system dependencies (dnf)..."
    dnf install -y python3 git curl
elif command -v pacman >/dev/null; then
    echo "📦 Installing system dependencies (pacman)..."
    pacman -Sy --noconfirm python git curl
else
    echo "⚠️ Unsupported package manager. Please ensure python3, python3-venv, and git are installed."
fi

# Clone the repository
if [ -d "$INSTALL_DIR" ]; then
    echo "🔄 Updating existing installation..."
    cd "$INSTALL_DIR"
    git pull
else
    echo "📥 Cloning repository..."
    git clone "$REPO_URL" "$INSTALL_DIR"
    cd "$INSTALL_DIR"
fi

# Initialize default commands
if [ ! -f "commands.json" ] && [ -f "commands.example.json" ]; then
    echo "📄 Initializing default commands..."
    cp commands.example.json commands.json
fi

# Setup Virtual Environment
echo "🐍 Setting up Python Virtual Environment..."
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -r requirements.txt

# Setup Security PIN
if [ ! -f ".env" ]; then
    echo ""
    echo "🔒 Security Setup"
    LUCIUS_PIN=""
    while [ -z "$LUCIUS_PIN" ]; do
        if [ -r /dev/tty ]; then
            read -r -s -p "Enter a secure PIN to access Lucius: " LUCIUS_PIN < /dev/tty || exit 1
        else
            read -r -s -p "Enter a secure PIN to access Lucius: " LUCIUS_PIN || exit 1
        fi
        echo ""
        if [ -z "$LUCIUS_PIN" ]; then
            echo "⚠️ PIN cannot be empty. Please try again."
        fi
    done
    (
        umask 077
        touch .env
        chmod 600 .env
        LUCIUS_PIN="$LUCIUS_PIN" python3 -c 'import os; from dotenv import set_key; set_key(".env", "LUCIUS_PIN", os.environ["LUCIUS_PIN"])'
    )
    chmod 600 .env
    echo "✅ PIN saved to .env (permissions: 600)"
fi

# Setup Systemd Service
echo "⚙️ Configuring Systemd Service..."
SERVICE_FILE="/etc/systemd/system/lucius.service"

# Use the current user if running via sudo, otherwise fallback to root
TARGET_USER=${SUDO_USER:-root}
if [ "$TARGET_USER" = "root" ]; then
    echo "⚠️ Warning: Running installer directly as root. The Lucius service will run as root."
    echo "   For better security, prefer running via 'sudo' from a regular user account."
fi

# Replace placeholders in lucius.service template
sed -e "s|__INSTALL_DIR__|$INSTALL_DIR|g" \
    -e "s|__USER__|$TARGET_USER|g" \
    lucius.service > "$SERVICE_FILE"

# Reload systemd and start service
systemctl daemon-reload

# Ensure the target user owns the installation directory for write permissions
echo "🔑 Adjusting permissions for $TARGET_USER..."
chown -R "$TARGET_USER:$TARGET_USER" "$INSTALL_DIR"
[ -f "$INSTALL_DIR/.env" ] && chmod 600 "$INSTALL_DIR/.env"

systemctl enable lucius
systemctl restart lucius

echo ""
echo "🎉 Lucius Installation Complete!"
echo "🌐 You can now access Lucius at: http://<your-server-ip>:8000"
echo "To check the service status, run: sudo systemctl status lucius"
