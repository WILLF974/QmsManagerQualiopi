"""
Extraction de texte PDF + analyse Claude pour REAC/REV Qualiopi.
Utilise le mode tool_use de l'API : la réponse est du JSON garanti valide.
"""
import os
import json

import anthropic
import pdfplumber
from json_repair import repair_json as _json_repair_lib


def _repair_json_fallback(raw: str) -> str:
    """Fallback : répare le JSON via json-repair si tool_use échoue."""
    start = raw.find('{')
    end = raw.rfind('}')
    if start == -1 or end == -1:
        return raw
    return _json_repair_lib(raw[start:end + 1])


MAX_CHARS_PER_DOC = 35_000

ANALYSIS_PROMPT = """Tu es un expert certifié en ingénierie de formation professionnelle française et en référentiel national Qualiopi (RNQ v5).

MISSION : Analyser le(s) document(s) fourni(s) (REAC et/ou REV d'un titre professionnel) et appeler l'outil submit_qualiopi_analysis avec :
1. La configuration RNCP complète extraite des documents
2. Des conseils SPÉCIFIQUES et ACTIONNABLES pour chacun des 32 indicateurs Qualiopi (indicateurs 1 à 32)
3. La liste précise des preuves documentaires à matérialiser par indicateur
4. Une synthèse des priorités pour la certification

CONTEXTE : Organisme de formation «Nouvel Entrant» (première certification, aucun historique de sessions).
Pour un Nouvel Entrant, l'auditeur Qualiopi vérifie l'EXISTENCE de procédures et de documents modèles, pas des résultats chiffrés.
Les indicateurs «Majeurs» sont non négociables. Concentre les recommandations sur les preuves à CRÉER et à MATÉRIALISER.

Les 32 indicateurs Qualiopi :
- Critère 1 (Ind. 1-3) : Information du public
- Critère 2 (Ind. 4-8) : Identification et analyse des besoins
- Critère 3 (Ind. 9-12) : Conception et adaptation de la formation
- Critère 4 (Ind. 13-16) : Adéquation des moyens pédagogiques
- Critère 5 (Ind. 17-20) : Qualification et développement des formateurs
- Critère 6 (Ind. 21-26) : Investissement et veille
- Critère 7 (Ind. 27-32) : Résultats et satisfaction

{documents_section}

RÈGLES :
- Sois TRÈS SPÉCIFIQUE : cite les blocs BC01, BC02..., les épreuves et équipements du titre
- Chaque conseil = 1-3 phrases, actionnables (pas de liste imbriquée)
- Chaque preuve = 1 nom de document précis, max 15 mots
- 3 à 4 preuves par indicateur
- Priorité «haute» = indicateur Majeur Qualiopi avec peu de preuves naturelles pour un Nouvel Entrant
- Pour les indicateurs 1 à 32 : fournis une entrée pour CHAQUE numéro dans qualiopi_guidance
- Si une info manque dans les docs, déduis-la logiquement ou mets (à confirmer)"""

