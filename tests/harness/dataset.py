"""
Harness Eval Dataset Loader & Schema Validator (TASK-052).

Loads and validates test cases from `tests/harness/datasets/*.jsonl`.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


DATASETS_DIR = Path(__file__).resolve().parent / "datasets"


@dataclass
class EvalTestCase:
    """A single evaluation benchmark test case."""
    id: str
    input: str
    expected_route: str
    expected_tool: Optional[str]
    expected_args: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvalTestCase":
        return cls(
            id=data["id"],
            input=data["input"],
            expected_route=data["expected_route"],
            expected_tool=data.get("expected_tool"),
            expected_args=data.get("expected_args", {}),
            tags=data.get("tags", []),
            metadata={k: v for k, v in data.items() if k not in {
                "id", "input", "expected_route", "expected_tool", "expected_args", "tags"
            }},
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "input": self.input,
            "expected_route": self.expected_route,
            "expected_tool": self.expected_tool,
            "expected_args": self.expected_args,
            "tags": self.tags,
            **self.metadata,
        }


def load_dataset_file(file_path: Path) -> List[EvalTestCase]:
    """Load eval test cases from a single JSONL file."""
    cases: List[EvalTestCase] = []
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                raw_json = json.loads(line)
                case = EvalTestCase.from_dict(raw_json)
                cases.append(case)
            except Exception as e:
                raise ValueError(f"Error parsing {file_path.name}:{line_no} - {e}") from e
    return cases


def load_all_eval_cases(datasets_dir: Optional[Path] = None) -> List[EvalTestCase]:
    """Load all eval test cases across all dataset files."""
    base_dir = datasets_dir or DATASETS_DIR
    all_cases: List[EvalTestCase] = []
    for file_path in sorted(base_dir.glob("*.jsonl")):
        all_cases.extend(load_dataset_file(file_path))
    return all_cases


def get_cases_by_tag(tag: str, datasets_dir: Optional[Path] = None) -> List[EvalTestCase]:
    """Retrieve test cases matching a specific tag (e.g. 'benchmark', 'policy_tier4')."""
    cases = load_all_eval_cases(datasets_dir)
    return [c for c in cases if tag in c.tags]


def get_benchmark_cases(datasets_dir: Optional[Path] = None) -> List[EvalTestCase]:
    """Retrieve all 11 canonical benchmark test cases."""
    return get_cases_by_tag("benchmark", datasets_dir)
