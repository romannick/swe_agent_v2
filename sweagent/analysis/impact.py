from pathlib import Path

def changed_files_from_diff(diff: str):
    files = []
    for line in diff.splitlines():
        if line.startswith('+++ b/'):
            path = line.removeprefix('+++ b/')
            if path != '/dev/null':
                files.append(path)
    return sorted(set(files))

def impact_for_repo(index, changed_files: list[str]):
    changed = set(changed_files)
    affected = set()
    for edge in index.graph.get('edges', []):
        if edge.get('to') in changed:
            affected.add(edge.get('from'))
    related_tests = []
    for changed_file in changed_files:
        stem = Path(changed_file).stem.lower().replace('test', '')
        for candidate in index.tree:
            if 'test' in candidate.lower() and stem in Path(candidate).stem.lower():
                related_tests.append(candidate)
    return {'changed_files': sorted(changed), 'affected_files': sorted(affected), 'related_tests': sorted(set(related_tests))}
