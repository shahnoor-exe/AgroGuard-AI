# CropDesk Datasets & Reference Provenance

## 1. PlantVillage Image Dataset Verification
- **Dataset:** PlantVillage Leaf Disease Dataset (Hughes & Salathé, 2015)
- **License:** **CC0 1.0 Universal (Public Domain Dedication)** on official PlantVillage/TensorFlow Datasets & Kaggle distributions.
- **CropDesk Usage Scope:** Used strictly for visual symptom pattern calibration and blur/quality test generation on target crops (**Tomato** & **Potato**). Original farmer-submitted and synthetic field test images are stored locally under `smartcrop_backend/media/fixtures/`.
- **Safety Policy:** PlantVillage labels alone are **never** used to prescribe treatments; every recommendation must come from the approved ICAR / State Agricultural University reference corpus below.

## 2. Approved Agricultural Advisory References (Tomato & Potato)
1. **ICAR-IIHR Bengaluru & UAS Bengaluru** — *Package of Practices for Tomato* (`ICAR-IIHR-TOM-01`, `TOM-02`, `TOM-05`, `TOM-06`)
2. **ICAR-IIHR Bengaluru & UHS Bagalkot** — *Tomato Integrated Pest & Disease Management Bulletin* (`ICAR-IIHR-TOM-03`, `TOM-04`)
3. **ICAR-Central Potato Research Institute (CPRI), Shimla** — *Package of Practices for Potato* (`ICAR-CPRI-POT-01`, `ICAR-CPRI-POT-02`)
