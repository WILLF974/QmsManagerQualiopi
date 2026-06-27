#!/bin/bash
# QMS Manager Qualiopi — Script de lancement Mac (double-clic)

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_DIR="$PROJECT_DIR/python"
VENV_DIR="$PYTHON_DIR/.venv"

# Couleurs
GREEN='\033[0;32m'
AMBER='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

clear
echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║     QMS Manager Qualiopi v3.0        ║"
echo "  ╚══════════════════════════════════════╝"
echo ""

# Vérifier Python 3
if ! command -v python3 &>/dev/null; then
    echo -e "${RED}  ✗ Python 3 introuvable.${NC}"
    echo "    Installez Python 3 depuis https://python.org"
    osascript -e 'display alert "Python 3 introuvable" message "Installez Python 3 depuis python.org" as critical'
    exit 1
fi

PY_VERSION=$(python3 --version 2>&1)
echo -e "  ${GREEN}✓ ${PY_VERSION}${NC}"

# Créer l'environnement virtuel si nécessaire
if [ ! -d "$VENV_DIR" ]; then
    echo "  Création de l'environnement virtuel..."
    python3 -m venv "$VENV_DIR"
    if [ $? -ne 0 ]; then
        echo -e "${RED}  ✗ Impossible de créer l'environnement virtuel.${NC}"
        exit 1
    fi
fi

# Activer l'environnement
source "$VENV_DIR/bin/activate"

# Installer/mettre à jour les dépendances
echo "  Installation des dépendances Python..."
pip install -q --upgrade pip
pip install -q -r "$PYTHON_DIR/requirements.txt"
if [ $? -ne 0 ]; then
    echo -e "${RED}  ✗ Erreur lors de l'installation des dépendances.${NC}"
    exit 1
fi
echo -e "  ${GREEN}✓ Dépendances installées${NC}"

# Créer .env à partir de l'exemple si inexistant
ENV_FILE="$PYTHON_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
    cp "$PYTHON_DIR/.env.example" "$ENV_FILE"
    echo ""
    echo -e "  ${AMBER}⚠  Première utilisation — Configuration requise :${NC}"
    echo ""
    echo "  Votre clé API Anthropic est nécessaire pour l'analyse REAC/REV."
    echo "  1. Allez sur https://console.anthropic.com"
    echo "  2. Créez une clé API"
    echo "  3. Collez-la dans le fichier qui va s'ouvrir"
    echo ""
    echo "  (Le fichier python/.env va s'ouvrir dans TextEdit)"
    echo ""
    sleep 2
    open -a TextEdit "$ENV_FILE"
    echo "  Appuyez sur Entrée quand vous avez sauvegardé votre clé API..."
    read -r
fi

# Créer les répertoires nécessaires
mkdir -p "$PROJECT_DIR/data" "$PROJECT_DIR/uploads"

# Libérer le port 8000 si un ancien serveur tourne encore
OLD_PID=$(lsof -ti:8000 2>/dev/null)
if [ -n "$OLD_PID" ]; then
    echo "  Arrêt de l'ancien serveur (PID $OLD_PID)..."
    kill -9 $OLD_PID 2>/dev/null
    sleep 1
fi

# Lancer le serveur
echo ""
echo "  Démarrage du serveur..."
echo "  L'application s'ouvrira dans votre navigateur."
echo ""
echo "  Pour arrêter : fermez cette fenêtre ou Ctrl+C"
echo ""

cd "$PROJECT_DIR"
python3 "$PYTHON_DIR/main.py"
