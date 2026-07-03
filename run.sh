#!/usr/bin/env bash
# Script de conveniencia para Linux Mint / Ubuntu / Debian.
# Crea un entorno virtual si no existe, instala dependencias y arranca la app.
set -e
cd "$(dirname "$0")"

if [ ! -d venv ]; then
    echo "Creando entorno virtual..."
    python3 -m venv venv
fi

source venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

python3 main.py
