# Sources du rapport final

Le rapport `docs/rapport_final.pdf` est assemblé à partir des fichiers Markdown de ce dossier.

```bash
# 1. Markdown -> Word (python-docx et Pillow requis)
python docs/rapport/build_rapport.py docs/rapport . docs/rapport_final.docx

# 2. Word -> PDF, avec mise à jour de la table des matières (Windows, Word installé)
powershell -File docs/rapport/export_pdf.ps1 -In "<chemin absolu>\docs\rapport_final.docx" -Out "<chemin absolu>\docs\rapport_final.pdf"
```

Le nom de l'établissement, celui de l'encadrant, les membres et l'année universitaire se règlent
en tête de `build_rapport.py`. Ordre des fichiers : `front`, `ch1` à `ch7`, `fin`, `biblio`, `annexes`.