# Schéma de l'outil : Claude remplit les paramètres → JSON valide garanti par le SDK
ANALYSIS_TOOL = {
    "name": "submit_qualiopi_analysis",
    "description": "Soumet l'analyse Qualiopi complète issue du REAC et/ou REV",
    "input_schema": {
        "type": "object",
        "properties": {
            "rncp_config": {
                "type": "object",
                "description": "Configuration RNCP extraite des documents",
                "properties": {
                    "code": {"type": "string", "description": "Code RNCP (ex: RNCP12345)"},
                    "titre": {"type": "string", "description": "Intitulé exact du titre professionnel"},
                    "niveau": {"type": "integer", "description": "Niveau EQF (1-8)"},
                    "nsf": {"type": "string", "description": "Code NSF et libellé"},
                    "certificateur": {"type": "string"},
                    "domaine": {"type": "string", "description": "Domaine technique (ex: Électrotechnique, Soins infirmiers, Bâtiment...)"},
                    "publicVise": {"type": "string"},
                    "blocs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "num": {"type": "string"},
                                "titre": {"type": "string"},
                                "competences": {"type": "array", "items": {"type": "string"}}
                            },
                            "required": ["num", "titre", "competences"]
                        }
                    },
                    "prerequis": {"type": "array", "items": {"type": "string"}},
                    "jury": {"type": "string"},
                    "epreuves": {"type": "array", "items": {"type": "string"}},
                    "conditionsValidation": {"type": "string"},
                    "equipements": {"type": "array", "items": {"type": "string"}},
                    "securite": {"type": "array", "items": {"type": "string"}},
                    "ressourcesPedagogiques": {"type": "string"},
                    "dureeTotal": {"type": "integer"},
                    "dureeCentre": {"type": "integer"},
                    "dureeEntreprise": {"type": "integer"}
                },
                "required": ["code", "titre", "niveau", "blocs"]
            },
            "qualiopi_guidance": {
                "type": "object",
                "description": "Clés = numéros d'indicateurs en chaîne (1 à 32). Doit contenir les 32 indicateurs.",
                "additionalProperties": {
                    "type": "object",
                    "properties": {
                        "conseil": {
                            "type": "string",
                            "description": "Conseil spécifique et actionnable, 1-3 phrases"
                        },
                        "preuves": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "3-4 documents précis à créer ou matérialiser"
                        },
                        "priorite": {
                            "type": "string",
                            "enum": ["haute", "moyenne", "faible"]
                        }
                    },
                    "required": ["conseil", "preuves", "priorite"]
                }
            },
            "synthese": {
                "type": "object",
                "properties": {
                    "points_forts": {"type": "array", "items": {"type": "string"}},
                    "points_vigilance": {"type": "array", "items": {"type": "string"}},
                    "priorites_immediates": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["points_forts", "points_vigilance", "priorites_immediates"]
            }
        },
        "required": ["rncp_config", "qualiopi_guidance", "synthese"]
    }
}


def extract_pdf_text(filepath: str) -> str:
    """Extrait le texte d'un PDF avec pdfplumber. Tronque si trop long."""
    text_parts = []
    with pdfplumber.open(filepath) as pdf:
        for i, page in enumerate(pdf.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(f"[Page {i+1}]\n{page_text}")
            if sum(len(t) for t in text_parts) > MAX_CHARS_PER_DOC:
                text_parts.append(f"\n[... document tronqué à {MAX_CHARS_PER_DOC} caractères ...]")
                break
    full_text = "\n\n".join(text_parts)
    return full_text[:MAX_CHARS_PER_DOC]


def analyze_with_claude(reac_text: str | None, rev_text: str | None) -> dict:
    """Envoie le(s) texte(s) REAC/REV à Claude via tool_use et retourne l'analyse."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key or api_key.startswith("sk-ant-VOTRE"):
        raise ValueError("Clé API Anthropic non configurée. Ouvrez python/.env et ajoutez ANTHROPIC_API_KEY.")

    docs_section = ""
    if reac_text:
        docs_section += f"=== REAC (Référentiel Emploi Activités Compétences) ===\n{reac_text}\n\n"
    if rev_text:
        docs_section += f"=== REV (Référentiel d'Évaluation) ===\n{rev_text}\n\n"
    if not docs_section:
        raise ValueError("Aucun document fourni pour l'analyse.")

    prompt = ANALYSIS_PROMPT.format(documents_section=docs_section)

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        tools=[ANALYSIS_TOOL],
        tool_choice={"type": "tool", "name": "submit_qualiopi_analysis"},
        messages=[{"role": "user", "content": prompt}],
    )

    token_count = message.usage.input_tokens + message.usage.output_tokens

    # Mode tool_use : .input est déjà un dict Python, aucun parsing JSON nécessaire
    tool_block = next((b for b in message.content if b.type == "tool_use"), None)
    if tool_block is not None:
        result = tool_block.input
    else:
        # Fallback très improbable : Claude a répondu en texte malgré tool_choice forcé
        raw = next((b.text for b in message.content if hasattr(b, "text")), "")
        repaired = _repair_json_fallback(raw)
        try:
            result = json.loads(repaired)
        except json.JSONDecodeError as e:
            char = e.pos
            context = repaired[max(0, char - 80):char + 80]
            raise ValueError(
                f"JSON invalide — {e.msg} (position {char})\n"
                f"Contexte : ...{context}...\n"
                f"Astuce : relancez l'analyse."
            )

    return {"result": result, "token_count": token_count, "model": "claude-sonnet-4-6"}
