#!/usr/bin/env python3
"""depchain - Dependency chain analyzer for task coordination.

A zero-dependency CLI tool that reads task dependency descriptions
(YAML or JSON) and outputs blocking chains, critical paths, waiting
lists, and circular dependency detection.
"""

import argparse
import json
import re
import sys


def _parse_yaml(text):
    """Parse a minimal YAML subset. Handles mappings, sequences,
    and nested list-of-mappings used by depchain's input format."""
    lines = text.split('\n')
    # Normalize: strip trailing whitespace, skip blanks/comments
    normalized = []
    for line in lines:
        s = line.rstrip()
        stripped = s.strip()
        if not stripped or stripped.startswith('#'):
            continue
        normalized.append(s)

    # Build a tree structure using indentation
    # Each node: {type: 'map'|'seq'|'scalar', value: ..., children: [...]}
    root = {'type': 'map', 'value': {}, 'children': []}
    stack = [(0, root)]

    for line in normalized:
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()

        # Pop stack to correct indentation level
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()

        # Determine if this is a sequence item or a mapping
        if stripped.startswith('- '):
            content = stripped[2:]
            # This is a sequence item
            parent_indent, parent = stack[-1]
            # Ensure parent has a list
            if parent['type'] == 'list_holder':
                pass  # continue adding
            else:
                # Convert parent value to a list
                parent['type'] = 'list_holder'
                parent['value'] = []

            # Check if content is a mapping (contains ': ' or ends with ':')
            if ': ' in content or content.endswith(':'):
                # This is a mapping item in a sequence
                item = {'type': 'map', 'value': {}, 'children': []}
                parent['value'].append(item)
                # Parse the first key:value from this line
                if ': ' in content:
                    colon = content.index(': ')
                    k = content[:colon].rstrip()
                    v = _parse_scalar(content[colon+2:])
                    item['value'][k] = v
                elif content.endswith(':'):
                    k = content[:-1].rstrip()
                    item['value'][k] = None
                    item['_pending_key'] = k
                stack.append((indent, item))
            else:
                # Scalar sequence item
                parent['value'].append(_parse_scalar(content))
                stack.append((indent, {'type': 'scalar', 'value': content}))

        elif ': ' in stripped or stripped.endswith(':'):
            # This is a mapping key:value
            if ': ' in stripped:
                colon = stripped.index(': ')
                key = stripped[:colon].rstrip()
                val_str = stripped[colon+2:].strip()
                val = _parse_scalar(val_str) if val_str else None
            else:
                key = stripped[:-1].rstrip()
                val = None

            parent_indent, parent = stack[-1]
            if parent['type'] == 'map':
                parent['value'][key] = val if val is not None else {}
                if val is None:
                    # Create a child context for this key
                    child = {'type': 'map', 'value': {}, 'children': [],
                             '_pending_key': key}
                    parent['children'].append(child)
                    stack.append((indent, child))
            elif parent['type'] == 'list_holder':
                if parent['value'] and isinstance(parent['value'][-1], dict):
                    parent['value'][-1][key] = val if val is not None else {}
                    if val is None:
                        stack.append((indent, {'type': 'map', 'value':
                            parent['value'][-1], '_pending_key': key}))

    # Convert tree to plain dict
    def _to_python(node):
        if node['type'] == 'scalar':
            return _parse_scalar(node['value'])
        elif node['type'] == 'map':
            result = {}
            for k, v in node['value'].items():
                if v == {} or v is None:
                    # Check if there's a child with more info
                    child_val = None
                    for c in node.get('children', []):
                        if c.get('_pending_key') == k:
                            child_val = _to_python(c)
                            break
                    result[k] = child_val if child_val is not None else {}
                else:
                    result[k] = v
            return result
        elif node['type'] == 'list_holder':
            result = []
            for item in node['value']:
                if isinstance(item, dict) and 'type' in item:
                    result.append(_to_python(item))
                else:
                    result.append(item)
            return result
        return node['value']

    return _to_python(root)


