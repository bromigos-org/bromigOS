//! The app bundle's lazygit settings (`apps/lazygit/config.yml`), which
//! `bromigos apps setup` copies to `~/.config/lazygit/config.yml` once. lazygit migrates a
//! config that uses an old key name: it prints "must be migrated" and rewrites the file
//! on first start. The shipped copy must use no such key, so the person's file stays as
//! it was seeded.
//!
//! `migrations` below is a stand-in for lazygit's migrations: each rule mirrors one step of
//! `computeMigratedConfig` in lazygit v0.68.0, the version Arch Linux ships
//! (`pkg/config/app_config.go`), with the value shape that step acts on. It reads the file
//! with a real YAML parser (yaml-rust2), so a key written with quotes or escapes is its
//! decoded name, as lazygit's yaml.v3 sees it, and it refuses what it cannot read the way
//! lazygit does rather than call it kept. `apps_lazygit/`,
//! beside this file, holds files real lazygit v0.68.0 was given and `verdicts.txt`, what
//! it did with each, including files it keeps although they name an old key; the
//! stand-in must agree with every verdict. `shipped.yml` there is the shipped file as real
//! lazygit kept it, and the shipped file must be that file byte for byte, so a change to
//! the shipped file needs a new recording. `lazygit_itself_keeps_the_shipped_file` runs a
//! real lazygit (`$LAZYGIT`, else `lazygit` on PATH) only when asked for with `--ignored`.

use std::path::{Path, PathBuf};
use std::process::Command;

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

fn shipped() -> String {
    std::fs::read_to_string(repo().join("apps/lazygit/config.yml")).unwrap()
}

/// Key paths lazygit v0.68.0 renames or moves whatever their value: `pathsToReplace` and
/// `pathsToMove` in `computeMigratedConfig` (`pkg/config/app_config.go`, lines 313-359 at
/// v0.68.0), plus `migrateAllBranchesLogCmd` (line 534), which acts on any value.
const MOVED: [&str; 12] = [
    "gui.skipUnstageLineWarning",
    "keybinding.universal.executeCustomCommand",
    "keybinding.universal.cyclePagers",
    "keybinding.universal.cyclePagersReverse",
    "gui.windowSize",
    "gui.wrapLinesInStagingView",
    "gui.useHunkModeInStagingView",
    "keybinding.files.openMergeTool",
    "keybinding.worktrees.viewWorktreeOptions",
    "gui.authorColors",
    "gui.branchColorPatterns",
    "git.allBranchesLogCmd",
];

/// Keys in a custom command lazygit v0.68.0 folds into `output`
/// (`changeCustomCommandStreamAndOutputToOutputEnum`, line 481).
const CUSTOM_COMMAND_KEYS: [&str; 3] = ["subprocess", "stream", "showOutput"];

/// A YAML node as lazygit's `yaml.Node` tree holds it (gopkg.in/yaml.v3, which
/// `computeMigratedConfig` parses the file with). Read with a real YAML parser, so a key is
/// its decoded text however it is written (`"paging"` and `'paging'` are `paging`),
/// and every block and flow form lazygit reads (an indentless list, `{a: b}`) is read
/// the same way.
#[derive(Debug)]
enum Node {
    /// Its pairs in file order: lazygit's `LookupKey` takes the first of a repeated key.
    Map(Vec<(String, Node)>),
    Seq(Vec<Node>),
    /// The decoded text, and whether it was written plain (unquoted, no block style):
    /// only a plain scalar can resolve to anything but a string in yaml.v3.
    Scalar(String, bool),
}

impl Node {
    /// `!!null` as yaml.v3 resolves it: a plain "", "~", "null", "Null" or "NULL".
    fn is_null(&self) -> bool {
        matches!(self, Node::Scalar(v, true) if ["", "~", "null", "Null", "NULL"].contains(&v.as_str()))
    }
}

/// The events of `text`, or why the stand-in will not read it.
fn events(text: &str) -> Result<Vec<yaml_rust2::Event>, String> {
    struct Sink(Vec<yaml_rust2::Event>);
    impl yaml_rust2::parser::EventReceiver for Sink {
        fn on_event(&mut self, ev: yaml_rust2::Event) {
            self.0.push(ev);
        }
    }
    let mut sink = Sink(Vec::new());
    yaml_rust2::parser::Parser::new_from_str(text)
        .load(&mut sink, true)
        .map_err(|e| format!("not YAML the stand-in can read: {e}"))?;
    Ok(sink.0)
}

