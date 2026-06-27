# QMS Manager Qualiopi

Outil local de pilotage de la conformité Qualiopi pour tout organisme de formation préparant un titre professionnel RNCP.

## Fonctionnalités

- **Checklist Qualiopi complète** — 7 critères, 32 indicateurs, mode Nouvel Entrant / Établi
- **Analyse REAC/REV par IA** — import PDF, analyse Claude (Anthropic), conseils par indicateur
- **Génération de 6 documents** — programme de formation, grille ECF, questionnaire de satisfaction, PAQ, convention de stage, règlement intérieur
- **Configuration RNCP** — fiche identité, blocs de compétences, prérequis, épreuves, équipements, EPI
- **Mode hors-ligne** — fonctionne sans serveur (localStorage), serveur optionnel pour l'IA

## Installation

```bash
# 1. Cloner le dépôt
git clone https://github.com/WILLF974/QmsManagerQualiopi.git
cd QmsManagerQualiopi

# 2. Copier et remplir le fichier de configuration
cp python/.env.example python/.env
# Ouvrir python/.env et coller votre clé API Anthropic

# 3. Lancer l'application (Mac)
double-clic sur "Lancer QMS Manager.command"
```

> **Clé API** : obtenez-la sur [console.anthropic.com](https://console.anthropic.com)

## Structure du projet

```
QmsManagerQualiopi/
├── html/index.html          ← Application principale (frontend complet)
├── css/style.css            ← Styles
├── python/
│   ├── main.py              ← Serveur FastAPI
│   ├── analyzer.py          ← Analyse REAC/REV via Claude API
│   ├── database.py          ← Persistance SQLite
│   ├── requirements.txt     ← Dépendances Python
│   └── .env.example         ← Modèle de configuration (NE PAS éditer)
├── Lancer QMS Manager.command  ← Script de démarrage Mac
└── .gitignore
```

## Stratégie de branches

| Branche | Rôle | Règle |
|---|---|---|
| `main` | Version stable, production | Jamais de commit direct — merge uniquement depuis `develop` via Pull Request |
| `develop` | Intégration des nouvelles fonctionnalités | Branche de travail principale |
| `feature/xxx` | Développement d'une fonctionnalité | Créée depuis `develop`, mergée dans `develop` |
| `hotfix/xxx` | Correction urgente en production | Créée depuis `main`, mergée dans `main` ET `develop` |

### Workflow quotidien

```bash
# Toujours travailler sur develop (ou une branche feature)
git checkout develop
git pull origin develop

# Créer une branche pour une nouvelle fonctionnalité
git checkout -b feature/ma-fonctionnalite

# ... coder, tester ...

git add <fichiers>
git commit -m "feat: description de la fonctionnalité"
git push origin feature/ma-fonctionnalite

# Créer une Pull Request sur GitHub : feature/xxx → develop
# Après review et merge, supprimer la branche feature

# Quand develop est stable → Pull Request develop → main
```

### Exemples de noms de branches

```
feature/export-pdf
feature/multi-rncp
feature/tableau-bord-indicateurs
hotfix/fix-analyse-json
```

## Fichiers exclus du versionnage

- `python/.env` — contient la clé API (secret)
- `python/.venv/` — environnement Python local
- `data/` — base SQLite et PDFs locaux
- `uploads/` — PDFs importés par l'utilisateur
- `.DS_Store` — métadonnées macOS

## Licence

Usage privé — Centre de formation.
