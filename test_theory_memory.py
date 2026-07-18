from __future__ import annotations

import json
import unittest
from pathlib import Path

import atlas
import theory_memory as tm


ROOT = Path(__file__).resolve().parent


def load_json(name: str) -> dict[str, object] | list[object]:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class GrammarTests(unittest.TestCase):
    def test_version_and_vocabulary(self) -> None:
        self.assertEqual(tm.__version__, "2.5.0")
        self.assertEqual(len(tm.ATOM_SPECS), 58)
        self.assertEqual(len(tm.ATOM_BY_ID), 58)

    def test_typed_atom_evaluation(self) -> None:
        profile = dict(atlas.operation_profile(atlas.DISTINGUISHED_SEED_CODE))
        profile["orbit_size"] = len(atlas.orbit_codes(atlas.DISTINGUISHED_SEED_CODE))
        profile["stabilizer_size"] = len(atlas.stabilizer(atlas.DISTINGUISHED_SEED_CODE))
        self.assertTrue(tm.ATOM_BY_ID["functionally_complete"].evaluate(profile))
        self.assertTrue(tm.ATOM_BY_ID["unary_clone_size_ge_27"].evaluate(profile))
        self.assertTrue(tm.ATOM_BY_ID["orbit_size_eq_6"].evaluate(profile))
        self.assertFalse(tm.ATOM_BY_ID["stabilizer_size_eq_6"].evaluate(profile))


class TheoryMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.memory = load_json("RESULT_THEOREM_MEMORY.json")
        cls.summary = load_json("RESULT_MEMORY_SUMMARY.json")
        cls.audit = load_json("RESULT_MEMORY_AUDIT.json")
        cls.counterexamples = load_json("RESULT_COUNTEREXAMPLE_INDEX.json")
        cls.laws = load_json("RESULT_STRUCTURAL_LAWS.json")

    def test_extensional_compression(self) -> None:
        self.assertEqual(self.memory["raw_atom_count"], 58)
        self.assertEqual(self.memory["extensional_atom_count"], 43)
        aliases = self.memory["canonical_alias_map"]
        self.assertEqual(aliases["functionally_complete"], "full_unary_clone")
        self.assertEqual(aliases["orbit_size_eq_6"], "rigid")
        self.assertEqual(aliases["stabilizer_size_eq_1"], "rigid")
        self.assertEqual(aliases["semigroup"], "associative")

    def test_atomic_implication_poset(self) -> None:
        self.assertEqual(self.memory["atomic_implication_count"], 196)
        self.assertEqual(self.memory["atomic_cover_count"], 79)
        covers = {
            (tuple(row["premises"]), row["target"])
            for row in self.memory["atomic_transitive_reduction"]
        }
        self.assertIn((("full_unary_clone",), "simple"), covers)
        self.assertIn((("has_two_state_term_retraction",), "rigid"), covers)

    def test_minimal_rule_census(self) -> None:
        self.assertEqual(self.memory["minimal_rule_count"], 1204)
        self.assertEqual(
            self.memory["minimal_rule_width_distribution"],
            {"1": 172, "2": 576, "3": 456},
        )

    def test_exact_rule_examples(self) -> None:
        rules = {
            (tuple(row["premises"]), row["target"], row["support"])
            for row in self.memory["minimal_rules"]
        }
        self.assertIn((("simple", "unary_clone_size_ge_15"), "full_unary_clone", 3774), rules)
        self.assertIn((("associative", "quasigroup"), "group", 3), rules)
        self.assertIn((("associative", "commutative", "idempotent"), "semilattice", 9), rules)

    def test_counterexample_trace(self) -> None:
        found = None
        with (ROOT / "RESULT_TRAINING_TRACES.jsonl").open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                if row["premises"] == ["commutative"] and row["target"] == "associative":
                    found = row
                    break
        self.assertIsNotNone(found)
        self.assertFalse(found["valid"])
        code = int(found["minimal_counterexample_code"])
        profile = atlas.operation_profile(code)
        self.assertTrue(profile["commutative"])
        self.assertFalse(profile["associative"])

    def test_training_trace_census(self) -> None:
        labels = {"theorem": 0, "counterexample": 0}
        count = 0
        with (ROOT / "RESULT_TRAINING_TRACES.jsonl").open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                count += 1
                labels[row["training_label"]] += 1
        self.assertEqual(count, 39285)
        self.assertEqual(labels, {"theorem": 4348, "counterexample": 34937})

    def test_counterexample_index(self) -> None:
        self.assertEqual(len(self.counterexamples), 141)
        indexed_ids = {
            statement_id
            for row in self.counterexamples
            for statement_id in row["statement_ids"]
        }
        self.assertEqual(len(indexed_ids), 20546)

    def test_structural_laws(self) -> None:
        self.assertTrue(self.laws["passed"])
        self.assertEqual(self.laws["law_count"], 6)
        self.assertEqual(self.laws["passed_count"], 6)

    def test_memory_audit(self) -> None:
        self.assertTrue(self.audit["passed"])
        self.assertTrue(self.audit["deep"])
        self.assertEqual(self.audit["check_count"], 17)

    def test_summary_census(self) -> None:
        self.assertEqual(self.summary["training_trace_count"], 39285)
        self.assertEqual(self.summary["minimal_rule_count"], 1204)
        self.assertEqual(self.summary["extensional_atom_count"], 43)


if __name__ == "__main__":
    unittest.main()
