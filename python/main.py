"""
QMS Manager Qualiopi — Serveur local FastAPI
Lance avec : python main.py
Ou double-clic sur "Lancer QMS Manager.command"
"""
import os
import sys
import json
import shutil
import webbrowser
from pathlib import Path
from threading import Timer

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Charger .env avant tout
ENV_PATH = Path(__file__).parent / ".env"
if not ENV_PATH.exists():
    example = Path(__file__).parent / ".env.example"
    if example.exists():
        shutil.copy(example, ENV_PATH)
load_dotenv(ENV_PATH)

import database as db
import analyzer

BASE_DIR = Path(__file__).parent.parent
HTML_DIR = BASE_DIR / "html"
UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="QMS Manager Qualiopi", version="3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# Servir le frontend HTML
# ─────────────────────────────────────────────

@app.get("/")
async def serve_index():
    index = HTML_DIR / "index.html"
    if not index.exists():
        raise HTTPException(404, "index.html introuvable")
    return FileResponse(str(index))


# ─────────────────────────────────────────────
# API — Santé et configuration
# ─────────────────────────────────────────────

@app.get("/api/health")
async def health():
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    key_ok = bool(api_key) and not api_key.startswith("sk-ant-VOTRE")
    return {
        "status": "ok",
        "version": "3.0",
        "api_key_configured": key_ok,
        "message": "Prêt" if key_ok else "Clé API Anthropic non configurée — ouvrez python/.env",
    }


# ─────────────────────────────────────────────
# API — État de l'application (persistance SQLite)
# ─────────────────────────────────────────────

@app.get("/api/state")
async def get_state():
    return JSONResponse({
        "mode": db.load_kv("mode", "newEntrant"),
        "checkedItems": db.load_kv("checkedItems", {}),
        "fiches": db.load_kv("fiches", {}),
        "rncpConfig": db.load_kv("rncpConfig", None),
    })


@app.put("/api/state")
async def save_state(request: Request):
    body = await request.json()
    for key in ["mode", "checkedItems", "fiches", "rncpConfig"]:
        if key in body:
            db.save_kv(key, body[key])
    return {"success": True}


# ─────────────────────────────────────────────
# API — Documents PDF (REAC / REV)
# ─────────────────────────────────────────────

@app.get("/api/documents")
async def list_documents():
    docs = db.get_all_documents()
    # Construire une map doc_type → métadonnées
    result = {}
    for d in docs:
        result[d["doc_type"]] = {
            "id": d["id"],
            "filename": d["filename"],
            "char_count": d["char_count"],
            "created_at": d["created_at"],
        }
    return result


@app.post("/api/upload/{doc_type}")
async def upload_document(doc_type: str, file: UploadFile = File(...)):
    if doc_type not in ("REAC", "REV"):
        raise HTTPException(400, "doc_type doit être REAC ou REV")
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Seuls les fichiers PDF sont acceptés")

    # Sauvegarder le fichier
    safe_name = f"{doc_type}_{file.filename.replace(' ', '_')}"
    filepath = UPLOADS_DIR / safe_name
    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    # Extraire le texte
    try:
        extracted_text = analyzer.extract_pdf_text(str(filepath))
    except Exception as e:
        filepath.unlink(missing_ok=True)
        raise HTTPException(500, f"Erreur extraction PDF : {e}")

    if not extracted_text.strip():
        filepath.unlink(missing_ok=True)
        raise HTTPException(422, "Impossible d'extraire du texte de ce PDF (PDF image/scanné ?)")

    doc_id = db.save_document(doc_type, file.filename, str(filepath), extracted_text)

    return {
        "success": True,
        "id": doc_id,
        "doc_type": doc_type,
        "filename": file.filename,
        "char_count": len(extracted_text),
        "preview": extracted_text[:600],
    }


@app.delete("/api/documents/{doc_type}")
async def delete_document(doc_type: str):
    if doc_type not in ("REAC", "REV"):
        raise HTTPException(400, "doc_type doit être REAC ou REV")
    doc = db.get_document(doc_type)
    if doc and Path(doc["filepath"]).exists():
        Path(doc["filepath"]).unlink(missing_ok=True)
    deleted = db.delete_document(doc_type)
    if not deleted:
        raise HTTPException(404, f"Aucun document {doc_type} trouvé")
    return {"success": True, "deleted": doc_type}


# ─────────────────────────────────────────────
# API — Analyse IA (Claude)
# ─────────────────────────────────────────────

@app.post("/api/analyze")
async def analyze_documents():
    reac_doc = db.get_document("REAC")
    rev_doc = db.get_document("REV")

    if not reac_doc and not rev_doc:
        raise HTTPException(400, "Aucun document REAC ou REV importé. Importez au moins un document.")

    reac_text = reac_doc["extracted_text"] if reac_doc else None
    rev_text = rev_doc["extracted_text"] if rev_doc else None

    try:
        analysis = analyzer.analyze_with_claude(reac_text, rev_text)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Erreur lors de l'analyse : {e}")

    result_json = json.dumps(analysis["result"], ensure_ascii=False)
    analysis_id = db.save_analysis(
        reac_id=reac_doc["id"] if reac_doc else None,
        rev_id=rev_doc["id"] if rev_doc else None,
        result_json=result_json,
        model=analysis["model"],
        tokens=analysis["token_count"],
    )

    return {
        "success": True,
        "analysis_id": analysis_id,
        "token_count": analysis["token_count"],
        "result": analysis["result"],
    }


@app.get("/api/analysis")
async def get_latest_analysis():
    analysis = db.get_latest_analysis()
    if not analysis:
        return JSONResponse({"found": False})
    return JSONResponse({
        "found": True,
        "id": analysis["id"],
        "created_at": analysis["created_at"],
        "token_count": analysis.get("token_count", 0),
        "result": analysis["result"],
    })


# ─────────────────────────────────────────────
# Démarrage
# ─────────────────────────────────────────────

def main():
    db.init_db()
    port = int(os.environ.get("PORT", 8000))
    print(f"\n{'='*50}")
    print(f"  QMS Manager Qualiopi v3.0")
    print(f"  http://localhost:{port}")
    print(f"{'='*50}\n")

    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key or api_key.startswith("sk-ant-VOTRE"):
        print("  ⚠️  Clé API Anthropic non configurée")
        print(f"  Ouvrez python/.env et collez votre clé\n")
    else:
        print("  ✓ Clé API Anthropic configurée\n")

    Timer(1.2, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")


if __name__ == "__main__":
    main()