/// The first document of `text` as a tree; `Ok(None)` for an empty file. What the stand-in
/// cannot read the way lazygit does is refused, never read as kept: an alias (lazygit's
/// `Walk` fails on one), an explicit tag, a key that is not a plain or quoted scalar, and a
/// second document.
fn tree(text: &str) -> Result<Option<Node>, String> {
    use yaml_rust2::Event;
    use yaml_rust2::scanner::TScalarStyle;
    fn node(evs: &mut std::slice::Iter<Event>) -> Result<Node, String> {
        match evs.next() {
            Some(Event::Scalar(v, style, _, None)) => {
                Ok(Node::Scalar(v.clone(), *style == TScalarStyle::Plain))
            }
            Some(Event::SequenceStart(_, None)) => {
                let mut items = Vec::new();
                while !matches!(evs.as_slice().first(), Some(Event::SequenceEnd)) {
                    items.push(node(evs)?);
                }
                evs.next();
                Ok(Node::Seq(items))
            }
            Some(Event::MappingStart(_, None)) => {
                let mut pairs = Vec::new();
                while !matches!(evs.as_slice().first(), Some(Event::MappingEnd)) {
                    let key = match node(evs)? {
                        Node::Scalar(k, _) => k,
                        k => return Err(format!("a key that is not a scalar: {k:?}")),
                    };
                    pairs.push((key, node(evs)?));
                }
                evs.next();
                Ok(Node::Map(pairs))
            }
            Some(Event::Alias(_)) => Err("an alias: lazygit's Walk refuses those".into()),
            Some(
                Event::Scalar(.., Some(_))
                | Event::SequenceStart(_, Some(_))
                | Event::MappingStart(_, Some(_)),
            ) => Err("an explicit tag".into()),
            ev => Err(format!("unexpected {ev:?}")),
        }
    }
    let evs = events(text)?;
    let docs = evs.iter().filter(|e| **e == Event::DocumentStart).count();
    if docs > 1 {
        return Err("more than one document".into());
    }
    let mut it = evs.iter();
    while let Some(ev) = it.next() {
        if *ev == Event::DocumentStart {
            return node(&mut it).map(Some);
        }
    }
    Ok(None)
}

/// lazygit's `LookupKey`: the value of the first `key` in a map; nothing in a scalar. A
/// list has no keys, but `LookupKey` would read its items in pairs: refused.
fn lookup<'a>(node: &'a Node, key: &str) -> Result<Option<&'a Node>, String> {
    match node {
        Node::Map(pairs) => Ok(pairs.iter().find(|(k, _)| k == key).map(|(_, v)| v)),
        Node::Scalar(..) => Ok(None),
        Node::Seq(_) => Err(format!("a list where lazygit looks up {key:?}")),
    }
}

/// The node at `path` the way `TransformNode` gets there: missing on the way is nothing.
fn at<'a>(root: &'a Node, path: &[&str]) -> Result<Option<&'a Node>, String> {
    let mut node = root;
    for key in path {
        match lookup(node, key)? {
            Some(n) => node = n,
            None => return Ok(None),
        }
    }
    Ok(Some(node))
}

/// Whether `renameYamlKey` (or `MoveYamlKey`'s lookup) finds `path`: it fails, and lazygit
/// with it, when a node on the way is not a map, so that counts as found.
fn renamed(root: &Node, path: &[&str]) -> bool {
    let mut node = root;
    for (i, key) in path.iter().enumerate() {
        let Node::Map(_) = node else { return true };
        match lookup(node, key) {
            Ok(Some(_)) if i + 1 == path.len() => return true,
            Ok(Some(n)) => node = n,
            Ok(None) => return false,
            Err(_) => return true,
        }
    }
    false
}

/// lazygit's `Walk`: every node with its path, `a.b` below a map and `a[0]` below a list.
fn walk(node: &Node, path: &str, f: &mut dyn FnMut(&Node, &str)) {
    f(node, path);
    match node {
        Node::Map(pairs) => {
            for (k, v) in pairs {
                let child = if path.is_empty() {
                    k.clone()
                } else {
                    format!("{path}.{k}")
                };
                walk(v, &child, f);
            }
        }
        Node::Seq(items) => {
            for (i, v) in items.iter().enumerate() {
                walk(v, &format!("{path}[{i}]"), f);
            }
        }
        Node::Scalar(..) => {}
    }
}

