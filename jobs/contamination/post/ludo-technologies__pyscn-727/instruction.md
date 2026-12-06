[BUG][auto] cbo-breakdown-collapses-to-import: CBO dependency-kind breakdown counters are always zero because the import check short-circuits

## Description

`CBOMetrics` exposes a breakdown of *how* a class couples to each dependency:
`InheritanceDependencies`, `TypeHintDependencies`, `InstantiationDependencies`,
`AttributeAccessDependencies`, and `ImportDependencies`. In practice the first
four are effectively always `0` and the entire `CouplingCount` is attributed to
`ImportDependencies`, because any dependency reached through an imported name is
bucketed as an import and its actual `kind` is discarded.

Root cause is the early `return` in `addDependency`
(`internal/analyzer/cbo.go:1064-1069`):

```go
dependencies.all[className] = true

if a.isImportedDependency(className) {
    dependencies.imports[className] = true
    return                       // <-- kind is dropped here
}

switch kind {
case dependencyKindInheritance:
    dependencies.inheritance[className] = true
case dependencyKindTypeHint:
    dependencies.typeHints[className] = true
case dependencyKindInstantiation:
    dependencies.instantiations[className] = true
case dependencyKindAttributeAccess:
    dependencies.attributeAccesses[className] = true
case dependencyKindImport:
    dependencies.imports[className] = true
}
```

The import check wins over every other category. Since cross-module coupling in
Python essentially always arrives via an import, and same-file top-level peers
are already dropped as internal (#637), the four non-import counters are
unreachable for realistic code. The breakdown carries no information beyond the
flat `DependentClasses` list.

These fields are user-visible in all three formatters — JSON, the text report
(`service/cbo_formatter.go:187-200`), and the CSV columns
(`service/cbo_formatter.go:253-257`).

## Repro

```python
# base.py
class Base:
    pass


class Helper:
    pass
```

```python
# child.py
from base import Base, Helper


class Child(Base):
    def __init__(self) -> None:
        self.helper = Helper()

    def make(self) -> Helper:
        return Helper()
```

```bash
pyscn analyze --json --no-open --select cbo .
```

## Expected

`Child` inherits `Base` and instantiates `Helper` twice, so roughly:

```
InheritanceDependencies:   1     (Base)
InstantiationDependencies: 1     (Helper)
TypeHintDependencies:      1     (Helper, as the return annotation)
```

## Actual

```json
{
  "Name": "Child",
  "FilePath": "child.py",
  "StartLine": 4,
  "EndLine": 9,
  "Metrics": {
    "CouplingCount": 2,
    "InheritanceDependencies": 0,
    "TypeHintDependencies": 0,
    "InstantiationDependencies": 0,
    "AttributeAccessDependencies": 0,
    "ImportDependencies": 2,
    "DependentClasses": ["Base", "Helper"]
  },
  "RiskLevel": "low",
  "IsAbstract": false,
  "BaseClasses": ["Base"]
}
```

`InheritanceDependencies` is `0` even though `BaseClasses` in the very same
record lists `Base`. The two fields directly contradict each other.

## Real-world confirmation

All 18 classes in `jodal/pykka` show the identical shape — every non-import
counter `0`, `ImportDependencies == CouplingCount`. Two representative records
straight from the analyze JSON:

```json
{
  "Name": "ThreadingActor",
  "FilePath": "src/pykka/_threading.py",
  "StartLine": 122,
  "Metrics": {
    "CouplingCount": 3,
    "InheritanceDependencies": 0,
    "TypeHintDependencies": 0,
    "InstantiationDependencies": 0,
    "AttributeAccessDependencies": 0,
    "ImportDependencies": 3,
    "DependentClasses": ["Actor", "queue.Queue", "threading.Thread"]
  },
  "BaseClasses": ["Actor"]
}
```

`class ThreadingActor(Actor):` is the only reference to `Actor` in that class
body — no type hint, no instantiation, no attribute access. It is an unambiguous
base-class reference, reported as an import dependency.

```json
{
  "Name": "Actor",
  "FilePath": "src/pykka/_actor.py",
  "StartLine": 36,
  "EndLine": 397,
  "Metrics": {
    "CouplingCount": 5,
    "InheritanceDependencies": 0,
    "TypeHintDependencies": 0,
    "InstantiationDependencies": 0,
    "AttributeAccessDependencies": 0,
    "ImportDependencies": 5,
    "DependentClasses": [
      "ActorDeadError", "ActorRef", "ActorRegistry",
      "messages._ActorStop", "threading.Event"
    ]
  },
  "BaseClasses": ["abc.ABC"]
}
```

`ActorRef` is instantiated (`self._actor_ref = ActorRef(self)`,
`src/pykka/_actor.py:218`) yet `InstantiationDependencies` is `0`.

## Note on the existing tests

`internal/analyzer/cbo_test.go` currently asserts these counters are `0` in many
places (lines 517, 529, 536, 543-544, 553, 599, 630, 661, 817-818, 1027, 1571,
1608, 1714), so the always-zero behavior is baked into the suite. Only
`app/cbo_usecase_test.go:114-117` uses non-zero values, and that is a
hand-constructed fixture that never goes through the analyzer. Fixing this needs
those assertions revisited.

One design question to settle first: whether a dependency should be counted in
both its `kind` bucket and the `imports` bucket (buckets then overlap and no
longer sum to `CouplingCount`), or whether `kind` should simply win over the
import check.

## Priority: P2

Per the rubric, a visible but bounded inaccuracy — fields internally inconsistent
while the gist is right. The headline `CouplingCount` and `DependentClasses` are
correct; only the categorization breakdown is wrong. Same shape as #643
(`CouplingBetweenObjects` always null), which was filed P2.

## Found via

The FP-audit skill in repo `jodal/pykka@0a7276126232462d8fb29372c1c418961c77288e`,
pyscn version `v1.29.0` (commit `81b7ec0`).
