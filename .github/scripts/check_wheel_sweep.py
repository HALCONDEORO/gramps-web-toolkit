#!/usr/bin/env python3
"""Fail when a package folder of the repo is not wired into pyproject.toml.

check_wheel.sh builds the wheel and runs every tool it installs, but it learns the tool list from
pyproject itself: a package folder missing from pyproject passes that job green without being
checked at all (this happened: a folder without its script entry, dev-mode dir and force-include
lines installed nothing and the wheel job stayed green). This sweep is the other half. Every
folder holding gwt_*.py modules or executable gwt-* launchers must be in dev-mode-dirs, every
module must reach the wheel (force-include, or a hatch packages entry), and every launcher must
have a [project.scripts] entry or a place in gwt_core.cli.TOOLS, or live in the exemption lists
below with the reason. An exemption is a decision; anything else missing fails the job.

Runs on the checkout alone: no wheel is built, so it fails fast and works outside CI too.

  python3 .github/scripts/check_wheel_sweep.py [repo-root]
"""
import os, re, sys

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11 outside CI
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        from pip._vendor import tomli as tomllib

KINSHIP = ('helpers of the gwt-kinship repo launcher, a script without --help whose logic is not in a '
           'module; wiring it means moving that logic first, its own PR')
EXEMPT_DIRS = {
    'spanish-poller': 'a Node tool; the pyproject header says it is not part of the Python distribution',
}
EXEMPT_MODULES = {
    ('kinship', 'gwt_kinship.py'): KINSHIP,
    ('kinship', 'gwt_connections.py'): KINSHIP,
    ('kinship', 'gwt_kinship_gramps.py'): KINSHIP,
}
EXEMPT_LAUNCHERS = {
    ('kinship', 'gwt-kinship'): KINSHIP,
}


def tools_names(root):
    """The tool names gwt_core.cli.TOOLS multiplexes, read from its source (importing it would need
    the repo python)."""
    src = open(os.path.join(root, 'core', 'gwt_core', 'cli.py'), encoding='utf-8').read()
    return set(re.findall(r'^\s+"([a-z0-9-]+)":\s*\("', src, re.M))


def sweep(root):
    with open(os.path.join(root, 'pyproject.toml'), 'rb') as fh:
        pp = tomllib.load(fh)
    wheel = pp['tool']['hatch']['build']['targets']['wheel']
    dev_dirs = set(wheel.get('dev-mode-dirs', []))
    forced = set(wheel.get('force-include', {}))
    pkg_dirs = {p.split('/')[0] for p in wheel.get('packages', [])}
    scripts = set(pp['project']['scripts'])
    tools = tools_names(root)
    gaps, ok = [], []
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if d.startswith('.') or not os.path.isdir(full):
            continue
        files = os.listdir(full)
        mods = sorted(f for f in files if re.fullmatch(r'gwt_.*\.py', f))
        launchers = sorted(f for f in files if re.fullmatch(r'gwt-[a-z0-9-]+', f)
                           and os.access(os.path.join(full, f), os.X_OK))
        if not mods and not launchers:
            continue
        if d in EXEMPT_DIRS:
            ok.append('%-16s exempt: %s' % (d, EXEMPT_DIRS[d]))
            continue
        if d not in dev_dirs and d not in pkg_dirs:
            gaps.append('%s: not in dev-mode-dirs (nor a hatch packages entry)' % d)
        for m in mods:
            if d in pkg_dirs or ('%s/%s' % (d, m)) in forced or (d, m) in EXEMPT_MODULES:
                continue
            gaps.append('%s/%s: not force-included into the wheel' % (d, m))
        for l in launchers:
            if l in scripts or l[len('gwt-'):] in tools or (d, l) in EXEMPT_LAUNCHERS:
                continue
            gaps.append('%s/%s: no [project.scripts] entry and not in gwt_core.cli.TOOLS' % (d, l))
        ok.append('%-16s wired (%d modules, %d launchers)' % (d, len(mods), len(launchers)))
    return gaps, ok


def main(argv):
    root = os.path.realpath(argv[1] if len(argv) > 1 else
                            os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
    gaps, ok = sweep(root)
    for line in ok:
        print('ok   ' + line)
    for g in gaps:
        print('GAP  ' + g)
    if gaps:
        sys.exit('check_wheel_sweep: %d gap(s): wire the folder into pyproject.toml or exempt it with the reason' % len(gaps))
    print('ok   every package folder of the repo is wired into pyproject.toml (or exempt with a reason)')


if __name__ == '__main__':
    main(sys.argv)
