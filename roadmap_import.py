"""Impor dataset kurikulum dan katalog bidang ke folder instance (tidak ikut Git).

Pemakaian dari folder proyek:

    python roadmap_import.py jalur/ke/csui_curriculum_complete.json
    python roadmap_import.py jalur/ke/dataset.json --periksa      # hanya validasi
    python roadmap_import.py --katalog jalur/ke/specializations.json
    python roadmap_import.py jalur/ke/dataset.json --katalog jalur/ke/specializations.json

Dataset hasil ekstraksi course.csui.dev belum jelas izin redistribusinya, jadi berkas
tidak disimpan di repositori. Katalog bidang Galaksi Karier untuk dataset itu memuat label
turunannya, jadi diperlakukan sama. Setiap anggota tim menyalin keduanya ke ``instance/roadmap/``
dengan perintah ini. Dataset dengan galat validasi ditolak; katalog dengan satu saja catatan
validasi (kode tidak dikenal, peran salah, bukti tidak ditemukan, program berbeda) juga ditolak.
Bila dataset dan katalog diimpor bersama, keduanya divalidasi dulu: tidak ada yang disalin bila
salah satunya gagal.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from roadmap_engine import CurriculumError, build_curriculum, load_curriculum, read_json
from roadmap_specialization import CatalogueError, build_catalogue, read_catalogue

ROOT = Path(__file__).resolve().parent
DEFAULT_TARGET = ROOT / "instance" / "roadmap" / "curriculum.json"
DEFAULT_CATALOGUE_TARGET = ROOT / "instance" / "roadmap" / "specializations.json"
ALIASES_PATH = ROOT / "data" / "roadmap" / "aliases.json"


def summary(curriculum):
    stats = curriculum.report["checks"].get("statistics", {})
    lines = [f"Program        : {curriculum.program} — {curriculum.program_name}",
             f"Mata kuliah    : {stats.get('courses')} ({stats.get('mandatory')} wajib, {stats.get('electives')} pilihan)",
             f"Sisi langsung  : {stats.get('direct_edges')}",
             f"Pasangan tidak langsung / terjangkau: {stats.get('indirect_pairs')} / {stats.get('reachable_pairs')}",
             f"Syarat tambahan: {stats.get('courses_with_extra_requirements')} mata kuliah",
             f"Asiklik        : {'ya' if curriculum.report['acyclic'] else 'TIDAK'}"]
    for key in ("derived_fields_match", "edges_match", "statistics_match", "semester_groups_match"):
        if key in curriculum.report["checks"]:
            lines.append(f"{key:<15}: {'cocok' if curriculum.report['checks'][key] else 'BERBEDA'}")
    for text in curriculum.report["errors"]:
        lines.append("GALAT     " + text)
    for text in curriculum.report["warnings"]:
        lines.append("PERINGATAN " + text)
    return "\n".join(lines)


def catalogue_summary(cat):
    courses = sum(len(field["courses"]) for field in cat["fields"].values())
    evidence = sum(len(item["evidence"]) for field in cat["fields"].values() for item in field["courses"].values())
    lines = [f"Katalog        : {len(cat['order'])} bidang, {courses} entri mata kuliah, {evidence} istilah bukti",
             f"Sintetis       : {'ya' if cat['synthetic'] else 'tidak'}"]
    lines += [f"  - {cat['fields'][fid]['name']} ({len(cat['fields'][fid]['courses'])})" for fid in cat["order"]]
    lines += ["CATATAN   " + text for text in cat["issues"]]
    return "\n".join(lines)


def check_catalogue(path, curriculum):
    """(katalog tervalidasi, isi berkas) atau CatalogueError. Ditolak bila ada satu saja catatan."""
    payload = Path(path).read_bytes()
    cat = build_catalogue(read_catalogue(path), curriculum)
    print(catalogue_summary(cat))
    if cat["issues"] or not cat["order"]:
        raise CatalogueError("Katalog ditolak: perbaiki catatan di atas lalu ulangi. Kode yang hilang tidak "
                             "pernah diganti otomatis.")
    return cat, payload


def record(target, name, source, payload, **extra):
    (target.parent / name).write_text(json.dumps({
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file_name": source.name,
        "sha256": hashlib.sha256(payload).hexdigest(),
        **extra,
    }, indent=2), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validasi dan pasang dataset Roadmap Mata Kuliah dan katalog bidangnya.")
    parser.add_argument("dataset", type=Path, nargs="?", help="dataset kurikulum (JSON hasil ekstraksi)")
    parser.add_argument("--tujuan", type=Path, default=DEFAULT_TARGET, help="lokasi berkas dataset hasil impor")
    parser.add_argument("--katalog", type=Path, help="katalog bidang Galaksi Karier untuk dataset ini")
    parser.add_argument("--tujuan-katalog", type=Path, default=DEFAULT_CATALOGUE_TARGET,
                        help="lokasi berkas katalog hasil impor")
    parser.add_argument("--kurikulum", type=Path,
                        help="dataset untuk memvalidasi katalog bila dataset tidak diimpor bersamaan "
                             "(bawaan: dataset yang sudah terpasang di --tujuan)")
    parser.add_argument("--periksa", action="store_true", help="validasi saja tanpa menyalin")
    args = parser.parse_args(argv)
    if not args.dataset and not args.katalog:
        parser.error("berikan dataset, --katalog, atau keduanya")

    dataset_payload = None
    if args.dataset:
        try:
            dataset_payload = args.dataset.read_bytes()
            curriculum = build_curriculum(read_json(args.dataset))
        except (OSError, ValueError, CurriculumError) as error:
            print(f"Dataset tidak bisa dibaca: {error}", file=sys.stderr)
            return 1
        print(summary(curriculum))
        if curriculum.report["errors"]:
            print("\nDataset ditolak karena masih ada galat.", file=sys.stderr)
            return 1

    catalogue_payload, cat = None, None
    if args.katalog:
        # Validasi persis seperti aplikasi: kurikulum yang sama, dimuat dengan alias yang sama.
        basis = args.dataset or args.kurikulum or args.tujuan
        if not basis.is_file():
            print(f"\nKatalog butuh dataset kurikulum untuk divalidasi, tetapi {basis} tidak ada. Impor dataset "
                  "dulu, atau berikan dataset dan --katalog bersamaan.", file=sys.stderr)
            return 1
        try:
            basis_curriculum = load_curriculum(basis, ALIASES_PATH)
        except (OSError, ValueError, CurriculumError) as error:
            print(f"\nDataset untuk memvalidasi katalog tidak bisa dibaca: {error}", file=sys.stderr)
            return 1
        try:
            print()
            cat, catalogue_payload = check_catalogue(args.katalog, basis_curriculum)
        except (OSError, ValueError) as error:
            message = str(error) if isinstance(error, CatalogueError) else f"Katalog tidak bisa dibaca: {error}"
            print(f"\n{message}", file=sys.stderr)
            if args.dataset and not args.periksa:
                print("Dataset juga tidak dipasang agar keduanya tetap cocok.", file=sys.stderr)
            return 1
        basis_sha = hashlib.sha256(dataset_payload if dataset_payload is not None else basis.read_bytes()).hexdigest()

    if args.periksa:
        return 0
    if dataset_payload is not None:
        args.tujuan.parent.mkdir(parents=True, exist_ok=True)
        args.tujuan.write_bytes(dataset_payload)
        record(args.tujuan, "import.json", args.dataset, dataset_payload)
        print(f"\nDataset dipasang di {args.tujuan}")
    if catalogue_payload is not None:
        target = args.tujuan_katalog
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(catalogue_payload)
        record(target, "specializations-import.json", args.katalog, catalogue_payload,
               curriculum_sha256=basis_sha, fields=len(cat["order"]))
        print(f"\nKatalog bidang dipasang di {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