/// What would make lazygit v0.68.0 migrate `text` (or fail on it): one finding per reason,
/// each rule mirroring a step of `computeMigratedConfig` (`pkg/config/app_config.go` at
/// v0.68.0, the function and line named on each), and one finding for a file the stand-in
/// cannot read. Empty: lazygit keeps the file as it is.
fn migrations(text: &str) -> Vec<String> {
    let root = match tree(text) {
        Ok(Some(root)) => root,
        // an empty document: every step does nothing
        Ok(None) => return Vec::new(),
        Err(why) => return vec![why],
    };
    let Node::Map(_) = root else {
        return vec!["the file is not a map: renameYamlKey fails on it".into()];
    };
    let mut found = Vec::new();
    // changeNullKeybindingsToDisabled, line 430, and
    // changeCustomCommandStreamAndOutputToOutputEnum, line 481: both test every node by
    // the path `Walk` (`pkg/utils/yaml_utils/yaml_utils.go`) gives it, built the same way
    walk(&root, "", &mut |node, path| {
        if path.starts_with("keybinding.") && node.is_null() {
            found.push(format!("{path} is null"));
        }
        if let Node::Map(pairs) = node
            && path.starts_with("customCommands[")
            && pairs
                .iter()
                .any(|(k, _)| CUSTOM_COMMAND_KEYS.contains(&k.as_str()))
        {
            found.push(format!(
                "{path}: subprocess, stream or showOutput becomes output"
            ));
        }
    });
    let mut checked = |what: &str, r: Result<bool, String>| match r {
        Ok(true) => found.push(what.to_owned()),
        Ok(false) => {}
        Err(why) => found.push(format!("{what}: {why}")),
    };
    for p in MOVED {
        let path: Vec<&str> = p.split('.').collect();
        checked(
            &format!("{p} is renamed or moved"),
            Ok(renamed(&root, &path)),
        );
    }
    // migrateBranchColors, line 741: an object, unless branchColorPatterns is there and is
    // neither an object nor null
    checked(
        "gui.branchColors becomes branchColorPatterns",
        (|| {
            let Some(gui) = at(&root, &["gui"])? else {
                return Ok(false);
            };
            let colors = matches!(lookup(gui, "branchColors")?, Some(Node::Map(_)));
            let blocked = lookup(gui, "branchColorPatterns")?
                .is_some_and(|p| !matches!(p, Node::Map(_)) && !p.is_null());
            Ok(colors && !blocked)
        })(),
    );
    // changeElementToSequence on git.commitPrefix, line 440: an object
    checked(
        "git.commitPrefix becomes an array",
        at(&root, &["git", "commitPrefix"]).map(|n| matches!(n, Some(Node::Map(_)))),
    );
    // changeCommitPrefixesMap, line 460: an object with an object among its nodes
    checked(
        "git.commitPrefixes elements become arrays",
        at(&root, &["git", "commitPrefixes"]).map(|n| match n {
            Some(Node::Map(pairs)) => pairs.iter().any(|(_, v)| matches!(v, Node::Map(_))),
            _ => false,
        }),
    );
    // changeCustomCommandStreamAndOutputToOutputEnum, line 481: any object below
    // customCommands with one of these keys
    fn custom_keys(node: &Node, below: bool) -> bool {
        match node {
            Node::Map(pairs) => {
                (below
                    && pairs
                        .iter()
                        .any(|(k, _)| CUSTOM_COMMAND_KEYS.contains(&k.as_str())))
                    || pairs.iter().any(|(_, v)| custom_keys(v, true))
            }
            Node::Seq(items) => items.iter().any(|v| custom_keys(v, true)),
            Node::Scalar(..) => false,
        }
    }
    checked(
        "a custom command's subprocess, stream or showOutput becomes output",
        at(&root, &["customCommands"]).map(|n| n.is_some_and(|n| custom_keys(n, false))),
    );
    // migratePaging, line 579: an object, and no newer array beside it
    checked(
        "git.paging becomes git.pagers",
        (|| {
            let Some(git) = at(&root, &["git"])? else {
                return Ok(false);
            };
            Ok(matches!(lookup(git, "paging")?, Some(Node::Map(_)))
                && lookup(git, "pagers")?.is_none()
                && lookup(git, "diffRenderers")?.is_none())
        })(),
    );
    // migratePagersToDiffRenderers, line 612: an array, and no diffRenderers beside it
    checked(
        "git.pagers becomes git.diffRenderers",
        (|| {
            let Some(git) = at(&root, &["git"])? else {
                return Ok(false);
            };
            Ok(matches!(lookup(git, "pagers")?, Some(Node::Seq(_)))
                && lookup(git, "diffRenderers")?.is_none())
        })(),
    );
    // migrateSkipHookPrefix, line 687: a `!!str` scalar, and no skipHookPrefixes beside it.
    // Any scalar that does not resolve to null counts: a plain number or bool, which
    // lazygit keeps, is refused too, never the other way round.
    checked(
        "git.skipHookPrefix becomes git.skipHookPrefixes",
        (|| {
            let Some(git) = at(&root, &["git"])? else {
                return Ok(false);
            };
            Ok(lookup(git, "skipHookPrefix")?
                .is_some_and(|v| matches!(v, Node::Scalar(..)) && !v.is_null())
                && lookup(git, "skipHookPrefixes")?.is_none())
        })(),
    );
    // migrateDefaultLogOrder, line 724: an order whose text is "default"
    checked(
        "git.log.order: default is removed",
        at(&root, &["git", "log", "order"])
            .map(|n| matches!(n, Some(Node::Scalar(v, _)) if v == "default")),
    );
    found
}

