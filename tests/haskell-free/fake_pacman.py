#!/usr/bin/env python3
"""A stand-in pacman for the haskell-free-tools migration's tests: the few queries and
transactions it uses, against a JSON file ($FAKE_PACMAN_STATE) of local and sync packages.
{"local": {name: {"depends": [...], "provides": [...], "conflicts": [...], "explicit": bool}},
 "sync": {name: {...the same, without "explicit"}}, "busy": bool, "no_marks": bool (-D fails),
 "fail": ["-Qi", "-Qi zettlr", ...] (those queries fail)}
Every transaction is appended to $FAKE_PACMAN_LOG. Nothing here touches a real pacman."""
import json
import os
import sys

STATE = os.environ['FAKE_PACMAN_STATE']
LOG = os.environ['FAKE_PACMAN_LOG']


def load():
    with open(STATE) as f:
        return json.load(f)


def save(s):
    with open(STATE, 'w') as f:
        json.dump(s, f)


def log(line):
    with open(LOG, 'a') as f:
        f.write(line + '\n')


def bare(dep):
    return dep.split('=')[0].split('>')[0].split('<')[0]


def version(v):
    return tuple(int(x) for x in v.split('-')[0].split('.') if x.isdigit())


def meets(have, op, want):
    """pacman's rule: a versioned dependency needs a version (a bare provide doesn't do)."""
    if not op:
        return True
    if have is None:
        return False
    h, w = version(have), version(want)
    return {'>=': h >= w, '<=': h <= w, '>': h > w, '<': h < w, '=': h == w}[op]


def split(dep):
    for op in ('>=', '<=', '=', '>', '<'):
        if op in dep:
            name, want = dep.split(op, 1)
            return name, op, want
    return dep, '', ''


def satisfiers(local, dep):
    d, op, want = split(dep)
    out = set()
    for n, p in local.items():
        if n == d and meets(p.get('version', '1'), op, want):
            out.add(n)
        for prov in p.get('provides', []):
            pn, _, pv = split(prov)
            if pn == d and meets(pv or None, op, want):
                out.add(n)
    return out


def required_by(local, name):
    return sorted(n for n, p in local.items() if any(name in satisfiers(local, d) for d in p.get('depends', [])))


def broken(local):
    return [(n, d) for n, p in local.items() for d in p.get('depends', []) if not satisfiers(local, d)]


def words(label, items):
    items = list(items) or ['None']
    print(f"{label:<16}: " + '  '.join(items[:3]))
    for i in range(3, len(items), 3):           # pacman wraps long fields like this
        print(" " * 18 + '  '.join(items[i:i + 3]))


def info(n, p, rb):
    print(f"Name            : {n}\nVersion         : 1-1")
    words("Provides", p.get('provides', []))
    words("Depends On", p.get('depends', []))
    if rb is not None:
        words("Required By", rb)
        print("Install Reason  : " + ("Explicitly installed" if p['explicit']
                                      else "Installed as a dependency for another package"))
    words("Conflicts With", p.get('conflicts', []))
    print("Description     : a stand-in\n")


def main(argv):
    s = load()
    local = s['local']
    op, args = argv[0], argv[1:]
    if (op + (' ' + args[0] if args and not args[0].startswith('-') else '')) in s.get('fail', []) \
            or op in s.get('fail', []):
        print("error: could not open database (stand-in failure)", file=sys.stderr)
        return 1
    names = [a for a in args if not a.startswith('-') and a != '%n']
    if op == '-Qq':
        if not names:
            print('\n'.join(sorted(local)))
            return 0
        found = sorted(satisfiers(local, names[0]))
        if not found:
            print(f"error: package '{names[0]}' was not found", file=sys.stderr)
            return 1
        print(names[0] if names[0] in found else found[0])
        return 0
    if op == '-Qi':
        for n in (names or sorted(local)):
            if n not in local:
                print(f"error: package '{n}' was not found", file=sys.stderr)
                return 1
            info(n, local[n], required_by(local, n))
        return 0
    if op == '-Si':
        n = names[0]
        if n not in s['sync']:
            return 1
        info(n, s['sync'][n], None)
        return 0
    if op == '-Qqd':
        n = names[0]
        return 0 if n in local and not local[n]['explicit'] else 1
    if op == '-Qdtq':
        for n in sorted(local):
            if not local[n]['explicit'] and not required_by(local, n):
                print(n)
        return 0
    if op == '-Rsp':
        gone = set(names)
        grew = True
        while grew:
            grew = False
            for n in list(gone):
                for d in local[n].get('depends', []):
                    for m in satisfiers(local, d):
                        if m not in gone and not local[m]['explicit'] and set(required_by(local, m)) <= gone:
                            gone.add(m)
                            grew = True
        print('\n'.join(sorted(gone)))
        return 0
    if op in ('-Rp', '-R'):
        rest = {n: p for n, p in local.items() if n not in names}
        if broken(rest):   # pacman's own words (LC_ALL=C)
            print("error: failed to prepare transaction (could not satisfy dependencies)", file=sys.stderr)
            for n, d in broken(rest):
                print(f":: removing {bare(d)} breaks dependency '{d}' required by {n}", file=sys.stderr)
            return 1
        if op == '-R':
            if s.get('busy'):
                print("error: failed to init transaction (unable to lock database)", file=sys.stderr)
                return 1
            if not os.environ.get('FAKE_ROOT'):
                return 1
            s['local'] = rest
            save(s)
            log('-R ' + ' '.join(sorted(names)))
        return 0
    if op == '-S':
        if s.get('busy') or not os.environ.get('FAKE_ROOT'):
            return 1
        new = dict(local)
        for n in names:
            p = dict(s['sync'][n])
            mine = {n} | {bare(x) for x in p.get('provides', [])}
            gone = set()
            for c in p.get('conflicts', []):
                gone |= satisfiers(new, c)
            gone |= {m for m, q in new.items() if mine & {bare(x) for x in q.get('conflicts', [])}}
            for c in sorted(gone):
                if '--ask=4' not in args:   # pacman's default answer to a conflict is no
                    print(f"error: unresolvable package conflicts: {n} and {c}", file=sys.stderr)
                    return 1
                del new[c]
            p['explicit'] = True
            new[n] = p
        if broken(new):
            print(f"error: could not satisfy dependencies: {broken(new)}", file=sys.stderr)
            return 1
        s['local'] = new
        save(s)
        log('-S ' + ' '.join(names))
        return 0
    if op == '-D':
        if s.get('no_marks') or not os.environ.get('FAKE_ROOT'):
            return 1
        for n in names:
            local[n]['explicit'] = False
        save(s)
        log('-D --asdeps ' + ' '.join(names))
        return 0
    print(f"fake pacman: unknown {argv}", file=sys.stderr)
    return 2


sys.exit(main(sys.argv[1:]))
