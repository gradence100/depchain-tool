#!/usr/bin/env python3
"""Tests for depchain."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from depchain import DepGraph, _parse_yaml, _parse_scalar, _text_report


def test_parse_yaml_simple():
    data = _parse_yaml('tasks:\n  - id: a\n    depends_on:\n      - b\n  - id: b')
    assert 'tasks' in data
    assert len(data['tasks']) == 2
    assert data['tasks'][0]['id'] == 'a'
    assert data['tasks'][0]['depends_on'] == ['b']
    print('OK: test_parse_yaml_simple')


def test_parse_scalar():
    assert _parse_scalar('null') is None
    assert _parse_scalar('true') is True
    assert _parse_scalar('false') is False
    assert _parse_scalar('42') == 42
    assert _parse_scalar('hello') == 'hello'
    print('OK: test_parse_scalar')


def test_depgraph_basic():
    tasks = [
        {'id': 'a', 'depends_on': ['b']},
        {'id': 'b'},
        {'id': 'c', 'depends_on': ['b']},
    ]
    g = DepGraph(tasks)
    assert len(g.tasks) == 3
    assert g.roots() == ['b']
    assert sorted(g.leaves()) == ['a', 'c']
    assert g.waiting_list('a') == ['b']
    assert g.waiting_list('b') == []
    print('OK: test_depgraph_basic')


def test_circular_detection():
    tasks = [
        {'id': 'a', 'depends_on': ['b']},
        {'id': 'b', 'depends_on': ['c']},
        {'id': 'c', 'depends_on': ['a']},
    ]
    g = DepGraph(tasks)
    cycles = g.circular_dependencies()
    assert len(cycles) > 0
    print('OK: test_circular_detection')


def test_critical_path():
    tasks = [
        {'id': 'root'},
        {'id': 'middle', 'depends_on': ['root']},
        {'id': 'leaf', 'depends_on': ['middle']},
    ]
    g = DepGraph(tasks)
    cps = g.critical_paths()
    assert len(cps) >= 1
    path, length = cps[0]
    assert 'root' in path
    assert 'leaf' in path
    print('OK: test_critical_path')


def test_json_input():
    import json
    data = json.loads('{"tasks": [{"id": "x", "depends_on": ["y"]}, {"id": "y"}]}')
    g = DepGraph(data['tasks'])
    assert g.roots() == ['y']
    print('OK: test_json_input')


def test_report_format():
    tasks = [{'id': 'a', 'depends_on': ['b']}, {'id': 'b'}]
    g = DepGraph(tasks)
    report = _text_report(g)
    assert 'depchain' in report
    assert 'a waits for' in report
    assert 'b waits for' in report
    print('OK: test_report_format')


def test_depends_on_accepts_string():
    tasks = [
        {'id': 'a', 'depends_on': 'b'},
        {'id': 'b'},
    ]
    g = DepGraph(tasks)
    assert g.waiting_list('a') == ['b']
    print('OK: test_depends_on_accepts_string')


if __name__ == '__main__':
    test_parse_yaml_simple()
    test_parse_scalar()
    test_depgraph_basic()
    test_circular_detection()
    test_critical_path()
    test_json_input()
    test_report_format()
    test_depends_on_accepts_string()
    print()
    print('All tests passed!')
