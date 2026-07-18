"""Build the frozen seed-to-univalent-completion reports in an isolated process."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ontogenesis import (
    audit,
    demo_report,
    finite_cyclic_cover,
    local_system_examples,
    ontogenesis_tower,
    seed_certificate,
    self_indexed_world,
    self_indexing_nerve,
    self_indexing_universal_cover,
    sphere_tower,
    univalent_completion_certificate,
)


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build(output_dir: Path, *, deep_audit: bool = False, maximum_sphere_dimension: int = 8) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "RESULT_SEED.json", seed_certificate())
    write_json(output_dir / "RESULT_FIRST_WORLD.json", self_indexed_world())
    write_json(output_dir / "RESULT_NERVE.json", self_indexing_nerve())
    write_json(output_dir / "RESULT_COVER.json", self_indexing_universal_cover())
    write_json(output_dir / "RESULT_LOCAL_SYSTEMS.json", local_system_examples())
    cyclic_covers = {
        str(sheets): finite_cyclic_cover(sheets, ((0, -1), (1, 0)))
        for sheets in (1, 2, 3, 4)
    }
    write_json(output_dir / "RESULT_CYCLIC_COVERS.json", cyclic_covers)
    write_json(output_dir / "RESULT_SPHERES.json", sphere_tower(maximum_sphere_dimension))
    write_json(output_dir / "RESULT_COMPLETION.json", univalent_completion_certificate())
    write_json(output_dir / "RESULT_TOWER.json", ontogenesis_tower(maximum_sphere_dimension))
    write_json(output_dir / "RESULT_SUMMARY.json", demo_report())
    audit_report = audit(deep_audit)
    write_json(output_dir / "RESULT_AUDIT.json", audit_report)
    return {"audit": audit_report}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", nargs="?")
    parser.add_argument("--output-dir", type=Path, default=Path("."))
    parser.add_argument("--deep-audit", action="store_true")
    parser.add_argument("--max-sphere-dimension", type=int, default=8)
    args = parser.parse_args()
    result = build(
        args.output_dir,
        deep_audit=args.deep_audit,
        maximum_sphere_dimension=args.max_sphere_dimension,
    )
    print(json.dumps({"output_dir": str(args.output_dir), "passed": result["audit"]["passed"]}, indent=2))
    return 0 if result["audit"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