def _parse_scalar(val):
    val = val.strip()
    if val == 'null' or val == '~':
        return None
    if val == 'true':
        return True
    if val == 'false':
        return False
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    if (val.startswith('"') and val.endswith('"')) or \
       (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    return val


class DepGraph:
    """Directed dependency graph with analysis methods."""

    def __init__(self, tasks):
        self.tasks = {}
        self.dependencies = {}
        self.dependents = {}
        self._build(tasks)

    def _build(self, tasks):
        for t in tasks:
            tid = t.get('id', '')
            self.tasks[tid] = t
            deps = t.get('depends_on', []) or t.get('dependencies', [])
            if isinstance(deps, str):
                deps = [deps]
            self.dependencies[tid] = []
            for d in deps:
                if isinstance(d, dict):
                    dep_id = d.get('id', str(d))
                    dep_type = d.get('type', 'blocks')
                else:
                    dep_id = str(d)
                    dep_type = 'blocks'
                self.dependencies[tid].append((dep_id, dep_type))
                if dep_id not in self.dependents:
                    self.dependents[dep_id] = []
                self.dependents[dep_id].append(tid)
        for tid in self.tasks:
            if tid not in self.dependents:
                self.dependents[tid] = []
            if tid not in self.dependencies:
                self.dependencies[tid] = []

    def roots(self):
        """Tasks with no dependencies."""
        return sorted(t for t in self.tasks if not self.dependencies[t])

    def leaves(self):
        """Tasks that nothing depends on."""
        return sorted(t for t in self.tasks if not self.dependents[t])

    def circular_dependencies(self):
        """Detect cycles using DFS three-color algorithm."""
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {t: WHITE for t in self.tasks}
        cycles = []

        def dfs(node, path):
            color[node] = GRAY
            path.append(node)
            for dep_id, _ in self.dependencies[node]:
                if dep_id not in color:
                    continue
                if color[dep_id] == GRAY:
                    idx = path.index(dep_id)
                    cycles.append(path[idx:] + [dep_id])
                elif color[dep_id] == WHITE:
                    dfs(dep_id, path)
            path.pop()
            color[node] = BLACK

        for t in self.tasks:
            if color[t] == WHITE:
                dfs(t, [])
        return cycles

    def critical_paths(self):
        """Find longest dependency chains from root to leaf."""
        memo = {}

        def longest_path(node):
            if node in memo:
                return memo[node]
            if not self.dependents[node]:
                memo[node] = ([node], 0)
                return memo[node]
            best_path, best_len = [], -1
            for dep in self.dependents[node]:
                p, l = longest_path(dep)
                if l > best_len:
                    best_path, best_len = p, l
            memo[node] = ([node] + best_path, best_len + 1)
            return memo[node]

        result = []
        seen = set()
        for r in self.roots():
            p, l = longest_path(r)
            key = ' -> '.join(p)
            if key not in seen:
                seen.add(key)
                result.append((p, l))
        result.sort(key=lambda x: -x[1])
        return result

    def waiting_list(self, task_id):
        return [d for d, _ in self.dependencies.get(task_id, [])]


def _text_report(graph):
    lines = []
    lines.append('=' * 60)
    lines.append('  depchain: Dependency Chain Report')
    lines.append('=' * 60)
    lines.append('')

    n_tasks = len(graph.tasks)
    n_deps = sum(len(d) for d in graph.dependencies.values())
    lines.append('  Tasks: %d' % n_tasks)
    lines.append('  Dependencies: %d' % n_deps)
    if n_tasks > 0:
        lines.append('  Roots (no deps): %d' % len(graph.roots()))
        lines.append('  Leaves (no dependents): %d' % len(graph.leaves()))
    lines.append('')

    cycles = graph.circular_dependencies()
    if cycles:
        lines.append('  !! CIRCULAR DEPENDENCIES DETECTED')
        for c in cycles:
            lines.append('     ' + ' -> '.join(c))
        lines.append('')
    else:
        lines.append('  OK No circular dependencies')
        lines.append('')

    if n_tasks > 0:
        lines.append('  -- Critical Paths (longest chains) --')
        cps = graph.critical_paths()
        for path, length in cps[:5]:
            lines.append('     ' + ' -> '.join(path) + ' (hops: %d)' % length)
        lines.append('')

    if n_tasks > 0:
        lines.append('  -- Waiting Lists --')
        for tid in sorted(graph.tasks):
            waits = graph.waiting_list(tid)
            if waits:
                lines.append('     %s waits for: %s' % (tid, ', '.join(waits)))
            else:
                lines.append('     %s waits for: (nothing)' % tid)
        lines.append('')

        lines.append('  -- Who is Awaited --')
        for tid in sorted(graph.tasks):
            awaited_by = graph.dependents.get(tid, [])
            if awaited_by:
                lines.append('     %s is awaited by: %s' % (tid, ', '.join(awaited_by)))
            else:
                lines.append('     %s is blocking no one (leaf)' % tid)
        lines.append('')

    lines.append('=' * 60)
    return '\n'.join(lines)


def _json_report(graph):
    cycles = graph.circular_dependencies()
    cps = graph.critical_paths()
    report = {
        'summary': {
            'tasks': len(graph.tasks),
            'dependencies': sum(len(d) for d in graph.dependencies.values()),
            'roots': len(graph.roots()),
            'leaves': len(graph.leaves()),
            'has_cycles': len(cycles) > 0,
        },
        'cycles': [' -> '.join(c) for c in cycles],
        'critical_paths': [
            {'path': ' -> '.join(p), 'hops': l} for p, l in cps
        ],
        'waiting': {
            tid: {
                'waits_for': graph.waiting_list(tid),
                'awaited_by': graph.dependents.get(tid, []),
            }
            for tid in sorted(graph.tasks)
        },
    }
    return json.dumps(report, indent=2)


def load_data(path):
    with open(path) as f:
        text = f.read()
    text = text.strip()
    if not text:
        return {}
    if text.startswith('{') or text.startswith('['):
        return json.loads(text)
    return _parse_yaml(text)


def load_data_stdin():
    text = sys.stdin.read().strip()
    if not text:
        return {}
    if text.startswith('{') or text.startswith('['):
        return json.loads(text)
    return _parse_yaml(text)


def main():
    parser = argparse.ArgumentParser(
        description='Dependency chain analyzer for task coordination.')
    parser.add_argument('file', nargs='?',
                        help='Input file (.yaml, .yml, or .json)')
    parser.add_argument('--json', action='store_true',
                        help='Output as JSON')
    parser.add_argument('--stdin', action='store_true',
                        help='Read from stdin instead of file')
    args = parser.parse_args()

    if args.stdin or (not args.file and not sys.stdin.isatty()):
        data = load_data_stdin()
    elif args.file:
        data = load_data(args.file)
    else:
        parser.print_help()
        sys.exit(1)

    tasks = data.get('tasks', [])
    if isinstance(tasks, dict):
        tasks = [{'id': k, 'depends_on': v} for k, v in tasks.items()]
    if not tasks:
        print('No tasks found in input.')
        sys.exit(0)

    graph = DepGraph(tasks)
    output = _json_report(graph) if args.json else _text_report(graph)
    print(output)


if __name__ == '__main__':
    main()
