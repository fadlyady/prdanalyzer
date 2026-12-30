# Scope — {{feature}}

| Field | Nilai |
| --- | --- |
| Alias aplikasi | {{alias}} |
| Fitur | {{feature}} |
| Dibuat | {{date}} oleh {{runner}} |
| Jenis perubahan | fitur baru / bugfix / regresi / smoke / hotfix |
| Kedalaman | {{depth}} |
| Dokumen sumber | nama file + versi/tanggal (simpan di `00-source/` bila perlu) |
| Modul dipilih | M0 Intake, M1 Analisa, M2 Test case, ... |
| Modul tidak dijalankan | (tulis eksplisit, mis. M4c API: NOT IN SCOPE) |
| Platform/layer dalam scope | mis. web: UI; db: DB |
| Reviewer & pemutus verdict | {{runner}} (user yang menjalankan workflow) |

Kedalaman menentukan gate analisa, jumlah adversarial, ukuran suite, dan wave yang dipakai
(`agents/shared/standards/analysis.md` §5). Lite = hotfix/bugfix kecil; Standard = umum; Full = finansial/keamanan/fitur besar.
Periksa analisa dengan `python3 scripts/qa_analysis_check.py <folder fitur>`.

## Catatan scope
- In-scope:
- Out-of-scope:
