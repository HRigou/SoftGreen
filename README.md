# SoftGreen
MVP local-first pour analyse de sols/plantes avec frontend React et backend FastAPI + PostgreSQL.

## Architecture
- `frontend/`: interface React + TypeScript.
- `backend/model/`: modèle de données (MCD, entités métiers, schéma).
- `backend/thinker/`: modèles YOLO exportés et scripts de préparation des données.
- `backend/app/`: API FastAPI (endpoints, services, persistence).
- `backend/storage/`: fichiers runtime (uploads, runs).
- `data/dataset/`: dataset principal.
- `data/enriched/`: enrichissements analytiques générés.

## Démarrage
```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`

## Contrat API vidéo
- `POST /api/v1/video-reports`
- input multipart: `video`, `frameIntervalSec`, `latitude`, `longitude`, `sampledAt`
- output: rapport agrégé + séries par frame + previews annotés.

## Thinker
- Service d'inférence actuel: `backend/app/services/thinker_inference.py`
- Détection YOLOv8n via OpenCV DNN, sur les classes `weed` (0) et `cotton` (1).
- Déposer un export ONNX de détection dans `backend/thinker/models/cotton-weed.onnx`, puis redémarrer le backend pour charger les nouveaux poids.
- Sans fichier ONNX, les résultats indiquent que les règles de couleur sont utilisées.
- Enrichissement dataset: `backend/thinker/scripts/enrich_dataset.py`

Pour réentraîner sur Windows avec une RTX, utiliser le CLI Ultralytics dans un environnement séparé avec CUDA. Cet outil dépend de PyTorch pour l'entraînement et l'export.

```powershell
python backend/thinker/scripts/prepare_yolo_splits.py
yolo detect train model=yolov8n.pt data=data/yolo_grouped/data.yaml imgsz=640 device=0
yolo export model=runs/detect/train/weights/best.pt format=onnx imgsz=640 dynamic=False simplify=False nms=False opset=12 device=cpu
```

Adapter le chemin de `best.pt` si Ultralytics choisit un autre nom de run. Copier l'export `best.onnx` vers `backend/thinker/models/cotton-weed.onnx`.

Le dataset généré répartit les images par préfixe de fichier présumé de la vidéo
source. Chaque lot comprend du coton, des images annotées uniquement avec des
adventices et des images sans objet annoté. Une étiquette vide ne garantit pas
l'absence de coton. Consulter `data/yolo_grouped/manifest.csv` pour retrouver
ces cas. Garder `test` réservé à l'évaluation finale (`yolo detect val
model=PATH_TO_BEST_PT data=data/yolo_grouped/data.yaml split=test`).
Repartir du modèle générique pour éviter de réutiliser un checkpoint SoftGreen
qui a pu voir des images du nouveau test.

## Notes
- Les scores hydratation/richesse actuels sont des proxys visuels.
- Les annotations actuelles produisent des rectangles. Des masques sont nécessaires pour entraîner YOLO en segmentation.
- Pour valider les estimations d'hydratation et de richesse, utiliser des mesures indépendantes de capteurs et de laboratoire.