/// The shipped file is the one real lazygit v0.68.0 was recorded keeping (`shipped kept`
/// in `verdicts.txt`): a change to it needs a new recording.
#[test]
fn the_shipped_lazygit_settings_are_the_file_lazygit_was_recorded_keeping() {
    let rec = recorded();
    let (_, text, verdict) = rec
        .iter()
        .find(|r| r.0 == "shipped")
        .expect("no shipped.yml recorded");
    assert_eq!(
        verdict, "kept",
        "lazygit was recorded migrating the shipped file"
    );
    assert!(
        shipped() == *text,
        "apps/lazygit/config.yml is not the file lazygit was recorded keeping \
         (tests/apps_lazygit/shipped.yml): record it again with real lazygit"
    );
}

#[test]
fn the_shipped_lazygit_settings_use_no_key_lazygit_migrates() {
    let found = migrations(&shipped());
    assert!(
        found.is_empty(),
        "lazygit would rewrite the seeded config.yml on first start: {found:?}"
    );
}

fn recorded_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/apps_lazygit")
}

/// The recorded files and what lazygit did with each: (name, text, verdict).
fn recorded() -> Vec<(String, String, String)> {
    let dir = recorded_dir();
    let rec: Vec<_> = std::fs::read_to_string(dir.join("verdicts.txt"))
        .unwrap()
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
        .map(|l| {
            let f: Vec<&str> = l.split_whitespace().collect();
            assert_eq!(f.len(), 2, "{l:?}");
            let file = dir.join(format!("{}.yml", f[0]));
            let text = std::fs::read_to_string(&file)
                .unwrap_or_else(|e| panic!("{}: {e}", file.display()));
            (f[0].to_owned(), text, f[1].to_owned())
        })
        .collect();
    let files = std::fs::read_dir(&dir)
        .unwrap()
        .filter(|e| {
            e.as_ref()
                .unwrap()
                .path()
                .extension()
                .is_some_and(|x| x == "yml")
        })
        .count();
    assert_eq!(
        files,
        rec.len(),
        "a .yml in {} has no verdict",
        dir.display()
    );
    for want in ["migrated", "kept"] {
        assert!(rec.iter().any(|r| r.2 == want), "no {want} file recorded");
    }
    rec
}

#[test]
fn the_stand_in_agrees_with_lazygits_recorded_verdicts() {
    let rec = recorded();
    assert!(
        rec.iter()
            .any(|(name, _, v)| name == "shipped-before" && v == "migrated"),
        "the old shipped file is recorded as migrated"
    );
    for (name, text, verdict) in rec {
        let found = migrations(&text);
        match verdict.as_str() {
            "migrated" => assert!(
                !found.is_empty(),
                "{name}: lazygit migrated it, we found nothing"
            ),
            "kept" => assert!(
                found.is_empty(),
                "{name}: lazygit kept it, we found {found:?}"
            ),
            v => panic!("{name}: unknown verdict {v}"),
        }
    }
}

/// What the stand-in cannot read the way lazygit does is a finding, never "kept": an
/// alias (lazygit's `Walk` fails on one, `pkg/utils/yaml_utils/yaml_utils.go`), an explicit
/// tag, a key that is a list or a map, a second document, a file that is not a map, and
/// text that is not YAML. An empty file is kept, as `TransformNode` does nothing with it.
#[test]
fn the_stand_in_refuses_what_it_cannot_read() {
    for text in [
        "git: &g\n  autoFetch: true\nother: *g\n",
        "git:\n  autoFetch: !!bool true\n",
        "? [a, b]\n: c\n",
        "git:\n  autoFetch: true\n---\ngit:\n  autoFetch: false\n",
        "- git\n",
        "git: [unclosed\n",
        "git:\n\tautoFetch: true\n",
        // real lazygit v0.68.0 exits on these two with "failed to parse YAML" (recorded
        // 2026-12-23): a mapping mixed into an indentless sequence, and a tab before an
        // item. Neither is a file that gets migrated or kept, so the stand-in must not
        // read either as kept.
        "git:\n  pagers:\n    - mode: normal\n  - mode: files\n",
        "git:\n  pagers:\n\t- pager: delta\n",
    ] {
        assert!(!migrations(text).is_empty(), "read as kept: {text:?}");
    }
    assert!(migrations("").is_empty());
    assert!(migrations("# only a comment\n").is_empty());
}

