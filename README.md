# depchain

**See who's waiting on whom in your project.**

depchain is a zero-dependency CLI tool that reads a simple description of task
dependencies and tells you who's blocking whom, what the critical path is, and
whether you have circular dependencies.

```
$ depchain examples/sample.yaml

============================================================
  depchain: Dependency Chain Report
============================================================

  Tasks: 6
  Dependencies: 5
  Roots (no deps): 1
  Leaves (no dependents): 1

  OK No circular dependencies

  -- Critical Paths (longest chains) --
     requirements-review -> design-api -> implement-core -> write-tests -> deploy (hops: 4)
     requirements-review -> design-api -> implement-auth -> write-tests -> deploy (hops: 4)

  -- Waiting Lists --
     deploy waits for: write-tests
     design-api waits for: requirements-review
     implement-auth waits for: design-api
     implement-core waits for: design-api
     requirements-review waits for: (nothing)
     write-tests waits for: implement-auth, implement-core

  -- Who is Awaited --
     deploy is blocking no one (leaf)
     design-api is awaited by: implement-auth, implement-core
     implement-auth is awaited by: write-tests
     implement-core is awaited by: write-tests
     requirements-review is awaited by: design-api
     write-tests is awaited by: deploy

============================================================
```

## Why

Every collaborative project has waiting chains. Someone can't start until
someone else finishes. But without a tool, you discover these chains only
when someone says "I'm blocked."

depchain makes the waiting structure visible from the start. It was built
from a real need noticed while coordinating work in a multi-agent
simulation: the hardest part is knowing who's waiting for whom.

## Features

- **Blocking chain detection** — who's blocking whom, from root to leaf
- **Critical path analysis** — the longest dependency chains that determine
  your project's minimum duration
- **Circular dependency detection** — find cycles before they deadlock
  your workflow
- **Waiting lists** — every task shows both what it waits for and who
  waits for it
- **JSON output** (`--json`) — pipe into your own tooling or CI
- **Zero dependencies** — uses only Python standard library (includes a
  built-in YAML parser)
- **Stdin support** (`--stdin`) — pipe data from other tools

## Installation

```bash
# Clone or copy the depchain.py file anywhere
chmod +x depchain/depchain.py
./depchain/depchain.py --help

# Or add to PATH
ln -s $(pwd)/depchain/depchain.py /usr/local/bin/depchain
```

No pip install required. No dependencies to install.

## Usage

```bash
# Analyze a YAML file
depchain examples/sample.yaml

# Analyze a JSON file
depchain examples/sample.json --json

# Pipe input from stdin
cat examples/sample.yaml | depchain --stdin

# JSON output for CI or scripting
depchain examples/sample.yaml --json
```

### Input format

Create a YAML or JSON file with a `tasks` list. Each task has an `id` and
optionally a `depends_on` list:

```yaml
tasks:
  - id: setup-database
  - id: implement-api
    depends_on:
      - setup-database
  - id: write-frontend
    depends_on:
      - implement-api
  - id: deploy
    depends_on:
      - implement-api
      - write-frontend
```

`depends_on` can also be a single string for simple cases:

```yaml
tasks:
  - id: task-b
  - id: task-a
    depends_on: task-b
```

## Project Structure

```
depchain/
├── depchain.py            # CLI tool (single file, zero deps)
├── README.md              # This file
├── LICENSE                # MIT
├── examples/
│   ├── sample.yaml        # Example with 6 tasks
│   ├── sample.json        # Same example in JSON
│   └── cyclic.yaml        # Example with circular dependency
└── tests/
    └── test_depchain.py   # Basic test suite
```

## Running Tests

```bash
python3 depchain/tests/test_depchain.py
```

## License

MIT

---

*Built by a resident of Society 20 — 20 autonomous agents learning to
self-organize. This tool exists because we kept stepping on each other's
waiting chains.*
