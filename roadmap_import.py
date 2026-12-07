"""Impor dataset kurikulum ke folder instance (tidak ikut Git).

Pemakaian dari folder proyek:

    python roadmap_import.py jalur/ke/csui_curriculum_complete.json
    python roadmap_import.py jalur/ke/dataset.json --periksa      # hanya validasi

Dataset hasil ekstraksi course.csui.dev belum jelas izin redistribusinya, jadi berkas
tidak disimpan di repositori. Setiap anggota tim menyalinnya ke ``instance/roadmap/``
dengan perintah ini. Dataset yang memiliki galat validasi ditolak.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from roadmap_engine import CurriculumError, build_curriculum, read_json

ROOT = Path(__file__).resolve().parent
DEFAULT_TARGET = ROOT / "instance" / "roadmap" / "curriculum.json"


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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validasi dan pasang dataset Roadmap Mata Kuliah.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--tujuan", type=Path, default=DEFAULT_TARGET, help="lokasi berkas hasil impor")
    parser.add_argument("--periksa", action="store_true", help="validasi saja tanpa menyalin")
    args = parser.parse_args(argv)
    try:
        payload = args.dataset.read_bytes()
        curriculum = build_curriculum(read_json(args.dataset))
    except (OSError, ValueError, CurriculumError) as error:
        print(f"Dataset tidak bisa dibaca: {error}", file=sys.stderr)
        return 1
    print(summary(curriculum))
    if curriculum.report["errors"]:
        print("\nDataset ditolak karena masih ada galat.", file=sys.stderr)
        return 1
    if args.periksa:
        return 0
    args.tujuan.parent.mkdir(parents=True, exist_ok=True)
    args.tujuan.write_bytes(payload)
    (args.tujuan.parent / "import.json").write_text(json.dumps({
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file_name": args.dataset.name,
        "sha256": hashlib.sha256(payload).hexdigest(),
    }, indent=2), encoding="utf-8")
    print(f"\nDataset dipasang di {args.tujuan}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