// ------------------------------------------------------------------ lazygit itself

/// `$LAZYGIT`, else `lazygit` on PATH, made absolute.
fn find_lazygit() -> Option<PathBuf> {
    let found = match std::env::var_os("LAZYGIT") {
        Some(p) => PathBuf::from(p),
        None => std::env::split_paths(&std::env::var_os("PATH")?)
            .map(|d| d.join("lazygit"))
            .find(|p| p.is_file())?,
    };
    Some(std::fs::canonicalize(&found).unwrap())
}

/// What a real lazygit does with `text` as the user's config.yml, in a throwaway HOME,
/// with no terminal: "migrated" when it says so and rewrites the file, "kept" when it gets
/// as far as opening /dev/tty with the file untouched. Runs it in a session of its own
/// (`setsid`), output to files, killed after 30 seconds.
fn lazygit_says(lazygit: &Path, text: &str) -> String {
    use std::os::unix::process::CommandExt;
    let home = tempfile::tempdir().unwrap();
    let home = home.path();
    let cfg = home.join(".config/lazygit/config.yml");
    std::fs::create_dir_all(cfg.parent().unwrap()).unwrap();
    std::fs::write(&cfg, text).unwrap();
    let repo = home.join("repo");
    std::fs::create_dir_all(&repo).unwrap();
    let path = std::env::var_os("PATH").unwrap_or_default();
    assert!(
        Command::new("git")
            .args(["init", "-q"])
            .current_dir(&repo)
            .env_clear()
            .env("HOME", home)
            .env("PATH", &path)
            .status()
            .unwrap()
            .success()
    );
    let out = home.join("out");
    let mut lg = Command::new(lazygit);
    lg.current_dir(&repo)
        .env_clear()
        .env("HOME", home)
        .env("PATH", &path)
        .stdin(std::process::Stdio::null())
        .stdout(std::fs::File::create(&out).unwrap())
        .stderr(std::fs::File::create(home.join("err")).unwrap());
    // SAFETY: setsid is async-signal-safe and touches nothing in the parent.
    unsafe {
        lg.pre_exec(|| {
            if libc::setsid() == -1 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let mut child = lg.spawn().unwrap();
    let start = std::time::Instant::now();
    while child.try_wait().unwrap().is_none() {
        if start.elapsed() > std::time::Duration::from_secs(30) {
            unsafe { libc::kill(-(child.id() as libc::pid_t), libc::SIGKILL) };
            let _ = child.wait();
            panic!("lazygit was still running after 30s");
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
    let said = format!(
        "{}{}",
        std::fs::read_to_string(&out).unwrap(),
        std::fs::read_to_string(home.join("err")).unwrap()
    );
    let after = std::fs::read_to_string(&cfg).unwrap();
    if said.contains("must be migrated") {
        assert_ne!(
            after, text,
            "lazygit said it migrated but kept the file: {said}"
        );
        "migrated".into()
    } else if said.contains("/dev/tty") {
        assert_eq!(
            after, text,
            "lazygit changed the file without a word: {said}"
        );
        "kept".into()
    } else {
        panic!("lazygit said neither: {said}")
    }
}

/// Runs only when asked for, and then needs a real lazygit:
/// `LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored`.
#[test]
#[ignore = "runs real lazygit: LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored"]
fn lazygit_itself_keeps_the_shipped_file() {
    let lazygit = find_lazygit().expect("no lazygit: set LAZYGIT or put it on PATH");
    assert_eq!(lazygit_says(&lazygit, &shipped()), "kept");
}

#[test]
#[ignore = "runs real lazygit: LAZYGIT=<path> cargo test -p bromigos --test apps_lazygit -- --ignored"]
fn lazygit_itself_gives_every_recorded_verdict() {
    let lazygit = find_lazygit().expect("no lazygit: set LAZYGIT or put it on PATH");
    for (name, text, verdict) in recorded() {
        assert_eq!(lazygit_says(&lazygit, &text), verdict, "{name}");
    }
}
