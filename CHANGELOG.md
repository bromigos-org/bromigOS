# Changelog

Every change to bromigOS and VECTOR, release by release: the technical log, made from the commit
subjects by git-cliff (tools/release/cliff.toml) when a release is prepared (docs/release.md).
What a release means for the people using it, in plain words, is the manual's What's new
(manual/src/whats-new.md).

This repository's history starts at 0.1.2. The commits before it, which the links in the
0.1.2 section and below name, are in the archives, `bromigos-org/bromigOS-archive` (and
VECTOR's, `bromigos-org/vector-archive`).

## Unreleased: security

Written by hand, ahead of the next release's generated log; fold it into that release's section
when it's cut.

- **Fixed: an app's port on bromigOS Server answered the internet.** A container's published
  port (Photos, Jellyfin, LiteLLM, qBittorrent's page, the media apps, Uptime Kuma and the
  rest) skipped the firewall, so on a server reachable from the internet (a rented server, a
  public IPv6 address, a router forwarding the port) anyone could reach it, whatever the
  firewall said. Now an app's port answers the home network and the lab's private network,
  and from the internet only the ports you made public (`public_tcp`, `public_udp`, the Game
  server's Minecraft port). Every server gets the fix with its next update. A game hosted
  through Pelican's Wings now needs its port in `public_tcp`/`public_udp`, as the docs said.

- **Hardening: git uses a bare repository only when it is named.** bromigos-core sets
  `safe.bareRepository = explicit` as a system-wide default (an include at the top of
  `/etc/gitconfig`; your own `~/.gitconfig` wins). Running git in a folder that is a bare
  repository, such as one a clone brought among its files, no longer uses it; `--git-dir`,
  `GIT_DIR` and worktrees of bare clones work as before. What was tried and how to turn it off:
  docs/git-defaults.md.

<!-- releases: tools/release/release.py adds each release below this line, newest first -->

## [0.1.10] - 2026-12-30
<!-- release: 0.1.10-rc4 -->

Release candidate v0.1.10-rc4.

Since v0.1.9. In plain words: the manual's What's new (manual/src/whats-new.md).

### Added

- VECTOR starts at login, so he can speak up before his first use (bromigos.vector_autostart) (#570) ([a1b0819](https://github.com/bromigos-org/bromigOS/commit/a1b0819e56f9884860a80bfa2c32a9bacc7f682f))

### Core (the bromigos command)

- update: VECTOR's restart stops him his own way, then gives what is left 10 s before SIGKILL (#573) ([dda9786](https://github.com/bromigos-org/bromigOS/commit/dda9786f7d5a24557e6aad102824789e3eea8916))

### Desktop

- desktop tests: lock screen config tests on the real hyprlang, none skipped; workflow edit documented (#759) ([80cf62f](https://github.com/bromigos-org/bromigOS/commit/80cf62ff2366659ac6ee9c2c229c796200fc8e61))

### Homelab

- lab sandbox setup: a missing Vault entry is put whole, and the Firestore step uses the gcloud login that may read bromigos-org (#572) ([42693ee](https://github.com/bromigos-org/bromigOS/commit/42693eee6552d89556e42b71713ced1855d809a4))
- lab catalog: weekly refresh 2026-12-15 (metadata, pending review entries, archive) ([cc9b9a1](https://github.com/bromigos-org/bromigOS/commit/cc9b9a1c00221116d0716ba4e65818473139457d))
- lab catalog: weekly refresh 2026-12-21 (metadata, pending review entries, archive) ([d6325eb](https://github.com/bromigos-org/bromigOS/commit/d6325eb424ff249cecfebda33d378bbf8a07c347))
- homelab tests: run on the lib/ modules they load, not every change under lib/ (#739) ([af51b6b](https://github.com/bromigos-org/bromigOS/commit/af51b6b17b946631dcb3d104e8cafc3df1ef2c51))

### Docs

- docs: the lab's-names triage note cites today's code, and a test keeps it there (#588) ([427e0af](https://github.com/bromigos-org/bromigOS/commit/427e0af91dfc63afb38ff4a4c31eee2a0fef4d7b))
- docs: the stories of Mire, Tidewell and Rime in the worlds page (BROMI-3322) (#628) ([f226ad3](https://github.com/bromigos-org/bromigOS/commit/f226ad3d66a093d9fb318e3be00c3a9c1bb50560))
- docs: say what stays free in bromigOS (#637) ([108fc4b](https://github.com/bromigos-org/bromigOS/commit/108fc4b8ca884ebf9ed51054ba45452aa1174255))
- docs: the architecture diagrams, true to 2026-12-18 (#677) ([1a61672](https://github.com/bromigos-org/bromigOS/commit/1a6167287b1d707fdbb5fef88b5991f8f61b4ea6))
- docs: the exact workflow patch for a zero-skip lock screen parser run (#913) ([697e381](https://github.com/bromigos-org/bromigOS/commit/697e381ef588e6c76c41587e2e7aec848058a7d3))
- docs: clarify which niri gradients the theme switch can flag (#1010) ([8e02de3](https://github.com/bromigos-org/bromigOS/commit/8e02de3eb25765f522cc60413729ce9f910910c6))

### Packaging and CI

- ci: publish to pkgs.bromigos.org with short-lived OIDC credentials (#600) ([0ccbc22](https://github.com/bromigos-org/bromigOS/commit/0ccbc22ed0c854a0425c5e7f175b46c41a5a6afc))
- ci: the faces publish job checks out its credentials action (#717) ([0f8de1f](https://github.com/bromigos-org/bromigOS/commit/0f8de1feec296810fb14451dd79cb44fc548536b))

### Other

- bromigos-ghost 0.1.5: instructions and Agent Skills from every tool, account sign-in, Dossiers (#565) ([6c491e3](https://github.com/bromigos-org/bromigOS/commit/6c491e3bac536b1e64867b5c28eec454c365947c))
- bromigos lab sandbox setup: the sandbox VECTOR's owner steps in one command (#566) ([9493e73](https://github.com/bromigos-org/bromigOS/commit/9493e732e61919eb1202826186c8386fd784b944))
- business engine take --switch-on: the kill switch on and the first tick, in the same command (#567) ([1eca870](https://github.com/bromigos-org/bromigOS/commit/1eca870b71b14f33fe881fbdf0932380bcd42bf3))
- business engine take: a first take seeds schedules/, and its rerun finishes an unfinished setup (#574) ([cd54418](https://github.com/bromigos-org/bromigOS/commit/cd544186e2c32147ea5a48ed29ac96411346607f))
- business engine take: a finished setup closes the pull requests its unfinished takes opened (#575) ([a8d9f6f](https://github.com/bromigos-org/bromigOS/commit/a8d9f6f0b051ba3fcd996324cf64d6d83ffa5747))
- ghosts: answer --recommended confirms every open question in one step (#581) ([88e53f1](https://github.com/bromigos-org/bromigOS/commit/88e53f184a5fa74cc11390394cb97dc664766200))
- Settings › Lab › Doctor: one-click Fix repairs the lab's private DNS and shows it passing (#582) ([325d7fa](https://github.com/bromigos-org/bromigOS/commit/325d7faddf6b12e1491a141d355aab0a38905a2f))
- ghosts: queue weekly digest schedule requests from the CLI (#585) ([04e968f](https://github.com/bromigos-org/bromigOS/commit/04e968f9e8d3478258f02b8f4fe0f55595831237))
- Verify that first-run setup selects llama.cpp on CPU-only machines (#589) ([52de3aa](https://github.com/bromigos-org/bromigOS/commit/52de3aa465473f1b401ed311c792a2216ecacf9b))
- CI: no image from Docker Hub; a check that says when an image stops pulling (#595) ([0b0c281](https://github.com/bromigos-org/bromigOS/commit/0b0c28126736b9e81627f718bea36203f2d30eab))
- bromigos ghost setup coordinator: ghost set up to do the coordinator's job in one folder (#596) ([f0ac10d](https://github.com/bromigos-org/bromigOS/commit/f0ac10dc680c139eafad98163cd13a97d87bc144))
- The cast gains Artist · Iris, for 3D, technical art and render tickets (#603) ([5dcf0f1](https://github.com/bromigos-org/bromigOS/commit/5dcf0f1195c496685b4cd015c8ad811ea08a2d97))
- README: current Status, the Lab board, tasks and connectors, Dictation and Den TV under What you get, the published manual (BROMI-1079) (#593) ([2f7a3ab](https://github.com/bromigos-org/bromigOS/commit/2f7a3abb0dd5ef6999105cdaf93f9ae6be2ea53d))
- bromigos mcp flow: count held cards from the store's held_counts, not the 50 it shows (#594) ([cc14652](https://github.com/bromigos-org/bromigOS/commit/cc1465264d51ddff619eeab59b855a3311f33600))
- fleet: guided `bromigos fleet setup` in the terminal, resumable (#599) ([ef4d4b6](https://github.com/bromigos-org/bromigOS/commit/ef4d4b6b5aa189be11506b597162e458a5adc514))
- CI: publish to the AUR from Arch's GHCR image, not a Docker Hub action (#602) ([72b0f17](https://github.com/bromigos-org/bromigOS/commit/72b0f178fddbb46b79cfc08fb00a42016b14b737))
- bromigos mcp: `runs` with `ghost=` works, and a run's ghost is named (#608) ([d194701](https://github.com/bromigos-org/bromigOS/commit/d1947014575188ab6f2324fcce6f7b78467fa0ef))
- bromigos-ghost 0.1.6: ghost serve, long waits, hand-offs to the fleet, sessions continued elsewhere (#610) ([cf67ce9](https://github.com/bromigos-org/bromigOS/commit/cf67ce9016093e4e11e2578a93f1c677346d3665))
- bromigos ghost setup coordinator: sessions can be continued on your other computers (#611) ([3991229](https://github.com/bromigos-org/bromigOS/commit/399122997b438ca5ec0d184df51d660e35fbfa08))
- connect token: the wait ends at its limit, and a value nothing uses yet is said stored (#609) ([5e9d8c7](https://github.com/bromigos-org/bromigOS/commit/5e9d8c7a777f784835b7c876af1dedb68b117762))
- Tests leave nothing in the temp folder, and a leftover fails the run (#612) ([431d6e1](https://github.com/bromigos-org/bromigOS/commit/431d6e10d5fbf93ad515759d6e5631b8c0a9e9a2))
- bromigos mcp: what came of a proposal, in channel and in the same call again (#617) ([72b2bd6](https://github.com/bromigos-org/bromigOS/commit/72b2bd67fafdb1317acbee0805959afd3bc1a0c3))
- mcp: Company Files in numbers, and what the archive job would move before it moves anything (BROMI-518) (#616) ([f87d4fb](https://github.com/bromigos-org/bromigOS/commit/f87d4fba8300017aa30dd0c6960133b42af19a27))
- connect site: sign the agents' account in to a website, from a fresh browser profile (BROMI-49) (#615) ([982b32c](https://github.com/bromigos-org/bromigOS/commit/982b32c850ae1a1cd1a06b1bd7c1942428347c7a))
- bromigos-mcp on a Mac: one download, signed in as the person, kept in the keychain (#613) ([f9fb195](https://github.com/bromigos-org/bromigOS/commit/f9fb19519f5b4d6da1e247fa57f86adf21c825bf))
- bromigos-ghost 0.1.7, and whole sessions on your other computers (#622) ([d33af40](https://github.com/bromigos-org/bromigOS/commit/d33af4024b4c12b88f8fe73def050db0de1602a0))
- VECTOR starts, steers and stops builders, and queues their pull requests (#598) ([0ab0b2d](https://github.com/bromigos-org/bromigOS/commit/0ab0b2ddf7e30b733695aee1fe23c82a080d7c99))
- VECTOR's tools always say why the store refused (#624) ([54a6744](https://github.com/bromigos-org/bromigOS/commit/54a6744538aaccb64b53924f60691431fe514020))
- Settings shares one DNS repair handler for Doctor and Network (#621) ([5b9d648](https://github.com/bromigos-org/bromigOS/commit/5b9d648767a3c5cfd0246b4d3747b55c9ca803af))
- Settings › Lab › Doctor ignores Fix while a repair and its refresh run (#632) ([b4276ae](https://github.com/bromigos-org/bromigOS/commit/b4276aec9d248e151d1f19f6c9963e5af1f014d6))
- CI: the 30 test files the merge queue didn't run (#635) ([bc6d5e6](https://github.com/bromigos-org/bromigOS/commit/bc6d5e62d00ff29ea88ea64826f1a63828fcbba3))
- Lab board: Next.js 16.4.5 (#639) ([0a35369](https://github.com/bromigos-org/bromigOS/commit/0a3536915780a17ed95a98e4eb49aa7cc8197323))
- connect site: a browser that can't start says why, and CI signs in with a real one (#636) ([d81df1b](https://github.com/bromigos-org/bromigOS/commit/d81df1b59c35c3d75411983c5d920feb9c13169b))
- connect site: a slow browser start, and its tests on a busy runner (#643) ([5a67d58](https://github.com/bromigos-org/bromigOS/commit/5a67d58c2393246a742bf13f75835d9ecf3bcad8))
- Builders and ghosts: the owner, not "he" (#641) ([1135278](https://github.com/bromigos-org/bromigOS/commit/11352782809aed301a20269da702555e5b088a2f))
- CI: a check that every test runs, and none is skipped unseen (#638) ([0556404](https://github.com/bromigos-org/bromigOS/commit/0556404367d17818019bb116c1cb7172b4084f78))
- bromigos-ghost 0.1.8: two ghosts at once never change each other's settings (#644) ([100e2cc](https://github.com/bromigos-org/bromigOS/commit/100e2cc740f503365dab100e5dc8c9610d53e67e))
- The merge line on the Lab board's Flow (#645) ([7f413c5](https://github.com/bromigos-org/bromigOS/commit/7f413c530b1b1e8f7ad6a151a1d2e48323a9a62c))
- Tickets say how old their list is, and one ticket can be read whole (#627) ([0cf3b09](https://github.com/bromigos-org/bromigOS/commit/0cf3b09224a76d8e58de2a58874df4c3812581f7))
- board-web: the page job gets 45 minutes (#648) ([d115daf](https://github.com/bromigos-org/bromigOS/commit/d115daf6bf3592ffa13c5445f8ccd5ab7bcd8402))
- connect site test: wait for the page as long as the command waits for a start (#647) ([dd4dc92](https://github.com/bromigos-org/bromigOS/commit/dd4dc92245af48e60f3e308c3d51b8b1879829c1))
- ghosts yes: your standing approvals, for one job or ghost at a time (#629) ([87f0e7d](https://github.com/bromigos-org/bromigOS/commit/87f0e7dfdf38f528a226c429fd025d2d2199564d))
- Builders: the owner's VECTOR may ask, from a message on a verified device (#646) ([4b91168](https://github.com/bromigos-org/bromigOS/commit/4b91168f1adad1601b2c76b5a6a25d43bdac410a))
- mcp image: test the commit `packages` published, and only an image that holds it (#650) ([3b53c02](https://github.com/bromigos-org/bromigOS/commit/3b53c02ae6ac8704823aa9e1d7b169298d968fb0))
- Start Ghost in the current project with bromigos code (#654) ([7b28787](https://github.com/bromigos-org/bromigOS/commit/7b28787ecffc059ac282e96d169a6e24b76bbe7b))
- Builder host: asks the store again each pass, and backs off while it can't (#651) ([d66aac2](https://github.com/bromigos-org/bromigOS/commit/d66aac28b505e84eeb8669a75fe667a9367fac27))
- CI: the every-test check runs on main too (#660) ([73fd27e](https://github.com/bromigos-org/bromigOS/commit/73fd27ed156b8c84332ff51b10515a4d94069923))
- bromigos-ghost 0.1.9: its own look, the crew by name, and the real model behind each answer (#661) ([c3f163d](https://github.com/bromigos-org/bromigOS/commit/c3f163d190f527c4ee1132065363d47bc4fc4eff))
- bromigos lab recovery-key: the key to the lab's encrypted backups, made in one step (#662) ([280b4f0](https://github.com/bromigos-org/bromigOS/commit/280b4f0014e43fa02197b95329af559f06596e4f))
- bromigos-ghost 0.1.10: a fix release, please update (#663) ([3e0aef0](https://github.com/bromigos-org/bromigOS/commit/3e0aef0e9c049ddcce071624b8a7be32c538c736))
- bromigos-ghost 0.1.11: a fix release, please update (#668) ([859a632](https://github.com/bromigos-org/bromigOS/commit/859a632e4031b1741118cadc66a9adc6c156f522))
- connect gcloud: one short command that gives less and says more (BROMI-3350) (#664) ([b6f7e37](https://github.com/bromigos-org/bromigOS/commit/b6f7e3705dfa35355f4ad2f9390955bffcc474d5))
- connect gcloud: never take a right away on a read that failed (#672) ([87907f1](https://github.com/bromigos-org/bromigOS/commit/87907f10210d10de3e81f494d7c4a814ede430a0))
- Hardening: git uses a bare repository only when it is named (#673) ([84680e4](https://github.com/bromigos-org/bromigOS/commit/84680e489ecdf258d3c11b19984530466ec2d2ff))
- Lab board: the follower keeps asking a store that doesn't answer, and says how old its data is (#671) ([f592c84](https://github.com/bromigos-org/bromigOS/commit/f592c84c16428e1720f70c2d8fee801f67114617))
- bromigos-ghost 0.1.12: ghost --sandbox (#674) ([28b19f7](https://github.com/bromigos-org/bromigOS/commit/28b19f71e4f75b8872075487f37c3b4b11362537))
- bromigos-ghost 0.1.13: the sandbox's terminal screen is filtered (#675) ([fab0ab3](https://github.com/bromigos-org/bromigOS/commit/fab0ab34d6827271848615bbbe6ba6648714a43b))
- bromigos lab gateway-keys --rotate and --retire: a new value for one key, the old one working until the second step (#665) ([862b6f8](https://github.com/bromigos-org/bromigOS/commit/862b6f884f3e8c628b131934a36abc00ebfe5841))
- DRIFTGLASS: one source of tokens for every renderer (#642) ([2571c09](https://github.com/bromigos-org/bromigOS/commit/2571c097ace09c512dfecce20a0f1ba701b4fede))
- bromigos-ghost 0.1.14: ghost run and the doctor name the crew (#679) ([8f07725](https://github.com/bromigos-org/bromigOS/commit/8f07725e453812955f67651e1d1cd6578830cdd9))
- ghost setup coordinator: the Lead's monitors run 4 hours by default (BROMI-3188) (#680) ([627300d](https://github.com/bromigos-org/bromigOS/commit/627300d4b4ccf0373937c8348726e4d795bc7683))
- bromigos-ghost 0.1.15: ghost --sandbox serve, monitors that outlast a restart (#682) ([cf681d4](https://github.com/bromigos-org/bromigOS/commit/cf681d420f57d606826f8a9d10c05ecc92a8f3f2))
- bromigos-ghost 0.1.16 (#683) ([9ebe6d4](https://github.com/bromigos-org/bromigOS/commit/9ebe6d440dd12406a5524b62981a34b3996a56ce))
- bromigos-ghost 0.1.17: the CC: steps take turns on more than one Claude plan (#685) ([f911e49](https://github.com/bromigos-org/bromigOS/commit/f911e499662b4ed392695aec4dca05beb6fead33))
- bromigos-ghost 0.1.18: please update (#686) ([523f27f](https://github.com/bromigos-org/bromigOS/commit/523f27f578c63520cccca8b69a3fcead4e9ee6fa))
- ghost setup coordinator: the Lead proposes a standing rule the person states (#684) ([55fbbbd](https://github.com/bromigos-org/bromigOS/commit/55fbbbd15e49d7ef23be0f6bc35e515478d0d2f0))
- bromigos-ghost 0.1.19: company rules, API-key accounts in the sandbox (#687) ([b9e521b](https://github.com/bromigos-org/bromigOS/commit/b9e521b408bea3e7f4a6c0098e4591db2587248e))
- bromigos-ghost 0.1.20: a security fix for CC: steps, plans in the sandbox (#688) ([e84e5cf](https://github.com/bromigos-org/bromigOS/commit/e84e5cf1d9b8480ea5a8de19fedebe84635ab0f1))
- Setup turns VECTOR's builders host on (BROMI-3850) (#689) ([771df12](https://github.com/bromigos-org/bromigOS/commit/771df1298ef104af6e5dcf25a37d799ff33c6b9a))
- manual: place the desktop tour's callouts from the desktop's own layout (#690) ([30e33cc](https://github.com/bromigos-org/bromigOS/commit/30e33cca0ca0259b73d520ff73773ff522077074))
- bromigos-ghost 0.1.21: your own Claude Code in the sandbox (opt-in) (#699) ([80d67d9](https://github.com/bromigos-org/bromigOS/commit/80d67d9a9b23d6d8324e43741a5dc1c62bf8a9c4))
- Settings: test that Doctor's and Network's DNS Fix share one repair (#701) ([5c92d37](https://github.com/bromigos-org/bromigOS/commit/5c92d37a3f3138d1ad2809ee7bb742bfead5be87))
- Builder host: its long poll for asks waits as long as the store holds it (#703) ([f5569fa](https://github.com/bromigos-org/bromigOS/commit/f5569fa68595da5aca9b9fd75616bfdfa5795159))
- connect gcloud: a non-string logType or an empty/non-string condition is an unread policy (#706) ([64ee909](https://github.com/bromigos-org/bromigOS/commit/64ee909b45619bb7fd6ad9caafd60519b6a0dd3a))
- Check the Lab console SHIFT tab 50 times in homelab CI (#707) ([ea46aae](https://github.com/bromigos-org/bromigOS/commit/ea46aae72adcff3062ca3ef359b7a3d6565182f1))
- installer: reject stale renders and show full Server labels in the six-screen review (#709) ([d0046b9](https://github.com/bromigos-org/bromigOS/commit/d0046b9a9d7a8841a572d8daa204e9a4da2466fe))
- release gate: a later scheduled run that re-ran what failed clears a red push run; image pulls retries rate limits (#719) ([eca5cde](https://github.com/bromigos-org/bromigOS/commit/eca5cdee7d1cee2dced37491a16dc36f63a9c72a))
- ShellCheck and pandoc without Haskell: static builds, and an update that drops the Haskell packages (#718) ([5727a74](https://github.com/bromigos-org/bromigOS/commit/5727a741ab3d11e3762ac82788adb8490fc04687))
- Builders: the owner's own ghost's calls carry its signature; the host takes ghost-owner asks (#722) ([29f34e7](https://github.com/bromigos-org/bromigOS/commit/29f34e7d5dda176d1cb23278f8b97bc35ca6e9a3))
- Every ask becomes a ticket: route_ask sends it to the fleet, a builder here, or the owner (#723) ([ac2394c](https://github.com/bromigos-org/bromigOS/commit/ac2394c474007f244b0e9a0409124d534f516740))
- bromigos-ghost 0.1.22: your ghost starts your builders as you; Company and Tickets in the sidebar (#724) ([a42df54](https://github.com/bromigos-org/bromigOS/commit/a42df54f5ba93792e9e52078e6873a9fcd2461de))
- Builders: a call ghost signed goes to the store with the key it signed (#725) ([528c760](https://github.com/bromigos-org/bromigOS/commit/528c760f9fb448acfc978eaf88a65aeb5f645b09))
- bromigos-ghost 0.1.23: Work I started, /fleet, and ghost login under your lab's CA (#726) ([a870cfa](https://github.com/bromigos-org/bromigOS/commit/a870cfaa72af287392e93176e8422d67289b40b0))
- hw: detect which GPUs llama.cpp can use (CUDA, Vulkan or none) (#727) ([915fffd](https://github.com/bromigos-org/bromigOS/commit/915fffd99a77901c8115c763d988c3500a062558))
- CI runners: a dated table of every CI job, its runner and lab fit; billed minutes unavailable (#728) ([ca30fa9](https://github.com/bromigos-org/bromigOS/commit/ca30fa9afc5922e2254ec9f714c3a4d108fc2587))
- bromigos-ghost 0.1.24: start screen, /next, /stages, ghost login opens your browser (#730) ([19935c4](https://github.com/bromigos-org/bromigOS/commit/19935c4ce6f94810408fba535b940b7353889843))
- bromigos owner-steps: the lab's jobs only its owner can do, one by one (#733) ([c41a0ab](https://github.com/bromigos-org/bromigOS/commit/c41a0ab5707c23aa928386ec57e31872c42addb2))
- Builder host: restarted with its package, its builders kept, every signal through pidfds (#736) ([f8dfbc4](https://github.com/bromigos-org/bromigOS/commit/f8dfbc4e87225b201a3de249c5e20a0203b3368b))
- Give package credentials to a pull request only once it is merged into main (#731) ([d71310a](https://github.com/bromigos-org/bromigOS/commit/d71310a8e4a89a44a131619854ed91f167d417ba))
- bromigos owner-steps: plainer words for a wrong name, no list, and a closed Google window (#741) ([55100b7](https://github.com/bromigos-org/bromigOS/commit/55100b773e01cad02391a38a8e84d483320ba969))
- Lab board: work out which running ghosts have gone quiet (status model and tests) (#740) ([8a7d5f6](https://github.com/bromigos-org/bromigOS/commit/8a7d5f69b5963a78d69e845bb7c02b1bb49845b5))
- bromigos-ghost 0.1.25: why the work waits, throughput, the loop guard says why, keys blanked in what goes back (#745) ([f8618b2](https://github.com/bromigos-org/bromigOS/commit/f8618b256847d9b191e7a19db8798beba5f15e99))
- CI: no re-run job while the repository is public; a newer push to a pull request cancels the older run in 16 more workflows (#737) ([4b3d560](https://github.com/bromigos-org/bromigOS/commit/4b3d5607271db0e7b7cd2390a35779537b92cd1a))
- Re-run once a job no hosted runner took; watch mcp standalone (#742) ([6aa5ea1](https://github.com/bromigos-org/bromigOS/commit/6aa5ea1567954db73d508fb22f0b42d1368f9940))
- bromigos owner-steps: reasons repeated whole, and a "Check again" list (#746) ([4c0109a](https://github.com/bromigos-org/bromigOS/commit/4c0109a848400d6cbe867a592ae0b0d058db7728))
- bromigos lab gateway-keys: say the builders' Vault token when BROMIGOS_BUILDER is set (#744) ([27b89cb](https://github.com/bromigos-org/bromigOS/commit/27b89cbc7f946a701bd290ffcd5baae367b62fd4))
- Package credentials: a private forge's jobs may ask too (#748) ([3208b27](https://github.com/bromigos-org/bromigOS/commit/3208b271707bd9e3fb3963a10b49fd1912519172))
- ISO: the credentials step finds its action again (#749) ([182f3bc](https://github.com/bromigos-org/bromigOS/commit/182f3bced32cdbdd8eaf33715f9dbece0638c73e))
- bromigos-mcp image: a fork's pull request can't reach the publishing job (#753) ([b322233](https://github.com/bromigos-org/bromigOS/commit/b322233db0e5a3ab502e3116f21e0f2d4bdadc36))
- installer tests: wait for the layout, not for a time, before measuring a step (#751) ([fb2d797](https://github.com/bromigos-org/bromigOS/commit/fb2d79775d0a0749acbd92f8b74967b6f9c13892))
- Builder host: a job that ends at once is said as ended; bromigos update says when a restart waits for work under way (#743) ([0378129](https://github.com/bromigos-org/bromigOS/commit/03781299b06aaa9c955553d79e2df59a2960631a))
- bromigos-ghost 0.1.26: what VECTOR did and why; a stopped Claude box frees its place (#755) ([2b27256](https://github.com/bromigos-org/bromigOS/commit/2b272560f97ec7cefc622ffd1bffc018f5dc79ea))
- CI runners: billed minutes per job attempt for one bromigOS run, from GitHub's record (#756) ([40e7c32](https://github.com/bromigos-org/bromigOS/commit/40e7c32c8d78bb8e8ba5eadc669ef24a013c9f96))
- bromigos shift doctor: show the shift doctor's reports and run it now through bromigos ghosts (#758) ([66d7bfe](https://github.com/bromigos-org/bromigOS/commit/66d7bfe989bb5a33cd4c498236466a0d2c57d173))
- main watch: a skipped run no longer hides a failure (#757) ([a6eb7f5](https://github.com/bromigos-org/bromigOS/commit/a6eb7f5dd6deaac59577446ff2cb6bc18db77217))
- VECTOR's messages and tickets can name the owner's message they come from (#747) ([8e350a8](https://github.com/bromigos-org/bromigOS/commit/8e350a82f3d9cb2986d5f07fbe347ec634ccdaf5))
- bromigos lab rollback: an app's earlier version runs again without git (#766) ([ffdd58b](https://github.com/bromigos-org/bromigOS/commit/ffdd58bd4ec672882f2e658147f16ab21a602c12))
- Keep lazygit recordings outside the fixture tree (#623) ([7e6806a](https://github.com/bromigos-org/bromigOS/commit/7e6806af0173ad4a86ff400339b57b73cc8d8ce3))
- Builders: queue_pr makes the review label when a repository has none (#729) ([bd23e85](https://github.com/bromigos-org/bromigOS/commit/bd23e85499a537d953587d07492544766b205122))
- VECTOR can read its own record: what it did on its rounds, and why (#775) ([574e477](https://github.com/bromigos-org/bromigOS/commit/574e477ee6ca05804cc2bdb568bace5908db8e42))
- VECTOR's tools: how the lab is (#762) ([c3dc4c0](https://github.com/bromigos-org/bromigOS/commit/c3dc4c0032392564dea89b4f01c1a980dec07285))
- bromigos ghosts facts: an owner says what another company's lead may ask (#760) ([d076038](https://github.com/bromigos-org/bromigOS/commit/d07603832a2be7044f4488cca1553263cf2aaf40))
- Lock launcher tests: fix the "text file busy" race behind the random fallback failures (#777) ([968eaf6](https://github.com/bromigos-org/bromigOS/commit/968eaf6aea4d5a848a2a015f04e7898b82af3a52))
- Give lazygit the world's colours from bromigOS's zsh defaults, unless you set LG_CONFIG_FILE (#778) ([1ff94bd](https://github.com/bromigos-org/bromigOS/commit/1ff94bdc6d3bb9e705c53cb7e3ea1e3563dc4b71))
- media: den TV and den colour-themes pictures drawn again, with their own headless job (#782) ([46e29a7](https://github.com/bromigos-org/bromigOS/commit/46e29a7d1d0e2de641a17c0541c5c7e766a06910))
- Theme switcher render: finish on a clean checkout, and say why a preview lacks its bar (#781) ([84ad501](https://github.com/bromigos-org/bromigOS/commit/84ad501b5ba5ca8f781798c4e28074ba4d74c721))
- connect google setup --use meeting: set up an account just for meetings, shown in the guide (#789) ([1a182ad](https://github.com/bromigos-org/bromigOS/commit/1a182ad8686e0e9e5e9eb5628dff4b72185c4666))
- Screenshots: draw the desktop tour only when its nested desktop is offscreen, with a test (#790) ([fdb9801](https://github.com/bromigos-org/bromigOS/commit/fdb980196a15ab6bc2d279b5a2137ef128df81a7))
- Ghosts manual page: explain ghost serve, and list the cast with Artist · Iris (#791) ([5647a3f](https://github.com/bromigos-org/bromigOS/commit/5647a3f467b9b77e1c50777c83af1293c5a700f7))
- Lab network reference: say which installer choices join by themselves (#794) ([641347e](https://github.com/bromigos-org/bromigOS/commit/641347ef8d30d7e5d3a2a3c948aa5fc67b5b2505))
- VECTOR's tool to set a ticket's priority (#754) ([aff14cc](https://github.com/bromigos-org/bromigOS/commit/aff14cc94ecfa7ceea1e72d10aa58a6380be7139))
- CI runners table: say when a fallback runner is not one GitHub hosts (#810) ([16f12d3](https://github.com/bromigos-org/bromigOS/commit/16f12d32be48d6a561b1b6adb389763725ecb056))
- Theming docs: the switcher's check imports Pillow as soon as it starts (#814) ([cd02df8](https://github.com/bromigos-org/bromigOS/commit/cd02df8409e3e6de37f459320267b3b3a4d7a827))
- Switcher render tests: an accept error in the silent compositor fails every watchdog test (#813) ([5404079](https://github.com/bromigos-org/bromigOS/commit/54040792f0854b6eee4c1ea0cec31af84bdfd14b))
- Manual: say connect token's wait ends at its limit, and a value nothing uses yet is said stored (#817) ([1b57286](https://github.com/bromigos-org/bromigOS/commit/1b57286386cede69ebb89d4a9223e037db0e6dd3))
- Theme tools: Cinder's four sounds, and a loop's edge fade for its smoking ground (#816) ([37cb250](https://github.com/bromigos-org/bromigOS/commit/37cb25077edae804d90271e2b1903a5b760c5b20))
- Google Cloud connect: refuse an access condition that has no rule (expression) (#819) ([c2567e7](https://github.com/bromigos-org/bromigOS/commit/c2567e7b3d9ef965465ccbeca2b462c4422e146f))
- Update docs and manual: explain the update's "waiting for ... to finish the work under way" line (#824) ([c98e772](https://github.com/bromigos-org/bromigOS/commit/c98e772281fa042a2394f8304cf29fa701c49382))
- Lab board: snooze a Needs you item until later, never past its expiry (#827) ([35323f2](https://github.com/bromigos-org/bromigOS/commit/35323f282f8726ce4c75e0940cbc2ab43dc35061))
- Graphics tests: write the modprobe stand-in from a short-lived sh, not the test process (#829) ([dfb49d6](https://github.com/bromigos-org/bromigOS/commit/dfb49d650b28fcaf13fda754836d3372c82189eb))
- Each builder runs in an area of its own, so nothing it starts can reach the person's login (#804) ([91de241](https://github.com/bromigos-org/bromigOS/commit/91de241b90bd92783dcb747413c7a28f1f6e3d30))
- Workflows: a package key goes to main's scripts only (#763) ([2ed8579](https://github.com/bromigos-org/bromigOS/commit/2ed8579ac48f77dae21c504f52b7add5d93b184a))
- bromigos-ghost 0.1.27: the Lead goes on with Claude when the ChatGPT plan runs out; ghost evaluate (#836) ([84bae69](https://github.com/bromigos-org/bromigOS/commit/84bae699171ba719d165ce2916257279add0e1ee))
- ghost setup: VECTOR's tools that start late still arrive (#833) ([3a4593f](https://github.com/bromigos-org/bromigOS/commit/3a4593f00f45d404c2a4095ebf733e9ab505c1a6))
- save_page says the page format itself (#834) ([1c0b5be](https://github.com/bromigos-org/bromigOS/commit/1c0b5beadf926013681b299ddffe9accda76d670))
- Den TV: the full-screen player stays open on NVIDIA, and comes back once in safe mode (#838) ([a355a7c](https://github.com/bromigos-org/bromigOS/commit/a355a7c222a292f34330f42e6f9dd8fd4ecf9f61))
- Release keys: a test that main is fetched by its whole name (#841) ([ebb4e24](https://github.com/bromigos-org/bromigOS/commit/ebb4e2438519060267dd196f3b04c9a122149742))
- A builder cut off by a restart says so and is sent on; never "working" while nothing runs (#837) ([ce34228](https://github.com/bromigos-org/bromigOS/commit/ce34228dfb9838ee8bc2fc911f7fef99cc3aa569))
- Den TV: the viewer in a window, and full screen with one button (#846) ([4259195](https://github.com/bromigos-org/bromigOS/commit/4259195ef9d7ae59f5dc1aca572b42dcdd9db673))
- One app: the shift opens in BRODEC, and bromigOS sends no notices of its own (#835) ([b1bf89d](https://github.com/bromigos-org/bromigOS/commit/b1bf89dacd63a17f1ac8dbac4bbb80d47a8ea466))
- Connect: bromigos connect chatgpt and copilot sign a company's plan in to this computer's fleet (#840) ([f384328](https://github.com/bromigos-org/bromigOS/commit/f384328cf1fd6e585c2078700c35a4b1b2a0e71f))
- Settings can pause every notification for a while, and turn an app off (#844) ([a9dfeac](https://github.com/bromigos-org/bromigOS/commit/a9dfeac978bb4fe27e8ab0904002eb3558cfe4c1))
- VECTOR's tools: evaluation, the store's answer on how the system does (#843) ([b2dc162](https://github.com/bromigos-org/bromigOS/commit/b2dc162dab079079777a0d55cb57eb9d4b72017e))
- Builder tests pass when git's name and email are set through the environment (#847) ([0618c6a](https://github.com/bromigos-org/bromigOS/commit/0618c6a262d6a1ed01a88158c04ad55ffc17f81a))
- Lab jobs: show each AI job's trust label (Lab only, Cloud allowed) in the desktop views (#845) ([4f15dd2](https://github.com/bromigos-org/bromigOS/commit/4f15dd23f6d02c465ac449186a783916a7561039))
- VECTOR's tools carry a person's own signed order from their ghost: stop, pause, resume, this first, tell the lead (off) (#849) ([442a165](https://github.com/bromigos-org/bromigOS/commit/442a165cd0de1af6e4c77e843114641654d42fda))
- Lab: one step puts the controller's key where the gateway's recovery job reads it (#848) ([1b07454](https://github.com/bromigos-org/bromigOS/commit/1b074541b8d148b4b3bf681aed2642f15eb35b71))
- bromigos-ghost 0.1.28: a spent plan is remembered; the company of the folder you are in (#856) ([26c702c](https://github.com/bromigos-org/bromigOS/commit/26c702caada5c53db614ba8131eece2960a55d75))
- Packages: publish never adds a version that goes down, or one commit at another hash length (#855) ([778a1bf](https://github.com/bromigos-org/bromigOS/commit/778a1bf460e66f05ad7cd6c8de80940aae9b63bc))
- Lab console: session notes go to the session the dialog named, and the mailbox line counts them (#868) ([3b9cc3a](https://github.com/bromigos-org/bromigOS/commit/3b9cc3a489bdb8a6d18e16074e028735ce50018a))
- bromigos context: export --memories carries VECTOR's memories; import files them in ECHOMANCER (#871) ([3383af4](https://github.com/bromigos-org/bromigOS/commit/3383af4390ae974b70bd1c0df846df58df44a42a))
- Start ghost from the desktop: an app entry, a menu line and a key (#880) ([4a66695](https://github.com/bromigos-org/bromigOS/commit/4a666952762f64a88a127bb509ee7d03cce9f08c))
- Rime: keep its code-based ambient sounds with a note, and check their config loads (#870) ([43389cb](https://github.com/bromigos-org/bromigOS/commit/43389cb0a6694124ae80cbee0e0dd9d3f6c0fbbb))
- Manual glossary: what a business is, and how it relates to a company and its manifest (#883) ([0888853](https://github.com/bromigos-org/bromigOS/commit/0888853f8f06100d192d261ea2dc185033b8c213))
- Manual: what VECTOR starts by himself, asks first and never does, and how to stop him (#888) ([1550fb2](https://github.com/bromigos-org/bromigOS/commit/1550fb29a2ef0feacf7d4ddf91937636bb9760bb))
- Homelab: a PHOTO BACKUP tile shows when Immich last backed up a photo (#889) ([9c2d1bd](https://github.com/bromigos-org/bromigOS/commit/9c2d1bd84a6fae4c2e56422e938fda30b39f5a77))
- Lab console: the proof shelf offers only what the store accepts, and keeps its place (#890) ([bf3105a](https://github.com/bromigos-org/bromigOS/commit/bf3105a7f1463149b616c02e7152ede0084b1004))
- Salvage scan: flag parts known to cause trouble, with a tier, and whether the log shows it now (#892) ([3b00aa3](https://github.com/bromigos-org/bromigOS/commit/3b00aa36c87b2f463e91d04ca9446859fed7e791))
- Welcome tour: four health cards and a People panel on its first-look page (#893) ([e3c69dd](https://github.com/bromigos-org/bromigOS/commit/e3c69ddb7e98aea8acba569a9dd14354308fd799))
- Desktop: a test that a session's proof shelf loads from the store and Preview, Seal, Revoke work (#894) ([c35fb1d](https://github.com/bromigos-org/bromigOS/commit/c35fb1ddf37161f12d25cc1b1f32a0a2f9d41eb8))
- Home: a read-only SMART PLUGS tile with a Hard Power Cycle button, marked planned (#896) ([8a3ba0a](https://github.com/bromigos-org/bromigOS/commit/8a3ba0a1e6127e7b73c45eafa612cc278926f1e9))
- Desktop: a backup status card that takes the feature's name and its status as props (#897) ([6cc42dd](https://github.com/bromigos-org/bromigOS/commit/6cc42dd69a46988e90e120df1d91b18001ac9027))
- Welcome tour: a Host this button on the Your lab step goes straight to a hosted lab's code (#898) ([40ed914](https://github.com/bromigos-org/bromigOS/commit/40ed914c1a02e7e093f0490d36db37d9905cfe14))
- bromigos lab worker: switch this computer in or out of the lab's cluster work (#899) ([5627021](https://github.com/bromigos-org/bromigOS/commit/562702123d24d690862a3c2fa1dad04a5d46a48a))
- Desktop: a test that a session's notes save to the store and load as waiting (#900) ([ee71326](https://github.com/bromigos-org/bromigOS/commit/ee7132661376c1514e41327a1d97efad483f37a7))
- media: test that status reports bromigOS's own manifest and lock correctly (#901) ([423227a](https://github.com/bromigos-org/bromigOS/commit/423227a8aa22dc12da8d59dec836f3ad8456a0f1))
- A builder is told when its queued pull request waits for it (#903) ([4a473e6](https://github.com/bromigos-org/bromigOS/commit/4a473e6132f59f4f42900a6bde407a5aeaabf948))
- The builder host can read the builders' sign-in, and says so at once when it can't (#904) ([5425a29](https://github.com/bromigos-org/bromigOS/commit/5425a29b34f20152e4cb11f17266085351242d26))
- The builder host's service isn't left failed after a normal stop (#908) ([8b9c45d](https://github.com/bromigos-org/bromigOS/commit/8b9c45d752531f892b0e89f5ee184c797faa3070))
- No builder starts in a public repository (#909) ([c59a912](https://github.com/bromigos-org/bromigOS/commit/c59a912834b7579daf6d166f942c0575561b3659))
- A builder in a public repository shows nothing of its card (#910) ([57b0cd6](https://github.com/bromigos-org/bromigOS/commit/57b0cd68befd3e7559f1968f25cd2463401af1ea))
- A builder can work in a repository on the company's own Git server (#911) ([5a38ba0](https://github.com/bromigos-org/bromigOS/commit/5a38ba07e5b3a29d2d3a5e216d05534fb01b5a4f))
- The weekly lab catalog run leaves its change on a branch and never writes to main (#912) ([a4084b5](https://github.com/bromigos-org/bromigOS/commit/a4084b5c41fca0559fc2c26af5bc2f215e5919b1))
- bromigos-ghost 0.1.29: a linked work folder keeps its company (#917) ([844be36](https://github.com/bromigos-org/bromigOS/commit/844be36b9e8201f54378e959d76b175cb2f0704a))
- A release that lands on our own git server starts at GitHub, once (#916) ([baa0d79](https://github.com/bromigos-org/bromigOS/commit/baa0d792efd78eed6750c03df937649cfaa6a68c))
- ghosts take: fetch a ghost's work with its hooks and settings held back, then open the agent (#918) ([6066857](https://github.com/bromigos-org/bromigOS/commit/60668576126487e84a411cd701d3bfac1ba20cd0))
- bromigos-ghost 0.1.30: other folders' settings need their own yes (#919) ([d11596d](https://github.com/bromigos-org/bromigOS/commit/d11596d5c49567864fc19a9c55b8999374a1e294))
- The checks a change needs before it lands on our own git server (#920) ([a4f6f58](https://github.com/bromigos-org/bromigOS/commit/a4f6f589bf36b1466ef503a73def2aac62d3be57))
- Trace the reported launcher Xvfb failure through public history (#921) ([d31fc70](https://github.com/bromigos-org/bromigOS/commit/d31fc70c3cf8eab885ff31887a1efc16428d3954))
- A check whose machine is lost is tested again, not taken for a failure (#922) ([51a5081](https://github.com/bromigos-org/bromigOS/commit/51a5081537f19429f657c77a97ef56dd15007c9a))
- What needs a machine isn't waited for where there is none (#924) ([733b724](https://github.com/bromigos-org/bromigOS/commit/733b724da9aa27a344c20ba55cc34bfef7da3df7))
- Nothing is published before the tests that need a machine have passed (#923) ([b323e04](https://github.com/bromigos-org/bromigOS/commit/b323e04315ec3b059dfca19911ad3efbbcfeae30))
- A machine test that never started is no pass (#925) ([cc5689e](https://github.com/bromigos-org/bromigOS/commit/cc5689e2bcf40b010013ccd8cf9775937074f99b))
- The core package's build fits on our own git server's runners (#926) ([62b8b70](https://github.com/bromigos-org/bromigOS/commit/62b8b70438429d907b22915f0944587aee0f9489))
- The agents' branches don't start the checks on our own git server yet (#927) ([eb1ac5c](https://github.com/bromigos-org/bromigOS/commit/eb1ac5ca6bf3286d14e12a307d09bb16bf4f4012))
- The board's page tests wait three times as long in CI, and say a failure at once (#928) ([0c89918](https://github.com/bromigos-org/bromigOS/commit/0c89918ad2413bfc3e461c465340711961042f2a))
- Scheduled releases: a candidate every weekday, stable on Fridays, bromigos-ghost follows ghost (#735) ([033e05c](https://github.com/bromigos-org/bromigOS/commit/033e05cf79175946aeacabab59602d36f7e19fcd))
- bromigos lead: one ghost session that stays, and messages into it that are never yours (#930) ([b14b5dd](https://github.com/bromigos-org/bromigOS/commit/b14b5dd22f32cdffca0db980c7a4345963e5a49d))
- Release pull requests ask for their review themselves (#931) ([e38d86a](https://github.com/bromigos-org/bromigOS/commit/e38d86a2fdd0ef157104eb98fbaa161df0f31e73))
- Tidy references in the coordinator's MCP page (#933) ([51a11c8](https://github.com/bromigos-org/bromigOS/commit/51a11c8c4a315c76fc464474f40e3e71c340fe68))
- The release's privacy check takes ghost's own name for no person's (#934) ([b321396](https://github.com/bromigos-org/bromigOS/commit/b32139604756629f90fc8550741a7a6017046b42))
- bromigos-ghost 0.1.31 (#935) ([c639223](https://github.com/bromigos-org/bromigOS/commit/c639223eb28768735e520578f15365ecc591c92f))
- The manual says which days a candidate comes, and on which channel ghost arrives (#938) ([6631781](https://github.com/bromigos-org/bromigOS/commit/66317813022cb945f0516303677de6078a61ad70))
- The desktop says Note, Steer, Queue, Interrupt or Stop for a message to a ghost (#863) (#939) ([1d4c02d](https://github.com/bromigos-org/bromigOS/commit/1d4c02d3d86af66423b0343dfd65c62754f6ca0d))
- lazygit no longer rewrites our settings on its first start (#770) (#940) ([4adbb8b](https://github.com/bromigos-org/bromigOS/commit/4adbb8b82a8d9c13fed6348f20c451ea8702f17a))
- VECTOR sends a builder's pull request in for the one commit it read (#937) ([24391a8](https://github.com/bromigos-org/bromigOS/commit/24391a84bd82bc6281006c7c7ef0a57bdfe1aace))
- bromigos lab: the way back for Argo CD without your own Git server (rollback --all, argo-source) (#953) ([0dd352f](https://github.com/bromigos-org/bromigOS/commit/0dd352fab5280685adaf312238b0eef96dc8c21e))
- Tests show the Sway OSD and i3 theme hooks keep going after a command is refused (#955) ([69b47d8](https://github.com/bromigos-org/bromigOS/commit/69b47d8e767edee16f8f516eb511c9c74decf4ee))
- bromigos lab argo-source github: one commit per app, from a record of its present sources (#957) ([664cdae](https://github.com/bromigos-org/bromigOS/commit/664cdae60316599f8fadeee25b51dd3fa963086e))
- Run one catalogue job per confirmed Hard Power Cycle and ask again for invalid codes (#956) ([1dbcff2](https://github.com/bromigos-org/bromigOS/commit/1dbcff2505bdcefe773e686f2d5ac3332f1587fa))
- Every check can run on a machine of its own on our git server (#948) ([edb2b2e](https://github.com/bromigos-org/bromigOS/commit/edb2b2ef1e7deddd1d3e8a1342ee0a1e781c9ca4))
- A builder hears once for each commit that its pull request waits for it, whoever started it (#950) ([9e6a4e7](https://github.com/bromigos-org/bromigOS/commit/9e6a4e70fdbb65f52d632833906436603253cb4f))
- A test checks Sunder's planned-world design holds every part and stays provisional (#963) ([da39bbf](https://github.com/bromigos-org/bromigOS/commit/da39bbf80e315a27bc6c7373be3ae5ebea056299))
- Theme switcher: accept the den's shared Mire and Tidewell palettes (#964) ([fed638a](https://github.com/bromigos-org/bromigOS/commit/fed638aa9f1661e9de03115071b57bb9c65b5adb))
- Installing the builders' host keeps what its seat signs in with, and says when it can't (#968) ([d38a84b](https://github.com/bromigos-org/bromigOS/commit/d38a84bab348f2fda0ce030c0465223f6ae87886))
- The coordinator's tools have a read-only door: read, beside act (#969) ([e89d268](https://github.com/bromigos-org/bromigOS/commit/e89d2683c0545cf2af2723e13263be1656a37f36))
- bromigos lead tell says which coding session it speaks for; ghost's signs from the Nerd Font (#967) ([e1a51ae](https://github.com/bromigos-org/bromigOS/commit/e1a51aef54fc8fe116d912ccd9cfbba2e97bb597))
- bromigos update adds read to ghost's list of read-only tools (#971) ([fe944b5](https://github.com/bromigos-org/bromigOS/commit/fe944b52260db91f1958f414e9b36efbfe4a8851))
- Claude Code and Codex get ghost's tools by themselves (#972) ([ec42e1d](https://github.com/bromigos-org/bromigOS/commit/ec42e1d2501d5b1d2cc85068c420104143f0e671))
- file_ticket: VECTOR's yes can go with the filing, and what is missing is said at once (#970) ([923483e](https://github.com/bromigos-org/bromigOS/commit/923483ef85ad998d7c33815a1cfd9d8581032bea))
- The builder host says that a builder's messages are its own (#977) ([2fd5567](https://github.com/bromigos-org/bromigOS/commit/2fd5567ea9d403c0000f9f2a4f731e06123a0b07))
- bromigos-ghost 0.1.32 (#979) ([2e15cff](https://github.com/bromigos-org/bromigOS/commit/2e15cfffb7a693d8fecec9c7a73d543e42c1f244))
- Two tests that failed on a busy runner (#954) ([95027d0](https://github.com/bromigos-org/bromigOS/commit/95027d09500d358ca38e29277180ed3e97f328ca))
- route_ask: the fleet by default in every repository, and the ticket says who asked (#980) ([e76b72e](https://github.com/bromigos-org/bromigOS/commit/e76b72eaeb5c26f55e9537bf5c8248f7178eb64c))
- bromigos lead shows in Herdr's list of agents (#981) ([aa8afba](https://github.com/bromigos-org/bromigOS/commit/aa8afbaa46aaa01ed90f4151f0b9c8f14f78d650))
- After an update the Lead's rules and the tool server are the new ones by themselves (#982) ([7e513a1](https://github.com/bromigos-org/bromigOS/commit/7e513a144dbca25cf91c61a612f8b97b8e753a7e))
- bromigos-ghost 0.1.34 (#984) ([03217d7](https://github.com/bromigos-org/bromigOS/commit/03217d7402c2da7e91c138f50a06957ba17e2ee4))
- Say that the Lead may start a builder after `bromigos lead tell`, in its own name (#975) ([17563c6](https://github.com/bromigos-org/bromigOS/commit/17563c69925b9dae4a2e9c499144aa318b96d2a1))
- Lab commands: a failed loop item says its reason (#987) ([5257a19](https://github.com/bromigos-org/bromigOS/commit/5257a1976db68c6fe2e47d41ca8535cdfbc54e0d))
- The Accounts screenshot has its media entry, naming both pages that show it (#986) ([1899514](https://github.com/bromigos-org/bromigOS/commit/1899514d14df40298415b87e47c1acfa4bf28e58))
- The ghosts' client tests have Node.js, for a test that loads the board's routes (bromigOS#932) (#988) ([d9dfe93](https://github.com/bromigos-org/bromigOS/commit/d9dfe93e1910268f2cf2b2f4cd22d463201c96bb))
- Live: regression tests that hold the actors' motion across frames (#993) ([3b72b45](https://github.com/bromigos-org/bromigOS/commit/3b72b4501602ea3dae386fcf7c0a6dcec419c1b5))
- Media: refresh the nine manual pictures of d325b48 from today's code (#990) ([de59507](https://github.com/bromigos-org/bromigOS/commit/de59507d8a844c15752f37e44ba9cc25b3bbed1f))
- The Lab board gets a Mail view, drawn from local fixtures (#994) ([e7c27d7](https://github.com/bromigos-org/bromigOS/commit/e7c27d705947717cbe883cba99705cfa5226dd90))
- bromigos-ghost 0.1.35 (#995) ([f61fb6c](https://github.com/bromigos-org/bromigOS/commit/f61fb6cfa3114411bb5a2c50d1dd5f4a341c5b4f))
- CI: ask GitHub for a Mac more than once (#996) ([9d628f3](https://github.com/bromigos-org/bromigOS/commit/9d628f36846e80beffac1ca847c2543772f42e51))
- CI: all jobs without a Mac are asked for again together (#997) ([0fc2051](https://github.com/bromigos-org/bromigOS/commit/0fc20519596cc80811e06d51081ffb086de3445d))
- Tests: a stand-in edition ends 30 days from now, not on a fixed day (#1006) ([37b3d2b](https://github.com/bromigos-org/bromigOS/commit/37b3d2b069546b13364b058d99b200039335e0eb))
- Release: don't wait for a scheduled run on the merge commit (#1005) ([4267e51](https://github.com/bromigos-org/bromigOS/commit/4267e51e8cd267f570cbbe6a9a1b0f8f13f89245))
- CI: ask for a Mac for up to six hours (#998) ([c9b9299](https://github.com/bromigos-org/bromigOS/commit/c9b929982c1212c4e707bddb648bcac1371750a8))
- The Lead's ghost keeps current copies of the repositories it works with (#1004) ([677ebfd](https://github.com/bromigos-org/bromigOS/commit/677ebfd2ac09eae20105309571e953cbd24706e9))
- Release schedule: a release blocker can name its own end (#1008) ([bc6d584](https://github.com/bromigos-org/bromigOS/commit/bc6d5844b9d1a12f39045dcdc8b457c0bbbc0ce5))
- bromigos-ghost 0.1.36 (#1009) ([8aa810d](https://github.com/bromigos-org/bromigOS/commit/8aa810d22244e3e176ba9b61500eef70133f65ca))
- CI: the desktop's tests run when their stand-in store changes (#1007) ([8339472](https://github.com/bromigos-org/bromigOS/commit/8339472dab3150a625b2c124803571920c5febda))
- The Lead's rules: work from another session or a ghost is taken on (#991) ([255eba3](https://github.com/bromigos-org/bromigOS/commit/255eba36516514c26abedeb055f8f8ae520c7895))
- The OpenCode ghost runs comes as a package, installed by root (#966) ([91b101e](https://github.com/bromigos-org/bromigOS/commit/91b101e9a9fc20f373d1d742ea486b19e382c96f))
- bromigos-ghost 0.1.37 (#1015) ([feb29b5](https://github.com/bromigos-org/bromigOS/commit/feb29b5fc169fbb2387d373e5a455ea65729649f))
- VECTOR's tools answer everything about one pull request in one call (#1017) ([5e80445](https://github.com/bromigos-org/bromigOS/commit/5e80445d0a70c128d8397748c021453bcbf70ccf))
- A builder's start waits in line, and it says which points are met (#1019) ([05b9d87](https://github.com/bromigos-org/bromigOS/commit/05b9d87fbf7eb49b4af0991af2708fa5118aa036))
- bromigos-ghost 0.1.38 (#1021) ([622b0e5](https://github.com/bromigos-org/bromigOS/commit/622b0e5fa0b1c7b3c68b0687116fc6c73b560434))
- VECTOR's tools say why a ticket waits, or everything that waits by cause (#1018) ([d96eccb](https://github.com/bromigos-org/bromigOS/commit/d96eccb960c86f0fd7c501ac0aa9599adaf60422))
- bromigos-ghost 0.1.39 (#1024) ([4aecd10](https://github.com/bromigos-org/bromigOS/commit/4aecd104f7694f93d77733cb4b8ccd112230f573))
- What a builder says and does reaches its session in the store (#1022) ([897171c](https://github.com/bromigos-org/bromigOS/commit/897171c42e8030c6b898ad27f2e9ebc875d7e614))
- The watch on main names a push that never got a machine (#1026) ([c768a0f](https://github.com/bromigos-org/bromigOS/commit/c768a0faaea8a3ce86fbfee56716728936613114))
- VECTOR's tools for a Mac are tested on one before landing only when the change has something special to it (#1023) ([60eaed8](https://github.com/bromigos-org/bromigOS/commit/60eaed8d10b9ac33728183a1a8facb4c0380cfae))
- A builder is told that a commit lands nothing (#1027) ([7434c94](https://github.com/bromigos-org/bromigOS/commit/7434c941c78b9f903cfe7aeb37d5b7ef76f659df))
- VECTOR's tools hand an existing ticket to the fleet and say what came of it (#1028) ([f84f9d0](https://github.com/bromigos-org/bromigOS/commit/f84f9d05b2ec259c842dc80886999900db5b67f5))
- VECTOR's tools say whether something they sent or changed really happened (#1020) ([012fd89](https://github.com/bromigos-org/bromigOS/commit/012fd891968d4a7030b02bce54e3f6da300dc8e8))
- VECTOR's tools find what is about the same thing, or say that nothing fits (#1029) ([6687b66](https://github.com/bromigos-org/bromigOS/commit/6687b668e878bb14f113d8efee3231a49359cb85))
- bromigos mcp: a tool ahead of its store says so; why_waiting takes several at once (#1037) ([af0ad57](https://github.com/bromigos-org/bromigOS/commit/af0ad577b9dbe39e2eafb7457354bfbaf8efe318))
- VECTOR's tools call a session that builds a builder session (#1030) ([44a8d3c](https://github.com/bromigos-org/bromigOS/commit/44a8d3c532ab64d43dea49abb57a263777e53a9e))
- bromigos mcp: a ticket's exact number finds the run that carries it (#1036) ([c343aeb](https://github.com/bromigos-org/bromigOS/commit/c343aeba48ad1174c4d0dd7019cab511dc1d793e))
- Release notes: a known issue stays until somebody takes it off the page (#1042) ([18280cc](https://github.com/bromigos-org/bromigOS/commit/18280cc53be5a156c27a7441f3f3fa4add66e2c9))
- VECTOR's tools say of each try who was to write it and what refused it (#1032) ([19e03ac](https://github.com/bromigos-org/bromigOS/commit/19e03ac389ea3d33e46eac4a62d01b235404d16c))

### VECTOR (bromigos-vector)

#### Added

- VECTOR starts at login and comes back after a crash (bromigos-vector.service) (#60) ([f760fdf](https://github.com/bromigos-org/vector/commit/f760fdf7e61e5131c3a8ef4d5f925ebc78dfe421))
- Memory corrections, a nightly view of the memories corrected in the last day (#35) (#67) ([db1cd3a](https://github.com/bromigos-org/vector/commit/db1cd3afc1638e20e75d1bd3ffe8257a10b1faa5))

#### Docs

- docs: explain how memory corrections preserve original quotes (#69) ([a6663fb](https://github.com/bromigos-org/vector/commit/a6663fb1f581637867728db08c1ed3fc66194e40))

#### Other

- Keep VECTOR's draft check to the owner's exact request (#59) ([558f2f3](https://github.com/bromigos-org/vector/commit/558f2f3f1c85535447fbb27182690818d2d5dd39))
- Recall the correction in place of a note corrected once (#61) (#62) ([9535d8c](https://github.com/bromigos-org/vector/commit/9535d8c90d00ebcd44239bbf272cec7d6a6d2d56))
- CI: run the memory corrections and draft scope tests offline (BROMI-426, BROMI-2674) (#63) ([1555031](https://github.com/bromigos-org/vector/commit/15550313a98c2b979b485fdfc7c293afa166d9f5))
- Keep a corrected memory's original quote, linked both ways (#34) (#64) ([e4d5308](https://github.com/bromigos-org/vector/commit/e4d53088031fa14dbbd47cd114fa689ad9c42481))
- Shift: "show me GS-12" opens one session on a screen, and changes nothing (BROMI-989) (#65) ([c4d6303](https://github.com/bromigos-org/vector/commit/c4d6303a3087a362fcf649dbe3381ca20b46da54))
- CI: Arch from GHCR, not Docker Hub; a check that every CI image pulls (#66) ([d473337](https://github.com/bromigos-org/vector/commit/d473337350c1fbe49f64aa307ac307089fce0eff))
- VECTOR explains a burst of lab alarms once, and names himself at the gateway (#72) ([fdfde96](https://github.com/bromigos-org/vector/commit/fdfde96cdcd1d8db7dd4a7e9190bd7f794f4fb82))
- media: the console picture is fresh again, checked against a new render of the current code (#74) ([4d34f88](https://github.com/bromigos-org/vector/commit/4d34f88263192b4440192fa9ce0d761b1e2f02a5))
- README: explain that VECTOR gives a burst of lab alarms one explanation (#76) ([800c9f6](https://github.com/bromigos-org/vector/commit/800c9f6686afcef0987bccd055dcfd1fb737842d))
- README: give each diagram a caption that asks and answers one question (#78) ([cc30681](https://github.com/bromigos-org/vector/commit/cc306817481419a1ad830966077a08807655590c))
- Document automatic VECTOR service restarts after upgrades (#82) ([b561c01](https://github.com/bromigos-org/vector/commit/b561c01107321d3dd7f1f7d5cd19846e3eb05a2d))
- Explain how VECTOR identifies itself at the model gateway (#84) ([a7d1ea8](https://github.com/bromigos-org/vector/commit/a7d1ea87a4db11f9455b77d0505cece0da0732fb))
- Show me a ticket: the event feed carries its state and its pull request's link (#86) ([a11c5c0](https://github.com/bromigos-org/vector/commit/a11c5c04df2eb63ef46c2ff4ec3a693b605cd891))
- Test that the draft scope check reads the whole draft, with no item cutoff (#89) ([6666f08](https://github.com/bromigos-org/vector/commit/6666f08c0ec0483a0d13613e5beacd60e3904e9f))
- Let owners confirm paraphrased and multi-part VECTOR drafts (#85) ([dfbc53f](https://github.com/bromigos-org/vector/commit/dfbc53f5f7455600cd2f8749ff7e71b01efd13a2))
- Flag rules in the coordinator's memory that have no company copy after a day (#92) ([0024998](https://github.com/bromigos-org/vector/commit/0024998adf743e5c1a127ae4f70ad9cc8b8dcc8f))
- Show all three VECTOR diagrams inline with numbered captions (#94) ([7a8b481](https://github.com/bromigos-org/vector/commit/7a8b4816523e2cb1e902a85c0c18d6dd627243f9))
- Queued work goes to the lead without making Sir wait for its answer (#98) ([7462abc](https://github.com/bromigos-org/vector/commit/7462abc47abb6524ec6c61815b9053e526be10c9))
- Let VECTOR's desktop console file tracker items when asked (file_item intent) (#100) ([df4ec15](https://github.com/bromigos-org/vector/commit/df4ec15e4619e6ed8d430772b9a621b2c6087448))
- In a call, VECTOR's holo projector shows the ticket he shows, with its state and PR link (#109) ([658aaee](https://github.com/bromigos-org/vector/commit/658aaeebfbad7de2a24c7be22c6e0de4133727a2))
- Tell an edited memory note from a replaced one (#112) ([7e0f75c](https://github.com/bromigos-org/vector/commit/7e0f75c17197c4e03184ba297d8d8721740a0ea2))
- VECTOR moves a draft's extras to suggestions instead of filing them (#114) ([cb2b8df](https://github.com/bromigos-org/vector/commit/cb2b8df5309f72b51a04059d5a3b4a621c6dee8d))

## [0.1.9] - 2026-12-14
<!-- release: 0.1.9 -->

Since v0.1.8. In plain words: the manual's What's new (manual/src/whats-new.md).

### Fixed

- Bromigos mcp: the coordinator's server answers again once the session store is back (#548) ([1295fc0](https://github.com/bromigos-org/bromigOS/commit/1295fc00256f3ec7eae15e48c924748720fc0e71))

### Desktop

- desktop tests: run the lock screen's config tests on the real hyprlang, none skipped (#541) (#557) ([1e2a16a](https://github.com/bromigos-org/bromigOS/commit/1e2a16adab17c28edb674a2998dfcf51a5d29508))

### Themes and art

- theme: niri's borders and focus ring take the active theme's colours (#508) ([2ac40af](https://github.com/bromigos-org/bromigOS/commit/2ac40afdb0a0d867f4c02709badd8768533fa6e6))

### Homelab

- lab catalog: weekly refresh 2026-12-08 (metadata, pending review entries, archive) ([7b25eb7](https://github.com/bromigos-org/bromigOS/commit/7b25eb753e6f4ce5879e605a2655d7691ad6cc9b))
- lab: bromigos lab vault apply TAG, the lab's Vault policies by the lab's own playbook (BROMI-709) (#501) ([0c542b2](https://github.com/bromigos-org/bromigOS/commit/0c542b24758ed0dcc6ad50f8c90d66ef41b633d6))
- homelab tests: a home of their own, never the developer's lab config (#529) ([f7ec730](https://github.com/bromigos-org/bromigOS/commit/f7ec730c905bb908d7e3d07a11c31d0787139b62))

### VECTOR

- vector status names the refused sign-in; this computer's pages look like the account pages (#563) ([bcda4d8](https://github.com/bromigos-org/bromigOS/commit/bcda4d817ed17ba72c6555f214d2ce954031ecd5))

### Docs

- docs: why the lab's names might not resolve on a joined desktop, read from the code (#536) ([f8a107e](https://github.com/bromigos-org/bromigOS/commit/f8a107e1b47022dc0e2eee484faf4d6224ac1e39))

### Other

- board: run a pinned ShellCheck image; fix test.sh's grep pipe race (BROMI-1596) (#434) ([5021fc5](https://github.com/bromigos-org/bromigOS/commit/5021fc5f5d8556afdf492ad3ceb5eeb05780a763))
- ghost with bromigOS: the bromigos-ghost package and bromigos ghost setup (BROMI-1605) (#437) ([5e8bb15](https://github.com/bromigos-org/bromigOS/commit/5e8bb159ca6f4deab6b7ad4058b66cf1751df062))
- bromigos update installs the bromigos package on a desktop that lacks it, so older installs get ghost (BROMI-1605) (#438) ([ed3b495](https://github.com/bromigos-org/bromigOS/commit/ed3b49515ad5ad6bb35d34008f9b9addb90ddb18))
- bromigos-ghost 0.1.1: parallel jobs and tickets from a session (BROMI-1608, BROMI-1609) (#439) ([ec2eeae](https://github.com/bromigos-org/bromigOS/commit/ec2eeae870515310716f3564d58b490b06410dbb))
- ghost 0.1.2 and bromigos ghost setup connects your company's tickets (BROMI-1610) (#440) ([dd417c3](https://github.com/bromigos-org/bromigOS/commit/dd417c3c10bf369dcce75819d7356cdb89cbc1b2))
- bromigos ghost setup connects your company's tickets with nothing to fill in (BROMI-1610) (#441) ([e5aa249](https://github.com/bromigos-org/bromigOS/commit/e5aa2495ba66eff9425357103eda98899e564284))
- Desktop CI: the shift calendar's clicks on real GTK 4, required (BROMI-404) (#377) ([414cc6e](https://github.com/bromigos-org/bromigOS/commit/414cc6e9692f63b65ef5190a13247eb4b5431498))
- bromigos ghosts mcp: MCP 2026-07-28, tool hints and output schemas (BROMI-1670) (#442) ([3acf17d](https://github.com/bromigos-org/bromigOS/commit/3acf17df5157b45159eea23372a4e41cfbe5639e))
- Lab connectors: sign in with your own account, the MCP 2026-07-28 way; Notion first (BROMI-1671) (#443) ([4e0bf3a](https://github.com/bromigos-org/bromigOS/commit/4e0bf3a4d9d8ae4dbf0345546611ef263881af8e))
- Explain why ghosts status cannot read runs on a default independent fleet (#444) ([e01ec74](https://github.com/bromigos-org/bromigOS/commit/e01ec74a381b7c09ee1b459a015693032d08c064))
- bromigos-ghost 0.1.3: jobs across several of your own computers' models (BROMI-1807) (#445) ([506480b](https://github.com/bromigos-org/bromigOS/commit/506480b947117d72e648ae834a9c6fddd45363e1))
- Manual and ISO docs: what to do when balenaEtcher fails with requestMetadata (BROMI-1826) (#446) ([abe16ed](https://github.com/bromigos-org/bromigOS/commit/abe16ed45796091a47ef8ca9806770290f05eeaf))
- connect: put the terminal back after Claude Code's screen, and Ctrl-C ends long waits (BROMI-1828) (#447) ([4dfa0f2](https://github.com/bromigos-org/bromigOS/commit/4dfa0f280b0d9ab37b31195d3b37a23cbdda7bec))
- bromigos-ghost 0.1.4: ghost finds your Claude Code and Codex sessions by itself (BROMI-1827) (#448) ([5f15853](https://github.com/bromigos-org/bromigOS/commit/5f1585390d68664de13007ff9ccc06a6f49e0bc0))
- connect google: sign in through this computer when the lab's address hangs; setup's plain words, public redirect, answers asked once (BROMI-1839) (#449) ([e160392](https://github.com/bromigos-org/bromigOS/commit/e16039232cd7196d54aa4b1eae9bef9b020d7307))
- connect gcloud: roles.run_as is reconciled too; acting as a runtime account the file no longer gives is taken away (#454) ([61ac985](https://github.com/bromigos-org/bromigOS/commit/61ac985940f09ec0c0069e5b7362a97190c8877b))
- bromigos mail: the founder's send switch per mailbox, the sends waiting, and Send (BROMI-1838) (#450) ([0ca0e59](https://github.com/bromigos-org/bromigOS/commit/0ca0e59abda0f73d6f8149935f4098ac2664abfc))
- bromigos import claude-export: a Claude Team export handed to the lab, masked, one conversation at a time (#452) ([5b462f4](https://github.com/bromigos-org/bromigOS/commit/5b462f49403f2f30ecd293e39636ad0af119a955))
- connect google: ask the lab whether its sign-in clients are there before any question (BROMI-1840) (#451) ([aa7939f](https://github.com/bromigos-org/bromigOS/commit/aa7939f65f4aa2dcd7d96383f9620cb600492291))
- bromigos desk sign-in: sign VECTOR's seat in with one command (BROMI-1847) (#455) ([958c839](https://github.com/bromigos-org/bromigOS/commit/958c839a73aaa2443e5d323445487b83a7423143))
- connect gcloud: say each read of the plan; connect: type-ahead never answers a question (#453) ([b71c3b8](https://github.com/bromigos-org/bromigOS/commit/b71c3b8340f655aa4ec3a9b1aedc83d964210dd2))
- connect gcloud: a meet event topic, published to by Meet's push account, with Workspace Events on (#456) ([b51d69b](https://github.com/bromigos-org/bromigOS/commit/b51d69b5c972d3d7c1f815d2bed13d5c080d9f7c))
- bromigos desk doctor: the desk's green or red list, with each red line's fix (#457) ([11e5852](https://github.com/bromigos-org/bromigOS/commit/11e5852c54297f67918fda963ceba27ff16bebb6))
- bromigos desk sso: set up VECTOR's seat to sign in with no password, once per company (#458) ([c0baded](https://github.com/bromigos-org/bromigOS/commit/c0baded7154b5a58f78b9043ebb118139758ef07))
- bromigos lab identity add: a platform service identity ready in one step (#459) ([9993fce](https://github.com/bromigos-org/bromigOS/commit/9993fce26230859a3c87d9a5145aead7b6f462b3))
- Packages publish again: shim pinned to Fedora's released 16.1-7, Koji pins checked (#461) ([491a694](https://github.com/bromigos-org/bromigOS/commit/491a6941d7b2be408231f87a7d7e7a5a3eb3d242))
- bromigos ghosts tracker: documented, with its screen, options and where else it shows (#476) ([48dd363](https://github.com/bromigos-org/bromigOS/commit/48dd363eff45acdf9d6964782e42e8523dfef561))
- bromigos desk sign-in: a desk run that failed is said in one line, not waited on (#474) ([2bc1846](https://github.com/bromigos-org/bromigOS/commit/2bc184664835f8bc37749729d0a03ec03c3a5674))
- bromigos mcp: the coordinator's MCP server, read tools, as a seat of its own (#467) ([fc02b2b](https://github.com/bromigos-org/bromigOS/commit/fc02b2bdfa9e56a72bbcb70360d4c72381f2cf75))
- Manual and board docs: the Lab board's Command Center, every company's week, the shift window's default (#477) ([e3b41b4](https://github.com/bromigos-org/bromigOS/commit/e3b41b4a45da408b71d2351c4ba1293ad11743dc))
- board web: make the contract's jobs on the samples' own clock (#482) ([499dfbc](https://github.com/bromigos-org/bromigOS/commit/499dfbc40d91aecfe9415a708ed2eabc12a49316))
- bromigos mcp: the write tools, each keyed and audited by: coordinator (#470) ([f29dca1](https://github.com/bromigos-org/bromigOS/commit/f29dca135cf472a7e9acdd05b3f2fbbdc6d581be))
- bromigos lab identity and update: no repo paths, no stale-hash warning, no "restart it yourself" (#475) ([0ddc5f6](https://github.com/bromigos-org/bromigOS/commit/0ddc5f6410e8a47eab1486c02dd7738972bb3959))
- Ghosts: the new cast everywhere ("Builder · Max"), never "a ghost" (#471) ([590701d](https://github.com/bromigos-org/bromigOS/commit/590701d8a5f9472c17ad414906c7f5f1fe67fe43))
- The cast's faces: every ghost but VECTOR has its own portrait on the desktop (#472) ([2cf8d51](https://github.com/bromigos-org/bromigOS/commit/2cf8d51a7d45b49252a15c443d4b97e51b5b3aff))
- Ghosts: old roster names never reach a surface; stored history unchanged (#473) ([6b70e54](https://github.com/bromigos-org/bromigOS/commit/6b70e54ff22436fbe1e1b01ada71437f28f9e276))
- bromigos-board-web check(): look for the cast's faces, not the old roster's (#490) ([600d527](https://github.com/bromigos-org/bromigOS/commit/600d5278f36bb7364e1b0d36d0b74e4de89ceb31))
- Package builds on PRs: a change to a package's inputs runs its makepkg check() before merge (#491) ([743b510](https://github.com/bromigos-org/bromigOS/commit/743b510c636feb2ceeb33eb6dc0ae6794ed95a4e))
- bromigos-core depends on python-mcp and what its Python commands import (#492) ([bcf048d](https://github.com/bromigos-org/bromigOS/commit/bcf048d404a4dcb6fb05c62072ac1ef4d68c2422))
- bromigos desk sign-in: never a silent wait; Ctrl-C and run again follows the same start (#493) ([9879f16](https://github.com/bromigos-org/bromigOS/commit/9879f168f87ffe0a2c6b66fdc9df747a1927bd65))
- packages: build and check the changed packages on pull requests, publish nothing (GS-231, #363) (#494) ([60d12b0](https://github.com/bromigos-org/bromigOS/commit/60d12b0929886af4819f9c1fa8b2b577697bd3cd))
- bromigos mcp: close_card, and a key that takes "/" (#495) ([a1a9f0d](https://github.com/bromigos-org/bromigOS/commit/a1a9f0dc9f1f0e06015e5bc39e79c680617fb4c7))
- Flow: every company's work on a line, with its GitHub Actions running (#496) ([3da6d4b](https://github.com/bromigos-org/bromigOS/commit/3da6d4b06527e6108f8e8ba332a0e96820db6294))
- mcp: hold arguments to each tool's schema before the store sees them, and the stand-in store to the store's contract (#497) ([01c5009](https://github.com/bromigos-org/bromigOS/commit/01c50093cd97746f6f2f4e6ca0c5500b086f27d3))
- Setup picks llama.cpp where it fits, installs and starts it, and lists it for the lab console (BROMI-176) (#502) ([34dddf9](https://github.com/bromigos-org/bromigOS/commit/34dddf94a4e5b659eba476a29d64d29aff62c4aa))
- ghosts status: show reviews waiting for their reviewers' plan reset (BROMI-1541) (#503) ([c4e82cf](https://github.com/bromigos-org/bromigOS/commit/c4e82cf76240f3aef8eec729b9fa9b720c394cf0))
- bromigos mail triage, and a personal Google account in connect google setup (BROMI-709) (#500) ([05684c5](https://github.com/bromigos-org/bromigOS/commit/05684c5b6b09c713b300ad69b6eb074e588bbffe))
- business setup control-repo: the business's private control repository, made by an owner, guided (BROMI-709) (#499) ([5f24afd](https://github.com/bromigos-org/bromigOS/commit/5f24afd91205aa8223ec1dd36b3fa9e507d47175))
- Wall off outside fleets' ghost shells: egress proxy, network policies, in-shell check (BROMI-1521) (#505) ([1db778b](https://github.com/bromigos-org/bromigOS/commit/1db778bf343d9c5c401a5872405ce5b815c87a5e))
- Lab board in the manual: the tracker on the big screen, your own due tickets, fresh pictures (BROMI-201, BROMI-285, BROMI-290) (#498) ([4f32122](https://github.com/bromigos-org/bromigOS/commit/4f32122fa522c405d09eb96cdfa53fedb071e3fa))
- CI: a public repository never asks for a homelab runner (BROMI-325) (#504) ([e040aca](https://github.com/bromigos-org/bromigOS/commit/e040aca4cf21ef288139da5f3ba888acfd11d286))
- bromigos lab egress-ca COMPANY: a company's egress CA and proxy token in Vault (BROMI-48) (#507) ([268937d](https://github.com/bromigos-org/bromigOS/commit/268937d5e52be76cea1092918b62346fa6550cb6))
- bromigos lab gateway-keys: the model gateway's keys by the lab's own playbook, with the owner's Vault login (#511) ([e14fdcc](https://github.com/bromigos-org/bromigOS/commit/e14fdcc5343617e075503ea57f7c5fb7d7c2dbb1))
- A computer on the lab's private network resolves the lab's names, with one Fix (GS-415) (#510) ([ff0536d](https://github.com/bromigos-org/bromigOS/commit/ff0536d91019bb291a05b18e525ac3a77974b8d3))
- business setup control-repo: a control repository on your own account, and its own runner App (personal space) (#512) ([188c0c7](https://github.com/bromigos-org/bromigOS/commit/188c0c73e4958a1f97a26e7410d5d8c30ff791a2))
- business engine take: an empty control repository's first take, a manifest by company id, manifests with no App (personal space) (#513) ([6d881e7](https://github.com/bromigos-org/bromigOS/commit/6d881e76dd449f5efcfbfabfafc7ae444207f7d4))
- tests: a generic Workspace address in test_connect_gsetup (public hygiene) (#517) ([94f7bca](https://github.com/bromigos-org/bromigOS/commit/94f7bca2128bb8671af3586d99054437524d345e))
- Open every page through one quiet helper: no browser noise in the terminal (#521) ([f4962da](https://github.com/bromigos-org/bromigOS/commit/f4962da46a4cc3e72e7ce2c48ab587c8eb6f8a55))
- connect google setup: a default project id of the company's own, checked before anything is made (#519) ([e3e3287](https://github.com/bromigos-org/bromigOS/commit/e3e3287fe5154d771287d56599ed281077bf0096))
- previews: a weston that dies part-way is started again, so every theme keeps its bar and terminal (#484) (#525) ([ea2ab25](https://github.com/bromigos-org/bromigOS/commit/ea2ab25430467ab9da2c313781a3e90c74ae01c0))
- manual: the hand-made pictures drawn by a command, headless, and drawn again (#463) (#526) ([1a1852c](https://github.com/bromigos-org/bromigOS/commit/1a1852cfacd578d02d8cd39b003d9d280023eb22))
- Installer: ghost, the coding agent, is one of the choices (bromigOS#429) (#528) ([fc309db](https://github.com/bromigos-org/bromigOS/commit/fc309db981121931bfa7638879ccd447cd789757))
- manual: the installer and Field Kit pictures drawn again; install-pictures.sh exits 0 when it worked (#488, #489) (#527) ([7d15953](https://github.com/bromigos-org/bromigOS/commit/7d159534624221280a48161b5056a4d920be3fdd))
- cinder: the desktop scene painted on the lab, and its layers (GS-100) (#530) ([568b20f](https://github.com/bromigos-org/bromigOS/commit/568b20f4ed3a54f8627f081afb02ffd5b8c550a6))
- Worlds: Sunder's provisional design in Planned worlds, with what its names and lore still need (#533) ([4d5a847](https://github.com/bromigos-org/bromigOS/commit/4d5a847b0a9318c455d73fe8333749e603c1f28a))
- highwind: Pip Arro and the creatures painted on the lab (GS-74, #279) (#532) ([48f8f7a](https://github.com/bromigos-org/bromigOS/commit/48f8f7a10b065ac80487c77f1aa3a35954c89708))
- cinder: Brask and the creatures painted on the lab (GS-101) (#531) ([d10f52b](https://github.com/bromigos-org/bromigOS/commit/d10f52bf6dbd65a7738d021fc06608022e7ff939))
- media: panels-cinder drawn headless; themes-grid and theme-switcher drawn again (#534) ([e1e6498](https://github.com/bromigos-org/bromigOS/commit/e1e64986490b1c9d971067d40d0c17df3a90cf20))
- Coordinator's seat: read a company's calls and Drive documents (#535) ([05a89f6](https://github.com/bromigos-org/bromigOS/commit/05a89f6796a4d9c0335a95015f1e46f4656b0e2d))
- theming: show where yazi's theme.toml and flavor go for each config folder (#542) ([bce090a](https://github.com/bromigos-org/bromigOS/commit/bce090a76ac51781cda276a5a2ab731350bc8ced))
- bromigos mcp: the reads alone, for VECTOR's brain in the lab (P1-5) (#547) ([3ad6d4d](https://github.com/bromigos-org/bromigOS/commit/3ad6d4d34d9f48c6643a16001c762b0c5a140f72))
- bromigos lab nas shares: make the NAS shares the lab declares, with your own Vault login (#550) ([ad4ab34](https://github.com/bromigos-org/bromigOS/commit/ad4ab34acc72e844f52a7ead922060b4e0739681))
- bromigos mcp: sign in as VECTOR's seat (--seat vector), coordinator an alias (#549) ([5c6c07d](https://github.com/bromigos-org/bromigOS/commit/5c6c07da0b0276f0ea924c0f7ea3eca73ba2c211))
- bromigos lab keys: an outside provider's key into the lab's Vault (#552) ([d2b4f6d](https://github.com/bromigos-org/bromigOS/commit/d2b4f6dc8c5c37de8a1ae6edb90edf895db34b86))
- bromigos lab identity client: a lab sign-in client's secret and client in one step (#551) ([426a54e](https://github.com/bromigos-org/bromigOS/commit/426a54e74b8444db7c2ddbeac3e1350a606f4134))
- labnas: no lab share name in the shipped docstring (#554) ([ca06008](https://github.com/bromigos-org/bromigOS/commit/ca06008b939de081a3c45bb8c77564cb755c7983))
- bromigos lab router: the lab's LAN names and certificates onto the gateway (#553) ([13d6046](https://github.com/bromigos-org/bromigOS/commit/13d60462f639a96d2c0c6f9931fb3bafcc4292fb))
- Tests: a neutral made-up address in the Claude export redaction test (#555) ([dfa3bbe](https://github.com/bromigos-org/bromigOS/commit/dfa3bbee10e9c15374c17bbc26a90fb40342ad32))
- bromigos vector connect | status | disconnect: a person's delegation to their own VECTOR (#558) ([8a202c9](https://github.com/bromigos-org/bromigOS/commit/8a202c949a21f30ff9128a68ce876223183437b3))
- bromigos connect github --schedule: the scheduled jobs' own App, so they spend a GitHub allowance of their own (#556) ([eb5bd29](https://github.com/bromigos-org/bromigOS/commit/eb5bd294c5723c5950b7fefe7017f45e45f4b8dc))
- bromigos mcp: label_item, link_issue and file_ticket through the store's seat tracker route (BROMI-1958) (#559) ([3f0af2a](https://github.com/bromigos-org/bromigOS/commit/3f0af2ac62094fbebf2a57e3aaae483a3f8dcbcd))
- bromigos connect github --merge-queue: the lab merge queue's own App, by the --schedule flow (#561) ([4e63483](https://github.com/bromigos-org/bromigOS/commit/4e634834cad39d2ac11a8d7436afff08ff9256fa))
- Installer: wait for udev and make the partitions again when the kernel was still reading the old ones (#560) ([975ebd6](https://github.com/bromigos-org/bromigOS/commit/975ebd6069cb5286c18a34b098749cd44d179bdb))
- bromigos context: your instructions, skills and pages as one Agent Plugin, out and in (#562) ([730d2ad](https://github.com/bromigos-org/bromigOS/commit/730d2adcb9a4fa1f236c529a0520718a41531469))

### VECTOR (bromigos-vector)

#### Added

- Bromigos update restarts VECTOR's user services after an upgrade (BROMI-1717) (#50) ([d0a6f0c](https://github.com/bromigos-org/vector/commit/d0a6f0c5136019aece9ec6051961f251425cce01))

#### Other

- VECTOR's LAN tool server behind the lab's TLS front door (BROMI-1668) (#49) ([0bc56ff](https://github.com/bromigos-org/vector/commit/0bc56ff1d7bc01f0fc5ef397be868289b53d25c6))
- VECTOR's MCP servers: 2026-07-28 beside the older protocol, reviewed hints on every act tool (BROMI-1667) (#48) ([f7b6473](https://github.com/bromigos-org/vector/commit/f7b647345f664a21cea55c07b4bc562bd0a0ee67))
- Protect VECTOR's memory-version code and test (#51) ([d575000](https://github.com/bromigos-org/vector/commit/d575000b0234d107c42682cfcd5e808026c1354f))
- packages: build and check bromigos-vector on pull requests, publish nothing (GS-235, #40) (#54) ([8b6a0eb](https://github.com/bromigos-org/vector/commit/8b6a0ebf557205f7b27c25c39b61ecc5edc301bc))
- VECTOR's LAN tool server learns the lab's front door by itself (BROMI-1668) (#55) ([1e427b2](https://github.com/bromigos-org/vector/commit/1e427b27b5b667d328cfce3474540f384aaca187))

## [0.1.8] - 2026-12-06
<!-- release: 0.1.8 -->

Since v0.1.7. In plain words: the manual's What's new (manual/src/whats-new.md).

### Boot and the ISO

- iso: release unused target LVM before erasing a disk (#425) ([ae32558](https://github.com/bromigos-org/bromigOS/commit/ae3255814fcd28f12038f8c9fa9c7cbffd01f627))
- iso: read command output whole before grep -q; cp -R (BROMI-1582) (#430) ([525bdc9](https://github.com/bromigos-org/bromigOS/commit/525bdc92cf0b6b6b2c70ea6d976504e9ad02b66e))

### Themes and art

- theme: a WezTerm colour scheme from the active world, linked by the apps hook (#323) ([823f1ac](https://github.com/bromigos-org/bromigOS/commit/823f1acded71092e694f6a2f4c32a8cc78b2df65))
- theme: a fastfetch config from the active world, linked by the apps hook (#322) ([f662241](https://github.com/bromigos-org/bromigOS/commit/f6622413ca7e49040e01dd6bdd1a6604cf11ccc2))
- theme: recolour starship from the active world, linked by the apps hook (#342) ([af25a1c](https://github.com/bromigos-org/bromigOS/commit/af25a1ca1cab3251c3ca8962a3a2eebc8d7191a9))
- theme: yazi's recorded verdicts for Gruvbox, Tokyo Night and Kanagawa (tools/yazi-probe/record.sh) (#389) ([9be04eb](https://github.com/bromigos-org/bromigOS/commit/9be04eb2101ff7d7fa39b94ec459892f1a8ad777))

### Homelab

- lab maintenance: named lab changes, previewed in check mode and verified in Vault (BROMI-315, part) (#403) ([60cbacc](https://github.com/bromigos-org/bromigOS/commit/60cbacc67fceab006fcd20a8a3fe26c0c412880d))

### Other

- Ghost UI tests: check what every shipped world must have, not how many there are (#326) ([b214529](https://github.com/bromigos-org/bromigOS/commit/b21452922b3c246deba946cb3a9c421156a838c5))
- Theme: add Catppuccin Mocha, a colour theme in Catppuccin's dark palette (#330) ([0aec441](https://github.com/bromigos-org/bromigOS/commit/0aec441c49f9df56ed22cfccc14d9fec659d7566))
- bromigos company setup: ask the lab to make a company's generated secrets, and say plainly what happened (#331) ([d3afb1a](https://github.com/bromigos-org/bromigOS/commit/d3afb1afcfec8a4259f434c7790b1fe9a0968ad3))
- Theme: add Nord, a colour theme in the Nord palette (#333) ([2fca32e](https://github.com/bromigos-org/bromigOS/commit/2fca32ee6f4c16944b00e891a4bb4d7731e31704))
- Packaged: bromigos company reaches the package, and a test that every command does (#334) ([58326fd](https://github.com/bromigos-org/bromigOS/commit/58326fd3909c2baf6313c1aec15cd2fb2e1b4466))
- Manual: a page each for the shift, the Command Center and steering a ghost (#332) ([4d889f0](https://github.com/bromigos-org/bromigOS/commit/4d889f04c026f58ba1a3e936ef0e5c8760066704))
- bromigos connect github: make a company's read-only GitHub App in two clicks, and say what it can read (#335) ([7b70a68](https://github.com/bromigos-org/bromigOS/commit/7b70a689351ea4af108a365a00ee940ade28bca0))
- Business: engine take adds the settings the control repository lacks, in the same pull request (#338) ([162221a](https://github.com/bromigos-org/bromigOS/commit/162221ac2e460c55b84ececd323ead872a20ab27))
- Notices in Slack or Discord: test a channel, see what goes there, choose your own kinds (#336) ([e134539](https://github.com/bromigos-org/bromigOS/commit/e134539c9be4980eeadd02dcd20cd23b1dcd92c1))
- Give the graphical installer the rounded Ghost UI look (#266) ([9b2bbf7](https://github.com/bromigos-org/bromigOS/commit/9b2bbf7215266e04aafa486d4facc69637be6ed3))
- Theme: add Everforest, a colour theme in Everforest's dark palette (#341) ([dbbd146](https://github.com/bromigos-org/bromigOS/commit/dbbd1466b810424ce21b735d555a453ddc1356b5))
- Slack or Discord notices: say each thing once, say what won't be sent, refuse a value that isn't a webhook (#344) ([be3ed14](https://github.com/bromigos-org/bromigOS/commit/be3ed14e444f7e61304484b4729adaf7cc3698fa))
- Finish Deepvein's world design: the archive, the singing and no TV (#345) ([62f857f](https://github.com/bromigos-org/bromigOS/commit/62f857f195538dfa1624d2a925787469f90dbddf))
- connect github: come back to the lab address this computer uses, resume or replace an App made before, keep waiting through a sign-in renewal (#343) ([6c1294b](https://github.com/bromigos-org/bromigOS/commit/6c1294bd83c3016bfbc3a5826b3b06a3805a5d31))
- Worlds: Highwind's design, with Pip Arro in the gondola between runs and the Petrel moored (#303) ([499adde](https://github.com/bromigos-org/bromigOS/commit/499addeb64b46d456f06c4d3a12ea934ea0fe683))
- Write Cinder's world design from the lore export: lava rivers, a VECTOR line, no TV (#346) ([b8e4b05](https://github.com/bromigos-org/bromigOS/commit/b8e4b057e2108143712f33aebb0ef202f45e5a99))
- Lowtown: finish its world design from the public lore export (#348) ([2a98a45](https://github.com/bromigos-org/bromigOS/commit/2a98a45cbf4a7a439039faac7d51cd5fb7ada53e))
- Recolour mako from the active world: a mako template the apps hook installs (#352) ([6390342](https://github.com/bromigos-org/bromigOS/commit/63903420d50a8496e8614148d5eb14981708b212))
- Decision record: a new colour theme is not held to the den pairs' shared-palette failure (#353) ([80c92bc](https://github.com/bromigos-org/bromigOS/commit/80c92bc182f60331d4e581b8adf7161ce5022125))
- Use BROMIGOS_TOKEN alone: never refresh from the keyring after it is refused (#356) ([ab16a81](https://github.com/bromigos-org/bromigOS/commit/ab16a81b371fc48113bdf82b7cfcb606cd95d7b3))
- Ghost Shift is the in-product name (#355) ([83503bb](https://github.com/bromigos-org/bromigOS/commit/83503bbea11bd73c7736fb66f30f05cbe62d7200))
- Theme: add Rosé Pine, a colour theme in Rosé Pine's main palette (#351) ([b77f634](https://github.com/bromigos-org/bromigOS/commit/b77f6344cd2d13093063927299083ad0673a2161))
- connect google --mail: connect the account's mailbox too, as an opt-in, with whose mail is customers' (#357) ([4324aaa](https://github.com/bromigos-org/bromigOS/commit/4324aaad90c87a8ac4e7edac98114f8d38c4ed9a))
- Theme: add Dracula, a colour theme in Dracula's classic palette (#361) ([670b9e0](https://github.com/bromigos-org/bromigOS/commit/670b9e04ce06a8406d7ee46e2933e2c48e40b178))
- Explain what Stop does across Ghost Shift (#359) ([c0365a3](https://github.com/bromigos-org/bromigOS/commit/c0365a3dfbbcfb1df3474509243cfba508d8ef1f))
- connect github --events: make the company's events App, so GitHub's events reach the lab's relay at once (#365) ([fc76fdf](https://github.com/bromigos-org/bromigOS/commit/fc76fdfc565cc243853b37d62b7ca7bb18dabe0b))
- bromigos assets: the company asset library's index and sync, which never deletes (BROMI-796) (#366) ([38644db](https://github.com/bromigos-org/bromigOS/commit/38644dbacb7ded5aab72ab057cefae32d5f1afab))
- manual: Plane in your lab, with what Plane's AGPL-3.0 licence asks of you (#367) ([c73af0c](https://github.com/bromigos-org/bromigOS/commit/c73af0c984bdb8622cf1b1e50d1790574f76cc7b))
- bromigos connect gcloud: a company's own Google Cloud identity, set up once (BROMI-483) (#368) ([8dc5a56](https://github.com/bromigos-org/bromigOS/commit/8dc5a563118acf7a23d7416ccce76ffb34cb5662))
- bromigos traces sign-in: open the lab's trace store and put its admin password on your clipboard (BROMI-638, part) (#369) ([9aaf18e](https://github.com/bromigos-org/bromigOS/commit/9aaf18e8ead95b6cb1132cdd45a88fceed8add05))
- ghosts: a company's pages in the terminal, and one page as plain lines (BROMI-597, BROMI-598) (#370) ([d461b13](https://github.com/bromigos-org/bromigOS/commit/d461b13dd4521e37a28e2ee2a3f66c043584b043))
- assets: set a company's icon from its library (BROMI-797, part) (#372) ([d12e255](https://github.com/bromigos-org/bromigOS/commit/d12e2554dbff0528460e4e70ffc9c06e39129214))
- bromigos connect gcloud: runtime accounts for restart and scale (roles.run_as) (BROMI-483) (#371) ([583f94f](https://github.com/bromigos-org/bromigOS/commit/583f94fcdce3c1fe54369e36c14fdd9467efea44))
- bromigos connect gcloud makes the event bus's topics, subscriptions and alert channel (BROMI-1188) (#373) ([9c66abf](https://github.com/bromigos-org/bromigOS/commit/9c66abfa96222059c70e0e1f6fa614ce3762a619))
- bromigos connect claude: a subscription into the Claude pool every company shares (#375) ([993b123](https://github.com/bromigos-org/bromigOS/commit/993b123fb3307dd68168ed4ef3ada4715385c967))
- connect google: a company's own account is not "personal", and --customer-mail none asks nothing more (#376) ([f5289a2](https://github.com/bromigos-org/bromigOS/commit/f5289a2b6786f577f2e62809c3b219af4b1fc9ef))
- connect github --events: the events App may start the planner's heartbeat again, and an App made before is asked for it (#380) ([8ab948b](https://github.com/bromigos-org/bromigOS/commit/8ab948b95a7082c448d84fa27ad69d3373fa5a58))
- ISO check: the installer's rendered cascade runs, in normal and high contrast (BROMI-396) (#378) ([6f3018e](https://github.com/bromigos-org/bromigOS/commit/6f3018ecb478adeacf5743b38f6f94d93729c9d0))
- Theme: recolour lazygit and yazi from the active world (#383) ([0b6588c](https://github.com/bromigos-org/bromigOS/commit/0b6588cc197a081e4ca6dfff8cf0334a6706dc66))
- Themes: add Gruvbox, Tokyo Night and Kanagawa (#381) ([a9705b3](https://github.com/bromigos-org/bromigOS/commit/a9705b35358f67839c61fcfc0c4951779c403327))
- connect gcloud: every call bills the named project, and every refusal quotes gcloud's own reason (#382) ([76d74ab](https://github.com/bromigos-org/bromigOS/commit/76d74ab3d5b3076ce12b5800f63790cc2b928cb3))
- Lab models: llama.cpp's llama-server, its models loaded and unloaded with no restart (BROMI-339) (#388) ([ef562c6](https://github.com/bromigos-org/bromigOS/commit/ef562c627795f6b43163b191a684bd21e01b7ff8))
- An X11 session beside Wayland: i3 with the bromigOS look (BROMI-1119, part) (#391) ([b7a1ad2](https://github.com/bromigos-org/bromigOS/commit/b7a1ad2cffa407c2ab2fad156d4779874c9cb2c2))
- Lite: every theme's still look, for older or slower machines (BROMI-1118, part) (#390) ([29e5f69](https://github.com/bromigos-org/bromigOS/commit/29e5f6982be9f4e5239421283cec7ac79d265524))
- Den TV tests: wait on what mpv and the player did, not a fixed span (BROMI-1241) (#394) ([3315c18](https://github.com/bromigos-org/bromigOS/commit/3315c182a544ac7eeca74494452314f8f7f97237))
- bromigos connect github --lab-pins: the lab's pin bot App, two clicks, installed on one repository (#393) ([f6f8bfe](https://github.com/bromigos-org/bromigOS/commit/f6f8bfef46cf66e5aa0a2aac3136e5468db55e25))
- Lite: offered on slow hardware by the first run and Settings, with what it saves (BROMI-1118) (#395) ([4d8fc3e](https://github.com/bromigos-org/bromigOS/commit/4d8fc3e9d4a1bb20e10490fb660a3164372465bd))
- CI: run the checks on the merge queue's branches, and test bromigos-core on pull requests (#392) ([84acd6c](https://github.com/bromigos-org/bromigOS/commit/84acd6cb6a72b669dc827748642c08b5431c8603))
- ghosts status: the fleet's line, from the broker's fleet row (BROMI-315, part) (#399) ([3215a35](https://github.com/bromigos-org/bromigOS/commit/3215a35cbad06009e60c73cf9fbdd4e415f89936))
- X11: doctor, Fix and the first run offer the X11 session where Wayland suits worse, and a CI smoke test (BROMI-1119) (#396) ([1f44e0c](https://github.com/bromigos-org/bromigOS/commit/1f44e0c9cc267ca99ce8400ef0528cc259280c6d))
- bromigos connect google setup: a company's Google sign-in from nothing (BROMI-315, part) (#400) ([9ab9faa](https://github.com/bromigos-org/bromigOS/commit/9ab9faa46281ced5e73155ea71472ed9d1594f92))
- bromigos business setup: the owner's GitHub steps, guided and checked (BROMI-315, part) (#404) ([4f20cca](https://github.com/bromigos-org/bromigOS/commit/4f20cca14ff36e6161fd68a5b7f43c5bf3888b7b))
- business YAML reader: merge keys, as Helm reads them (BROMI-315, part) (#408) ([07123fb](https://github.com/bromigos-org/bromigOS/commit/07123fbb9dc283531cf5a1df577f50167aec15a9))
- business adopt: a broker entry in the chart's instances/, as Helm lays it over (BROMI-315, part) (#410) ([2c38044](https://github.com/bromigos-org/bromigOS/commit/2c380443c66dd194bf45e9c0132f9f24ba2cf65e))
- ghosts acts stop|start --check: what a stop would do, nothing sent (BROMI-315, part) (#409) ([60352f6](https://github.com/bromigos-org/bromigOS/commit/60352f6377edabe4e4a598026fd410596b71e117))
- media TUI test: wait for the tab bar to settle, not a fixed moment (#411) ([63004be](https://github.com/bromigos-org/bromigOS/commit/63004beb671f93f6a05a68ff1a2533182f82ef54))
- CI: re-run, once, a job whose lab runner was stopped (BROMI-1244) (#412) ([1d9b505](https://github.com/bromigos-org/bromigOS/commit/1d9b505924a27d159368ef88ae9afcb5c3b382f4))
- Manual: the guided owner steps, as you run them (docs as we go) (#413) ([cc65f43](https://github.com/bromigos-org/bromigOS/commit/cc65f43dae24928dd3852728297ab9521a805857))
- Lab board: what VECTOR decides shows under With VECTOR, never Needs you (#414) ([c6ae957](https://github.com/bromigos-org/bromigOS/commit/c6ae957884d3ce203842376d94c4c337fac364d4))
- connect github --events: an App that still sends check_run and workflow_run is told to untick them (#417) ([07f3586](https://github.com/bromigos-org/bromigOS/commit/07f35867bd09909ff212757631078fb393fffe72))
- Server: publish experimental Jetson TX2 support and installation docs (#423) ([f3e0061](https://github.com/bromigos-org/bromigOS/commit/f3e00613debe31b593b2a0688570cba93b484bf6))
- server: preserve Jetson download filenames on GitHub Releases (#424) ([ce4f1d3](https://github.com/bromigos-org/bromigOS/commit/ce4f1d39e540e75fa4226b7d89a298a97a568cb2))
- Fleet: set up an independent company from the installer and Settings (#426) ([2565867](https://github.com/bromigos-org/bromigOS/commit/2565867b2a71b0197dd021a49c1709a2411ec570))

### VECTOR (bromigos-vector)

#### Added

- Memory consolidate writes a new version of VECTOR's memory; memory use N undoes it (#38) ([8f765b7](https://github.com/bromigos-org/vector/commit/8f765b79a05d64e4cc84d1e3fd14c6d53ffb902a))

#### Other

- Offline tests: VECTOR's memory versions on every pull request (BROMI-620, BROMI-431) (#41) ([5323ddc](https://github.com/bromigos-org/vector/commit/5323ddcb97bdd22c380c390be0e744b97f3c1508))
- Record the evidence missing from the memory correction attempt (#44) ([8e496c7](https://github.com/bromigos-org/vector/commit/8e496c723889842f90c0e839298a7c52fd8a11db))
- CI: re-run, once, a job whose lab runner was stopped (BROMI-1244) (#46) ([caea2d8](https://github.com/bromigos-org/vector/commit/caea2d8b5c752c6296a84d6fb2a07b0d4afba7dc))

## [0.1.7] - 2026-12-01
<!-- release: 0.1.7-rc2 -->

Release candidate v0.1.7-rc2.

Since v0.1.6. In plain words: the manual's What's new (manual/src/whats-new.md).

### Changed

- CI test and check jobs run on the runner the repository names (#269) ([723b3ae](https://github.com/bromigos-org/bromigOS/commit/723b3ae3b90e825cf97a9053dc2c15e9802a3020))

### Fixed

- An online Server install no longer asks the repositories for bromigos-fieldkit (#181) ([bbc13f1](https://github.com/bromigos-org/bromigOS/commit/bbc13f1c801c647ee1f69973c7ed3ecaf7ac825e))
- The lab dashboard no longer fails as it closes (#272) ([5878b11](https://github.com/bromigos-org/bromigOS/commit/5878b112755723a435bb24ce70268ebc6c0218b5))

### Desktop

- desktop: the shift on the bar, in Peek, a window, a panel and the decks, all opening one route (#183) ([01c8652](https://github.com/bromigos-org/bromigOS/commit/01c8652b5b55f11f79c059964def85abf9f0d314))

### Live layer

- live: a sample-data mode for the offscreen renderer, and Den TV as a short loop (#238) ([a73c754](https://github.com/bromigos-org/bromigOS/commit/a73c75472a3d93e25792f2345d2141604fc60218))

### Boot and the ISO

- iso test: a new vault is up when Vaultwarden answers, not when its database file has bytes (#188) ([fa68efd](https://github.com/bromigos-org/bromigOS/commit/fa68efdcf209f9c3489edd84bf3186d0674530ab))

### Themes and art

- theme: a Ghostty theme from the active world, linked by the apps hook (#226) ([94c8d04](https://github.com/bromigos-org/bromigOS/commit/94c8d04641350474affab43794269364f5fa8f5b))
- theme: an Alacritty theme from the active world, linked by the apps hook (#228) ([8c0a118](https://github.com/bromigos-org/bromigOS/commit/8c0a1186cb964a6e4e43a56ee1cb0371c13081cc))
- theme: each world's lock-screen colours, as hyprlock variables (hyprlock.conf.tpl) (#248) ([a738521](https://github.com/bromigos-org/bromigOS/commit/a7385212d8066534b92738868eadd3f2f12b09fe))

### Homelab

- lab console: a SHIFT tab, what a company's ghosts are doing (#182) ([947d91c](https://github.com/bromigos-org/bromigOS/commit/947d91c34cb2ed281389e725b4b560354021cb59))
- lab console: a muted status line, and the SHIFT tab's one key line from the design (#204) ([874eb45](https://github.com/bromigos-org/bromigOS/commit/874eb45d96bb929467b331c2cf137d466d7b8141))
- lab console: ShiftTabTest waits for the app to settle, not for guessed delays (#234) ([07b0c70](https://github.com/bromigos-org/bromigOS/commit/07b0c7054ce4fc044b20b9ed628cace5bcfa18b1))
- lab tests: the dashboard's pilot tests wait on the app, not on timed pauses (#273) ([4709de3](https://github.com/bromigos-org/bromigOS/commit/4709de3e574cd8f2a3863c943576c7e2f159ccbe))
- lab catalog: weekly refresh 2026-12-01 (metadata, pending review entries, archive) ([8551d75](https://github.com/bromigos-org/bromigOS/commit/8551d752668aeceda13ae66e62461b33936022e1))

### Docs

- docs: the manual's shift words in the glossary, the ghosts files, and plain rows for bromigos shift and tv guide (#195) ([26f9b00](https://github.com/bromigos-org/bromigOS/commit/26f9b00cd530f3d79c2803f68053606282ffaf55))
- docs: Your ghosts points to the shift window's MAILBOX and PROOF SHELF, and the lab console's m, b and e (#196) ([a1ee68d](https://github.com/bromigos-org/bromigOS/commit/a1ee68d955251639406300b6fd57d587ea01d3b6))
- docs: the Bromigos account service is live; the Lab board signs in with the same issuer and client (#210) ([b71c26c](https://github.com/bromigos-org/bromigOS/commit/b71c26c8411adc2cefe072b2546840812b612705))
- docs: four architecture diagrams, drawn from text and rendered to SVG (#215) ([bcb135f](https://github.com/bromigos-org/bromigOS/commit/bcb135f116a1496a48d18c1e84a101c6acaafd38))
- docs: the company's tracker on the Lab board's big screen, in board.md (#235) ([ef34e7e](https://github.com/bromigos-org/bromigOS/commit/ef34e7e16516286dc2fea7084f67c43cd95952de))

### Packaging and CI

- packaging: mehshell 0.2.7 (#227) ([01ab42d](https://github.com/bromigos-org/bromigOS/commit/01ab42dde3137e1a3b1f22452a410be6ad8f89b6))

### Other

- bromigos business: tickets (Plane, Linear) and `provision tickets` (#184) ([2bd5a39](https://github.com/bromigos-org/bromigOS/commit/2bd5a39c2871071bfe452ba70faee02a5ad2a654))
- Welcome tour pays on bromigos.org, PLAN.md as of 2026-11-28, ECHOMANCER's public name (#179) ([53e37d0](https://github.com/bromigos-org/bromigOS/commit/53e37d07abfb52b9559d4924655447a55e85d346))
- ghosts: bromigos ghosts, the session store's client and the local view (#180) ([306269c](https://github.com/bromigos-org/bromigOS/commit/306269cac869b9a552a0b1c4478945e00d52d256))
- board: the company room, a company's shift with its proof shelf, answers, schedules and accounts (#186) ([0b16c86](https://github.com/bromigos-org/bromigOS/commit/0b16c86bd6315210afeac9eafe694c9f86cfdd24))
- shift window: the optional first-run tour, five steps with Today and Proposed (#185) ([b552a0f](https://github.com/bromigos-org/bromigOS/commit/b552a0f97a15c54470d4dc8cf5c024625b751536))
- shift: the store's merged contract, read through bromigos ghosts's client (#187) ([0d5555b](https://github.com/bromigos-org/bromigOS/commit/0d5555bb686e6f67fdd27ba877b8ff6281337783))
- ghosts: answer your ghosts' requests from the command line; faces from the public roster (#189) ([7dff6f9](https://github.com/bromigos-org/bromigOS/commit/7dff6f9ab1d20b61968b3cb746475e85232b3d7a))
- shift: land #190 and #191 on main (#192) ([f187735](https://github.com/bromigos-org/bromigOS/commit/f187735a9813e43f4dc6d63236ca78c8e78bd1dc))
- shift: mailboxes for your own sessions, a note from the lab console, and the proof shelf on desktop, TUI and board (#194) ([5fba79b](https://github.com/bromigos-org/bromigOS/commit/5fba79ba96a6e8da5dfa5ec4f5e0df9e2b1e6e11))
- ghost ui: the bar's island, Peek as face rows and a decision card, and notices that open on a click (#198) ([d286a0b](https://github.com/bromigos-org/bromigOS/commit/d286a0b9d3ca16350a195c98605c488f35df0cd1))
- ghost ui: the shift window rebuilt to the approved dive-fold layout (#199) ([99f5f0e](https://github.com/bromigos-org/bromigOS/commit/99f5f0e5300be9a818a5093ea804b2de8f5cbb30))
- ghost ui: the Shift panel, all of Settings, the tour, rounded Ghost UI windows and the ghosts' roles (#200) ([f6649eb](https://github.com/bromigos-org/bromigOS/commit/f6649eb2c795bf0f6c47696f6f16d11a958c941c))
- ghost ui: theme cards in the Ghost UI's shapes, keeping each world's preview (#201) ([d93729e](https://github.com/bromigos-org/bromigOS/commit/d93729ee9d2057cf0e6874ebd4ea1fc12b0e94e9))
- ghost ui: the Lab board's company room rebuilt to the board design, with tokens for all eleven worlds (#202) ([22a44b0](https://github.com/bromigos-org/bromigOS/commit/22a44b0718a23676868fe95235b174463fa8cd7e))
- ghost ui: the lab console's SHIFT tab borderless with presence glyphs, and the welcome tour's Your ghosts step (#203) ([bfef388](https://github.com/bromigos-org/bromigOS/commit/bfef38861d257fb936e1e18983a486ec88e83140))
- board: sign in with your Bromigos account, the right code command for a cluster, and the door and shell in the Ghost UI (#206) ([228fde9](https://github.com/bromigos-org/bromigOS/commit/228fde9a745bb053aad20efb796e20b37fca8510))
- ghosts: the Command Center across every company, calendar, crew, feedback and direction (#207) ([0d34a4e](https://github.com/bromigos-org/bromigOS/commit/0d34a4ecef842fe8a760639445ea73ae332d5116))
- shift: the window opens on the Command Center, with every company's calendar and crew (#209) ([ae51412](https://github.com/bromigos-org/bromigOS/commit/ae514121a95b46f91b3cc48037f5967d60a23339))
- board: every company at once, the Command Center, the week and the crew on the big screen (#208) ([aa0f89f](https://github.com/bromigos-org/bromigOS/commit/aa0f89f20ca1bb45fe52a4998bcf97d6ed8ab7a7))
- account: a refreshed sign-in survives programs renewing at once, and an ended one says "Sign in again" (#211) ([1a2e886](https://github.com/bromigos-org/bromigOS/commit/1a2e886f590c437797e87fc12e3e185e739514ba))
- board: the overview fixture's drafted job is on plan tokens, as the lead sends it today (#212) ([e5234c8](https://github.com/bromigos-org/bromigOS/commit/e5234c8944f087c6ec964865e94a51d3995dc8d0))
- ghosts: the company's tracker on every screen: `bromigos ghosts tracker`, your tickets, due dates, cycles and plates (#213) ([41edeea](https://github.com/bromigos-org/bromigOS/commit/41edeeadb042f41ac720a59c061de4b73f093176))
- board: the company's tracker on the big screen: due dates and cycles in the calendar, intake proposals, each ghost's plate (#217) ([cb6cf90](https://github.com/bromigos-org/bromigOS/commit/cb6cf9084f8c3e7c79a44e18e33d5829c4eaed63))
- worlds: the playbook for building a world, and every new world's art made on the lab (#214) ([f18eaa0](https://github.com/bromigos-org/bromigOS/commit/f18eaa0cb55da9e5b1436d8629e0e591a645bf16))
- worlds: a TV in the scene; Den TV on Mire's porch set and Tidewell's drowned monitor (#218) ([055e726](https://github.com/bromigos-org/bromigOS/commit/055e72621a5e5a08ad9c01f3a51870d7196f76fb))
- board: say whether it reads each company's session store, in /api/health, /api/metrics and a plain banner (#219) ([4d21a7d](https://github.com/bromigos-org/bromigOS/commit/4d21a7ddff7fe433d753a43a2006a0e380ac4491))
- board and ghosts: a day's folded due dates and the "any ghost" tickets, on the big screen and in the terminal (#220) ([bae8e10](https://github.com/bromigos-org/bromigOS/commit/bae8e10a8dd7707c5f5337b49844b47401fbcec0))
- media: every picture listed with the command that makes it; the manual's and README's stale pictures re-shot (#216) ([4edd21e](https://github.com/bromigos-org/bromigOS/commit/4edd21e738d72ffa178b7be359079e68463b63db))
- board: the Projects strip on the Command Center, each active project's CI, open bugs, days since its release and docs gaps (#224) ([940b82b](https://github.com/bromigos-org/bromigOS/commit/940b82bf663d39d5f3f937190390b07711d0c142))
- worlds: Rime, the first world built on the lab, and the lab's layer split (#229) ([8e437f8](https://github.com/bromigos-org/bromigOS/commit/8e437f8c52e24b6471fe4882cd4045a4c0a66687))
- board: /api/metrics says when a try to read a company's store failed (bromigos_board_store_down), apart from an idle board (#233) ([1b21584](https://github.com/bromigos-org/bromigOS/commit/1b215847bb9d052e394dfe5634a46e18b3ec77a7))
- Den TV guide: in a world, the set by its name, not the den's three screens (BROMI-263) (#232) ([6a74f9e](https://github.com/bromigos-org/bromigOS/commit/6a74f9e0adfede4da6f5f7431d0ecf6f14426eba))
- ASSETS: Rime's art ships (#230) ([c4eedda](https://github.com/bromigos-org/bromigOS/commit/c4eeddac702cb5854bd26bc95d4255b0927bbf1e))
- manual: the Lab board's session-store banner, /api/health and /api/metrics (#241) ([77a90ce](https://github.com/bromigos-org/bromigOS/commit/77a90ce58d8c9cd4ea673b33df969cf616b60850))
- Rime comes alive: loops, craft overhead, sounds and its own lock screen (#240) ([d8e65a6](https://github.com/bromigos-org/bromigOS/commit/d8e65a611f55e79664ccb4e5eedaae4baa8f68dd))
- board: the signed-in person's own tickets apart and red, from the store's members' marks; everyone else's in the day's fold (#236) ([acc225b](https://github.com/bromigos-org/bromigOS/commit/acc225b741e1cd6496aa82bc41c8e4ed4762bd5f))
- main watch: skip a workflow that only runs when another calls it (#250) ([cc23986](https://github.com/bromigos-org/bromigOS/commit/cc23986856df1448b0d4f0f79fde8a416a4c4499))
- board tests: the systemd check waits for the reader's path unit to watch again before the door asks, and says what it saw (#247) ([cec6297](https://github.com/bromigos-org/bromigOS/commit/cec62976cb5a9318a25a0de5d552191eb2b4115d))
- board: the room shows work only, and every column fits the screen (#245) ([ace454f](https://github.com/bromigos-org/bromigOS/commit/ace454faa2513fe35f319b91ac2c0ffcb8cf3329))
- Lock screen: the background fills the screen cropped, not stretched (#249) ([0203f7d](https://github.com/bromigos-org/bromigOS/commit/0203f7d106d37c9987dee13aac7429e896e53f4f))
- board: every ticket a readable card, and its own page (#251) ([cc7168c](https://github.com/bromigos-org/bromigOS/commit/cc7168cf196550ac51e043420f88472c4bb7bc0b))
- board: a ghost's question card never sends the owner elsewhere; the ticket page clears the activity strip (#254) ([c997e9b](https://github.com/bromigos-org/bromigOS/commit/c997e9b721de05bb65b11b69fc6415a158453330))
- board: an owner's choice on a card is sent as them (the acting sign-in) (#253) ([d99a55e](https://github.com/bromigos-org/bromigOS/commit/d99a55e0d43e16986e2bf4d53e3a653f09ce5f83))
- account: status() always says whether the sign-in expired, and PRs run the packages' own check() (#256) ([a97d478](https://github.com/bromigos-org/bromigOS/commit/a97d478914c4f7ce2618bedc4ec30d53213581ea))
- board: a stuck ticket's choice goes to the store's decide route, and the card shows what came of it (#257) ([232bc7b](https://github.com/bromigos-org/bromigOS/commit/232bc7b96ffdd44a4dfbc9422936a2b195be309c))
- board: the judge's findings on the room and a ticket's page (#258) ([ed2eb5d](https://github.com/bromigos-org/bromigOS/commit/ed2eb5dbee9157cd84b4f492f8f7b78767e42415))
- CI: no build or test waits on one try at a pinned download (#263) ([d550413](https://github.com/bromigos-org/bromigOS/commit/d550413e96e8ec8cc1e686a3031c04981974da72))
- Sunder: the painted world, its layers, actors, keeper and sounds, made on the lab (#252) ([580a1c8](https://github.com/bromigos-org/bromigOS/commit/580a1c8ca3049582857e461ba7c90d663be73fb3))
- Connections: bromigos connect lists each company's connections, and bromigos connect google connects its Google Workspace (#267) ([2a55dc5](https://github.com/bromigos-org/bromigOS/commit/2a55dc580b36c0f6a709a3eb44109e20d022555e))
- Connections: bromigos connect google works when the lab's private-network names don't resolve on this computer (#270) ([07224b6](https://github.com/bromigos-org/bromigOS/commit/07224b6248d9f9487c839acaf25db697bd37708c))
- Ghosts: bromigos ghosts status says whether everything is on; the lab doctor checks the names a sign-in needs (#274) ([c8c5bce](https://github.com/bromigos-org/bromigOS/commit/c8c5bce3c49f1338be4fd1919e8a2c2612bd0bf1))
- bromigos connect google: connect, replace and remove another Google account of a company (#277) ([b230d93](https://github.com/bromigos-org/bromigOS/commit/b230d93f6a9b76a41dab6dbe632865d9b66b81c5))
- worlds: Highwind has no TV, recorded in its design (#282) ([c5c6b5b](https://github.com/bromigos-org/bromigOS/commit/c5c6b5be5673e1cfb76f7abc03427f9a74ee428f))
- Ghosts: run a scheduled job now, and stop making things, from the terminal (#275) ([4d501a6](https://github.com/bromigos-org/bromigOS/commit/4d501a6f85d8aa066a55389fd40d842a4259bf4b))
- Connections: bromigos connect admin and connect token hand the lab a company's own tools, then wait for the lab's word (#276) ([dfa2fdf](https://github.com/bromigos-org/bromigOS/commit/dfa2fdfb6825c088eceac2951dbb40ddc01c2185))
- Business: bromigos business engine take brings a newer engine into a control repository as a pull request (#283) ([0b6bbef](https://github.com/bromigos-org/bromigOS/commit/0b6bbef02d49347186673c8d851c9ce089e26c10))
- Lab: bromigos-lab names Arch's llama-cpp and its GPU backends as optional dependencies (#290) ([b081d73](https://github.com/bromigos-org/bromigOS/commit/b081d7367a9c478ea7bb3a184d6f7c32078c6ea4))
- Account tests: the stand-in issuer keeps both tokens from a grace-period trade live, as the real one does (#291) ([9cb5648](https://github.com/bromigos-org/bromigOS/commit/9cb5648880aa807d6210ad00a8a91bd60b35238e))
- Calendar: a tracker ticket's due date links to its ticket on the board, shift window and terminal (#299) ([2b19c8b](https://github.com/bromigos-org/bromigOS/commit/2b19c8be9fcb241b03140a557d41baf54409fdec))
- Docs: a short tinygrad study, with a yes or no for each use in bromigOS (#301) ([93fe9fa](https://github.com/bromigos-org/bromigOS/commit/93fe9faccaefa299f0639395cf9fb2dfdb433797))
- Lab board: cards drawn from the store's card shape, with the purpose line (#268) ([237eecd](https://github.com/bromigos-org/bromigOS/commit/237eecdd6f354ada1dd25cdd4be42b92b837caf8))
- Connections: what each company has connected for its ghosts, on the Lab board (Shift > Accounts) and in bromigos connect (#264) ([9224fa2](https://github.com/bromigos-org/bromigOS/commit/9224fa282044c35a31f32465fe0a0d81a106e7d3))
- Lab board: the rail and the top bar paint only Ghost UI tokens (#318) ([77a34a5](https://github.com/bromigos-org/bromigOS/commit/77a34a5676937c850dbece824d59a890f5357410))
- Theme: recolour fuzzel from the active world, linked by the apps hook (#320) ([b241fd8](https://github.com/bromigos-org/bromigOS/commit/b241fd886e0723a812699b56e3e7fce82832ba4d))
- Theme: recolour foot from the active world, linked by the apps hook (#325) ([f35ca2a](https://github.com/bromigos-org/bromigOS/commit/f35ca2abca058006ab0419c545cb9904ab7a6838))
- Board: a station that shows every company's ghosts at their real work, live (#265) ([77b0fa7](https://github.com/bromigos-org/bromigOS/commit/77b0fa7c54b295d58178ca4f1a57331fba6b1ec1))

### VECTOR (bromigos-vector)

#### Added

- VECTOR runs the shift: what the ghosts are doing, controls by voice and chat, the lead once, "did you call X?" from the log (#18) ([007ac7b](https://github.com/bromigos-org/vector/commit/007ac7b8731ee643e612fe1686c3039a386fe10a))
- VECTOR reads the ghosts' requests aloud; reserved ones go to your phone, and he never answers (#19) ([9868dd0](https://github.com/bromigos-org/vector/commit/9868dd08ff880812410afb1e3c1f37bda6acb1d0))

#### Docs

- docs: three diagrams of how VECTOR fits together, drawn from text (#20) ([e74ca96](https://github.com/bromigos-org/vector/commit/e74ca9674d9daf666946dd7772241d273a345c7e))
- docs: the README names the current release, v0.1.6-rc1 (#22) ([4febf22](https://github.com/bromigos-org/vector/commit/4febf2224d1779ff7cac81c26de57faaad2c3a71))
- docs: the README points to the releases page and the changelog, not one version (#29) ([484bb32](https://github.com/bromigos-org/vector/commit/484bb32503d4d450991176df62f64660037f1c4e))

#### Other

- media: VECTOR's README picture re-drawn, and a media list (#23) ([c3d9ec3](https://github.com/bromigos-org/vector/commit/c3d9ec36247b346776f6ededf05514caf4521517))
- main watch: skip a workflow that only runs when another calls it (#25) ([22a5ef6](https://github.com/bromigos-org/vector/commit/22a5ef656b1ead35ee5f28d35931e7be0eca8f4e))

## [0.1.6] - 2026-11-28
<!-- release: 0.1.6-rc1 -->

Release candidate v0.1.6-rc1.

Since v0.1.5. In plain words: the manual's What's new (manual/src/whats-new.md).

### Added

- Main watch, an issue that stays open while a workflow's latest run on main has failed (#159) ([a6374b2](https://github.com/bromigos-org/bromigOS/commit/a6374b278ef4de5e48fcec89680acae535f86f9a))
- Lab: a connector catalogue, and bromigos lab connectors to browse it (#162) ([65bdb11](https://github.com/bromigos-org/bromigOS/commit/65bdb114294302f6d3c4ae132e781ef77d62a2c8))
- Activity: a job's record can name the AI agent that asked for it (#163) ([8497662](https://github.com/bromigos-org/bromigOS/commit/84976622699c301c228ca3e5c0b3f9cca59ca211))
- Lab agents: Hermes and OpenClaw can be given one-click connectors (#164) ([6366a92](https://github.com/bromigos-org/bromigOS/commit/6366a92e50ad7f25731060350ade35a91cd3e3d9))
- Board: the post, the lab's jobs as a station's crew at work, on Activity (#165) ([05a1472](https://github.com/bromigos-org/bromigOS/commit/05a147200e74914674255084b2bcc557b9346223))
- Board: every room on the post wears its name (#166) ([462c326](https://github.com/bromigos-org/bromigOS/commit/462c326652efb0573551db9fe24ce21fb3d327c3))
- Board: the Lab board in a container, for a lab that is a cluster (#167) ([efb41ad](https://github.com/bromigos-org/bromigOS/commit/efb41ad55ef26c80112659537fd51b8d2c8d8529))
- Lab: power status can read a rack PDU from the lab's metrics (#170) ([aa17ee0](https://github.com/bromigos-org/bromigOS/commit/aa17ee02db6d769697e386c588e2538ae650e998))
- Lab: a Tasks card and bromigos lab tasks show what a fleet of coding agents is doing (#172) ([53f3cea](https://github.com/bromigos-org/bromigOS/commit/53f3cea2cfe2b82128d9661f1e75f05e48b52a56))
- Board: a fleet's tasks on Activity, the post and Home, read from the lab's status mirror (#175) ([adb55b4](https://github.com/bromigos-org/bromigOS/commit/adb55b47db5943fd86dfe67b91ad00cc4493bb3b))

### Fixed

- Server: an app's published port answers only the home and lab networks, and the ports made public (#155) ([4d98cd9](https://github.com/bromigos-org/bromigOS/commit/4d98cd9b0892d9cf0501f5c83c56a4b540838422))
- The board package builds again: its tests' libraries are check dependencies (#157) ([c629222](https://github.com/bromigos-org/bromigOS/commit/c62922268a3d9b8836153d6d78326a8ef8a28063))
- The live package builds again: its den TV tests get yt-dlp, as users have it (#158) ([6dcc95d](https://github.com/bromigos-org/bromigOS/commit/6dcc95dba30fb5b6177d52a908f9b77ae72b19a9))
- Live: after about three days up, the glyph rain was all one glyph (#160) ([adabb7f](https://github.com/bromigos-org/bromigOS/commit/adabb7fa7ddec1571f8d0d6a197228306a18c332))
- Board image: the version tag names the page's revision too (#168) ([0901671](https://github.com/bromigos-org/bromigOS/commit/0901671e2ae5c5bd2b51d4338b148c84693ba20b))
- Lab: GPU readouts work with DCGM Exporter 4.9.0's renamed metrics (#171) ([291388c](https://github.com/bromigos-org/bromigOS/commit/291388c1b94095ad3f331fd93b96e5fa08155454))

### Desktop

- settings: VECTOR's local voice and where he speaks from (#147) ([65cc55c](https://github.com/bromigos-org/bromigOS/commit/65cc55c78dcae5b833a83fb24f00c48df0857141))

### Live layer

- live desktop: the welcome card and the installer are never open together (#105) ([da1ef16](https://github.com/bromigos-org/bromigOS/commit/da1ef167ecce89198d5a2584995baf1430297bb7))
- live: a TV plays on behind windows, muted or not (#144) ([273f1f6](https://github.com/bromigos-org/bromigOS/commit/273f1f6a46567cdcac4a51f82b9445113e4c5b78))

### Boot and the ISO

- iso tests: the first update always has something to change (#95) ([819c78a](https://github.com/bromigos-org/bromigOS/commit/819c78ad786cbfeee526e59a45bc165eb5096f0f))
- iso tests: the desktop medium's chains of VMs run side by side (#98) ([0723d4d](https://github.com/bromigos-org/bromigOS/commit/0723d4d04eb2462549a7376309872dfd0216aa24))
- iso tests: ukify is installed with its own systemd, so a newer systemd in Arch doesn't fail the Secure Boot lane (#106) ([ff6af78](https://github.com/bromigos-org/bromigOS/commit/ff6af78f26e8c375d24273683c69850311e666cc))

### Homelab

- lab catalog: weekly refresh 2026-11-09 (metadata and pending review entries) ([01db0cc](https://github.com/bromigos-org/bromigOS/commit/01db0ccba186952092d47ca75beefe91ffd835d0))
- homelab: salvage scan: what an old PC can do as a home server (bromigos hw salvage) (#100) ([56a374d](https://github.com/bromigos-org/bromigOS/commit/56a374dda25983c38d593c8262ee50acb53dac33))
- lab: backups: the health line, restore and a monthly test restore for bromigOS Server (#103) ([c905801](https://github.com/bromigos-org/bromigOS/commit/c90580181ce75c7e95e0c0c3869bca147d146092))
- lab: the catalogue says each app's job, page, data and health check (format 2) (#108) ([07174e9](https://github.com/bromigos-org/bromigOS/commit/07174e9170590ac17b897ee478fb3d718bb836a4))
- lab: apps: list, show, add, remove, restart and logs for a Server's apps (bromigos lab apps) (#115) ([dbcfbd4](https://github.com/bromigos-org/bromigOS/commit/dbcfbd4544835687a77270229f33b7a85ef8f08c))
- lab catalog: one review queue, the art pipeline's jobs, and licence lineage (#116) ([80d75a6](https://github.com/bromigos-org/bromigOS/commit/80d75a6eb7399802762fc3bb1a9e74043cf8ae49))
- lab: the catalogue's apps that broke as installed: the web vault, LiteLLM, Autoscan, the S3 page, folder modes, the installer's disk budget (#113) ([e2a4c5e](https://github.com/bromigos-org/bromigOS/commit/e2a4c5eed56d54819f9785949ac7e4bfd356605a))
- lab: Sonarr and Radarr are connected to Autoscan by the engine (#128) ([24a7316](https://github.com/bromigos-org/bromigOS/commit/24a7316ecf238f18ebf26f43ab3db22081d8bbf3))
- lab: the apps with a key of their own start, and a key Podman didn't take is said (#142) ([62c9c5c](https://github.com/bromigos-org/bromigOS/commit/62c9c5c93a8cc4345f13cf55962e152977a35687))
- lab: the Creation studio, ComfyUI as a lab app (NVIDIA and AMD) (#149) ([f3f9d76](https://github.com/bromigos-org/bromigOS/commit/f3f9d7607f220f2d1e86e9ec69303adbbcd0a75b))
- lab: the Creation studio installs the relay node with its own token, so its jobs show live (#156) ([0bd7fa4](https://github.com/bromigos-org/bromigOS/commit/0bd7fa428d7f224f8f558c7785b71f3e12c51fdf))
- lab catalog: weekly refresh 2026-11-16 (metadata, pending review entries, archive) ([01adb23](https://github.com/bromigos-org/bromigOS/commit/01adb231ae86afc9374c15a554cb92771bdee6b9))
- lab catalog: weekly refresh 2026-11-24 (metadata, pending review entries, archive) ([0a515b3](https://github.com/bromigos-org/bromigOS/commit/0a515b374bb7f745c2f2fcdc7d636f3dc51235a8))
- homelab: bromigos business S0: business manifests, render, adopt and diff (read-only) (#176) ([2d5f00f](https://github.com/bromigos-org/bromigOS/commit/2d5f00f7d9ed58935c2cb32cf6713b3155d7e43a))

### Docs

- docs: board.md lists the models that ship (#174) ([0511030](https://github.com/bromigos-org/bromigOS/commit/0511030fba42cee360ef3f41a38b3cac7d5c21da))
- docs: the Lab board's manual page, edge notes, BRODEC on Play, what's public of a fleet (#177) ([90eb0d0](https://github.com/bromigos-org/bromigOS/commit/90eb0d0fb7ecceba1cee1bf9d3aed85562ff3ff5))

### Packaging and CI

- ci: main runs the ISO's builds and VM checks when what they test changes (#143) ([7cf0ea7](https://github.com/bromigos-org/bromigOS/commit/7cf0ea780aa32cce42bd042133bd562660ade58d))

### Other

- installer: a name typed as its step goes away fills in nothing, instead of crashing (#93) ([0a8c5d7](https://github.com/bromigos-org/bromigOS/commit/0a8c5d71edb614d6ca5d683a70d8bafada7d5de9))
- AUR lab release: install what the recipe asks for, and really fail if bromigos is there (#94) ([3be8e63](https://github.com/bromigos-org/bromigOS/commit/3be8e6392a96dd2f0b2ba4a78db78cb92921cdcb))
- Installer: fields take typing again, and the text installer shows on its console (#97) ([4dd98a2](https://github.com/bromigos-org/bromigOS/commit/4dd98a239792b807588096a1158d5cbd72dc7ac4))
- launcher: no entry's keyword repeats its name (desktop-file-validate 0.29) (#102) ([efa890a](https://github.com/bromigos-org/bromigOS/commit/efa890a851c01e6c28539fac9e1e48e5219c2351))
- alerts: drives are judged by their history, and the alarm follows the verdict (#99) ([49f2f9d](https://github.com/bromigos-org/bromigOS/commit/49f2f9d14ec0891757f0ac5ef662e7b7b19cfa85))
- activity: long jobs keep a record with named steps, in a unit of their own (#104) ([6924de5](https://github.com/bromigos-org/bromigOS/commit/6924de57a4c9cff0b68c5bc0a84254230e023167))
- Server: the apps keep their data on the data disks, and the pages say which apps update (#101) ([d38864b](https://github.com/bromigos-org/bromigOS/commit/d38864b8440a125d7763e99543a0a3cd4fd6491b))
- black screen check: a kernel folder left behind is not an installed kernel, and its alert clears by itself (#107) ([4aadd76](https://github.com/bromigos-org/bromigOS/commit/4aadd76f88bd56dde4fbf6213d1f1873e831a0b2))
- activity: a job can ask a question, wait its turn and say when stopping is safe (#110) ([f9fa976](https://github.com/bromigos-org/bromigOS/commit/f9fa976902e9e59f788791127ed0d7b4ce95523c))
- Server: the vault, the media library and the backups folder are on the data disks, and the tour names real commands (#109) ([dcfd65a](https://github.com/bromigos-org/bromigOS/commit/dcfd65ad19fb6df07678f0536e9bdf3824f644ba))
- backups: the Go Bag: a USB drive that copies the backup when plugged in, and says when it is safe to unplug (#111) ([1edd75a](https://github.com/bromigos-org/bromigOS/commit/1edd75a305c42ba578ed5776cf6a971ae7f8da7c))
- alerts: channels: Discord and signed webhooks, with their own severities, sources, quiet hours and detail (#121) ([5be4b3c](https://github.com/bromigos-org/bromigOS/commit/5be4b3c1bb28411269cf905d163e18e3c04c87af))
- Field Kit: the stick service no longer starts NetworkManager on installed systems (#114) ([87a242e](https://github.com/bromigos-org/bromigOS/commit/87a242e9b6c741d1d6bb39624510f70756eb1c13))
- Server: every backup holds the apps' data, named by itself, and their databases copied whole (#112) ([5d79b7f](https://github.com/bromigos-org/bromigOS/commit/5d79b7f6e63888a01b4f1b124dc95c0d8ca8279c))
- board: the Lab board's page: the shell, the door, Home, a machine, Data and Supply, read from the service's real answers (#117) ([330db8d](https://github.com/bromigos-org/bromigOS/commit/330db8d5712b170e71f0f3e1e1556ebdb1074700))
- board: the rail's update arrow is a small corner mark, and a long sheet never runs under the strip (#127) ([b7f87b4](https://github.com/bromigos-org/bromigOS/commit/b7f87b43919b673b42df02bf8a4308d0908eec62))
- board: Activity's own page: every job the page knows, and one job by its address (#130) ([7b04be1](https://github.com/bromigos-org/bromigOS/commit/7b04be1506b6d0de7ddb3c2b029bffcf5c7a135a))
- board: one app's page: what it takes, where its data lives, and Restart and Remove with the server's leave (#132) ([b407935](https://github.com/bromigos-org/bromigOS/commit/b4079356a0f82cf995dfa743166593b2ebb0cd8d))
- board: People › Ways in: the signed-in browsers, signing one out, and the steps for a new code (#134) ([3026aef](https://github.com/bromigos-org/bromigOS/commit/3026aef217c1324223239146073cf24ecd9019b1))
- board: Settings, read-only: the lab, where alerts go with their quiet hours, and the mascot's command (#137) ([135584f](https://github.com/bromigos-org/bromigOS/commit/135584fa2e31789d5b4cf9821fbd993bbb984b0a))
- board: Lamplight, the living station, as Home's hero and a machine's hero (#136) ([2862e87](https://github.com/bromigos-org/bromigOS/commit/2862e879a5ecc3d0ab3392edb48dc3d6935c2443))
- board tests: the workers' comment says which specs draw holograms (#138) ([8891e2a](https://github.com/bromigos-org/bromigOS/commit/8891e2a0dd17d73254fbcbfd57e222679813b9b5))
- Server: the installer's web ports are the local network's, and a server it left open to everyone is closed again (#135) ([5d6d73a](https://github.com/bromigos-org/bromigOS/commit/5d6d73a785bb92a7e2d24f465fdb62f4f6d4dc2e))
- Server: the Lab board's server side: its API, sign-in with a one-time code, and the site Caddy serves (#120) ([3af7799](https://github.com/bromigos-org/bromigOS/commit/3af7799e4d083ef48eda43cce13083fefe7614df))
- Server: the Lab board's actions: restart, add or remove an app from the page, checked again by root (#122) ([3c6af6c](https://github.com/bromigos-org/bromigOS/commit/3c6af6c561a8fa974b879d7b636eb9cedf762ca6))
- board: what fixed itself by the job's own title, a machine's hardware as the service sends it, and the busy answer (#139) ([7a4257b](https://github.com/bromigos-org/bromigOS/commit/7a4257b53d76f0336bb8b915bbd0d4add50f3b97))
- Server: the Lab board's job actions: answer, stop or start again a job from the page, checked again by root (#131) ([c824aab](https://github.com/bromigos-org/bromigOS/commit/c824aabd46f19554c898fd19805948ee3fa12e53))
- Server: the Lab board: five tries a minute really is five, the lab range comes in only on its own interface, and two more secret shapes (#140) ([a2db16d](https://github.com/bromigos-org/bromigOS/commit/a2db16dd076e69f4f29689f1a478121230168099))
- board: a job's answers, Stop and Start again, from the page, with the server's leave (#141) ([77160da](https://github.com/bromigos-org/bromigOS/commit/77160da9a6df1e2490bb51ab838b29713921abb5))
- backups: every catalogue app's database has a hook, the lab's own backup raises an alert, and an app added later isn't a failed backup (#129) ([2bc8941](https://github.com/bromigos-org/bromigOS/commit/2bc8941c470098dc09872aa9758203965bf84fca))
- den TV: full screen plays a transcode when the server's file doesn't come, and says why (#146) ([72559b4](https://github.com/bromigos-org/bromigOS/commit/72559b4a5410039e601d5d3b0d4db8be3eb46a3e))
- holograms: the clean remakes ship; storage, node, router and battery are drawn, and the rack is rebuilt (#145) ([d9579c3](https://github.com/bromigos-org/bromigOS/commit/d9579c3a7509f3ea9b419679eb570adbda947c9c))
- Lamplight examples: a fix never pays XP (#148) ([21e16de](https://github.com/bromigos-org/bromigOS/commit/21e16def03c46559100bec74d4fb4968625b2266))
- activity: the lab's jobs, ComfyUI generations and job feeds, in bromigos activity (#150) ([7ce0b98](https://github.com/bromigos-org/bromigOS/commit/7ce0b98340964e4832e199ef3e3b3f74ca5fddf0))

### VECTOR (bromigos-vector)

#### Added

- The local voice — Qwen3-TTS 0.6B on the NVIDIA card, Parakeet on the processor, out of the way of games (#13) ([b150244](https://github.com/bromigos-org/vector/commit/b15024412e0b0f6db403c199f70668a557867398))
- Guard: VECTOR's terminal may read the lab's agent tasks (bromigos lab tasks) (#16) ([e466097](https://github.com/bromigos-org/vector/commit/e466097bf57015a54a441faa39ec18c09905ea2f))

#### Fixed

- Docs_search with repo "dotfiles" searches the dotfiles (#10) ([8c1cd6f](https://github.com/bromigos-org/vector/commit/8c1cd6ff130451ea456dd2d70224b51998c7c63f))
- Test-media checks the MCP lists wherever it runs, CI included (#11) ([cced7e6](https://github.com/bromigos-org/vector/commit/cced7e62c726285f49c94738639d87e816576ae1))
- Packages build again (launcher entry keyword) (#14) ([6601d93](https://github.com/bromigos-org/vector/commit/6601d93c51405c8e271242cf6731cf41abf00cdb))

#### Docs

- docs: the repository is public, and test-shell.py isn't an offline test (#12) ([f459a3a](https://github.com/bromigos-org/vector/commit/f459a3a9adddd2860c130b8b4f25db9fa3e6d11d))

## [0.1.5] - 2026-11-08
<!-- release: 0.1.5 -->

Since v0.1.4. In plain words: the manual's What's new (manual/src/whats-new.md).

### Homelab

- lab catalog: weekly refresh 2026-11-02 (metadata and pending review entries) ([3b8bfa9](https://github.com/bromigos-org/bromigOS/commit/3b8bfa90a5d2d0895d508af6f9ee77001846a490))
- lab: bromigos lab link links this computer to your Bromigos account from bromigos.org/link (#84) ([8c00640](https://github.com/bromigos-org/bromigOS/commit/8c0064038e1e92c591d31e56033080bc5a9efd19))

### Other

- What's new: the links the 0.1.2 and 0.1.3 notes lost ([6bcc605](https://github.com/bromigos-org/bromigOS/commit/6bcc605b8f5b54f641d798c74d038ef143ab7319))
- brodec-faces: publish THE CUFF for Watch Face Push to pkgs.bromigos.org (#83) ([d35f3b5](https://github.com/bromigos-org/bromigOS/commit/d35f3b5e0c2b6139bcfbb919381825f26314cdc2))
- welcome tour: Your lab as three tiles, then a code to approve on bromigos.org/link (#85) ([a5508f5](https://github.com/bromigos-org/bromigOS/commit/a5508f52c799dfc29d72f9e4968b8144ed208301))
- den TV: audio and subtitles per screen and cast target, and a DVR pause from the remote (#88) ([f933830](https://github.com/bromigos-org/bromigOS/commit/f93383063fd03cc1c0d36959ba2e821144e6c3f4))
- Den TV: muting no longer pauses a screen a window only touches (#87) ([47363f8](https://github.com/bromigos-org/bromigOS/commit/47363f82dce2819191cd9e94895b7c956672ddd4))
- Lab media server: MediaMTX for brodec-lab (off), and den TVs that join BRODEC channels (#86) ([fcbacd0](https://github.com/bromigos-org/bromigOS/commit/fcbacd082ea930390a815da944e68c53ad160d94))
- Cast: a TV gets an address it can load, and a cast that can't load says so (#89) ([6972462](https://github.com/bromigos-org/bromigOS/commit/69724628d20cd1931f596cd4d4ac4ec2d950fa96))
- installer: unattended installs that match one machine and one disk; make-stick --answers/--image (#90) ([f7de29d](https://github.com/bromigos-org/bromigOS/commit/f7de29dc7f5f90402d5bd48d9277be22b3a35ab6))
- installer: a name typed while the installer closes no longer crashes it (#91) ([391762b](https://github.com/bromigos-org/bromigOS/commit/391762be592da55c1ad59db6c822aa4b8c85c771))

## [0.1.4] - 2026-11-01
<!-- release: 0.1.4-rc1 -->

Release candidate v0.1.4-rc1.

Since v0.1.3. In plain words: the manual's What's new (manual/src/whats-new.md).

### Core (the bromigos command)

- update: packages declare what restarts after they upgrade (restart.d); other stale user services are reported ([122020a](https://github.com/bromigos-org/bromigOS/commit/122020ab354d295f2dba0229dbe5fe434c5bd5a5))
- core: bromigos bluetooth tui, Bluetooth in the terminal (ratatui, DRIFTGLASS GLOW) ([90e27f9](https://github.com/bromigos-org/bromigOS/commit/90e27f93dc0836552cee30604b701ddbca4e9d4a))
- update: a move to a channel that lacks a package here waits, plainly, and happens by itself later ([55203ac](https://github.com/bromigos-org/bromigOS/commit/55203ac242012aa137bb2f1397fc2789605b5924))

### Desktop

- peripherals: an Xbox controller module installs xpadneo, with each installed kernel's headers ([7c9acdc](https://github.com/bromigos-org/bromigOS/commit/7c9acdcc8fba9185c7224e2d0df006fad89560fc))
- desktop: a Bluetooth icon on the bar, with a panel to pair and connect and a quick menu ([1b3e96c](https://github.com/bromigos-org/bromigOS/commit/1b3e96c81158d1a06fcd861a04c7360efe123bee))
- desktop: the volume's sound popup: outputs, microphones, their volumes, on hover or a click ([cd90017](https://github.com/bromigos-org/bromigOS/commit/cd9001784ff196440095997852fe4f2ae531aee4))
- desktop: bromigos bluetooth session, the bluez core as JSON lines; a controller's evdev input and rumble ([c50cef8](https://github.com/bromigos-org/bromigOS/commit/c50cef8f8b44bd4e42999c901b6b89867bc1d59e))
- settings: Bluetooth becomes a devices page: device cards, a pairing wizard, each device's own page ([cefea43](https://github.com/bromigos-org/bromigOS/commit/cefea439dc0a86d513eaab184de828e5485e11ca))
- desktop: Steam and Proton: bromigos game setup, game proton (GE-Proton, SHA-512 checked) and game check (--fix) ([cbfe5e5](https://github.com/bromigos-org/bromigOS/commit/cbfe5e56a349530640547267cfa01781a9a116bd))
- desktop: bar popups close on a click anywhere else, and never block the desktop ([20532fb](https://github.com/bromigos-org/bromigOS/commit/20532fbf65239dc2ba8ec68583224593bbbfeb02))
- desktop: the controller tester reads each pad by its real layout; peripheral list says what a pad is ([96bb689](https://github.com/bromigos-org/bromigOS/commit/96bb689e59a8eae74fb2a4a20f6247dcbc26cc2c))
- desktop: the welcome tour after an install (bromigos welcome) ([b558df5](https://github.com/bromigos-org/bromigOS/commit/b558df562be84512164026d273db7c7894085647))
- desktop: bromigos welcome hands over to the console tour where there's no desktop; the command reference ([bf06c5f](https://github.com/bromigos-org/bromigOS/commit/bf06c5f6f0eff0f22605649e8391cd32d8856c7f))
- desktop: the bar and the live layer come back by themselves; update restarts nothing into its own cgroup; the saved wallpaper is kept ([cf6607c](https://github.com/bromigos-org/bromigOS/commit/cf6607cbaa71165446489617a4243d585ffdc84a))
- desktop: the bar and the live layer wait for the session at login instead of being skipped ([30fb045](https://github.com/bromigos-org/bromigOS/commit/30fb0453dca989d418bcb1c519d6bf4ee03284de))

### Live layer

- live, desktop, iso: nothing drawn over a working window at partial opacity; nothing idles over the installer ([1aa914d](https://github.com/bromigos-org/bromigOS/commit/1aa914d82991d05ed81d9a0f1087d73ed2da29e4))

### Boot and the ISO

- iso: built, tested, signed and published by CI, one file on R2, with Secure Boot ([f90a4ad](https://github.com/bromigos-org/bromigOS/commit/f90a4ada2eb72f39f718ca69c78cc9614168bdc2))
- iso/ci-test.sh: QEMU's display devices (qemu-desktop), and free ports beside other VMs ([670e388](https://github.com/bromigos-org/bromigOS/commit/670e3889100229a937a009dde7766f0409e59fa4))
- iso: CI's Secure Boot test enrolls the key in MokManager as a person does; the live checks take the live background for the wallpaper ([c3f40f6](https://github.com/bromigos-org/bromigOS/commit/c3f40f6ac53d04ca5762b8ca0d6b674f98b22d7b))
- iso: the privacy guard takes judged findings in published packages; the widgets' demo uses a documentation address ([3362f35](https://github.com/bromigos-org/bromigOS/commit/3362f35cef84982c8c7249a7c55319b7c74ce9fa))
- iso: the build retries the package download; the workflow clears toolchains only on a runner short of disk ([1560502](https://github.com/bromigos-org/bromigOS/commit/1560502f5431960ba04409b107d33409646f1fa8))
- iso/publish.sh: ISO_PREFIX for a test's own folder; an ISO is cached for an hour, so a rebuild reaches people ([23a8d71](https://github.com/bromigos-org/bromigOS/commit/23a8d71ac107a5ae26b4117b6b1979eda3b1721e))
- iso: graphical and text installers (alongside Windows, erase, reinstall; desktop or bromigOS Server) ([f325ffe](https://github.com/bromigos-org/bromigOS/commit/f325ffee6e3292ed76b0817e3db1db029d4fb0a5))
- iso: the installers' Before you start step asks the medium's bromigos-iso-secureboot check ([3ae4438](https://github.com/bromigos-org/bromigOS/commit/3ae443834893da34604fd77bc71a215c71224497))
- iso: a reinstall works (archinstall's --skip-boot), and puts the old system back if it stops ([9aa3d3e](https://github.com/bromigos-org/bromigOS/commit/9aa3d3e710cf7d73011c9fee61bcbc7025a63fbd))
- iso.yml: bromigos-secureboot's runtime dependencies for makepkg ([f7087aa](https://github.com/bromigos-org/bromigOS/commit/f7087aaf46412a3c1628b192ac63249a7dec3a44))
- iso tests: the package check works in any login shell; beside Windows, the installer's own answers file ([c10d4dc](https://github.com/bromigos-org/bromigOS/commit/c10d4dc976cdc513535e8e0354334040818d87cc))
- iso tests: the medium's menu must keep its theme with Secure Boot on ([13bf959](https://github.com/bromigos-org/bromigOS/commit/13bf9599c49b623ab895f69e05f0391476b727b1))
- iso tests: UKI boot screenshots and serial console; beside Windows, the Secure Boot checks with sudo and C:'s NTFS check ([71a639c](https://github.com/bromigos-org/bromigOS/commit/71a639c591ce146a7f2c3f9e72ac92c7dd8e1736))
- iso: Field Kit, bromigOS without the desktop, as its own medium and in the full one's boot menu ([6260067](https://github.com/bromigos-org/bromigOS/commit/6260067e696b15db75ceadf703da0a8ce006b0a1))
- iso: Field Kit's own CI test, the installer's text mode on the stick, the medium's checks ([ef48dac](https://github.com/bromigos-org/bromigOS/commit/ef48dac70623e09c21013e37f2438570ddf79df7))
- iso: Field Kit's menu labels short enough for any screen ([7f0823f](https://github.com/bromigos-org/bromigOS/commit/7f0823f380878d27250a5e4483bda1de793a8796))
- iso: an edition's install leaves out the desktop's sound; test.py --direct boots ([2f2b393](https://github.com/bromigos-org/bromigOS/commit/2f2b393102126ca0db99ab0cff5d2757d874acfe))
- iso: test.py takes the first free VNC display, so test VMs can run side by side ([5647650](https://github.com/bromigos-org/bromigOS/commit/564765018b27fb3796c1bc5a63c313f16f48560a))
- iso: Field Kit's CI hook runs the installer on its own and looks in ([40c5640](https://github.com/bromigos-org/bromigOS/commit/40c56402303257e11f1e745acc5e597052873ad0))
- iso: Field Kit's if_available packages, when a repository has them ([69ca8dc](https://github.com/bromigos-org/bromigOS/commit/69ca8dc654adb146ec7029e9598814848b0fa955))
- iso: the Field Kit stick's store carries what the installer adds to every install ([7a4147b](https://github.com/bromigos-org/bromigOS/commit/7a4147bbfa25c4f71d8d80de5b2d1667333ca304))
- iso: Field Kit's CI hook: the welcome tour left pending, then out of the harness's way ([2608ba4](https://github.com/bromigos-org/bromigOS/commit/2608ba491c5339701f50ccee001711ccf4bf182a))
- iso: test.py runs each command in a subshell, so set -e can't sign the harness out ([5368653](https://github.com/bromigos-org/bromigOS/commit/5368653289afa391a5f5d37846956b872bc0d551))
- iso: Field Kit's CI hook checks the installed Server without sudo ([2acbac8](https://github.com/bromigos-org/bromigOS/commit/2acbac8ef75fa37b2c947ed38d0a46da43c615fe))
- iso: Field Kit's CI hook reads the boot menu as root, before the boot; docs: the hook's findings ([73e8a56](https://github.com/bromigos-org/bromigOS/commit/73e8a5629e6d39e1a96d7e2886299cf76775d73b))
- iso: Field Kit's CI hook decodes the pairing QR from kmscon and the bare console ([5a6870f](https://github.com/bromigos-org/bromigOS/commit/5a6870f72b2deffb8ff333c3c95b5730d0c57395))
- iso: Field Kit's QR decode test shows the bare console: kmscon off, the QR's VT brought forward ([d3f775c](https://github.com/bromigos-org/bromigOS/commit/d3f775cd5bbfcdc093def5a4b03932d20aadfd30))
- iso: Field Kit's QR decode test uses VTs 7 and 8, past logind's login consoles ([fef503d](https://github.com/bromigos-org/bromigOS/commit/fef503dc4335b8b5ef5a72266bec581b75f076a6))
- iso: Field Kit's tagline in the menus' help and the build's words: Repair. Recon. Deploy. ([d6a1205](https://github.com/bromigos-org/bromigOS/commit/d6a12053b534436f870da77a44f5ec46f3d9818e))
- iso CI: a pull request's medium has edge's packages plus the ones it adds or changes, built from it ([89e8bb7](https://github.com/bromigos-org/bromigOS/commit/89e8bb78e51707cf83dac412bfb34d03aa348c20))
- iso/ci-local-packages.sh: a package the channel has at another version than this ref makes is built too ([b06ffb1](https://github.com/bromigos-org/bromigOS/commit/b06ffb1963b17cb3ae50644b9870bf707b13567d))
- iso CI: a pull request's medium skips the first update; this ref's bromigos-secureboot replaces the store's signature too ([bf43c6b](https://github.com/bromigos-org/bromigOS/commit/bf43c6bf9568d500529a509c16a4e54e1a04ac77))
- iso/ci-test.sh: a medium with no live desktop gets Secure Boot's MokManager steps and its themed menu ([5ef7ba5](https://github.com/bromigos-org/bromigOS/commit/5ef7ba5a907005eedfb6f469180be01ee786275b))
- iso/ci-test.sh: --dev-build passed on as an array (shellcheck); iso-check runs shellcheck on ci-local-packages.sh ([bb35115](https://github.com/bromigos-org/bromigOS/commit/bb3511552919facddae3744f1ab4f34b671ed5da))
- iso tests: the guidance check where an installer's first step chose it ([28cc650](https://github.com/bromigos-org/bromigOS/commit/28cc65009292b027838e5cf9d5e9799ce72dfe9e))
- iso-check: shellcheck on iso/fieldkit/term-capture.sh ([a8a1897](https://github.com/bromigos-org/bromigOS/commit/a8a1897faac98c5fb963524d957c9fbcf2d3045c))
- iso: smaller media with nothing lost: zstd 19 on the desktop image, and the live images leave out what they never read ([70a572c](https://github.com/bromigos-org/bromigOS/commit/70a572c67f998fc23b5f318f70e949770f8dad1f))
- iso live checks: when the bar or the live layer is missing, how the user manager saw them ([e053279](https://github.com/bromigos-org/bromigOS/commit/e053279d75ec458620710bffb8c69e68add4e30b))
- iso: install by copying the live system, with a store of only what it lacks ([7290f26](https://github.com/bromigos-org/bromigOS/commit/7290f262647bf8f38fc2fd0bf46cc37bf1a95e70))
- iso: the store's mount point goes after an install; the build lists the store; Server GUI's ComboRow text unescaped ([5422d09](https://github.com/bromigos-org/bromigOS/commit/5422d0954c2a4e715a7aa51d607c94b6a2336a17))

### Widgets

- widgets: survive Hyprland 0.57's special workspaces, which have no id ([703ae5e](https://github.com/bromigos-org/bromigOS/commit/703ae5e32894d10b00926a9de686ca453947287d))

### Themes and art

- theme: the bar's Bluetooth icons: the rune, five battery cells, and a glyph per kind of device ([669d282](https://github.com/bromigos-org/bromigOS/commit/669d282a1b2f3df1aa4d544370c7f84176b814ad))
- art: Apache-2.0 Qwen-Image-2512 and Edit-2511 are the image defaults ([1e96acc](https://github.com/bromigos-org/bromigOS/commit/1e96accb17698076815f2a36f66100e74148a969))

### Homelab

- lab catalog: weekly refresh 2026-10-26 (metadata and pending review entries) ([ffe772c](https://github.com/bromigos-org/bromigOS/commit/ffe772c2174f9f3df98573edf98c42d4e2e1c26b))
- lab: your lab's own private network (bromigos lab network, Headscale) ([8906798](https://github.com/bromigos-org/bromigOS/commit/8906798a58f36f04aa8dc58c27d38d5cf19ffa32))
- lab network: the QR test measures visible width (the themed QR component colours each cell) ([f2442a2](https://github.com/bromigos-org/bromigOS/commit/f2442a29117a115bc6f4df9a6e2e5f0991d52fdb))
- lab network: its example LAN address is a documentation address (192.0.2.20) ([4d65008](https://github.com/bromigos-org/bromigOS/commit/4d6500828aecc01514b18195153f9b1a1cad7b3c))
- lab: the box's mDNS service file has no "--" in its comment ([e203175](https://github.com/bromigos-org/bromigOS/commit/e2031752e16c482da857d76759a1a3ba5b78c1c9))
- lab: the provisioning catalogue: items to tick instead of only Core and Advanced ([bf9a9b8](https://github.com/bromigos-org/bromigOS/commit/bf9a9b86a3d6b3d7e0c3d3bfe5ee91195f7bd648))
- lab: one secret store for the installer, provisioning and services ([fff7ce9](https://github.com/bromigos-org/bromigOS/commit/fff7ce9273f94605cb2fc38e8babd0b83f1bf243))
- lab: bromigos lab provision --local: a server sets itself up ([f8d7cfa](https://github.com/bromigos-org/bromigOS/commit/f8d7cfab3d15e54a852cc480fef051387cf436ea))

### Tests and tools

- iso/test.sh: scp's port option without rewriting paths that contain -p ([6fe072a](https://github.com/bromigos-org/bromigOS/commit/6fe072a89374cdabc339826cf18c292d9ed300df))
- iso/test.sh: keep the theme previews' render log when their check fails ([e5321e8](https://github.com/bromigos-org/bromigOS/commit/e5321e89dfb079f2c166f52f26d3350511235a3f))
- test/vm/checks.sh: the theme previews' check is a SKIP on a VM with no 3D ([834c423](https://github.com/bromigos-org/bromigOS/commit/834c423c2056b11823c427195b9dda7bcdce4067))
- iso/test.sh param: GRUB's editor has a blank line after setparams ([b7a39a7](https://github.com/bromigos-org/bromigOS/commit/b7a39a7fee049d87f81817907c3b28e33f774976))
- iso/test.sh: the first update moves to an older channel only when it has every bromigOS package installed ([c8c8879](https://github.com/bromigos-org/bromigOS/commit/c8c887941d0e65911bafd920fcebf9b3fea9221c))
- iso/test.sh: the pointer parked in a corner before each installer capture, so none shows a tooltip ([2609aa4](https://github.com/bromigos-org/bromigOS/commit/2609aa49897b3e5f31fa2c812c894b6f2d6f1aee))

### Docs

- docs: DRIFTGLASS, the design language and its words (#12) ([912ed28](https://github.com/bromigos-org/bromigOS/commit/912ed28835df4fa1439ce8386fac7cf53ce55de2))
- docs/iso.md: the first CI run of the ISO's build and tests ([bb5dd5c](https://github.com/bromigos-org/bromigOS/commit/bb5dd5cec87a686e4a3e502330f753151234ef2f))
- docs: games, graphics cards and Bluetooth, plain path first, then a power-user layer ([5e00929](https://github.com/bromigos-org/bromigOS/commit/5e0092921f26e944f48eeac4f3c07834ef7159b6))
- docs/iso.md: the installers' QEMU test runs; live-checks reads sshd -T in any case ([da1b39a](https://github.com/bromigos-org/bromigOS/commit/da1b39a9a54c676cf8cafb94ae9e6d18db8113b7))
- docs/secureboot.md: BitLocker, start Windows from the firmware's boot menu ([03ac951](https://github.com/bromigos-org/bromigOS/commit/03ac9519006e17a2f60e241197822ba4e43dcd26))
- docs: the package tables, generated again on main's newer list ([12ec9e6](https://github.com/bromigos-org/bromigOS/commit/12ec9e663d267b0d907dff93d752ed17bf0b543b))
- docs: the full ISO's Field Kit entry by its menu label ([de07384](https://github.com/bromigos-org/bromigOS/commit/de073845735dd6009c27e3c14ac3103a285ca95f))
- docs: Field Kit's package manifest from the 0.1.3 dev build's sizes ([40f63ef](https://github.com/bromigos-org/bromigOS/commit/40f63ef77b0ea423954938999b76e369164548e1))
- docs: Field Kit's CI test and the QR decode in its test runs ([8432630](https://github.com/bromigos-org/bromigOS/commit/84326309fa2c849ba07200a6b5a5cc8de5551a73))
- docs: bromigOS Server's base and roles, in plain words and for power users ([ad934b9](https://github.com/bromigos-org/bromigOS/commit/ad934b9c92c8167a48038b4b598ed099e7589377))
- docs: the command reference lists bromigos welcome console --step ([0d3dfa5](https://github.com/bromigos-org/bromigOS/commit/0d3dfa58fd05c4fd1ef9bd0ac6d6386f46d13116))
- docs/iso.md: the unpacking times measured (zstd 19 nearly as fast as 6; xz six times slower) ([6fd6cb5](https://github.com/bromigos-org/bromigOS/commit/6fd6cb56a4e90a39fb93320d01482cb2c9faf282))
- docs: the command reference's bromigos lab line, with provision --local and secrets ([95585d4](https://github.com/bromigos-org/bromigOS/commit/95585d440698c488fc09edc2bd1c9414286965f9))
- docs: the media's sizes, before and after installs copy the live system ([090474c](https://github.com/bromigos-org/bromigOS/commit/090474cdb35501794e1639eb02d865230c267af1))
- docs: Field Kit's store, as measured ([0bf71f0](https://github.com/bromigos-org/bromigOS/commit/0bf71f0dc7cbac486e0f1e1ac57e7610a6383d38))
- docs: Field Kit 1.7 GB, its store 339 MiB, NVIDIA's driver from the network ([9c285db](https://github.com/bromigos-org/bromigOS/commit/9c285db4c5fb25a476d397ce9e05288631c4cc19))

### Packaging and CI

- packaging: brodec-lab, BRODEC's lab bridge, as a public image, Helm chart and opt-in package ([25e1c88](https://github.com/bromigos-org/bromigOS/commit/25e1c88e4b70ad59a8641aa406b76057e51849dc))
- packaging: bromigos-bar-hover builds against gtk3's headers in CI (makedepends) ([ab430ee](https://github.com/bromigos-org/bromigOS/commit/ab430eece8800c6cad7ac4a873906ddcfb1d69e3))
- packaging: oo7 at upstream e55a1b1, which has the console-login fix (linux-credentials/oo7#624); no local patch ([8fcdf19](https://github.com/bromigos-org/bromigOS/commit/8fcdf190687a1403ccc1dcfa20129c164ac22980))
- packaging: oo7 installs with meson install --no-rebuild ([62c7d3b](https://github.com/bromigos-org/bromigOS/commit/62c7d3b635983cc1d373cd329fb3627a29e61cf0))

### Other

- login: a QR code of the sign-in page with the code filled in, for your phone ([853d7eb](https://github.com/bromigos-org/bromigOS/commit/853d7ebe578df2173951961fb47ab66ecedbb525))
- brodec-lab chart: his name, and how to change it ([c0bf70e](https://github.com/bromigos-org/bromigOS/commit/c0bf70ea4f0f2b07298a5d9f0b33c1bedd0f081c))
- brodec-lab chart: guests get their own brain, or none ([68592a5](https://github.com/bromigos-org/bromigOS/commit/68592a521cf5707b43f1d4c38f40517cde8888b3))
- tv: JSON volume, sound, back to den, back to channel and poster, for remotes ([28b651b](https://github.com/bromigos-org/bromigOS/commit/28b651be1be0001970e7761677266af64659901b))
- media: cast to Chromecasts, DLNA TVs, AirPlay, Jellyfin's apps and the den ([a563f91](https://github.com/bromigos-org/bromigOS/commit/a563f910b3d2c1325c05801f43d5d29f748a8dcb))
- grub preview: QEMU through vm-keeper.py, so a killed preview stops its VM ([ab7c356](https://github.com/bromigos-org/bromigOS/commit/ab7c3567fe72fd6d6851656b4c67ef9c17084fe4))
- grub preview tests: the stand-in QEMU runs this interpreter by its path, and only the keeper's budget skips ([810193b](https://github.com/bromigos-org/bromigOS/commit/810193bbac83815ce7b473a6514f0620d9a57152))
- bar: bromigos-hover, a waybar module that gives another module a hover popup ([04b0de1](https://github.com/bromigos-org/bromigOS/commit/04b0de17171edc6cdd3ceaa96313d283460ed2d1))
- bluetooth: one list of pairing kinds and their pair-mode steps, in the core; the TUI reads it from the session ([0379086](https://github.com/bromigos-org/bromigOS/commit/03790865b7d431eecb30d714d6ce8ed64ef91182))
- keyring, account: a gi without PyGObject (only another package's overrides) means no libsecret bindings ([8f7d33e](https://github.com/bromigos-org/bromigOS/commit/8f7d33eb1f7747dd364489275c85c44cc42d1576))
- hw: Proton games get NVAPI on NVIDIA's own driver (PROTON_ENABLE_NVAPI=1 in the session, guarded by the loaded module) ([6b1434b](https://github.com/bromigos-org/bromigOS/commit/6b1434b7ede5db0146ef5f1a365334b6c99734cc))
- Settings › Graphics: what each card is for (desktop, games and heavy apps, VMs), with bromigos hw graphics, display use|keep|cancel|reset, games, run and vfio ([49b05f9](https://github.com/bromigos-org/bromigOS/commit/49b05f91f1c92618517eb7189fc809f46869537a))
- hw display use: choosing the kept card while another is tried ends the try (no new trial); Settings goes back to it without asking ([286a891](https://github.com/bromigos-org/bromigOS/commit/286a89109e7311b52928efc75da5b2914de05b06))
- games: Steam and Proton keep themselves ready (game maintain), plain-language status and Fix in Settings ([0d7e825](https://github.com/bromigos-org/bromigOS/commit/0d7e82525a4e73d27c9e6fcae5310ab0560599f6))
- manual: install from the USB stick, step by step: download, check, make the stick, start it, Secure Boot's MokManager screens, then install; each step's terminal way beside it ([5b93b97](https://github.com/bromigos-org/bromigOS/commit/5b93b9725aaad9441a47ed8482abd825fd7c4fe3))
- welcome tour: VECTOR in your lab, your lab in the window, and pairing your phone; bromigOS Server's console tour gets the same ([9d4c6e7](https://github.com/bromigos-org/bromigOS/commit/9d4c6e732d9bc6abd3050579a9e6323d180f4a07))
- manual: the installer's and the welcome tour's screens in place ([c3db57a](https://github.com/bromigos-org/bromigOS/commit/c3db57a029baf3ebf9520cff23d681e076b99523))
- welcome tour: Your screens finds Hyprland from outside the session, and is never empty ([5a89caa](https://github.com/bromigos-org/bromigOS/commit/5a89caab082ad849f6b2123994d487529d95f88e))
- welcome tours: Pair your phone runs BRODEC's own setup-screen pairing ([06a26a7](https://github.com/bromigos-org/bromigOS/commit/06a26a70b7cd5c1f04e17aa6ae61f4655c254e88))
- installer: the split shows the whole partition; Pair your phone fits one screen ([55cd3f5](https://github.com/bromigos-org/bromigOS/commit/55cd3f514792adab50a0a2e8cb74f8d7db4bc595))
- manual: the split and Pair your phone, as they are now ([0ce2b64](https://github.com/bromigos-org/bromigOS/commit/0ce2b640a3ea49a268ff6bd863138781a8285960))
- Wake-on-LAN stays on for wired network cards, on every edition ([0fb519a](https://github.com/bromigos-org/bromigOS/commit/0fb519ae2f17d5af924f0f2d70c45e8f1efce1db))
- text installer: the page scrolls to everything on a small screen; the tours use their own lib ([53b9729](https://github.com/bromigos-org/bromigOS/commit/53b9729793ad79ef18e57f27ac0da28761108c32))
- Wake-on-LAN: record each wired card's state for programs that run as you ([81a3525](https://github.com/bromigos-org/bromigOS/commit/81a3525dd2188da75796ac567507da31bdd9d9e2))
- installer: containers, k3s, /srv and the update history get subvolumes of their own ([8eed4e1](https://github.com/bromigos-org/bromigOS/commit/8eed4e1f1c50c72dd7b775f056cad98004bcae06))
- test: the data-subvolume checks run on both editions without clobbering the encryption argument ([2774b62](https://github.com/bromigos-org/bromigOS/commit/2774b62b7f5e6d3202da3ab7559932fab9aec064))
- Secure Boot stays on: installed systems signed on the computer, and the themed boot menu under Secure Boot ([6c0160c](https://github.com/bromigos-org/bromigOS/commit/6c0160c3a2a51d46ea84951418d03197d6c92b69))
- bromigos-secureboot: its own entry by label too (Field Kit's may show shim's option as hex) ([e0bdfa8](https://github.com/bromigos-org/bromigOS/commit/e0bdfa814c707380900606bdaedac2248715a107))
- bromigos-secureboot: the installer's own GRUB at the fallback path becomes shim too ([0658f22](https://github.com/bromigos-org/bromigOS/commit/0658f223b4618429918085fd64cbbbe413eee9ca))
- bromigos-secureboot: setup marks itself set up only once GRUB and shim are in place; a failed MOK request is a problem, not an abort ([588b307](https://github.com/bromigos-org/bromigOS/commit/588b30705b9946bc5863af04d90924563a469e59))
- bromigos-secureboot: Field Kit's firmware entry gives shim its image's path ending in a NUL ([a7fce41](https://github.com/bromigos-org/bromigOS/commit/a7fce41d077a02fb81ab00038c89d273e18ac264))
- Field Kit and bromigOS Server's packages: bromigos-boot, the Field Kit screens and engine, VECTOR in the terminal, bromigos-server ([cd90dfd](https://github.com/bromigos-org/bromigOS/commit/cd90dfd7dc96a80615d96dc4c521440aa5c93510))
- Field Kit: install through the medium's text installer ([e5f8417](https://github.com/bromigos-org/bromigOS/commit/e5f8417cd80de403dc887bee00856f4eba4e7e4d))
- bromigOS Server's firewall: the local network's ranges added at apply time; screen dumps by env ([73a31f3](https://github.com/bromigos-org/bromigOS/commit/73a31f3d38dbeadc905f50fc19b9c97fa9ee3792))
- Field Kit's screens after review: Home's rows, VECTOR's chips and questions, the same badges ([b808c4b](https://github.com/bromigos-org/bromigOS/commit/b808c4b8f12a21471b1e500027ef3b82ac288114))
- Field Kit's VECTOR: the network chip stays when the row is short; a stick question on the stick ([a18c859](https://github.com/bromigos-org/bromigOS/commit/a18c859f77384a43c2365e7b4e00c3b96023162e))
- BRODEC on Field Kit and bromigOS Server: the agent's own package, machine controls, pairing screens ([3a4955a](https://github.com/bromigos-org/bromigOS/commit/3a4955aed5fb43fc59ccf464291c63ed1779399a))
- Field Kit: Pair with BRODEC in the Server section too ([14e3f3d](https://github.com/bromigos-org/bromigOS/commit/14e3f3d5489f83dab54ad810627d22fac349deb5))
- Field Kit's tests: Home, Repair, Lab and a finding saved at every size ([cbcb6c8](https://github.com/bromigos-org/bromigOS/commit/cbcb6c863f4c1cd8e0a46d2f22b25afc0f956ada))
- bromigos-tui: the orb shared, a disk map, a lab constellation, meters, sparklines, a glow ([177e455](https://github.com/bromigos-org/bromigOS/commit/177e455b4a887e2e5baf595b368379574d802994))
- Field Kit's overview: how busy the computer is, each disk's partitions, the drives' verdicts ([2594da6](https://github.com/bromigos-org/bromigOS/commit/2594da6e9526870342f66f07a58c8ebfa29faad4))
- Field Kit's Home: the orb as its FLARE, glowing tiles, live readings and disk maps ([3294c8d](https://github.com/bromigos-org/bromigOS/commit/3294c8d18b3553516b7b1c4e6ee07dcfb3fbea61))
- Field Kit's findings: severity marks in colour, and a Spark when a fix works ([5573649](https://github.com/bromigos-org/bromigOS/commit/5573649b8dd00dec12d285eb502a93770ceea3ca))
- Field Kit's Lab: the lab's parts as a small map on wide screens ([0dad6b5](https://github.com/bromigos-org/bromigOS/commit/0dad6b538bf43f5b46e9e16674c617159b752842))
- Shapes shared with the installer: `bromigos fieldkit shapes` and lib/bromigos_drift.py ([c32be88](https://github.com/bromigos-org/bromigOS/commit/c32be88a62d11bacae2f9880d14994de58f2a82f))
- Field Kit's Home: a tile's whole line on up to four rows when there's room ([64b2d70](https://github.com/bromigos-org/bromigOS/commit/64b2d70b6a03527c7bb4b2941a7a547d13bfe55f))
- Field Kit on the Linux console: a selected tile reads black on green, not grey ([9eb8835](https://github.com/bromigos-org/bromigOS/commit/9eb883574145d8425daa5c5f375f6aebaad7498e))
- Field Kit's edition file names it bromigOS Server, as the Install screen and the installer show it ([e36a750](https://github.com/bromigos-org/bromigOS/commit/e36a750b1608451f10169cb8eeaf8a62740e3c36))
- Field Kit's pairing QR: no seams between rows on any console font; bromigos fieldkit qr ([60630e6](https://github.com/bromigos-org/bromigOS/commit/60630e60de41ba09f84feda4c6eba23860f9c8f0))
- Field Kit's Home: the whole block centred on wide screens, the orb at full size when there's room; drift's tests in core's check ([917ea36](https://github.com/bromigos-org/bromigOS/commit/917ea36b6298aa7f364166deb3d9915ccaf71729))
- Field Kit's tagline: Repair. Recon. Deploy. ([453a56f](https://github.com/bromigos-org/bromigOS/commit/453a56f574d28d3aeb16bb8d481f14687c4e9db9))
- alerts: bromigos alerts finds what needs you, for the desktop and BRODEC's phone ([317432b](https://github.com/bromigos-org/bromigOS/commit/317432bf87aed390c4c56db00ca9bdab0675dabb))
- Themed QR codes: the world's colours and emblem, BRODEC's inverted and art styles, checked by decoding ([b6d3b8e](https://github.com/bromigos-org/bromigOS/commit/b6d3b8eaec9e5e6febc46b1c5e9a58d445a5e450))
- bromigos_qr: another world's emblem, tinted, shows on the dark styles ([b77b272](https://github.com/bromigos-org/bromigOS/commit/b77b272ff969e369d8613350bc910997c8d8cb50))
- Packages build again: the drift tests get rich; alerts read the Server's backup state ([9865fea](https://github.com/bromigos-org/bromigOS/commit/9865fea8f4c2dd9807ed210c361a26d9b7ec6cb7))
- fieldkit: Lab › Join my lab network, Server › Network ([70ee1f8](https://github.com/bromigos-org/bromigOS/commit/70ee1f81334c630a01d22eaf00ee6a11adf5cdaf))
- Packages: dislocker 0.7.4 and nwipe 0.43.1, the versions their checksums pin ([3f13690](https://github.com/bromigos-org/bromigOS/commit/3f13690af57c85538aebf3e41434188afdf6498e))
- Packages: nwipe and dislocker build in CI's container (their build requirements as makedepends) ([01f6f00](https://github.com/bromigos-org/bromigOS/commit/01f6f0077f5f2d1c4b4c1b46385efe1edc4ec2b9))
- Field Kit's store: bromigOS Server's new base and its roles' packages ([8a6aedc](https://github.com/bromigos-org/bromigOS/commit/8a6aedcba83b10ef5059972f4f9f3198484a19b4))
- bromigOS Server: the base every Server gets, and its roles as data ([7b85dd1](https://github.com/bromigos-org/bromigOS/commit/7b85dd149f9e60e6340fdc634a40ce41e6a55a53))
- Field Kit's edition.json: bromigOS Server's roles and its two kernels, for the installer ([bd160c1](https://github.com/bromigos-org/bromigOS/commit/bd160c10cae3ce84f6c05960d76a1b0f862eeb00))
- server: the disk-alert hook executable in the tree; the containers' drop-in names its docs section ([b6773c3](https://github.com/bromigos-org/bromigOS/commit/b6773c3422e7b8d7f3e07c476efaa49a137638d1))
- server tests: the backup test's own state helper, so the update tests it inherits read the update's ([fbb0640](https://github.com/bromigos-org/bromigOS/commit/fbb064097a5d9decff2256cf3a88b71ad7cba303))
- BRODEC's power on in Field Kit's capability file: [wake] ([6805f1b](https://github.com/bromigos-org/bromigOS/commit/6805f1bf3d650570560ba661454ba4a6ee9d6725))
- installer and tours: DRIFTGLASS redesign of four screens, for review ([43066c8](https://github.com/bromigos-org/bromigOS/commit/43066c8b61fc6a20d8c891e3727a6eeff041e492))
- redesign: a scannable terminal QR, a disk map of one thickness, badges that never truncate ([8078be6](https://github.com/bromigos-org/bromigOS/commit/8078be6d8f1342a73b75579ef4f345bccc0945a1))
- redesign: the art moves to desktop/art, packaged by bromigos-desktop into /usr/share/bromigos/art ([0fbfdf0](https://github.com/bromigos-org/bromigOS/commit/0fbfdf016592d04c196952a74337395a95aebae5))
- installer and tour: DRIFTGLASS on every remaining screen ([1d88032](https://github.com/bromigos-org/bromigOS/commit/1d88032ed14a3e73fd754354fecd855272099b57))
- redesign: a key press under full motion, the lock in a tall area, a tour of three brains ([391fcf3](https://github.com/bromigos-org/bromigOS/commit/391fcf36296b5dc70513d74ae97f07480f2dee7b))
- redesign: every installer step and the Server tour in DRIFTGLASS ([e199866](https://github.com/bromigos-org/bromigOS/commit/e199866c80b445874fa077ed6036c7dcf0bcdcf3))
- redesign: the 16-colour console's chosen card, the countdown's meter in its own colour ([81104bc](https://github.com/bromigos-org/bromigOS/commit/81104bc1a129ff28545cbfadd4bc3ffd1188e818))
- text installer: no race when a disk is picked; each step opens at its heading; Secure Boot's code big on the last page ([0cce5fe](https://github.com/bromigos-org/bromigOS/commit/0cce5fe7481567c35f1dad7066a990081cca097a))
- text installer: no redraw into an app that's quitting; the first view checked after the layout; the VM driver waits longer for the disks ([9d9b486](https://github.com/bromigos-org/bromigOS/commit/9d9b486212fec5b40b749eaee4586846641a994c))
- text installer: a long disk model gives way before its badge ([4698322](https://github.com/bromigos-org/bromigOS/commit/4698322e1f5282770fda6734e70fd0818e7aeb37))
- manual: the installer and welcome tour pictures from the redesign; the Done page's Secure Boot code ([c33bd44](https://github.com/bromigos-org/bromigOS/commit/c33bd4475fda6f79185ae83cd745ba4b2be22aa2))
- test: the badge check waits for the layout ([d173d19](https://github.com/bromigos-org/bromigOS/commit/d173d19bb5be95c42c82b8b1380fa30ae0a2ecc8))
- graphical installer: its script types the old disk's passphrase on an encrypted reinstall ([8610326](https://github.com/bromigos-org/bromigOS/commit/861032690de124ae752cc05087ee8b8a9d873f39))
- installers: a blank disk's map shows bromigOS over the whole disk ([6551473](https://github.com/bromigos-org/bromigOS/commit/65514732dab2128ed346b68b482eae027bac9acc))
- installers and tours: "How would you like to be guided?" first, and VECTOR's voice guide ([d70e12a](https://github.com/bromigos-org/bromigOS/commit/d70e12a7a01358c55ddf722af47723cfa9e41788))
- test: the installed desktop keeps the guidance choices for the new user ([aafbd8a](https://github.com/bromigos-org/bromigOS/commit/aafbd8a6d50b5106194982002893f64ea8034d79))
- Den TV: STATIC hosts the channel guide and the media TUI ([f70fbed](https://github.com/bromigos-org/bromigOS/commit/f70fbed2fac7544e6ac2c5f07ddb882d17f42d35))
- STATIC: art from a manifest, Settings › Mascot, one STATIC per screen ([8690ee3](https://github.com/bromigos-org/bromigOS/commit/8690ee339c2571a827cf81f7b749674258ad055e))
- bromigOS Server: the Media role, the S3 rule set, the installer's picks and choices in the status ([5b3f0ff](https://github.com/bromigos-org/bromigOS/commit/5b3f0ff94661208ccd8befb041a4fcd3c301340d))
- Field Kit: the disk map of one thickness, the pairing code big where no QR fits; captured in real terminals ([4b69593](https://github.com/bromigos-org/bromigOS/commit/4b69593551cd3c46429c866bd4423ab781e98fa9))
- bromigOS Server: update modes (auto, download, off), the window, channel, notify, cluster reboots; health.d ([892d964](https://github.com/bromigos-org/bromigOS/commit/892d9647adaf50e6621aa9dc14a714578e22b422))
- installer: archinstall's wipefs waits for the partition udev is still making ([cbdbebe](https://github.com/bromigos-org/bromigOS/commit/cbdbebeddf602edb9c9d93ceed3017cd86b003a7))
- installer: the wipefs shim notes each device it found, and has a test (stand-in wipefs and udevadm) ([5484440](https://github.com/bromigos-org/bromigOS/commit/5484440707b3c6098ef4ef75578f1515a543ee24))
- Merge remote-tracking branch 'origin/main' into den-bumps-58 ([63acb78](https://github.com/bromigos-org/bromigOS/commit/63acb787704a433de371755330cf6de92ea5e3a2))
- STATIC's art: a least height and what it shows, per name; the command reference has bromigos mascot ([f4311ea](https://github.com/bromigos-org/bromigOS/commit/f4311eac86b98555a767561f7aa12b090f51a35d))
- Merge remote-tracking branch 'origin/main' into den-bumps-58 ([098e6cf](https://github.com/bromigos-org/bromigOS/commit/098e6cf277e913ba8ecafe0624dddf68deb0ca5e))
- STATIC's painted shells host Den TV's guide (bromigos-mascot-art) ([b72b260](https://github.com/bromigos-org/bromigOS/commit/b72b260d5e7f8eb3374ee5224b626fa09184732a))
- installer: bromigOS Server's path, on main with the guidance step ([8320a40](https://github.com/bromigos-org/bromigOS/commit/8320a40f558ec03d0f1275178e28354c72af7278))
- graphical installer: a long rail packs its rows so VECTOR still fits ([f1da0bc](https://github.com/bromigos-org/bromigOS/commit/f1da0bc054a0ef3319e12da5b743daf21b17be5d))
- text installer: VECTOR's line always shows whole ([8045fac](https://github.com/bromigos-org/bromigOS/commit/8045fac0b8b4b9e034a2809272d32314edc3a244))
- text installer: the rail's fit survives the app closing; the briefing test waits for its jump ([4d29eef](https://github.com/bromigos-org/bromigOS/commit/4d29eef600a2efeb837c7ea582b7bdcc1077695d))
- Server path: nothing on the stick shaped like a private name ([d103552](https://github.com/bromigos-org/bromigOS/commit/d10355260bc075a407b778b7f812b6882929f39c))
- Server apps' names: <app>-<server>.local, published over mDNS ([f388a75](https://github.com/bromigos-org/bromigOS/commit/f388a75b2181020a6e2dbcc6eaa3657997bedb73))
- bromigOS Server's screens: the rack hologram, the holo-table and hologram tiles ([700ccb8](https://github.com/bromigos-org/bromigOS/commit/700ccb8c189483da6683a8ef0367ec5a8ac5bb55))
- installer tests: the Server's offscreen pictures skip where there's no weston ([72e965f](https://github.com/bromigos-org/bromigOS/commit/72e965ff16ec9a96caafe271f9bf08cad030e54d))
- Merge remote-tracking branch 'origin/main' into den-bumps-58 ([04f2f73](https://github.com/bromigos-org/bromigOS/commit/04f2f73962ef50c2da57311965cac3aac479e2de))
- STATIC's art: approved (BLACKFLAME, 2026-11-01); the cut script has no stings ([9bfcb24](https://github.com/bromigos-org/bromigOS/commit/9bfcb2443c46e67596064e454a51fd474ea0b462))
- Den TV: bumps between items and on a channel change, mostly in the night block ([134e8fd](https://github.com/bromigos-org/bromigOS/commit/134e8fdb62944da04af4b0b0ff502fc1fb832c39))
- STATIC's bumps: the first pack (eight clips, six stings) in bromigos-mascot-art ([a6811a5](https://github.com/bromigos-org/bromigOS/commit/a6811a511d14e54a55a2dfdc529b3d7199e4cd14))
- Bumps play silent: no stings anywhere (BLACKFLAME, 2026-11-01) ([3c61b4b](https://github.com/bromigos-org/bromigOS/commit/3c61b4bff9488104cd61f548aefbbe21c2e8006d))
- Settings › Mascot: its modes as a dict, so VECTOR's guard test passes ([fa2ed97](https://github.com/bromigos-org/bromigOS/commit/fa2ed97fd812eba33f46c7b1b849dec430e6f95a))
- CI: run the desktop package's unit tests on PRs ([2f9e11d](https://github.com/bromigos-org/bromigOS/commit/2f9e11d8faa56f635bd8593724a8824790121b85))
- CI: desktop tests run as a normal user, like makepkg's check() ([10d808e](https://github.com/bromigos-org/bromigOS/commit/10d808e6916b568d6a7a8c6402137cbf868046a3))
- STATIC: never take his art for missing while it's still loading ([fdaf047](https://github.com/bromigos-org/bromigOS/commit/fdaf04774a9342e49e6a2439cf2d07d2530bc07a))
- CI: run the homelab package's unit tests on PRs ([f5d11a4](https://github.com/bromigos-org/bromigOS/commit/f5d11a4ff5cabacbfab3343924cf6460e5295b21))
- manual: current pictures of the installer, bromigOS Server and Field Kit ([959ddca](https://github.com/bromigos-org/bromigOS/commit/959ddca20eaade0752984011c6553013c165349a))
- Words about installing that the copy changed; Field Kit's manifest page regenerated ([3d05fdb](https://github.com/bromigos-org/bromigOS/commit/3d05fdbf362d38edf1234ddd1115ec78c19bedfa))
- Two ISOs per release in the docs; fieldkit usb/make-stick find a downloaded ISO ([54428c9](https://github.com/bromigos-org/bromigOS/commit/54428c981f000354e4ec48d7371466b8d5871f79))
- Installer picture: the copy stage, as an install now shows it ([9640cd8](https://github.com/bromigos-org/bromigOS/commit/9640cd8068fb240f23add1fcf615e52dd876566a))
- Field Kit: no NVIDIA driver in the store; an NVIDIA machine downloads it, or gets it at the first update ([12563ee](https://github.com/bromigos-org/bromigOS/commit/12563eeaf740d53cf3496678699f4499a1b93b43))

### VECTOR (bromigos-vector)

#### VECTOR

- holo: the holo projector (holo/projector.py), drawn beside his portrait in one stream over shared memory (portrait.py version 2) ([62ce950](https://github.com/bromigos-org/vector/commit/62ce950e76c0f6ae7d5230d711c0780cbbccb9d9))

#### Docs

- docs: VECTOR in Field Kit's terminal (bromigOS Field Kit and Server reuse the persona and the switch) ([f197689](https://github.com/bromigos-org/vector/commit/f19768940ee7e8ec43867247dafc91f468b4e15f))

#### Other

- portrait: he speaks with his real voice (`voice`), and projector contacts can talk ([119688a](https://github.com/bromigos-org/vector/commit/119688a43b7311d360c28fa2c7ad6c0642766c12))
- tools: cast to the house's screens (tv_cast_targets, tv_cast, tv_cast_control, tv_cast_handback) ([ca5468e](https://github.com/bromigos-org/vector/commit/ca5468e1387596f03bffa121091cc99c9366bdcb))
- sandbox: a private runtime folder for his terminal, read-only views of systemd, logind and Hyprland, and Docker's, X's, tmux's and herdr's sockets masked (#4) ([247ae6b](https://github.com/bromigos-org/vector/commit/247ae6b112cf76c2e7c37cb966aff17882ce004c))
- create: the homelab's image models are the Apache-2.0 Qwen pair; licence warnings reach him ([1905cdd](https://github.com/bromigos-org/vector/commit/1905cdd968079b19eb2035bf4a930929c490ff5a))

## [0.1.3] - 2026-10-26
<!-- release: 0.1.3-rc1 -->

Release candidate v0.1.3-rc1.

Since v0.1.2. In plain words: the manual's What's new (manual/src/whats-new.md).

### Core (the bromigos command)

- install: a --with package no synced repository has comes from the AUR with the helper (1password on the public mirror) ([9df93cb](https://github.com/bromigos-org/bromigOS/commit/9df93cb74bff601de016bfa6d90b4d987395a21c))
- setup answers: an [extensions] install entry can be a table, { source, path, ref }, for an extension in a folder of its repository ([079e510](https://github.com/bromigos-org/bromigOS/commit/079e510f3f12c57f9f31a5cd7d5dd21d4df5ae0a))
- migrations: machines installed from the first v0.1.2 ISO move from the r2.dev address to pkgs.bromigos.org ([2a3b405](https://github.com/bromigos-org/bromigOS/commit/2a3b405d03b0be619eca549a79a62d8933b82187))
- core: cargo fmt on snapshot.rs (it failed cargo fmt --check) ([516eb26](https://github.com/bromigos-org/bromigOS/commit/516eb26313c38d2b1b7d70588a25e23aeb9f55a9))
- setup: the first-run Homelab question offers Find my lab, and Settings › Lab has a Find my lab… button ([2b42a31](https://github.com/bromigos-org/bromigOS/commit/2b42a31ff951e0d978ad4d2c5e0d8b3d4cbc3f7c))
- update: before the transaction, say to answer y when oo7 takes gnome-keyring's place ([6fbac7f](https://github.com/bromigos-org/bromigOS/commit/6fbac7fdd53c5f39346443bcf9054b4209c1f0f0))

### Desktop

- desktop: the den TV's keys (Super+Alt+P full screen, Super+Alt+. and , channel, Super+Alt+M sound), and e2e_tv_nested.py: the TV in a nested Hyprland with a fake Jellyfin and a PipeWire nobody hears ([c2dd6fd](https://github.com/bromigos-org/bromigOS/commit/c2dd6fdcdc201023ded4bb3182918737c17789d5))
- settings: a widget's sign-in lists each account, with Add another account… and Remove ([8dd3506](https://github.com/bromigos-org/bromigOS/commit/8dd3506cca896fc92d6c3f4dc61e46e89f6d7324))
- settings: Den TV, the channel guide: every channel on every screen as a TV guide (now, next, poster, progress, on air), Add channel (a library, picked shows, YouTube, a folder, downloaded YouTube), remove with Undo, drag to reorder or onto another screen, rename, Tune now ([9f6fb72](https://github.com/bromigos-org/bromigOS/commit/9f6fb72687489a42d32dc7d6b253f1baaedb7e4b))
- desktop: add game mode and bridge legacy tray icons ([d1729b1](https://github.com/bromigos-org/bromigOS/commit/d1729b121ab067fd614e10750974f6f590687229))
- settings: Account has an optional Bromigos account row: sign in, sign in with an SSH key, sign out ([9eb7eca](https://github.com/bromigos-org/bromigOS/commit/9eb7eca402606aac8d36aa722e15fef20a9e04e5))
- desktop: the keyring comes with the desktop: oo7, gcr's password window and libsecret, oo7's daemon in every session ([db4adf7](https://github.com/bromigos-org/bromigOS/commit/db4adf7a5569a6776440d14f2fb8e0c5e961ea2f))

### Live layer

- live tests: the private-names check no longer flags VECTOR's public tool names (k8s_restart, k8s_scale, k8s_delete_pod, k8s_run_job); k8s_<share> names stay caught ([75058e7](https://github.com/bromigos-org/bromigOS/commit/75058e738775940582ce14b6acaff356562cb43c))
- live: the den TV: channels from Jellyfin, Plex, YouTube or files on the den's screens after each one's own picture, played by libmpv into a texture in the screen's glass (curve, scanlines, glow, the den's tint), paused when it can't be seen; the hover hint, the wheel, full screen with sound in mpv at the same moment, sound through PipeWire (muted with bromigOS, ducked for VECTOR, silent when locked); bromigos-live tv; the den pixel for pixel as before with no media channel on; a locker only counts for its own Hyprland ([df6b97c](https://github.com/bromigos-org/bromigOS/commit/df6b97c0a2997addfab8c1ee26a751c8ca2f2cb9))
- live: keep the static wallpaper only as a fallback ([fd704e1](https://github.com/bromigos-org/bromigOS/commit/fd704e14b2ad863b800764afec13d7d1e73a3b50))
- live: hand over the wallpaper after the first frame and answer ownership promptly ([666be82](https://github.com/bromigos-org/bromigOS/commit/666be82a47fd0ad4d1048567cf296dd1d9cb03cb))
- live: remove the still as soon as the background paints its first frame ([bf8bdc5](https://github.com/bromigos-org/bromigOS/commit/bf8bdc50ae3c360b5f4657b578340ddafbd895d5))
- live: refresh every surface when the palette changes ([262369a](https://github.com/bromigos-org/bromigOS/commit/262369a6f340139524bb49f9c747c9a63a42ea5d))
- live: use palette tokens for scanners, HUDs and shader colours ([fc59106](https://github.com/bromigos-org/bromigOS/commit/fc59106015eafebcc81b81fd40d499d4900721e6))
- live: read actor colours without importing OpenGL ([3bab68f](https://github.com/bromigos-org/bromigOS/commit/3bab68f43ea0ebff8887a735053c51ce83900a1c))
- live, media: den TV knobs, on-demand playback and number-pad remote ([bc77971](https://github.com/bromigos-org/bromigOS/commit/bc779713264ed4d3a67dbaac05c6329514c1f1c4))
- live: install the den controller's headless test dependencies ([64b56e8](https://github.com/bromigos-org/bromigOS/commit/64b56e8dfe307b9a46ca9a75c24f8c9304f982fc))
- live: clear den knob readouts when the pointer leaves ([163c514](https://github.com/bromigos-org/bromigOS/commit/163c5143152aeecba7491ee9095c0c75f371c060))
- live: wait for the null player's worker before test cleanup ([c6af216](https://github.com/bromigos-org/bromigOS/commit/c6af216be77b398fb048aef126da15b8cb2e0ee1))
- live: show the mute glyph on every den TV control path ([08c04c1](https://github.com/bromigos-org/bromigOS/commit/08c04c1da10911a56cbe4264abedf4776dada67a))
- live: remove the den TV equipment controls ([f2486e0](https://github.com/bromigos-org/bromigOS/commit/f2486e0cf7cbaa310d4c570d790a4de8a979b69f))
- live, widgets: add Skip to the TV hover menu and MEDIA remote ([670a266](https://github.com/bromigos-org/bromigOS/commit/670a266eb0554f50cae10afe1eeabdd34e74a117))
- live: keep notification cues quiet during game mode ([88bafec](https://github.com/bromigos-org/bromigOS/commit/88bafecd1f7f13a64f49e6cf4a1c541ff915e9a5))

### Boot and the ISO

- iso: the medium installs with no network; a release's ISO names the public mirror and is checked ([85fc5cf](https://github.com/bromigos-org/bromigOS/commit/85fc5cf64551a303b737fb2733a2a862792e56d3))

### Widgets

- widgets: edit mode (drag to move, a corner to resize, × to hide, snapping to an 8 px grid and the other panels' edges with guides, undo, keyboard-only editing) and the widget gallery in its tray; every panel says its description, category, what it reads and its sizes; layout.json written in one step through a dotfiles symlink ([ff0c197](https://github.com/bromigos-org/bromigOS/commit/ff0c197020bafad79889ec492f7146f5fb70fdd5))
- widgets: size classes (compact, standard, wide, tall, large): a panel declares sizes and default_size, lays out for size_class(w, h); edit mode resizes freely inside a class and snaps between them; a size picker on the gallery's cards, Add to desktop at the default class, bromigos panels size NAME CLASS, render --size ([59284c0](https://github.com/bromigos-org/bromigOS/commit/59284c00acae3708afca58e2919839c863a1e2b7))
- widgets: a layout for every size class of every panel: SYSTEM large with each thread's history and the busiest processes, NETWORK wide and large with the last hour and its connections, WEATHER's hourly strip and week, STORAGE's reads and writes, WORKBENCH's commits, SHORTCUTS in columns, CONNECTIONS tall, and LAB large with the constellation hologram (10 fps while shown, still with reduced motion); each reads more only while it's shown ([250f5cf](https://github.com/bromigos-org/bromigOS/commit/250f5cf17cc9840d6eefe26bdc69481301946854))
- widgets: Panel.available(): a panel that can't show anything here (no source configured) isn't offered in the gallery, and is greyed out with the reason while it's on the desktop; asked once per opening ([88e4507](https://github.com/bromigos-org/bromigOS/commit/88e450730fc13f3abc9d0bb9a19d9e1ff2e94ffe))
- widgets: a plugin's wake() redraws its panel at once: the window holds a SafePanel around the plugin, which wakes with its own instance (plugins.same_panel) ([8fa0c20](https://github.com/bromigos-org/bromigOS/commit/8fa0c2003b010482c4d02a6d431e938db9d4fb9f))
- widgets: a widget's own settings: a panel lists its fields (text, list, number, bool, choice, secret-signin), reads them with self.setting(key) from ~/.config/bromigos/widgets/<name>.toml (re-read when it changes; written in one step through a symlink); Settings draws the form, with sign-ins through bromigos_account (the code, Copy, Open the page, a countdown; Connect <service>; a GitLab token); bromigos panels settings|set|unset ([93fe591](https://github.com/bromigos-org/bromigOS/commit/93fe59130691c0fe7d9a1cc66f888b10f458a1d8))
- widgets tests: SHORTCUTS gets a fixed set of binds in the layout test, so its size classes are checked in a clean home (a package build) too; the whole suite passes with an empty HOME ([a2f7293](https://github.com/bromigos-org/bromigOS/commit/a2f729375eb0485a8cfd590b9b33c5f92bee5fc0))
- widgets: the built-in plugin panels' kit (settings in widgets/<name>.toml, polling that pauses while a panel is hidden, empty states, buttons, pictures) and lib/bromigos_account.py, the sign-in helper widgets share: the device flow, PKCE on a loopback redirect, tokens in the keyring through libsecret; `bromigos account` ([6e97d45](https://github.com/bromigos-org/bromigOS/commit/6e97d45ff6eab213acd3005646254a24983688af))
- widgets: GPU, a built-in panel: load, video memory, temperature, power, clocks and each process's use through NVML; AMD and Intel from /sys/class/drm, saying what their drivers don't give; ten minutes of history when large ([ea8b91c](https://github.com/bromigos-org/bromigOS/commit/ea8b91c13019378acac090fb15235c3897eb933a))
- widgets: NOW PLAYING, a built-in panel: any MPRIS player's track, cover and position, with previous, play/pause, next and seek; a cava visualizer only while something plays, the panel is seen and motion is full ([b9ca2ba](https://github.com/bromigos-org/bromigOS/commit/b9ca2baa78a303f9d8a017d44e6eadc909c74bf4))
- widgets: SPOTIFY, a built-in panel: what your account plays on any device, the queue and recently played, signed in with PKCE through the account helper; transport through MPRIS when the Spotify app is here, else the Web API ([1a55895](https://github.com/bromigos-org/bromigOS/commit/1a558951a07490d3108ec3710f08d050f4a7c88d))
- widgets: every built-in plugin panel is checked for its gallery words and size classes that don't overlap; the sign-in empty state opens with what the panel reads ([77e7003](https://github.com/bromigos-org/bromigOS/commit/77e700373cbecc19599230d8f4509f32237fc4b5))
- widgets: UPDATES, a built-in panel: repository and AUR updates waiting, migrations, what needs a restart or a reboot, and the last updates with their snapshots, from bromigos update --check --json at most every 3 hours while it's seen; Update runs it in a terminal ([a06789c](https://github.com/bromigos-org/bromigOS/commit/a06789c007ae474a43265d26c14e7225617d8040))
- widgets: VECTOR, a built-in panel: his state, the emergency switch (off at once, on only after a YES), his recent tool calls from his audit log with argument values never shown, and his pull requests waiting for your review ([5dad122](https://github.com/bromigos-org/bromigOS/commit/5dad1227110b33836ca7b819fb494927df6d45a0))
- widgets: CI & PRs, a built-in panel: the build-status board for the repositories you list (each default branch's checks and recent runs) and the pull requests waiting on you, in one GraphQL query every 3 minutes through gh ([af59d13](https://github.com/bromigos-org/bromigOS/commit/af59d1378441a833231b2a435ba2780ca6f9092a))
- widgets: TWITCH, a built-in panel: your channel live or not (viewers, title, category) and the channels you follow that are live, each a click away, signed in with the device flow; large adds the stream's picture and chat activity (a count, never the text) from Twitch's anonymous chat; bromigos_account.refresh() ([4ea368f](https://github.com/bromigos-org/bromigOS/commit/4ea368f397a1876b68ec730bbb8ed657713218b7))
- widgets: DISCORD, a built-in panel: who's online in a server, from its invite or its server widget, with no token; the members, their status and voice channels when the widget is on, and the online count over time ([d5dfa9b](https://github.com/bromigos-org/bromigOS/commit/d5dfa9baedb44ca8b061fa38522db65402d6338a))
- widgets: YOUTUBE, a built-in panel: a channel's latest videos and whether it's live, with no API key (bromigos_youtube when it's there, else the channel's feed and its live page); thumbnails when large ([6a29cdf](https://github.com/bromigos-org/bromigOS/commit/6a29cdfbe6047701404d46d2aa2903b81e5a2cfe))
- widgets: a built-in plugin adds its folder after the standard library and installed modules, so a panel's file name never hides one; an account with a pasted token needs no client ID ([052d44e](https://github.com/bromigos-org/bromigOS/commit/052d44ec3c849ddc21bbeabbaddbe9ae1a4a4bd4))
- widgets: CALENDAR, a built-in panel: today's and the coming days' events from ICS addresses (a CalDAV server's export, webcal), local .ics files and vdirsyncer folders, with repeats expanded; an agenda when tall and a week's hour grid when large; no sign-in ([956b9ec](https://github.com/bromigos-org/bromigOS/commit/956b9ec67820722db1045f519dfbaaeb70da2efc))
- widgets: GITHUB, a built-in panel: your personal feed (notifications, reviews asked of you, what's assigned to you, your repositories and their stars, their activity) and your contribution graph when large; your gh login, else the device flow ([39f754c](https://github.com/bromigos-org/bromigOS/commit/39f754c2e70f8e1caf88a9a8ce0bb4055d391d32))
- widgets: GITLAB, a built-in panel: merge requests assigned to you or asking for your review, your to-dos, and your projects' pipelines, on gitlab.com or your own instance; the device flow or a personal access token ([2f72adf](https://github.com/bromigos-org/bromigOS/commit/2f72adf075752fcfaf9683b73ad4e9fe41bab86e))
- widgets: the built-in panels read their settings through widget_settings (what Settings' form writes); bromigos_account.sign_in takes cancelled as a callable or an Event; the plugin tests decide demo readings themselves ([4b6360e](https://github.com/bromigos-org/bromigOS/commit/4b6360e96bd5a639b8549083e2e89861d9396af8))
- widgets: MEDIA, a built-in panel: the den TV's now and next, continue watching and recently added with posters; its settings make a TV channel (a library, collection or playlist the servers offer, or YouTube); offered only with a media source ([1eec912](https://github.com/bromigos-org/bromigOS/commit/1eec912078815d26cb96685b8e26a1417add0148))
- widgets: each panel on any monitor. layout.json keeps a panel's own monitor ("output": make, model and serial, the connector as the fallback) and is version 2; edit mode puts a canvas on every monitor, a drag over a monitor's edge moves the panel there, and the tray's Monitor list sets the picked panel's; an unplugged monitor's panels stand in on the primary (their own place kept and saved) and go back when it returns; an old single-monitor layout is migrated when the panels start, written through its symlink. bromigos panels monitor puts every panel on one and forgets each one's own. Tests: arrange's monitors and migration, the CLI, and the nested e2e with a second output ([db520ca](https://github.com/bromigos-org/bromigOS/commit/db520ca255aecbcb4b1ca4732070ccc926324181))
- widgets: category buttons from what the widgets declare everywhere. gallery.categories() makes them (bromigOS's in order, then any other a widget names, each with its word, a hint and how many widgets it holds) for edit mode's tray, and `bromigos panels gallery` hands them to Customize's Widgets tab and Settings › Widgets, which draw them with one helper (widgetform.category_buttons); the fixed six lists are gone. Tests: a widget of your own in a new category gets a button ([1518fd8](https://github.com/bromigos-org/bromigOS/commit/1518fd8d5e0e9c98e0cfc11d434c7437c5666845))
- widgets: one panel shows several accounts, rows merged and tagged ([b53089c](https://github.com/bromigos-org/bromigOS/commit/b53089ca68f3bc37e810b43a520f77625dd45a12))
- widgets: layouts (Minimal, Developer, Homelab, Streamer, Media, Gamer, Everything, and each theme's own), Tidy up, and never stacking a widget on another ([9988b0f](https://github.com/bromigos-org/bromigOS/commit/9988b0f94d0b050686b2138359182898bd68efb1))
- widgets: a layout counts an account widget as signed in when any of its accounts is (several accounts per service) ([5e21783](https://github.com/bromigos-org/bromigOS/commit/5e21783d657f69ad86f28e97412ebc6d8aa8b66a))
- widgets: VECTOR's panel asks his daemon whether he's running, as `bromigos vector status` does ([97e81a1](https://github.com/bromigos-org/bromigOS/commit/97e81a131d501a171c28462f9c0ea88e58d63494))
- widgets: panels fit their content and never cut it off; a bigger panel pushes its neighbours aside, never onto the scene ([70d4d31](https://github.com/bromigos-org/bromigOS/commit/70d4d3162df477325e2c39d7933131d2b5a65e79))
- widgets: make the missing calendar dependency test deterministic ([a720167](https://github.com/bromigos-org/bromigOS/commit/a720167a5ae69bed236a5f9539f47ffa5785c9c7))
- widgets: restore the visible set and fit panels to their actual frames ([b72c234](https://github.com/bromigos-org/bromigOS/commit/b72c234a8dfa804237749bdcf4f476c3ea160023))
- widgets: open the standalone Den TV app from the media remote ([60cd077](https://github.com/bromigos-org/bromigOS/commit/60cd077ecf6d845f0298d620e3e24ab6e5e0b661))
- widgets: add optional storage display names ([a4d9959](https://github.com/bromigos-org/bromigOS/commit/a4d99592b61e82ca4376edfbb66b7127e25ac26a))
- widgets: keep storage display names on one line ([5c9cd5f](https://github.com/bromigos-org/bromigOS/commit/5c9cd5f9277ee67af1d731843bb77b0404ab0d19))
- widgets: VECTOR panel test no longer races the panel's own daemon poller ([6da8a85](https://github.com/bromigos-org/bromigOS/commit/6da8a85d0cc08815777eb6e531784af8366020ef))
- widgets: LAB draws a null CPU or memory reading as 0% instead of failing (five failures in a minute had switched the panel off) ([f9f51aa](https://github.com/bromigos-org/bromigOS/commit/f9f51aa15136fd02ad2b49903ccaeaf57c921f48))
- widgets: a monitor switched off and on again puts every panel back where it was, not where the smaller stand-in squeezed it ([1b8f68c](https://github.com/bromigos-org/bromigOS/commit/1b8f68cb9dda8cdaa985ec84519b59d296706bcf))

### Themes and art

- theme cards: an older preview's hint says "A newer preview is on its way"; with previews held, the finished state; theming.md says how an older preview is marked ([183fb93](https://github.com/bromigos-org/bromigOS/commit/183fb93afd1fee0c59c2ee65f4a05ba955d7c788))
- theme: colour Zettlr in every theme ([15d2264](https://github.com/bromigos-org/bromigOS/commit/15d2264b4632b71023d95f2fd53a0875158c5287))
- themes: Wick · Tidewell and Wick · Mire, the den in the two worlds' colours ([c11e973](https://github.com/bromigos-org/bromigOS/commit/c11e973b2b09fde1e7d5e2b4c0a20a2bc1edf0a1))

### Homelab

- homelab: the energy capability and an enphase adapter (an Envoy's production.json, with a token for firmware 7 and later), a minecraft adapter for games (Server List Ping: players, version, message of the day), and a link to each alert's detail ([415c53c](https://github.com/bromigos-org/bromigOS/commit/415c53ca9f01c925933ccaba58e213ebf612d72c))
- homelab: SOLAR, a widget: what the panels make, what the house uses and what goes to or from the grid and the battery, from the energy capability; a power-flow picture and the day's curve when large ([8f9c5e1](https://github.com/bromigos-org/bromigOS/commit/8f9c5e14c3ca0b4e0bcc6a721a9cb20b8bae150d))
- homelab: GAME SERVERS, a widget: each game server's status and players (Pelican, Minecraft), with the names of who's on when large ([8ea2e24](https://github.com/bromigos-org/bromigOS/commit/8ea2e24b001f5b6bdcb14662ee13692b671b2003))
- homelab: ALERTS, a widget: firing and pending alerts, worst first, each a click away from its detail; counts by severity and the last 24 hours when large ([3330706](https://github.com/bromigos-org/bromigOS/commit/33307069b1a47fa35edc78576b893ea04855a2c4))
- homelab: LAB JOBS, a widget: the lab job queue's running job and its progress, what waits and why, the GPU's free memory, and what finished; the last six hours when large. Each homelab widget appears only when its source is configured ([f0b2c38](https://github.com/bromigos-org/bromigOS/commit/f0b2c381ad4f79de0aa810f79e35e7e6a522176f))
- homelab: Pinchflat, the YouTube downloader: an adapter (sources, newest videos, the download queue, failed jobs), the youtube-downloader capability, the console's YouTube downloads card, and bromigos lab youtube sync ([357b6d5](https://github.com/bromigos-org/bromigOS/commit/357b6d5b9ed566c49e0994af106060cdf34dd2c1))
- homelab: the Storage card names the NAS behind each share and shows its free space ([29583f9](https://github.com/bromigos-org/bromigOS/commit/29583f9ad977251b0b34eaf0fd8c481fca3019e0))
- lab catalog: Plex and Pinchflat in the media group, configure steps, and a Storage step (use the NAS you already have) ([be01340](https://github.com/bromigos-org/bromigOS/commit/be013408cc739d19d22f0d12fe27ebb606c84346))
- homelab: the video capability: a Jellyfin or Plex server's libraries, collections and playlists, their items, continue watching, recently added, a stream (direct, or an H.264 transcode over direct_max_mbps) with the key in a header, the web page and the poster; tested against fake servers ([756b316](https://github.com/bromigos-org/bromigOS/commit/756b3164e15a77ffc84354527ac42769776431f2))
- homelab: bromigos lab youtube add|list|remove|pause|resume|refresh|status|quality|cookies: Pinchflat without its web page, driven through its own forms (GET the page, its CSRF token and session, POST it back; pinned to v2025.9.26, and a changed form stops before anything is sent). add picks the profile from the URL, --since, --name, --quality best|2160p…480p|audio (a "<profile> · <quality>" copy made from Pinchflat's own template form, reused after); remove asks first and keeps the files unless --delete-files; quality changes new downloads only; cookies set|clear|status keeps a Netscape cookies.txt in a Vault field or a file and turns each source's Cookie Behaviour to When Needed, never showing a value; [youtube] quality is the lab's default; --json on each. The YouTube card's "Add a channel or playlist…" in the lab dashboard (key a) runs the same code. The adapter takes user_ref beside auth_ref, and reads the route token from the Sources page when the basic auth is set. Tests: a fake Pinchflat built from pages recorded read-only from a real one (no host, tokens or lab names), every command, the CSRF check, the form-changed stop, the dashboard form. Docs: the manual's Lab and Homelab pages (disk space per hour, measured), docs/lab.md and docs/homelab.md ([bef9e84](https://github.com/bromigos-org/bromigOS/commit/bef9e84f3ce6ebb0510e00ddaab0f73da4c64f17))
- homelab tests: the cert-manager metrics test reads the fixtures' clock, not the real one (it failed once the fixed "now" was two days old) ([8161aa0](https://github.com/bromigos-org/bromigOS/commit/8161aa0a0758a3e71ba5e833aefbc503e7b92a84))
- homelab: bromigos lab media search|get|status|upcoming|recent|language|calendar: ask the lab's media stack for films, shows, anime and music at the best quality its profiles allow, in your languages ([c41460f](https://github.com/bromigos-org/bromigOS/commit/c41460fe9fbcebc873d8c9bd8280054bf5c159ea))
- homelab: bromigos media: the media library in a terminal (TV, movies, music, YouTube, downloads, upcoming, add), with monitor, profile, search now, open, play and delete ([b55e30a](https://github.com/bromigos-org/bromigOS/commit/b55e30a1c89f09c81ebce1c8248b3658ddbe6cbd))
- homelab: media status: a download whose time left is over 30 days is stalled (no seeds or no speed), not "587 d left" ([3580366](https://github.com/bromigos-org/bromigOS/commit/358036600cb8d1b86262cd275e45ad909c00f459))
- lab: provision Core and Advanced through reviewed repositories ([71bd8eb](https://github.com/bromigos-org/bromigOS/commit/71bd8ebb0b43bb867bc03e9c5e32a7c88b05312e))
- homelab: provision agents against an existing model endpoint ([7081951](https://github.com/bromigos-org/bromigOS/commit/7081951b578a175377a3c05f5c4679a86bd60651))
- lab: provision owned VMs, grow k3s clusters and install monitoring ([7d66846](https://github.com/bromigos-org/bromigOS/commit/7d6684624ee837807a2ac293a5131dd4d3f45853))
- lab: ship the standalone console and publish tested source releases to AUR ([a10f06c](https://github.com/bromigos-org/bromigOS/commit/a10f06c1632ad7a484ca40a26927db59f46e2ba4))
- lab catalog: weekly refresh 2026-10-12 (metadata and pending review entries) ([acb5e1e](https://github.com/bromigos-org/bromigOS/commit/acb5e1e04cb647f5ade250fe4e831062a2a34b2c))
- lab: add reviewed rack maintenance checklists and journals ([347512f](https://github.com/bromigos-org/bromigOS/commit/347512fde1b91e4e1b40ea2fc9d1e2e704d0ba06))
- lab: monitor PDU outlets and review named Ansible power plans ([4633187](https://github.com/bromigos-org/bromigOS/commit/4633187afe035e74e914fb8ecf5ad938c087839d))
- lab: recognize the alternate PDU Pro model identifier ([b29b61f](https://github.com/bromigos-org/bromigOS/commit/b29b61f42fdf387839413ec3e49a37e3bbc31134))
- lab catalog: weekly refresh 2026-10-19 (metadata and pending review entries) ([ee2b6a9](https://github.com/bromigos-org/bromigOS/commit/ee2b6a933288a60534a05138e2f4071c275a2cc9))
- lab: bromigos lab provision with no arguments walks a new user through setting up a spare box, and the plan says what hardware the box has ([c705f8b](https://github.com/bromigos-org/bromigOS/commit/c705f8bb429b04a83b401a3f4822c334674aef5e))
- lab: Find my lab finds the devices this computer and the lab already know, and checks only those (bromigos setup homelab --find) ([703f77e](https://github.com/bromigos-org/bromigOS/commit/703f77e50412cb360b65548f1a836959d67b2bae))
- lab: the guided setup's box step offers the machines Find my lab found that answer SSH, with "Type an address" kept ([6a2ab84](https://github.com/bromigos-org/bromigOS/commit/6a2ab84fb331d441a7878ef487c5bbbbf3ed20a0))
- lab: a provisioned box announces _bromigos-lab._tcp over mDNS, so Find my lab always finds it ([89a61d6](https://github.com/bromigos-org/bromigOS/commit/89a61d6e5999f175616b7d6173ff435776412f60))
- lab: provisioning offers the Bromigos account's SSH keys for the new box's authorized_keys ([26459fb](https://github.com/bromigos-org/bromigOS/commit/26459fbca17d187f3e823bf61eba752be4e5f5be))

### VECTOR

- vector: SUPER+ALT+C reads Claude Code's replies aloud as they finish (VECTOR's follow mode), with ◉ READING CLAUDE on the bar and a menu entry ([273a485](https://github.com/bromigos-org/bromigOS/commit/273a4853d2c04cd11bb08a4e34b45abc0ba659ac))

### Docs

- docs: CODE_OF_CONDUCT.md (Contributor Covenant 2.1, contact@bromigos.org), linked from the README and CONTRIBUTING.md ([ebea325](https://github.com/bromigos-org/bromigOS/commit/ebea32571140975bfcdec9133b4c5dfa4571a02c))
- docs: a release's ISO (how it's built, checked, tested, signed and attached), and v0.1.2's run ([ba15dab](https://github.com/bromigos-org/bromigOS/commit/ba15dab4c67b53e18a18fb1ecdff9bacdd040f3b))
- docs: edit mode, the widget gallery, adding a widget, and what a panel tells the gallery; the manual's Arrange the panels and Choose panels; Super+Alt+W in the key table ([3a2c5ad](https://github.com/bromigos-org/bromigOS/commit/3a2c5ad30c1cfe921321cf90e0d1d0177620d040))
- docs: a panel's settings in widgets/<name>.toml, the built-in panels' kit, and a widget that needs an account (lib/bromigos_account.py, `bromigos account`); libsecret for the widgets' sign-ins ([1afe746](https://github.com/bromigos-org/bromigOS/commit/1afe746c68eac4a1ead789689dfa704ba1d7e2b0))
- docs: the built-in widgets (GPU, UPDATES, VECTOR, CI & PRs, GITHUB, GITLAB, CALENDAR, NOW PLAYING, SPOTIFY, TWITCH, YOUTUBE, DISCORD, and the homelab's LAB JOBS, SOLAR, GAME SERVERS, ALERTS), each one's setup; the manual's panels that need an account; the energy capability, the enphase and minecraft adapters; bromigos account in the command reference ([056e305](https://github.com/bromigos-org/bromigOS/commit/056e3057c12d6fe2cd1049587e9d7589606771af))
- docs: YouTube downloads in the lab console (the card, bromigos lab youtube and its sync, the pinchflat source) and the Storage card's NAS and free space; the manual's Lab and Homelab pages too ([9027921](https://github.com/bromigos-org/bromigOS/commit/9027921251e6f249b61ad3a5f8d8294704ee4459))
- docs: Customize, its two tabs and their tools (theming.md, widgets.md, desktop.md, menu.md, the manual's Themes and worlds and Panels) ([af42ae3](https://github.com/bromigos-org/bromigOS/commit/af42ae3b0caffdbcc863cc1392b9a604dad95ada))
- docs: the den TV (live/README.md, ELEMENTS.md, the manual's Themes and worlds, Panels, keys and glossary), the video capability and video libraries (homelab.md), the MEDIA panel (widgets.md), bromigos_tv and bromigos_youtube (lib/README.md) ([2aa26f4](https://github.com/bromigos-org/bromigOS/commit/2aa26f485924d56983b69068a30ff60a06fc73a6))
- docs: the den TV's measured cost ([db87846](https://github.com/bromigos-org/bromigOS/commit/db878461457448b768a2d551bb9f464cbdd73a1f))
- docs: pictures of the Customize window on its Themes tab (theme-switcher.webp, docs and manual) and its Widgets tab, and of edit mode, in widgets.md, theming.md and the manual's Panels and Themes and worlds pages; each in ASSETS.md. Drawn offscreen with demo readings by tools/screenshots/render.py (new shots customize-widgets and edit-mode; the switcher's previews held); the switcher's --screenshot waits for its first frame instead of failing now and then ([cd105e1](https://github.com/bromigos-org/bromigOS/commit/cd105e1ad17b7a15e606ce9f337e26f8410455ec))
- docs: v0.1.2's ISO names pkgs.bromigos.org and is public; when the r2.dev address can go ([b9ba196](https://github.com/bromigos-org/bromigOS/commit/b9ba196fedafa87e8b3d1fc69b41650679e40bae))
- docs: the secrets command is `bromigos secrets sync` (bromigos-secrets is internal, in /usr/lib/bromigos/bin) ([8283f2d](https://github.com/bromigos-org/bromigOS/commit/8283f2d476229786b5b86ca224d5076387c4b2d8))
- docs: several accounts per service, in the widgets docs, plugins docs and the manual ([12b78a3](https://github.com/bromigos-org/bromigOS/commit/12b78a338e164a0e9894acbbfc0c45984b8e2c70))
- docs: layouts, keep-clear areas, a layout per theme and Tidy up, in docs/widgets.md, the theme folder, the manual's Panels page and first run; commands regenerated ([ca1407d](https://github.com/bromigos-org/bromigOS/commit/ca1407d01399b5c5b40e62252331e910075b4ef4))
- docs: the den TV on every screen at once (sized streams, sound on one screen, covering, max_playing and its measured cost), shows you pick, and the channel guide (live/README.md, the manual's Themes and worlds, keys, panels and glossary, docs/settings.md, widgets.md, homelab.md, lib/README.md) ([be763c9](https://github.com/bromigos-org/bromigOS/commit/be763c91d498a1e63f669c2e55548615f23e8c14))
- docs: SUPER+ALT+C in the keys page and the SHORTCUTS panel: VECTOR reads Claude's replies aloud as they finish (on/off) ([e1170f5](https://github.com/bromigos-org/bromigOS/commit/e1170f537236a1eafb8b5270f4402eafb66d7d14))
- docs: bring media tasks together and retain shipped release highlights ([32001fc](https://github.com/bromigos-org/bromigOS/commit/32001fc1ddc4ef29ed6a589c60d9e71f177a627b))
- docs: include the merged lab provisioner and media title fonts ([aad6e22](https://github.com/bromigos-org/bromigOS/commit/aad6e2203ce12298f07018d3722731c6efadc008))
- docs: include the themed shell and refresh the command audit ([e0580c1](https://github.com/bromigos-org/bromigOS/commit/e0580c1c9686ddb6b2d6d181f4e9bd404d13747a))
- docs: describe mirrorlist files and keep AUR package releases in sync ([6d6dc92](https://github.com/bromigos-org/bromigOS/commit/6d6dc92128695312310e54efb1f200295159c9aa))
- docs: fix agent notes link in the rendered manual ([5ec75f8](https://github.com/bromigos-org/bromigOS/commit/5ec75f8b38ca43cdf065af133f812556b1556e4a))
- docs: describe agent provisioning in the homelab package README ([9706afd](https://github.com/bromigos-org/bromigOS/commit/9706afd3791453032bdf709b0b59efac5c19713b))
- docs: distinguish den equipment controls from channel pictures ([9b8ee4e](https://github.com/bromigos-org/bromigOS/commit/9b8ee4eef7eea11cda5c7600315d66ba7125b751))
- docs: add a concise pull request template ([48983f1](https://github.com/bromigos-org/bromigOS/commit/48983f12d35e7aacabc069e8be7f099147a380c2))
- docs: Wick · Tidewell and Wick · Mire in theming, the manual, the README and the glossary ([c0767f1](https://github.com/bromigos-org/bromigOS/commit/c0767f1f832d50a256337917c2de065bd32462fb))
- docs: theme-switcher.webp redrawn with all eleven themes, each preview the whole desktop ([10c0bd7](https://github.com/bromigos-org/bromigOS/commit/10c0bd7efcc9142420b53b82141ffa76d54404a0))
- docs: give VECTOR files and pictures (drag them on, paste, + ATTACH, ask --file) ([5265c28](https://github.com/bromigos-org/bromigOS/commit/5265c28725120725db1d2e188aa3bea1e9ae96d5))
- docs: Find my lab, in the homelab pages, first run, Settings and the guided setup ([ac74252](https://github.com/bromigos-org/bromigOS/commit/ac74252901690e2eeb5d8ea0092eab92cf4bbf19))
- docs: the Bromigos account sign-in, in the manual, the lab setup, Settings and the command reference ([759232a](https://github.com/bromigos-org/bromigOS/commit/759232af74c76757a8eee899aed294ddb6c04fef))
- docs: your keyring: oo7, the login that unlocks it, bromigos keyring, and what sign-in says when there's none ([c145e67](https://github.com/bromigos-org/bromigOS/commit/c145e67406051873ef837cb87814e960bc42d3b2))

### Packaging and CI

- packaging: every channel is also copied to a private Cloud Storage mirror, ready to go public with tools/release/go-public.sh ([431fe6a](https://github.com/bromigos-org/bromigOS/commit/431fe6af88bc35abf98af03214e04870813bc560))
- packaging: the public mirror is a Cloudflare R2 bucket, not Cloud Storage (free downloads) ([0e809c3](https://github.com/bromigos-org/bromigOS/commit/0e809c37df119e6520845ebf0c600fe3a6044bf6))
- packaging: the public mirror leaves out 1password; its databases are repo-removed copies, signed again ([5d0747b](https://github.com/bromigos-org/bromigOS/commit/5d0747bcb5d776781c2d4eec4765fd47628da52c))
- packaging: on GitHub's runners the R2 bucket is the primary (PKGS_PRIMARY=public), with a test folder (PKGS_ROOT) ([f340f7d](https://github.com/bromigos-org/bromigOS/commit/f340f7d5dbd6f6dc46fbb0c43d6ab0c28287a34d))
- ci: every workflow can run on GitHub's runner (input hosted), as once the repositories are public ([3be8b2b](https://github.com/bromigos-org/bromigOS/commit/3be8b2b7164e7050635aef551d4070f6ab34b072))
- packaging: the den TV's player and YouTube support (python-mpv, mpv, yt-dlp, deno) and every built-in panel's tools (playerctl, cava, pacman-contrib, github-cli, python-icalendar, python-dateutil, libsecret, git, zoxide, iputils, …) are installed with bromigos-live and bromigos-widgets instead of left optional ([81d55b4](https://github.com/bromigos-org/bromigOS/commit/81d55b429e93ef24272d3ea99b444de1f00df21f))
- packaging: noto-fonts-cjk with bromigos-settings, so Japanese, Chinese and Korean titles (anime openings, music, YouTube) draw instead of empty boxes ([2232ede](https://github.com/bromigos-org/bromigOS/commit/2232ede9d090986256954cd6bf3211a4198d8e00))
- packaging: require mehshell with theme colour support ([9c9a475](https://github.com/bromigos-org/bromigOS/commit/9c9a475795c6ff53843e8943c9fc7e75c855a1c8))
- packaging: bump mehshell for the package conflict declaration ([50a5260](https://github.com/bromigos-org/bromigOS/commit/50a52601e1d0f3d2a6868b4f5ecb4ca1bfe6f304))
- packaging: publish the keyring and mirrorlist through the AUR ([6f8c6e3](https://github.com/bromigos-org/bromigOS/commit/6f8c6e3cc345adbb7f1a402f59db05e58148ee76))
- packaging: pin AUR sources only when bootstrap files change ([6dfbd1f](https://github.com/bromigos-org/bromigOS/commit/6dfbd1f6f00bfc918b6758350369fe4325d4b1d0))
- packaging: use the release credential for immutable source tags ([3025f08](https://github.com/bromigos-org/bromigOS/commit/3025f0863cc548487b8c3736506ae619f0947047))
- packaging: reuse verified source tags without moving them ([e62c4fc](https://github.com/bromigos-org/bromigOS/commit/e62c4fcfa954fd0928679954301ac4b9952aae8c))
- packaging: build herdr with a pinned zig 0.16.0, and move to 0.9.5 ([f166c5d](https://github.com/bromigos-org/bromigOS/commit/f166c5d791132cf2047ffa41615c3dcb5ecd0a71))
- packaging: brodec-desktop, BRODEC's optional desktop app, signed here and published to every channel ([d662dbf](https://github.com/bromigos-org/bromigOS/commit/d662dbf150fc3c5d8e3dbb824d0faa3226159878))
- packaging: oo7, the keyring, built from upstream so a text console login unlocks it ([9dc2253](https://github.com/bromigos-org/bromigOS/commit/9dc2253c487fc957f7c1629444a1614c1b7cf4c6))

### Other

- release-tools: go-public.sh compares with sha256sum, not cmp (archlinux:base has no diffutils), and CI installs jq ([62a638c](https://github.com/bromigos-org/bromigOS/commit/62a638c28a3058b4fdf8e64136980ee7ba3b0052))
- release-tools: go-public.sh checks the prepared branch's address without grep -q in a pipe ([c150b33](https://github.com/bromigos-org/bromigOS/commit/c150b3312bda8115e5434f3c4d84cbf3523e06ea))
- tests: fixtures use the documentation ranges (RFC 5737 IPv4, RFC 7042 MACs), so the privacy guard is quiet ([b33ec71](https://github.com/bromigos-org/bromigOS/commit/b33ec71b736eba1da16b81188c1b0b0a764f1f7a))
- tests: each `privacy: allow` in the release tests says why the private shape is needed ([5984a6c](https://github.com/bromigos-org/bromigOS/commit/5984a6c12cef887dd477733fb7de791982086bce))
- release-tools: go-public.sh --ci moves CI to GitHub's runners (--ci --private moves it back) ([841c3d8](https://github.com/bromigos-org/bromigOS/commit/841c3d817686d96f4399add6ada5ae482341889e))
- release-tools: go-public.sh --repos makes bromigOS, vector and extensions public; a custom domain keeps r2.dev on ([1207fdc](https://github.com/bromigos-org/bromigOS/commit/1207fdc9f0da88fdcdc6591c2c8145eeb8c483a4))
- packages: public at https://pub-725f58eecf5c43748779ba6473eb9720.r2.dev (install.sh's default; the docs drop the early-access notes) ([0ddf657](https://github.com/bromigos-org/bromigOS/commit/0ddf6571605254d90f1ef7db65d25d4c81b5936f))
- packages: the public repository is https://pkgs.bromigos.org ([50dd91d](https://github.com/bromigos-org/bromigOS/commit/50dd91d5f17c13e0a8093fb024ea2ac8506bd073))
- bromigos panels edit|add|gallery, Super+Alt+W, the menu's Edit widgets, and Settings › Widgets as the widget gallery with Get more widgets from the catalog; reset writes bromigOS's layout through a symlinked layout.json instead of removing the link ([ee61649](https://github.com/bromigos-org/bromigOS/commit/ee61649d2910a063a3a13d3300f5cac370116330))
- tests: e2e_widgets_nested.py drives edit mode in a nested Hyprland with a virtual pointer (vptr.py) and keyboard; the Settings shortcuts driver passes render as the dict the app reads ([31e5857](https://github.com/bromigos-org/bromigOS/commit/31e585785320527381ec01f0bc243619056b3927))
- tests: edit mode's resize snaps between size classes, and the pointer arrives before it presses ([51fb75e](https://github.com/bromigos-org/bromigOS/commit/51fb75e2f88fb213a7dadc77cf15771107946311))
- Install from URL in the widget gallery: a git URL or a folder, checked first (bromigos panels inspect: ext info, and each widget's words read from its code without running it), then Install, the approval, given through an answers file Settings writes and keeps; tested end to end in the nested session with the widget settings form ([b979eec](https://github.com/bromigos-org/bromigOS/commit/b979eece27830f7a4e39ed0494fbdd99b90c744b))
- manual: Make your own widget: from bromigos ext new widget to a widget others install by its link, and into the catalog ([af1d0a0](https://github.com/bromigos-org/bromigOS/commit/af1d0a085b90f33f566f6bb65a44dc24c71a440e))
- packages: the checks' own dependencies: bromigos-desktop's tests read the widget gallery and bromigos-widgets' tests draw every panel, so both check with python-cairo, python-gobject, pango and python-psutil ([ab31e6c](https://github.com/bromigos-org/bromigOS/commit/ab31e6ca2cfb19d1fab258dcbc16246b9c8c6de5))
- tests: e2e_widget_plugins_nested.py: in a nested Hyprland, the gallery lists every built-in plugin widget and the homelab's, each is added and draws without an error, the tray finds them by search, and TWITCH's settings form in its sign-in states (widget_form_driver.py, with a stand-in sign-in that reaches no service) ([6608392](https://github.com/bromigos-org/bromigOS/commit/66083925add7dcabc5356401a0dc3f200c8add42))
- bromigos_account: Plex, signed in with its PIN (a code entered at plex.tv/link, no app of your own), and plex_claim_token() for a new Plex server's PLEX_CLAIM ([4558097](https://github.com/bromigos-org/bromigOS/commit/4558097a15d6ee4dbec96f2fdd7c52143ca49f8b))
- widget settings form: the whole title ("Twitch settings"), each text field with its label and hint above its box, the path as ~/…, the device code laid out down the row (the code large with Copy and Open the page, the page's address short), "Waiting for you to approve" once the code shows, the connect help said once; the forms can show in a host's sheet; gallery pictures take demo readings when asked ([9b68593](https://github.com/bromigos-org/bromigOS/commit/9b6859372882ad877235d0ba2130c84f5f86f05c))
- Customize: the theme switcher and the widget gallery in one window, with tabs (Themes | Widgets; Ctrl+Tab). Themes keeps everything the switcher did and adds Make your own (theme new --from), Remove (yours only), Install from URL and the options in Settings; Widgets is the gallery as cards: on/off, sizes, Add to desktop, settings, Remove, Install from URL, Get more, Arrange on the desktop. bromigos customize [--tab]; the launcher's Customize entry; Settings links to it ([694e910](https://github.com/bromigos-org/bromigOS/commit/694e91023d1536638c7e2b25c3b26adb82aee605))
- Customize: the Widgets tab four or five cards to a row with pictures that fill them, its category buttons from what the widgets declare, every gallery picture drawn with made-up readings (SHORTCUTS and FIELD NOTES too, never empty on a fresh install); the Themes tab marks an older preview quietly (DRAWING only when there's none), and a held render shows the finished state ([5789d0d](https://github.com/bromigos-org/bromigOS/commit/5789d0d5b28fcce93bbba4f6b196ac7c1f09aff6))
- lib: bromigos_tv, the den TV's channels and their wall-clock schedule (in order, or shuffled the same all day; each screen's channel, sound and volume remembered), and bromigos_youtube, a playlist or channel through yt-dlp --flat-playlist -J, cached, live now, and keeping videos in the Plex and Jellyfin layout at a low priority, never on battery, under a size cap ([9fc4674](https://github.com/bromigos-org/bromigOS/commit/9fc4674b5ecf24b59523b8b6d02200f81e1b770e))
- lib: bromigos_youtube.channel_videos() for the YOUTUBE panel, and live_now() says False when a channel isn't live (None only when it can't tell) ([ee440c2](https://github.com/bromigos-org/bromigOS/commit/ee440c2276dd26932e7d4d4f28a98c4eaae363a0))
- Customize › Widgets: each row of cards as tall as its own cards, so a short last row stays short; the flow boxes aren't homogeneous any more, and each card is a column wide, keeping the grid at four or five to a row ([9f328e7](https://github.com/bromigos-org/bromigOS/commit/9f328e7fae7ea580cca4258072d4d6c272e892cb))
- accounts: bromigOS's own Twitch app ships as the default, so the TWITCH panel goes straight to Sign in with nothing to register; your own client ID still wins (bromigos account configure) ([9070721](https://github.com/bromigos-org/bromigOS/commit/90707218e395bbe18abca3d3698fff61c356cf75))
- accounts: bromigOS's own GitHub OAuth app (device flow) ships as the default, used when gh isn't signed in; your own client ID still wins ([cecd9b9](https://github.com/bromigos-org/bromigOS/commit/cecd9b999ec80a81d6074fd52b108f468e8230a0))
- accounts: bromigOS's own gitlab.com application ships as the default (device grant, no secret); a self-hosted GitLab still asks for an application of its own ([721d73d](https://github.com/bromigos-org/bromigOS/commit/721d73d3630773b9702ab34592166b240a59a914))
- accounts: several named accounts per service (gitlab.com and your company's GitLab side by side) ([b25ba16](https://github.com/bromigos-org/bromigOS/commit/b25ba164e909ae9197944a6448e6ba26e0e5a8f5))
- den TV: mpv trusts the system's roots plus the lab's CA (one bundle), not the lab's CA alone, which failed every YouTube stream ("Peer certificate failed verification": static on the den, a black full screen that closed) ([51f6adc](https://github.com/bromigos-org/bromigOS/commit/51f6adc0c0ec913d6c04469dbeb05cc7bdb76d1b))
- customize: a Layouts row at the top of the Widgets tab (a miniature of the screen per layout over the scene, the theme's own first, Made for <theme>; Use this layout, Undo, Tidy up); Settings › Widgets: Layouts and Tidy up, and overlapping widgets named; previews: a scene's plugin widgets shown, the made-up lab for any homelab widget; tools/widgets/render-layouts.py; the nested e2e applies a layout, undoes it and tidies ([3747fc6](https://github.com/bromigos-org/bromigOS/commit/3747fc6d662f2ad7a339d836848b586b96c6aad8))
- den TV: every screen plays its own channel at once (a player each, sized streams, sound on one screen at a time), channels of picked shows that shuffle or take turns, YouTube resolved ahead, and a config writer that keeps comments ([05cd7c3](https://github.com/bromigos-org/bromigOS/commit/05cd7c32abfe847b231510f6cdc7bcd8f5aefb56))
- den TV: the guide's card menu is a popover of buttons (Settings exports no actions: the VECTOR guard), and the TV tests clean their sandboxes (test_tv's kept videos left 764 MB in /tmp per run) ([9d34cdc](https://github.com/bromigos-org/bromigOS/commit/9d34cdc467269898fb7936124b79ff1bdbcd4b8a))
- den TV: every channel on every screen unless its `screens` says otherwise, [tv.start] for each screen's first channel, one player for two screens on the same channel (the same moment), and `bumpers = true`: a station card opening each item ([677650c](https://github.com/bromigos-org/bromigOS/commit/677650cb8cf456e19086f2ad5e5332e4fd01c553))
- den TV: the channel guide shows each channel once with a tune button per screen (lit where it's on air), bumpers and screens in its menu; the MEDIA panel is a remote for the three screens (choose one, then channel, sound, full screen, guide); docs ([a613e2c](https://github.com/bromigos-org/bromigOS/commit/a613e2cf1bba3e215e545a761dcaecba143a0964))
- den TV: no more transcode floods. A screen sharing another's channel never opens a stream of its own (it reloaded every frame); the drift check seeks at most every 10 s (it seeked every frame for a second); files the GPU decodes cheaply play direct; a screen's transcode is ended when it moves on, each screen with its own device id ([449def3](https://github.com/bromigos-org/bromigOS/commit/449def3bab5c7204e2abd4dd009b7b3248ea1db0))
- tests: give the live wallpaper ownership test a distinct module name ([e28a9fd](https://github.com/bromigos-org/bromigOS/commit/e28a9fdcad640fdc2e082b1dba197457d4cb2c2b))
- test: fix lab snapshots to a known palette and colour mode ([e3d5f36](https://github.com/bromigos-org/bromigOS/commit/e3d5f36af3994c78c24426c563cb09e9a2397213))
- shell: add themed mehshell and a saved prompt choice ([cbe7f31](https://github.com/bromigos-org/bromigOS/commit/cbe7f3189ab2b2aa659755b6953b141ab2430244))
- fix(media): quit safely and navigate between tabs and content ([a0b1fd1](https://github.com/bromigos-org/bromigOS/commit/a0b1fd117ff5e7dd9cd9dd190144828cba2b1947))
- media: share den TV channels across the media library, guide and CLI ([b982967](https://github.com/bromigos-org/bromigOS/commit/b982967240b59127df39ce36df8ceea9c078df79))
- tv: refresh channel state and stop playback for emptied picks ([86ffb4e](https://github.com/bromigos-org/bromigOS/commit/86ffb4e34cb18d8b5b8da8716609126758c40cc9))
- media: let h and l move across the top tabs ([545cff7](https://github.com/bromigos-org/bromigOS/commit/545cff7753dd1d0d27d97dc57b24335661d054b1))
- media: confirm deletion with Delete and Cancel buttons ([07cbaa8](https://github.com/bromigos-org/bromigOS/commit/07cbaa834cff9d9269bccdb73492615ce29740ac))
- Add hold-to-dictate with a live transcript at the cursor ([e68047b](https://github.com/bromigos-org/bromigOS/commit/e68047bff958a17dfb86f44d1f11349b60405b11))
- Install the dictation keymap library for package checks ([404ecb3](https://github.com/bromigos-org/bromigOS/commit/404ecb3914378b0129fbb221899ae56bed624202))
- Make the dictation idle test independent of runner uptime ([acf7e2d](https://github.com/bromigos-org/bromigOS/commit/acf7e2ddb27e2e194a74a1620434da0286e574a9))
- Give Media a Search tab and keyboard-operated delete confirmation ([9d268ce](https://github.com/bromigos-org/bromigOS/commit/9d268cea4a1d97459269f81299fd93d7fe135199))
- Make adding Media titles to channels visible in every title tab ([942609c](https://github.com/bromigos-org/bromigOS/commit/942609ccc67c6eedb9e512acd8cbbfcd679823eb))
- Show channel memberships on Media selections and hover hints ([c008cd4](https://github.com/bromigos-org/bromigOS/commit/c008cd4187751b924820e3d8e20ff7f12a866216))
- Report real media transfer totals and stalled torrent states ([1f1b6d3](https://github.com/bromigos-org/bromigOS/commit/1f1b6d3eae8a44c952ac6e52b6868a3cf7190cd7))
- Keep skipped channel progress when retuning the den TVs ([5ff576b](https://github.com/bromigos-org/bromigOS/commit/5ff576bb0b35a78db04344e7e0f8654ad143353e))
- Make Media and Lab navigation and confirmations consistent ([bb4aa80](https://github.com/bromigos-org/bromigOS/commit/bb4aa800fff6c390414126bc3db5510094f58a8f))
- Preserve the lab form cancel button explanations ([fd281fd](https://github.com/bromigos-org/bromigOS/commit/fd281fdff9d5b93b10cb49f096f921570ac9e682))
- tests: check tray embedding before opening its menu ([6057f5d](https://github.com/bromigos-org/bromigOS/commit/6057f5d76408dac818671c96ec334ebe73f3b516))
- game: confirm exit visibly and document first-login activation ([3d1ad27](https://github.com/bromigos-org/bromigOS/commit/3d1ad278312883ea8e5ab03850a022c9e088ab37))
- storage: add local drive planning and verified data migrations ([2aaa1d4](https://github.com/bromigos-org/bromigOS/commit/2aaa1d44489ca2310f95ed494fb74f1459d41b60))
- storage: group capacity and add reviewed snapshot cleanup ([d7e3bf2](https://github.com/bromigos-org/bromigOS/commit/d7e3bf2ff23f9391512e1884a407f9f43a9670ec))
- storage: execute planned native cache cleanup ([5d90011](https://github.com/bromigos-org/bromigOS/commit/5d900117c0b3b8953782d19581c858b46a4ee415))
- storage: draw smooth usage bars in desktop terminals ([22d963f](https://github.com/bromigos-org/bromigOS/commit/22d963f81a94e93750486a1e0c81e8434bf060d4))
- console: add font presets and ship TTY-aware mehshell ([c9cdd1e](https://github.com/bromigos-org/bromigOS/commit/c9cdd1e2c09038c7a8a19e85d5c0c3dc504a7d3b))
- console: brand login and add keyboard power and splash controls ([725ba33](https://github.com/bromigos-org/bromigOS/commit/725ba337f830d15191c2cae52510c8ce66d08ce3))
- feat: add bromigOS shell diagnostics and prompt controls ([1255dbd](https://github.com/bromigos-org/bromigOS/commit/1255dbd99c7715af44c914761db4b2adb3b9a8c9))
- feat: save and manage widget layouts from Customize ([ff71899](https://github.com/bromigos-org/bromigOS/commit/ff7189977157c87c591d082b1190d1b1fa46cbc6))
- fix: hide monitoring helpers from lab alerts ([d9041ef](https://github.com/bromigos-org/bromigOS/commit/d9041ef05f326a69dcd955de6adf6bb1d105db91))
- fix: discard late lab dashboard reads during shutdown ([dccb1ee](https://github.com/bromigos-org/bromigOS/commit/dccb1eedc27428986b3ea146b0f7bfc044019048))
- hardware: prefer the GPU with connected monitors at login ([d92e3ae](https://github.com/bromigos-org/bromigOS/commit/d92e3aed2aaadde7fa8b67ae073e7019664ed37f))
- shell: ship the mehshell command status fix ([3f39360](https://github.com/bromigos-org/bromigOS/commit/3f393602e0684bb9b4d1cf79a7532bc16b9920ad))
- fix(shell): recover desktop access in persistent terminal panes ([c52f271](https://github.com/bromigos-org/bromigOS/commit/c52f271e6602594af8f45632c87b8be25d59be4c))
- fix(live): smooth the rotating emblem rim across GPUs ([a9aa27d](https://github.com/bromigos-org/bromigOS/commit/a9aa27d37093396cc503dbbc4ac91997b5135567))
- defaults: a Markdown notes kind, offering Zettlr ([91042cb](https://github.com/bromigos-org/bromigOS/commit/91042cb325f19bb96b1dcd00cdadfdff3bdca52a))
- previews: NAME-STAMP only, so wick's pictures never take wick-mire's or wick-tidewell's ([933ff3e](https://github.com/bromigos-org/bromigOS/commit/933ff3e7a39a31fbab8922c9d180826d89c6bbe6))
- previews: the whole desktop again on kwin 6.8, and a wrong-size picture is never kept ([1e3ffdf](https://github.com/bromigos-org/bromigOS/commit/1e3ffdf84b05074ff3ecc577633e7a5b508bf564))
- tests: the nested harness at the size it asks for on kwin 6.8, and it stops if not ([edba131](https://github.com/bromigos-org/bromigOS/commit/edba131082e412f84c2486764109deb766ceaab4))
- previews: the nested Hyprland never takes a login session, so it draws and grim gets its picture ([529f193](https://github.com/bromigos-org/bromigOS/commit/529f193c3207493def382676c68381fbfb717623))
- manual: VECTOR's attach button is a paperclip ([9fde699](https://github.com/bromigos-org/bromigOS/commit/9fde6992b34302a92da9926493e7861ff1e4b297))
- account: Bromigos is a sign-in provider, with OIDC discovery, rotating refresh under a lock and BROMIGOS_TOKEN ([174460c](https://github.com/bromigos-org/bromigOS/commit/174460ce7d9292bc96f2e61a8f26dea708fab8b3))
- account: bromigos login, logout and whoami: a code on the website, an SSH key, or a personal access token ([5023094](https://github.com/bromigos-org/bromigOS/commit/50230947bccd92c0118246a224eaf27bd7643034))
- keyring: bromigos keyring status and setup; your login unlocks the keyring, and an update sets it up once ([df30e1b](https://github.com/bromigos-org/bromigOS/commit/df30e1bf17305b4dacb66396cde8e3627cb89265))
- login: check the keyring before the code is shown, and say keyring errors in plain words ([333d043](https://github.com/bromigos-org/bromigOS/commit/333d043dac8fc1c7bf54a5aa8a18fcf25f96d04c))

### VECTOR (bromigos-vector)

#### Changed

- Pr_merge never merges a homelab PR until its `validate` check has passed (REQUIRED_CHECKS); a missing check is waited for, not the 150 s "no CI" grace, since Argo CD deploys whatever lands on master ([285835c](https://github.com/bromigos-org/vector/commit/285835cc3f929b4ec51a2a232c87624ac56c936a))
- VECTOR's dotfiles clone uses his public_repo token; the org's repos his fine-grained one (bromigodev's all-scope token is out of his sandbox) ([b79de0b](https://github.com/bromigos-org/vector/commit/b79de0b3d82444201aea9e71b9ea1821dbe339b2))

#### VECTOR

- holo: the transcript ends above the input box, however tall it grows, instead of at a fixed 78 px that the box covered ([247ba80](https://github.com/bromigos-org/vector/commit/247ba8099a67a18957696e9a30ac00169b3bf741))

#### Docs

- docs: CONTRIBUTING.md (build, test, commit style, how his safety rules affect a change) and CODE_OF_CONDUCT.md (Contributor Covenant 2.1, contact@bromigos.org), linked from the README ([e5f819e](https://github.com/bromigos-org/vector/commit/e5f819ec3c401867d90715d199d62290a0597ee8))
- docs: the secrets command is `bromigos secrets sync` ([934776c](https://github.com/bromigos-org/vector/commit/934776c8a029952bea43247417466a582a30a21f))

#### Packaging and CI

- packaging: copy each channel to the private Cloud Storage mirror too, like bromigOS's publish.sh ([141b492](https://github.com/bromigos-org/vector/commit/141b492a9125527d6cc113d5ca745b56ecb7c96b))
- packaging: the public mirror is a Cloudflare R2 bucket (PKGS_PUBLIC_*), like bromigOS's publish.sh ([fc71354](https://github.com/bromigos-org/vector/commit/fc71354fc72253cd0b83836ec00241cd1e1e7fcc))
- packaging: the public mirror leaves out 1password, as bromigOS's publish.sh does ([b284266](https://github.com/bromigos-org/vector/commit/b284266b4e8e74dceac9aebc08519110d9aa1851))
- packaging: on GitHub's runners the R2 bucket is the primary (PKGS_PRIMARY=public), as in bromigOS ([dbe7a10](https://github.com/bromigos-org/vector/commit/dbe7a105f030eab94af4c50bf4cb8cd6c66b97e4))

#### Other

- privacy guard: the RFC 7042 documentation MACs (00:00:5E:00:53:xx) pass; test-devflow's LAN address is marked as needed ([cbbe4d2](https://github.com/bromigos-org/vector/commit/cbbe4d29f20f4896941d0c2e53acb0f91eef794c))
- tests: each `privacy: allow` in test-privacy-guard says why the private shape is needed ([6f9f1f2](https://github.com/bromigos-org/vector/commit/6f9f1f289789e70aefac64f5d4e9d573dda57554))
- media: media_search, media_get, media_status, media_upcoming, media_recent, media_language: VECTOR asks the homelab's media stack for films, shows, anime and music (bromigOS's `bromigos lab media`) ([2dfe753](https://github.com/bromigos-org/vector/commit/2dfe7536b279a54a08686c5bb532eeeb917278e2))
- tests: test-media.py brings an empty private-overlay module where bromigos-core isn't installed (CI), as test-devflow.py does ([db85c54](https://github.com/bromigos-org/vector/commit/db85c547173fedfccba8e87a5f8422069a29a816))
- media: media_delete: a title, a season, episode files or an album, files and all, only when Sir's latest words name it and ask for a delete ([b2a0448](https://github.com/bromigos-org/vector/commit/b2a0448acf4d9387173c5fa67e7f0e4fc04a96d3))
- claude: claude_sessions, claude_read, claude_search, claude_memory, claude_logs, claude_say_latest, claude_follow: VECTOR reads Claude Code's transcripts, jobs, memory and logs directly, read only and redacted ([cda25bb](https://github.com/bromigos-org/vector/commit/cda25bbb6b37ca034053e51397152ac754e7281d))
- tv: audited channel tools for the desktop and phone picks ([f530c8c](https://github.com/bromigos-org/vector/commit/f530c8c16a3535eb5716b43f7d04c53efaa52670))
- tv: resolve legacy channel names consistently ([a32f62e](https://github.com/bromigos-org/vector/commit/a32f62eabf2b731540d6c312e887d19938ec771c))
- tools: play specific media and use the den TV remote ([c126ff9](https://github.com/bromigos-org/vector/commit/c126ff9137f5c88cc3564f61ba5fd138a5a79bf7))
- attach: files and images for VECTOR: drop them on him, paste with Ctrl+V, + ATTACH or ask --file; chips by the box, read as data never instructions, never a secret, only references kept ([dd34c38](https://github.com/bromigos-org/vector/commit/dd34c3878ced0cd88c976c29560703952dce835a))
- attach: the attach button is a paperclip drawn in the button's theme colour, not "+ ATTACH" ([69a188c](https://github.com/bromigos-org/vector/commit/69a188cda4f5fb1251df80874b76150656b04edf))
- attach: the paperclip is the input box's right end, the box's height and joined to it, with a larger icon centred in it ([eaea66e](https://github.com/bromigos-org/vector/commit/eaea66e4de41f4104cdcde926e94e1ddcf13afdc))
- portrait: VECTOR's portrait as a stream of frames (holo/portrait.py), so another app shows him live without running his renderer inside it ([1b98754](https://github.com/bromigos-org/vector/commit/1b98754c259b229534be471e6bdd84ff778217c4))

## [0.1.2] - 2026-10-09
<!-- release: 0.1.2-rc2 -->

Release candidate v0.1.2-rc2.

Since v0.1.1. In plain words: the manual's What's new (manual/src/whats-new.md).

### Added

- VECTOR's emergency switch on the desktop: SUPER+CTRL+ESCAPE, a power mark on the bar (a red VECTOR OFF while he's off), and one switch in Settings › VECTOR; bromigos status reads it ([d7b3296](https://github.com/bromigos-org/bromigOS-archive/commit/d7b329696eb06217b24db045b6167dcfec04f47d))

### Core (the bromigos command)

- core: bromigos peripheral: optional peripheral modules, and setup's peripherals section ([0aef1cf](https://github.com/bromigos-org/bromigOS-archive/commit/0aef1cf6f445c322bac2d93741a541793d06f3e1))
- core: bromigos hw: the GPUs and the machine's kind from files, drivers from NVIDIA's and Mesa's own tables, hw setup ([bca146e](https://github.com/bromigos-org/bromigOS-archive/commit/bca146e4a6b26bf5f9242b0010a9a31eb1e76f90))
- core: accessibility: reduced motion and high contrast, set from bromigos accessibility and setup ([2f5ab91](https://github.com/bromigos-org/bromigOS-archive/commit/2f5ab91059297f3fd94a5b82d0fd741d2f6e5f05))
- core: idle and lock as data: idle.toml, `bromigos idle`, hypridle rendered and restarted ([8efee8e](https://github.com/bromigos-org/bromigOS-archive/commit/8efee8ec508e3f151f3756ec66ea322cc890d128))
- core: bromigos idle waits for the compositor to start the new hypridle (2 s at most) ([7241f66](https://github.com/bromigos-org/bromigOS-archive/commit/7241f66cd198fe92a2337bb75b70729ca7bafc51))
- core: bromigos idle start --detach: hypridle started in this session now, unless it runs ([8252b04](https://github.com/bromigos-org/bromigOS-archive/commit/8252b04645bd602398bb08a2e64d0b0338f6ae45))
- core: idle: a file written in the second before hypridle started isn't newer than it ([366645a](https://github.com/bromigos-org/bromigOS-archive/commit/366645a7d78e72b450a4f584e835bf1c7be60554))
- core: the theme switcher's previews drawn in the background after update, ext install/update and theme new ([3037244](https://github.com/bromigos-org/bromigOS-archive/commit/3037244cb5a70cc2b9c0a209ae249aa21597f09d))
- core: pacman's hooks hold Hyprland's auto-reload while a transaction replaces its config, then one verified reload ([d9d2763](https://github.com/bromigos-org/bromigOS-archive/commit/d9d2763b0513594b0dfb1854f50ff082e27e429a))
- core: bromigos peripheral follow ID vector|theme: what a module's lighting follows ([3d94809](https://github.com/bromigos-org/bromigOS-archive/commit/3d94809670ed86e334f32e01514ddd3638355d33))
- core, desktop, live, widgets, homelab: every bromigOS window in the app launcher, listed once in the menu ([35d2c6f](https://github.com/bromigos-org/bromigOS-archive/commit/35d2c6fe060a803495eaaa7e6e5cdc2e3447da79))
- target: check and probe say when a better model would fit the lab's GPUs (the lab model catalog) ([d109c2a](https://github.com/bromigos-org/bromigOS-archive/commit/d109c2a9cd4ace8ca0a3c3dfde284eab6a2f0266))
- core: rollback status says bromigos update makes its own snapshot pair (snap-pac's brackets any other pacman run) ([25f5e4b](https://github.com/bromigos-org/bromigOS-archive/commit/25f5e4bf8aea63383fb81ad4c62f57f218f92593))
- core: setup's module comment says where the monitors go (a bromigos.monitors block in the user's hyprland.lua, the primary in monitors.toml), not a monitors.lua, and lists the extensions section ([0884b52](https://github.com/bromigos-org/bromigOS-archive/commit/0884b523579e8dff6d020d16cea030028f92fc3d))
- core: bromigos whats-new, and the first update after a new release says so ([4e9d20c](https://github.com/bromigos-org/bromigOS-archive/commit/4e9d20c9ee5619aca4901a8fd52fc2842c8232ca))
- core: the AUR: paru at install and through a migration, AUR packages inside bromigos update's snapshot pair, bromigos aur, AUR-only NVIDIA drivers offered by hw setup ([9be878f](https://github.com/bromigos-org/bromigOS-archive/commit/9be878f5937be111f1d366fa5c4e36f39083cf6a))
- core: setup's Homelab page starts on Skip, so Enter goes on; the homelab.toml choice wants a path first ([ea7ccf4](https://github.com/bromigos-org/bromigOS-archive/commit/ea7ccf43af1272862515d9a1f3e4dc32a015f28f))
- install.sh: piped into bash, it asks on the terminal; with no terminal it needs --yes ([676456b](https://github.com/bromigos-org/bromigOS-archive/commit/676456bfd22e2b3e0677d09c291b05fd8e903ca3))
- core: the private overlay is decrypted at login, and again when it changes, as the docs said ([749e38d](https://github.com/bromigos-org/bromigOS-archive/commit/749e38d880d79fac4bb6ee299c4c9e6ee5645f67))
- core: bromigos update --rollback in a snapshot booted from the boot menu makes that snapshot the root ([17247b7](https://github.com/bromigos-org/bromigOS-archive/commit/17247b76c7961f995e6bd83e39dbd7cf2acfb832))
- core: an update from 0.1.1 renders the theme again: the templates default a11y, and an update that replaced bromigos hands the theme to the new one ([0a0791c](https://github.com/bromigos-org/bromigOS-archive/commit/0a0791cc7d15e1ac7288f122dbe8e185456f55aa))
- core: bromigos update holds back the live layer and VECTOR while a new NVIDIA driver or kernel waits for a restart, and ends by asking for one ([b62b79f](https://github.com/bromigos-org/bromigOS-archive/commit/b62b79ff0144b41d9e5948fd1b751c045d896595))

### Desktop

- desktop: peripheral modules: the Hyprland loader, the dial and lighting daemon ([d47c01b](https://github.com/bromigos-org/bromigOS-archive/commit/d47c01b62b2c1c094d255119911853d0974d01bb))
- desktop: laptops: the battery and power profile in the bar, profiles in the menu, tap to click and a workspace swipe ([5bafdf5](https://github.com/bromigos-org/bromigOS-archive/commit/5bafdf5c6babbb8cf1a64b12f9d63614a195de34))
- desktop: accessibility: window animations and borders follow it, the menu's rows, the panels ([aa7368e](https://github.com/bromigos-org/bromigOS-archive/commit/aa7368e6c04d14836c85c04fccd05ea9fde6df21))
- desktop: Settings (bromigos settings, SUPER+,): a page registry, Idle & lock complete ([946cbf9](https://github.com/bromigos-org/bromigOS-archive/commit/946cbf90cdd996b4e21ff6f2e039ceeef54f16cb))
- desktop: the bar's idle eye (stay awake's cup) and the Settings gear ([3db8aae](https://github.com/bromigos-org/bromigOS-archive/commit/3db8aae492cabf8ba0c41367e9ee0b24a1d492de))
- desktop: Settings: the accessibility page reads `bromigos accessibility`; the interaction check ([253a72f](https://github.com/bromigos-org/bromigOS-archive/commit/253a72fcc87043b4e0305e04a80a1a89b3f32884))
- desktop: one safe save for every hyprland.lua change, auto-reload off first ([e112bd4](https://github.com/bromigos-org/bromigOS-archive/commit/e112bd495ae2702a844d67f6ff1cb5af63d87057))
- desktop: bromigos keys, the shortcut picker: press the keys to rebind ([fab4711](https://github.com/bromigos-org/bromigOS-archive/commit/fab47112a2af962d51a48bde0fd107d4756e891c))
- desktop: Settings: Shortcuts opens the key picker (bromigos keys) and counts your own ([ca7b9c3](https://github.com/bromigos-org/bromigOS-archive/commit/ca7b9c3aac38f484a8f51deeb2ee39ac2833e4ff))
- desktop: SETUP › Config files: idle.toml, and an edited idle file is applied ([ae5ac6f](https://github.com/bromigos-org/bromigOS-archive/commit/ae5ac6f326e8a56bd8dec9b58b982df6b819511f))
- desktop: Settings: Idle & lock offers to start hypridle when it isn't running ([025dc5b](https://github.com/bromigos-org/bromigOS-archive/commit/025dc5bc844365690e51970a181abefbfbc7d69b))
- desktop: bromigos keys: undo, list --all, --json outcomes; the capture window opaque ([22f17d2](https://github.com/bromigos-org/bromigOS-archive/commit/22f17d2a5e199f9d8e01826fe3daa8e526c2f546))
- desktop: Settings: the Shortcuts page, complete: every key with Change…, yours, reset ([50379e4](https://github.com/bromigos-org/bromigOS-archive/commit/50379e44f5309cd795f647d0bab663e1e42b8ce2))
- desktop: bromigos keys and peripheral modules: K.exclude's keys spelled as the module does ([cba39c1](https://github.com/bromigos-org/bromigOS-archive/commit/cba39c181ecb2652ca558d34e06e35077d600fe0))
- desktop: Settings: Accessibility, complete: motion, a high-contrast switch, the theme measured ([37e6773](https://github.com/bromigos-org/bromigOS-archive/commit/37e6773e8923032e38b5fa26d7ec8f2659fca7f5))
- desktop: a safe save writes through a symlink: a hyprland.lua kept in dotfiles stays linked ([61e8307](https://github.com/bromigos-org/bromigOS-archive/commit/61e8307a470acf6308fd80cfc836aa1af4ff2d58))
- desktop: Settings: a page's icon may name several, the first the icon theme has ([8b9225c](https://github.com/bromigos-org/bromigOS-archive/commit/8b9225c349529ccade6ddd86187b129693f3ccd7))
- peripherals: the lighting can follow the theme (rgb_follow = "theme"): its primary, changing with the theme ([d3a5e56](https://github.com/bromigos-org/bromigOS-archive/commit/d3a5e5695a1e4b42043190215a014654be5b786e))
- desktop: the theme switcher shows each theme as the desktop wearing it, sized to the monitor ([5b82e7e](https://github.com/bromigos-org/bromigOS-archive/commit/5b82e7e03998a9eeadfab8d976316eccc95d7561))
- desktop: the switcher's tests build without Pillow; the Wick's card says DEN ([f873ac1](https://github.com/bromigos-org/bromigOS-archive/commit/f873ac1f08b32e84acf36e6c1132f9fdfc897ab9))
- desktop: bromigos-wallpaper restarts only its own session's swaybg ([9da347e](https://github.com/bromigos-org/bromigOS-archive/commit/9da347e4ca485af2ce4414b7b681371ba9cc9301))
- desktop: theme previews are screenshots of the real desktop: Hyprland nested in a headless kwin ([ad5bf1e](https://github.com/bromigos-org/bromigOS-archive/commit/ad5bf1e897ac3d602aa66cae8a883d48cc8549d3))
- desktop: Settings › Theme: wear a theme from its preview, what moves in its world, the options around it, more themes ([69a57d1](https://github.com/bromigos-org/bromigOS-archive/commit/69a57d17d37b89240c459af6d78d4576f0857f61))
- desktop: Settings: groups, a search across every setting, one page layout, Advanced lines, Sound ([42db24c](https://github.com/bromigos-org/bromigOS-archive/commit/42db24c8044f8a9a041906e676f30e7553e7b2ba))
- desktop: theme previews: the nested Hyprland writes no log (its runtime directory is in /tmp, often small) ([e8070a4](https://github.com/bromigos-org/bromigOS-archive/commit/e8070a489e3e4c7865ec38a6eb68e9e485a8b007))
- desktop: Settings › Theme in the new Settings shell: its header, the search's entries, keyed rows, Advanced lines ([9d92d97](https://github.com/bromigos-org/bromigOS-archive/commit/9d92d973ee91e609aa126bb9f32563092f4173b9))
- desktop: Settings › Lab in the new shell: the lab group, its explanation, the manual's page, and the search's entries (status, models, jobs, doctor, targets, connect) ([64dcd26](https://github.com/bromigos-org/bromigOS-archive/commit/64dcd26dc41590ec82c245feda25f33e5b07a8c2))
- desktop: Settings: Idle & lock, Shortcuts and Accessibility in the new layout: their settings searchable, Advanced lines, Reset to defaults ([f02cc01](https://github.com/bromigos-org/bromigOS-archive/commit/f02cc01d0634fb41c74d0dbe39bfd933795201f3))
- desktop: Settings: the keyboard, end to end: typing anywhere searches, Enter opens a result on its row, Esc, Ctrl+F, Ctrl+1…6, Ctrl+PgUp/PgDn ([e44b322](https://github.com/bromigos-org/bromigOS-archive/commit/e44b3225d5bedc920292baa75eb9df1fa435ef64))
- desktop: Settings › Displays, Network and Bluetooth (bromigos display, net, bluetooth) ([fd3178c](https://github.com/bromigos-org/bromigOS-archive/commit/fd3178c193ca42939aafc8532a820bb9963f1443))
- desktop: Settings › Power, Keyboard & input, Date & time, Notifications (bromigos power, clock, notifications; setup input) ([44fe33d](https://github.com/bromigos-org/bromigOS-archive/commit/44fe33d0a2cf4724297555f1b04e532f5a26f363))
- desktop: Settings › VECTOR, Creation targets, Account, About, Updates & recovery (bromigos memory, about, avatar) ([c76b084](https://github.com/bromigos-org/bromigOS-archive/commit/c76b084ad9487f08404bd94573e331d492297013))
- desktop: Settings › Default apps, Startup, Widgets, Live layer & holograms, Peripherals, Extensions (bromigos defaults, startup, panels) ([b970a8e](https://github.com/bromigos-org/bromigOS-archive/commit/b970a8ef3b8cd72722c8617b753bf07ab6ad745c))
- desktop: Settings: combo rows show their escaped text, group descriptions escaped, Advanced lines plain; renders as a laptop; the Displays end-to-end steps ([611c77c](https://github.com/bromigos-org/bromigOS-archive/commit/611c77c586056d5be24a9051ad06985e177e6c5f))
- desktop: the extensions window and Settings › Extensions share one list (bromigos_extlist); Settings' terminals are bromigos terminal ([dab836d](https://github.com/bromigos-org/bromigOS-archive/commit/dab836d590780764e8c5eedefb168ed27cf8b72f))
- desktop: Settings end to end in a nested Hyprland, 37/37: Displays applied, left to revert by itself, kept, reset; Keyboard & input live; a combo row no longer locks up ([2cd74b3](https://github.com/bromigos-org/bromigOS-archive/commit/2cd74b3fa4c1897fbb73e526719fc31827f8c24d))
- desktop: Settings › Lab without bromigos-homelab: a row for each thing the search finds (greyed, saying why), Connect your lab, where AI runs ([f48bc0b](https://github.com/bromigos-org/bromigOS-archive/commit/f48bc0ba6b24b495bd03fbe7c1407c3e53514197))
- desktop: Settings › Lab › Models: each capability's switch says what it does for that capability (the plan's switch, Always on); the audit with the recorded lab: 0 unhinted (13 before) ([8b9936b](https://github.com/bromigos-org/bromigOS-archive/commit/8b9936b73094ed61d6e269990b6d14ee7fa372e9))
- desktop: Settings › Theme's grid reflows: three cards to a line, two, then one, so it fits a narrow window ([0221fe8](https://github.com/bromigos-org/bromigOS-archive/commit/0221fe84e538bb578b2378e5317276ef8ab4f00b))
- desktop: the theme switcher's previews show the den in a colour theme's colours, and a new live layer redraws them ([38ce275](https://github.com/bromigos-org/bromigOS-archive/commit/38ce27518e6f705e415a45ee1501cf451bb7810f))
- desktop: a colour theme's card says the den behind it takes the theme's colours (since 75a1285), not that it keeps the Wick's green ([95ae68e](https://github.com/bromigos-org/bromigOS-archive/commit/95ae68e187f5e734dcdcac21aac79aedb29dac53))
- settings/sddm: theme.conf says bromigos-settings' PKGBUILD puts the Wick's pictures in assets/, not a build.py that doesn't exist ([a663022](https://github.com/bromigos-org/bromigOS-archive/commit/a663022c6b0a51d9bb743f58f1f89c7855cd47be))
- desktop: the rofi menus' titles read whole again: one quoted string per line in the title theme (rofi read the title as BROMIGOS"; … font: "Geist Mono Bold 12) ([e1ea131](https://github.com/bromigos-org/bromigOS-archive/commit/e1ea13177be058a438e8bdd0460e27f6a779e988))
- desktop, widgets: theme previews draw any panels where you put them and the terminal you want (--panels, --scene), every reading a demo one: the bar's built-in modules showed this machine's (a fixed demo text now, thresholds out of reach), a made-up player fills its middle, WEATHER, WORKBENCH, CONNECTIONS and LAB (a made-up lab, widgets/demo_lab.py, which the decks see too) have demo data; bromigos menu --filter TEXT ([dd4c4c6](https://github.com/bromigos-org/bromigOS-archive/commit/dd4c4c636ff005c3c81548fba4640528a2caad16))
- desktop: the rofi menus' titles sit above the search box again: the title expands (rofi's default for a textbox); a fixed-height one made rofi 1.7.9 and 2.0.0 skip the header's layout and draw the title under the input, in the menu, keys, extensions, the setup tools, the power menu and the quick note; the menu's picture rendered again ([4a1e203](https://github.com/bromigos-org/bromigOS-archive/commit/4a1e20327e795f909594d5f63f368885813f3d39))
- desktop: Alt+Esc suspends with plain systemctl suspend, which logind allows the active session; sudo failed without a passwordless rule ([58b32b5](https://github.com/bromigos-org/bromigOS-archive/commit/58b32b50f8a19545161877cc57b7673d32fbed56))
- desktop: searching Settings for "dark" finds Themes, not Bluetooth's Look for devices ([558159e](https://github.com/bromigos-org/bromigOS-archive/commit/558159ea522487f31731782c9bbd79c00b04cb88))
- desktop: with mod = "SUPER", no key does two things: bromigOS's own Super key a window key would share moves to Alt ([525a107](https://github.com/bromigos-org/bromigOS-archive/commit/525a10761453e1ec3c9e155062f57ffe0bdbbc61))
- desktop, packaging: Settings' F1 and About open the manual installed here, else <base>/bromigos/manual/, where it's published ([64a3bf2](https://github.com/bromigos-org/bromigOS-archive/commit/64a3bf2ef16ea705065e05df914e95e7ca02f8ab))
- desktop: the mod = SUPER test checks the live layer's keys, not VECTOR's, which only exist where he's installed ([f4fb7fe](https://github.com/bromigos-org/bromigOS-archive/commit/f4fb7fea5ecba6da6dce0277e00e9b9d89429f97))
- desktop, homelab: bromigos memory clears VECTOR's notes in Gnosis too, archived first; undo files them again ([fd5997f](https://github.com/bromigos-org/bromigOS-archive/commit/fd5997f2f9be2c27cdecc362bfd7f31f9eb5b5bd))
- desktop: the theme previews draw nothing while NVIDIA's driver halves differ, and a run gives up after one GPU failure ([9f9ff3c](https://github.com/bromigos-org/bromigOS-archive/commit/9f9ff3c4b793d746ab11e85a67718e2c2ea69627))

### Live layer

- live: reduced motion: calm and still modes for the den, the worlds, the overlays and decks ([3705ee5](https://github.com/bromigos-org/bromigOS-archive/commit/3705ee5ee0e03b328186007cc1886bc9151d75fc))
- live: reduced motion: the intercept's crossfade from the frozen screen runs 0.9 s ([6a1feba](https://github.com/bromigos-org/bromigOS-archive/commit/6a1feba19acb2df8361892bee8f2f3458a640684))
- live: a mouse movement ends the screensaver again (an overlay's motion handler was shadowed) ([fba5688](https://github.com/bromigos-org/bromigOS-archive/commit/fba5688a7889b615d1b6cc314a5aabec5389e6af))
- live: the underlay loads at any screen width (a pixbuf's rows at their own stride; alpha over black) ([321b883](https://github.com/bromigos-org/bromigOS-archive/commit/321b883619b7cccbdfd2aa6835b8ce947f9fe072))
- live: one daemon per user, and stop/restart stop exactly it (by PID and start time, never pkill -f) ([d9872d5](https://github.com/bromigos-org/bromigOS-archive/commit/d9872d52bbb4f5e3ec63dd0292a9759b837858ca))
- live, desktop, homelab: nothing private ships: the lab's name, its nodes, the decks and the fills feed come from config and plugins ([cda67e8](https://github.com/bromigos-org/bromigOS-archive/commit/cda67e8fd93af2ceb214ea7992b06b2078028202))
- live: a zombie isn't a running daemon (stop and the tests, where PID 1 doesn't reap) ([2689bc2](https://github.com/bromigos-org/bromigOS-archive/commit/2689bc2751684c83ecbb710c39dbf6f3ff10ca84))
- live, desktop: the den follows a colour theme: its painted plate, its shaders' own greens, the burn-in, the wallpaper and the lock screen ([75a1285](https://github.com/bromigos-org/bromigOS-archive/commit/75a1285478632f56e5f552d43d65231e6d83f48f))
- live, homelab: the constellation's positions as a list of {node, at}, so an overlay encrypts every host name ([86cd139](https://github.com/bromigos-org/bromigOS-archive/commit/86cd139ea55d60394396acfb1d5c8afddb4b467b))
- live: the Drift map's lore catalog ships with the package and is the default (bromigos.org's public lore export); [driftmap] catalog still names another ([0eb9ddc](https://github.com/bromigos-org/bromigOS-archive/commit/0eb9ddcd295243506fa4c39b0dc8ff5638145834))
- live: the quick-launch ring's NOTES opens the FIELD NOTES panel, ready to type in, not nvim ~/notes ([1e3d023](https://github.com/bromigos-org/bromigOS-archive/commit/1e3d023c25bd1047b49363d26379d1ec29c072e7))
- live: on a software renderer (llvmpipe, softpipe, swrast) the background holds a still frame, decks at 10 fps, and says so once ([b9dec13](https://github.com/bromigos-org/bromigOS-archive/commit/b9dec13689ea2834b77a22e4ca24e09ddf877eda))

### Boot and the ISO

- iso: the installer adds this machine's hardware packages and services from the medium ([1b80a06](https://github.com/bromigos-org/bromigOS-archive/commit/1b80a06b4c7c8a5b7d760e4465a1088e1b7b7a62))
- boot menus: "tuning into the relay": a GRUB theme for installed systems, themed ISO menus ([e92a2c8](https://github.com/bromigos-org/bromigOS-archive/commit/e92a2c82d9c9052a0f767f52750d43d4082def8e))
- settings/grub: the boot theme's helper ignores the firmware's loader name in an install chroot (the live medium's, not the new system's) ([e475829](https://github.com/bromigos-org/bromigOS-archive/commit/e4758297d6f56d6d3f323955e7e3a77ea1a34f30))
- settings/grub: the boot menu's icons get a thin edge in the background colour, so the selected entry's reads on the phosphor bar ([8aec889](https://github.com/bromigos-org/bromigOS-archive/commit/8aec889b5277d831b53ce0eb74521bd96fe1306f))
- iso: the BIOS menu's font goes in the profile's grub/ (mkarchiso copies only syslinux's .cfg and splash); docs: the harness's boot-menu commands ([a03cc70](https://github.com/bromigos-org/bromigOS-archive/commit/a03cc70dec18ddd32fc26cc3289bf8f072a1fb8e))
- iso: Memtest86+ on UEFI again (memtest86+-efi 8 ships memtest86x64.efi, which mkarchiso 91 doesn't copy: the build puts it in grub/); iso/test.sh menu live presses no key ([d52bb6d](https://github.com/bromigos-org/bromigOS-archive/commit/d52bb6d8fa5ed4b4e042cb9ca900b675b4f9c4f4))
- settings/grub: the boot theme's helper syncs grub.cfg and /boot before it returns (a power cut leaves the old or the new); iso/test.sh boots the medium first by bootindex (after an install the firmware's own order puts the disk first) ([f8fdb3e](https://github.com/bromigos-org/bromigOS-archive/commit/f8fdb3eca0881af2ab2b46457f94f8df9f799ddd))
- boot menus: the medium's Boot from disk chainloads the disk's boot loader (else the firmware's next device); a snapshot's kernels say their microcode; docs: GRUB 2.16's firmware entries, the sync ([36933cf](https://github.com/bromigos-org/bromigOS-archive/commit/36933cf380e31e9e6425ecb6a834ef82f8c64f8c))
- settings/grub: on a BIOS the boot theme asks GRUB for 1024x768, then 800x600, before VBE's auto (640x480 without the screen's EDID); an older block is brought up to date by apply and the pacman hook ([bf84135](https://github.com/bromigos-org/bromigOS-archive/commit/bf841355803f97f45c710aad7fe6086f86307400))
- iso: Boot from disk connects the firmware's other disks (connectefi) and chainloads the first boot loader on another disk than the medium, archinstall's removable path too; the test wants the installed theme's bar ([3a8a572](https://github.com/bromigos-org/bromigOS-archive/commit/3a8a572416b553c9e0fb18158c6c0dbc69409b7e))
- iso: Boot from disk on UEFI reads the installed system's grub.cfg (a chainloaded GRUB lost its prefix: grub rescue), then other loaders, then the firmware ([6cf6288](https://github.com/bromigos-org/bromigOS-archive/commit/6cf62887f638daad4dddc45ab90664f69fa76abf))
- iso: the UEFI menu's screen-reader entry is back (the Boot from disk rework took it out) ([58f61dd](https://github.com/bromigos-org/bromigOS-archive/commit/58f61dddf5f3df954e27e51301608e811e20a96a))
- boot menu: the installed system's entries read "bromigOS Linux": GRUB_DISTRIBUTOR in the boot theme's block (10_linux names and classes the entries by it); off takes the block out, so Arch's own name is back, and /etc/os-release stays Arch Linux's; bromigos-settings' pacman hook (refresh) brings an older block up to date whichever theme is in /boot, and a migration retries it where the hook couldn't; status --json says block_outdated; the preview's installed menu named the same ([68ab3b0](https://github.com/bromigos-org/bromigOS-archive/commit/68ab3b06a24fe11a9fbe413f13325549456ccec7))
- boot menu: the VM runs for the entries' names (an installed machine updated, its pacman hook rewriting the block; a fresh install from a test medium, encrypted: live 16/16, installed 76/76, update and rollback 7/7; off and on again after reboots); the docs' picture of the installed menu taken again in Mire; no fallback initramfs on today's installs (one entry per kernel), and grub-install names its EFI folder bromigOS ([4380484](https://github.com/bromigos-org/bromigOS-archive/commit/4380484c1530aa907aec7011bf6292dd744a3451))
- iso: test.sh takes BROMIGOS_ISOTEST_MEM, the VM's memory in MiB (6144 by default) ([b59b6a8](https://github.com/bromigos-org/bromigOS-archive/commit/b59b6a89cd0570d64ae8e810c2edfb4d2c4ebdd2))

### Widgets

- widgets: SHORTCUTS calls Alt+Left and Alt+Right "Move split left" and "Move split right", not Narrower and Wider ([716ca5b](https://github.com/bromigos-org/bromigOS-archive/commit/716ca5b2046939436853119d5496e72f80f13d71))

### Themes and art

- themes: hologram models for the eight worlds, and the shared craft and relay ([50f6ee0](https://github.com/bromigos-org/bromigOS-archive/commit/50f6ee03e75d236010d7d5697ef3eb98c50dbd8a))
- art: create.toml may list several workflows per provider, tried in order ([9e51beb](https://github.com/bromigos-org/bromigOS-archive/commit/9e51beb235858c9a985647b70ed45e662444fcc0))
- art: video.loop on a ComfyUI: Wan 2.2 (TI2V-5B on the lab, I2V-A14B ready), model-agnostic ([ca5f11f](https://github.com/bromigos-org/bromigOS-archive/commit/ca5f11fb0e99630c1a76cf86633d3d37f349550d))
- art: a workflow the ComfyUI lacks files or nodes for, or whose card is too small, is skipped for the next ([e80771f](https://github.com/bromigos-org/bromigOS-archive/commit/e80771f4c5245054354e1791e59fc460306570b9))
- theme: the app launcher's icons: a bold glyph in the burn-in's ring, drawn in code per size ([79fd73f](https://github.com/bromigos-org/bromigOS-archive/commit/79fd73f7824be4c5a7cc0b3339f2c242993e3ab1))
- art, lab: cutouts on Lucida, 3D on Pixal3D (stood upright), and upscales of images and clips on SeedVR2 7B ([947713c](https://github.com/bromigos-org/bromigOS-archive/commit/947713c652b529f7e77e45185212a2631b8ab640))
- theme: mire: the Sleeper's eight clips sharpened with SeedVR2 7B on the lab ([7b111ce](https://github.com/bromigos-org/bromigOS-archive/commit/7b111ce751d089c6b61d55bb61e88f47684e0d58))
- art: a clip upscale asks an idle ComfyUI to unload its models first, so SeedVR2's temporal chunks get the whole free VRAM ([9ed6e44](https://github.com/bromigos-org/bromigOS-archive/commit/9ed6e44fee1299c5b717f3e72fd18f89deccdd23))
- themes, homelab: the hologram previews rendered again with demo readings: no lab name, no likeness ([843a992](https://github.com/bromigos-org/bromigOS-archive/commit/843a9921d78c2fd5328cd411726e5db7a9e928df))

### Homelab

- homelab: the lab console's seams: status cards, doctor checks, job kinds, the job queue ([823f562](https://github.com/bromigos-org/bromigOS-archive/commit/823f5629d891578e8d8c00d90cfb1bcda7c7df79))
- homelab: capabilities for the lab's own services (gpus, logs, routes, certs, ddns, network, storage, apps, games, library, runners, packages, backups, ocr) ([105fffe](https://github.com/bromigos-org/bromigOS-archive/commit/105fffe0b61835a2dcbd514096a1d9cbe889633b))
- homelab: the lab console's dashboard and its tests: status, doctor and the queue against a recorded lab ([3fe0e99](https://github.com/bromigos-org/bromigOS-archive/commit/3fe0e99064454eb6bba526473e847ad55d6dbe28))
- homelab: the lab dashboard's pilot tests and snapshot (Textual 8.2.8) ([091a867](https://github.com/bromigos-org/bromigOS-archive/commit/091a86785bdfbae0c616f1c4df45a9428518b89c))
- homelab: adapters for the rest of a lab: GPUs, logs, the edge, storage, games, the media library, AI services, CI, packages, backups ([5aee3ae](https://github.com/bromigos-org/bromigOS-archive/commit/5aee3ae2ae6f0206ae045c3c1d42c91dc08e688d))
- homelab: tests for the lab adapters and their doctor checks, against recorded (sanitised) answers ([6e49feb](https://github.com/bromigos-org/bromigOS-archive/commit/6e49febc787310d26ede1e8f4a747e3d0e448073))
- homelab: bromigos setup homelab detects the lab's services from its metrics and its cluster ([a7113a1](https://github.com/bromigos-org/bromigOS-archive/commit/a7113a1f6ce21de6ca92db60019ce3bc3b560f8c))
- homelab: the redis adapter counts a command's bytes, not its characters (RESP) ([3bccf53](https://github.com/bromigos-org/bromigOS-archive/commit/3bccf533d5d6f0943b61f064521e9c2c1ac397ab))
- homelab: a test: a kubeconfig that may not proxy to services leaves the source unreachable, saying why ([714385c](https://github.com/bromigos-org/bromigOS-archive/commit/714385c69481c70261d009cf197b1ad6ab122a38))
- homelab: bromigos lab: the console's command, its job queue's service, the Lab deck (SUPER+SHIFT+H), Settings › Lab ([6f0b7e4](https://github.com/bromigos-org/bromigOS-archive/commit/6f0b7e46659abf25f539c0b4012f4cbc4e94a596))
- video loops on the lab: the lab's video kind, the first run's targets, the docs ([2f84cda](https://github.com/bromigos-org/bromigOS-archive/commit/2f84cdaefe6f02e9fcb2f6299eea07ec9518dd5f))
- homelab: the Lab deck keeps its labels in the panel (a narrower orbit, shorter holds on the left) and shows a drilled card's values whole ([2e7605e](https://github.com/bromigos-org/bromigOS-archive/commit/2e7605ee79dd1ee260fb0a2a2b0e9c11036b86cc))
- homelab: the lab model catalog: the best open models per capability and GPU, a planner, upgrades, a weekly refresh ([e7b7d74](https://github.com/bromigos-org/bromigOS-archive/commit/e7b7d7482f52bc8b9289f4648218df8927fe0ebe))
- lab catalog: three licences corrected (GLM-Image, GLM-OCR: MIT; Granite Speech 5.0: Apache 2.0), and a quieter refresh ([e4f2714](https://github.com/bromigos-org/bromigOS-archive/commit/e4f2714e05ef98760a41d6f0a2d14fcdc0730971))
- lab catalog: where Actions can't open pull requests, the weekly refresh commits its tested change and files the report as an issue ([e9d36ff](https://github.com/bromigos-org/bromigOS-archive/commit/e9d36ffecf6ea24f3626583b288616fb0974fc26))
- lab catalog: weekly refresh 2026-10-09 (metadata and pending review entries) ([283c68b](https://github.com/bromigos-org/bromigOS-archive/commit/283c68b5dad0b86b7bd28dea93cacf653e8fcc2b))
- lab catalog: LLM serving figures from published benchmarks on the same hardware; agents' prompts and the server's sequence cap count; the licence region from the time zone ([0b52495](https://github.com/bromigos-org/bromigOS-archive/commit/0b52495a7ed07689547406c2afe8532f2f52fcbf))
- lab catalog: a family's newer member counts only under a pipeline the catalog covers; the three FLUX.3 action robot policies dismissed ([a75ef18](https://github.com/bromigos-org/bromigOS-archive/commit/a75ef185c55854aef84fcecf78c205ef42a934c8))
- homelab: the LAB panel finds the object store's NAS share in the snapshot (the share its claims are bound on), named as the lab names it, or "on the NAS"; no share name in the code, and the private-names check scans homelab/widgets for k8s_ share names ([ef32f7a](https://github.com/bromigos-org/bromigOS-archive/commit/ef32f7a2785af46563428cc2731db68b916fd9d0))
- lab doctor: a homelab target that fails behind the one a service uses is no finding ([b11d6a4](https://github.com/bromigos-org/bromigOS-archive/commit/b11d6a4c9a0ad0d7488f3e6176b0b5f2653ae9f5))
- homelab: bromigos lab moves with the arrows and Vim's keys: j/k between cards and rows, h/l between the STATUS panes, g/G, Ctrl+D/U, ] [ (L H) through the tabs; a tab's list takes the keyboard when it opens ([1bf4c1d](https://github.com/bromigos-org/bromigOS-archive/commit/1bf4c1dd4c05334d23c644af22ad59a2055b3f29))
- homelab: a heavy lab job short of VRAM asks an idle ComfyUI to unload, instead of waiting five minutes for the sidecar ([2d26919](https://github.com/bromigos-org/bromigOS-archive/commit/2d26919b23502a15360801decf217d556a4afdb8))
- homelab: the Proxmox fixture's VMs have made-up names ([71e5a0d](https://github.com/bromigos-org/bromigOS-archive/commit/71e5a0da43785244fdc0738749ef7aba94b164bb))

### Tests and tools

- test/vm: a second VM beside the first, and a faked notebook chassis for the hardware test ([63772cc](https://github.com/bromigos-org/bromigOS-archive/commit/63772cc772e7652d052a11220f6c7ed2baf6a395))
- iso/test.sh: the installed system's channel is checked against the medium's ([1cfa85d](https://github.com/bromigos-org/bromigOS-archive/commit/1cfa85dd64aadf1340e8f0e6ba75af63649f7e59))
- iso/test/live-checks.sh: /boot's mode is reported, not required ([4156364](https://github.com/bromigos-org/bromigOS-archive/commit/415636467e6f9dd182924126a30f3523d24ec2ad))
- desktop/tests: the shortcut picker: unit tests, offscreen renders, a nested end to end ([e85110e](https://github.com/bromigos-org/bromigOS-archive/commit/e85110e6342735bff21429fdab4683a93750a232))
- iso/test.sh: a run beside another (its own port and display), and extra QEMU arguments for a faked laptop ([a089a25](https://github.com/bromigos-org/bromigOS-archive/commit/a089a256bf073d412ab559120df45e2a2e120e8f))
- desktop/tests: the Settings registry's tests skip without GTK 4's bindings (the package builder) ([976d82b](https://github.com/bromigos-org/bromigOS-archive/commit/976d82bb408c7e0c37137b5e0e669b71d45e8166))
- desktop/tests: bromigos keys' undo, --json and list --all; the Settings page, drawn and driven ([98501ec](https://github.com/bromigos-org/bromigOS-archive/commit/98501ec6e99c89e9432a758812527fe517fedaef))
- desktop/tests: bromigos keys' tests pass on the package builder (no VECTOR, no xkbcommon) ([6e45d0e](https://github.com/bromigos-org/bromigOS-archive/commit/6e45d0ef4e2b8be20c7a431f438e8ed02b6c366c))
- test/vm: the fresh machine checks bromigos keys; docs: peripheral modules and the picker ([5f8da6a](https://github.com/bromigos-org/bromigOS-archive/commit/5f8da6a36ac7061c7b636353834e972c02c89f14))
- desktop/tests: bromigos keys' command tests verify with a stand-in Hyprland ([c69aa39](https://github.com/bromigos-org/bromigOS-archive/commit/c69aa39c4b85cc941ca9abb6e6d047d2368078c2))
- test/vm: idle and lock end to end (idle-e2e.sh); docs: idle: the VM run, 30/30 ([844a69e](https://github.com/bromigos-org/bromigOS-archive/commit/844a69e7a705904150a9cec5d0bc1bbeae059176))
- tools/settings/render.sh: the throwaway home gets a new user's hyprland.lua (the Shortcuts page reads it) ([a45c8da](https://github.com/bromigos-org/bromigOS-archive/commit/a45c8dacf172a949f7ee9260771f38444271d5b7))
- test/vm: the keys check reads bromigos keys' own key order (SUPER ALT CTRL SHIFT), and resets even when a step fails ([bd9c5c6](https://github.com/bromigos-org/bromigOS-archive/commit/bd9c5c676341ab509e5a7118783905176e6b678a))
- iso/test.sh: the boot menus: menu ENTRY (the medium's menu, then a channel booted and checked), grub NAME (the installed system's GRUB saved), up ([dfb0bc9](https://github.com/bromigos-org/bromigOS-archive/commit/dfb0bc944743a116f70eeb22c54d03a2be8f9ee7))
- desktop/tests: the stand-in bromigos pretends one built-in per file (fixtures/builtins/), else routes like the real one; renders fall through to the real CLI ([3599558](https://github.com/bromigos-org/bromigOS-archive/commit/35995588327a72eb4e2c5b22069d0c9ef589b04e))
- desktop/tests: Settings end to end in a nested Hyprland with a PipeWire nobody hears: Sound, 11/11 ([f7d5616](https://github.com/bromigos-org/bromigOS-archive/commit/f7d5616c5a159c6c55ff55827c64fff9d4eee4b6))
- desktop/tests: the network stand-in's addresses from the documentation ranges (RFC 5737) ([c62542b](https://github.com/bromigos-org/bromigOS-archive/commit/c62542b66f351cb4961dee87c21942e7313b4951))
- test/vm: Settings against the real services in the fresh-machine VM, 22/22; Breeze's names for five pages' icons ([d5661fc](https://github.com/bromigos-org/bromigOS-archive/commit/d5661fcabad732b7eead95b25bb073c5d27fca97))
- tools/screenshots: the loop's frames complete: Hyprland's animations off for the capture, and each picture taken again until it shows its frame whole ([795a11b](https://github.com/bromigos-org/bromigOS-archive/commit/795a11b56a2fa000ebfe4e8b90b4d56219b2f9b8))

### Docs

- docs: peripheral modules: the doc, the manual's page, the commands and their JSON ([f86bcd0](https://github.com/bromigos-org/bromigOS-archive/commit/f86bcd068de4111018d18f2baaebcab79d2eaf58))
- docs: PLAN: the peripheral modules batch is done ([156a489](https://github.com/bromigos-org/bromigOS-archive/commit/156a489eae3614e3550673d03de305fa78f74c5b))
- docs: ASSETS: the operator's decisions: lab-made holograms on the site, no AI captions ([166f843](https://github.com/bromigos-org/bromigOS-archive/commit/166f843be8c7e1ea0a0e1ded5f9be3e7f16d6e44))
- docs: the README and desktop/README name the peripheral modules ([e91238b](https://github.com/bromigos-org/bromigOS-archive/commit/e91238b0295aa4afaee8946354e9c21d72c52953))
- docs: ASSETS: the Seedream and Seedance assets are cleared by the operator's decision ([64a5d10](https://github.com/bromigos-org/bromigOS-archive/commit/64a5d1098c47092524a32ac319a3ce62bdef5197))
- docs: hardware: bromigos hw, the GPU matrix, laptops, the touchpad, what's proven; PLAN: the hardware batch is done ([6a8b664](https://github.com/bromigos-org/bromigOS-archive/commit/6a8b664f7169c6fac5227cb26bf343f7bae7eba6))
- docs: accessibility: the doc, the manual's page, the commands and their JSON; PLAN: the batch is done ([c487c0a](https://github.com/bromigos-org/bromigOS-archive/commit/c487c0a8a6d4001299a86c01368291ae9ababbeb))
- docs: ASSETS: every bromigOS and brand asset is cleared for shipping and the site (operator) ([99c638e](https://github.com/bromigos-org/bromigOS-archive/commit/99c638eec8320e5ab9ad91fc14fd35fa2efa9c46))
- docs: the v0.1.1 candidate's runs: the ISO (UEFI encrypted, BIOS plain) and the fresh machine ([ee5e5cb](https://github.com/bromigos-org/bromigOS-archive/commit/ee5e5cb56930f634f70cdd662a1dd86480f3e4ba))
- docs: install: the stable v0.1.1 fresh-machine run (install.sh's defaults, 40/40) ([81493c9](https://github.com/bromigos-org/bromigOS-archive/commit/81493c9aa986da7aaf8670e26428d1b72cdf7bbb))
- docs: idle and lock (docs/idle.md), Settings and its page registry (docs/settings.md), the manual's pages ([a9fadfa](https://github.com/bromigos-org/bromigOS-archive/commit/a9fadfa5b887b252f1f38f7c0c010c5415455cfe))
- docs: settings: the interaction check ([0c49e0e](https://github.com/bromigos-org/bromigOS-archive/commit/0c49e0e1f78ee0b981f8ff279382ea601a781d02))
- docs: the shortcut picker: desktop.md's Shortcuts, the manual's own keys, the menu, web apps ([0e1e4d5](https://github.com/bromigos-org/bromigOS-archive/commit/0e1e4d55092df34bb3424c754ed6f9beff2e5dfd))
- docs: README: the hardware batch (bromigos hw), and phase 4's batches done ([c6ace1b](https://github.com/bromigos-org/bromigOS-archive/commit/c6ace1b5ef4147f9a8ed6caacce78597bfdcb04c))
- docs: hardware: the ISO run (a faked notebook installed from a medium built with it) ([314e24b](https://github.com/bromigos-org/bromigOS-archive/commit/314e24b34d435edf86330b4b7f254a04f037ce99))
- docs: Settings' Shortcuts page, bromigos keys undo, list --all and --json ([965ca5a](https://github.com/bromigos-org/bromigOS-archive/commit/965ca5af62e9e33c325dba756bc27b005960c765))
- (withheld by the privacy check) ([b35d3a9](https://github.com/bromigos-org/bromigOS-archive/commit/b35d3a99672c809d73d870335c2e37f4171550e3))
- docs: the README opens on the Wick, and lists Settings, idle and lock, the shortcut picker and the work in progress ([6d19d3c](https://github.com/bromigos-org/bromigOS-archive/commit/6d19d3cbb2067762d01e3efda965e7b85b6a1339))
- docs: accessibility: VECTOR's holograms and construct follow the motion setting (vector ee0c832, bromigos-vector r32) ([7ebd3e0](https://github.com/bromigos-org/bromigOS-archive/commit/7ebd3e021ae1e50128b57092ec50be4ff2137912))
- docs: homelab: the lab's own services: their capabilities, the adapters (what each reads and what it powers), the doctor's checks, the ocr job; the manual's table ([33a5bb5](https://github.com/bromigos-org/bromigOS-archive/commit/33a5bb53e68d9b6316c4595afb70a588cbfd3133))
- docs: the lab console (docs/lab.md, the manual's chapter), provisioning's design (docs/lab-provision.md), the plan's phases 2 and 3 ([5ca9cf4](https://github.com/bromigos-org/bromigOS-archive/commit/5ca9cf4d37db825ff2fccfd9500ee308b6daa8c2))
- docs: lab: video runs on the lab now (Wan 2.2): the video kind, creature-loop, the shared jobs.toml ([2abd6e7](https://github.com/bromigos-org/bromigOS-archive/commit/2abd6e76aefe993b29800cc22454aee5b3ae0aba))
- docs: VECTOR's gallery shows the worlds' holograms, each on its world's shelf in its colours ([33e560b](https://github.com/bromigos-org/bromigOS-archive/commit/33e560b4ea6adecadc772f3fa459b95c88c95d0e))
- docs: the app launcher: every bromigOS window in it, what each entry runs, the menu listing each once, the tests ([d29bf71](https://github.com/bromigos-org/bromigOS-archive/commit/d29bf71db7095a31c9cfe5604b705a26325c4fba))
- docs: settings: the Lab page sits first in the Lab group ([d0819bd](https://github.com/bromigos-org/bromigOS-archive/commit/d0819bde35f50177558a815a792febc06fd1189d))
- docs: the commands reference: bromigos display, net, bluetooth, power, clock, notifications, defaults, startup, panels, memory, about, avatar; setup input's new options ([f27f6e1](https://github.com/bromigos-org/bromigOS-archive/commit/f27f6e1bcc4461a669c691ad94c676a3fc99bde9))
- docs: Settings: the window (groups, the search, the layout, Advanced, Undo, keys, sizes), every page and the command it drives, the API for a page or a section, the tests; the manual's chapter, a section per page (F1 opens it) ([c2cdd15](https://github.com/bromigos-org/bromigOS-archive/commit/c2cdd15ee76e721cc92e7d6d46e1eeddbb3cf36d))
- docs: settings: the VM run, 22/22, and what it can't reach (a virtual Bluetooth controller) ([282fe3b](https://github.com/bromigos-org/bromigOS-archive/commit/282fe3bd032f6112284bec811ca4da55145d7365))
- docs: settings-audit: the After column as built (Ctrl+1…6, narrow rows, the clamp, restyling) ([35ba84d](https://github.com/bromigos-org/bromigOS-archive/commit/35ba84d7ce4ad691c6f7e7397ba0461da6534a48))
- docs: the boot menus' VM runs: UEFI and BIOS, the medium's channels, the installed theme, what they turned up ([58d2616](https://github.com/bromigos-org/bromigOS-archive/commit/58d2616ae1dd3df38c24296754eef54857423fc8))
- docs: install: the fresh-machine run with the keys checks and the live layer's fixes (43/43) ([d64d1aa](https://github.com/bromigos-org/bromigOS-archive/commit/d64d1aac97a344320a3019a8ec3d2096703af1a7))
- docs: README status: the boot menus, the switcher's real previews, the den in colour themes and bromigos lab phase 1 are done; lab phases 2 and 3 planned ([bc78208](https://github.com/bromigos-org/bromigOS-archive/commit/bc782089a3c2658402b30b95448e0b9637a2b454))
- docs: VECTOR's emergency switch in Settings, on the bar and on SUPER+CTRL+ESCAPE; his guard records changes (bromigos vector guard log) instead of switching his terminal off ([06deb5c](https://github.com/bromigos-org/bromigOS-archive/commit/06deb5ce76c9427822c2d47bede57eb9121d03c1))
- docs: add WRITING.md, the guide every doc follows; AGENTS.md points to it ([cb967e9](https://github.com/bromigos-org/bromigOS-archive/commit/cb967e9fda861bd77e159074d9f8943316089e98))
- docs: add CONTRIBUTING.md: layout, build, test, docs and CI ([bf4fc1b](https://github.com/bromigos-org/bromigOS-archive/commit/bf4fc1b5914490fd549d58acb0cdf4299de8d56c))
- docs: rewrite the docs index by topic ([3f85d90](https://github.com/bromigos-org/bromigOS-archive/commit/3f85d906fd624fbb79a32d0e25743ece98edd632))
- docs: images for the README and docs; ASSETS.md as a short checklist with provenance below ([1cab690](https://github.com/bromigos-org/bromigOS-archive/commit/1cab690e257154128f43b40bc10664fbad6ee484))
- docs: rewrite install, update, ISO, encryption and boot pages in plain words ([b4f5cee](https://github.com/bromigos-org/bromigOS-archive/commit/b4f5cee3001896f2e292c77aaaa67eeeacb1037c))
- docs: rewrite theming, worlds and art pages; unbuilt world features marked Planned ([25f2192](https://github.com/bromigos-org/bromigOS-archive/commit/25f2192b86a2fcd9538f91e58f8634c43f3000bf))
- docs: rewrite the desktop, Settings, idle, accessibility, menu and app pages ([a75b92f](https://github.com/bromigos-org/bromigOS-archive/commit/a75b92f103558901c476d77897ba3615fcc9996e))
- docs: rewrite the homelab, lab, model catalog, provisioning and targets pages ([8a6ed48](https://github.com/bromigos-org/bromigOS-archive/commit/8a6ed48743c07652cd1f28978bf0420b4d4a57bc))
- docs: rewrite the extension, plugin, widget, peripheral and hardware pages and the starters' READMEs ([cf35d0a](https://github.com/bromigos-org/bromigOS-archive/commit/cf35d0ab873f94cf45c3aaa9b6ad62b76298da4e))
- docs: rewrite the core, packaging and brand READMEs; add the missing JSON schemas ([3684612](https://github.com/bromigos-org/bromigOS-archive/commit/3684612273dbf9171df3055c8e8874a378eafacb))
- docs: rewrite the live layer, elements and hologram READMEs ([42be161](https://github.com/bromigos-org/bromigOS-archive/commit/42be161d5bbfdb36bb0fc57add6c2c74d4d749f7))
- docs: PLAN.md as a readable plan and decision log ([12bf7f8](https://github.com/bromigos-org/bromigOS-archive/commit/12bf7f8cccfabb1207f9a55cf3a1fc686cd3c1f3))
- docs: README rewritten for someone deciding whether to try bromigOS ([3632acf](https://github.com/bromigos-org/bromigOS-archive/commit/3632acf55c81a99cb14f23de402221e8fbe14e19))
- docs: mark the passages where VECTOR's guard switches his terminal off by itself ([ac10e5b](https://github.com/bromigos-org/bromigOS-archive/commit/ac10e5b4815cc1550c3f68da24ef2f0b899ed691))
- docs: README's hero and theme grid re-exported; the whole LAB widget beside the homelab section ([05ec87c](https://github.com/bromigos-org/bromigOS-archive/commit/05ec87c1a3417d56f66b30b76b5b42efc6a6f55f))
- docs: ASSETS.md: the manual's pictures as one row, listed below the table ([e2e917c](https://github.com/bromigos-org/bromigOS-archive/commit/e2e917c9837ae58d8317c075e101256c756d43f4))
- docs: links follow the manual's new outline: page titles, What gets installed, manual-reference.toml ([ddf7541](https://github.com/bromigos-org/bromigOS-archive/commit/ddf75413a6240b9003085869682ccef405b97fca))
- docs: the Drift map's lore catalogue ships with bromigos-live; its ASSETS.md row in the new layout ([9f596bf](https://github.com/bromigos-org/bromigOS-archive/commit/9f596bf670d6f705c409c9701bf506668674fc2c))
- docs: upscales on SeedVR2, cutouts on Lucida and 3D on Pixal3D in the rewritten art, lab, targets and catalog pages ([0b9c704](https://github.com/bromigos-org/bromigOS-archive/commit/0b9c704ccd3e15c6ce6534810d1e23139d6a10cc))
- docs: VECTOR's emergency switch and the guard's audit log in the rewritten pages ([cc02367](https://github.com/bromigos-org/bromigOS-archive/commit/cc0236733f88ed8e9741bfe5a99c7e7cbfa38e66))
- docs: ASSETS.md: the manual's Welcome picture in the list ([f117a76](https://github.com/bromigos-org/bromigOS-archive/commit/f117a762f8b7ef0ebc895180e4a51d0cd3fcafa3))
- docs: ASSETS.md: the manual's 27 pictures, with the new render set ([35958c6](https://github.com/bromigos-org/bromigOS-archive/commit/35958c62e07f6ee8733f52f7fe2c4082ca7bf1ea))
- docs: README: the full render set, the Tidewell loop near the top, and VECTOR, the menu and bromigos lab in the grid ([5e742f0](https://github.com/bromigos-org/bromigOS-archive/commit/5e742f0314a028324c56dcfb39dfc60b65b2f909))
- docs: the docs index and CONTRIBUTING.md link release.md, CHANGELOG.md and the release workflows ([e730432](https://github.com/bromigos-org/bromigOS-archive/commit/e7304329b5c2d2cd6cc3d51d1519c4cbc7b66fa3))
- docs: README: the loop under the header and the final renders; CONTRIBUTING.md lists tools/screenshots/render.py ([1a87ea4](https://github.com/bromigos-org/bromigOS-archive/commit/1a87ea4a785b5bc5071214899758e34c101ff588))
- docs: the AUR (docs/aur.md): paru, AUR packages in bromigos update's snapshot pair, the review, turning it off, drivers only the AUR has; the VM runs ([c4eb8d5](https://github.com/bromigos-org/bromigOS-archive/commit/c4eb8d52e5f21e83a31b6902268b74adae4465f6))
- docs: the AUR in the rewritten pages: paru at install, AUR packages inside the update's snapshot pair, bromigos aur, AUR-only NVIDIA drivers ([0992673](https://github.com/bromigos-org/bromigOS-archive/commit/0992673779c15079ac625a290ef31a621b2d9d32))
- docs: the package note says 1password repackages 1Password's own download; only herdr and paru are built from source ([028674f](https://github.com/bromigos-org/bromigOS-archive/commit/028674f0c63c2b56bfbd2141d5a453f4af8f43b3))
- docs: release: a known limitation: one web manual, built from main, for every channel; each machine's installed copy matches its packages ([0fecefc](https://github.com/bromigos-org/bromigOS-archive/commit/0fecefc39d3bc44c351248dc83868dc8190068ed))
- docs: the README's Tidewell loop without its flicker: 41 frames the capture rendered without the glow pass, rebuilt from their neighbours ([029b5a3](https://github.com/bromigos-org/bromigOS-archive/commit/029b5a3da5612ecdb568ca135a90c0828eaa473f))
- docs: the README's Tidewell loop deflickered: each frame's lighting matched to the median of the nine around it (some frames were captured brighter than their neighbours too) ([b7bab4e](https://github.com/bromigos-org/bromigOS-archive/commit/b7bab4edaec2b0d57d97a81406159804b3ffbb0a))
- docs: mark the sections bromigos.org reads with <!-- site:… --> comments, so a rewrite can rename them without breaking the site's export ([02e93cb](https://github.com/bromigos-org/bromigOS-archive/commit/02e93cb27d5075b27111e6eec3623753333b98f1))
- docs: SECURITY.md and issue templates ([8374841](https://github.com/bromigos-org/bromigOS-archive/commit/8374841c73ff42f28abe2203a0d9bb5e6dc060f1))
- docs: VECTOR proposes changes as pull requests from his own clones (manual: VECTOR); CODEOWNERS names the operator for the code behind his limits (made from VECTOR's devflow.LIMITS: his merge tool leaves those PRs to you) ([5282cb1](https://github.com/bromigos-org/bromigOS-archive/commit/5282cb1cb526687ff617ebc71852243cc6b0e7ae))
- docs: the README's Tidewell loop rendered again with the capture fixed: every frame whole, no hand repair (120 frames at 960 wide, 1.6 MB) ([d26f41a](https://github.com/bromigos-org/bromigOS-archive/commit/d26f41a5829131062fefff638c296cb3d2956095))
- docs, manual: Mire on the desktop rendered again, with the Sleeper's sharpened clips (7b111ce) ([4b30a91](https://github.com/bromigos-org/bromigOS-archive/commit/4b30a91269fa4e8b34329d979a6ddb8c748e70f1))
- docs: when the kernel or the graphics driver changes: what the update holds back, the live layer's guard, the previews, and the test runs ([60e17ca](https://github.com/bromigos-org/bromigOS-archive/commit/60e17ca354503303320e95dce77b50e71e4019bc))

### Packaging and CI

- ci: iso-check looks for each boot channel's own menu entry, not the word anywhere ([b47009f](https://github.com/bromigos-org/bromigOS-archive/commit/b47009f856414ac777bf5050134224902c0f5236))
- packaging: a tag's publish copies a package another channel has, signed, instead of building it; release tags only from main ([1af68e1](https://github.com/bromigos-org/bromigOS-archive/commit/1af68e1ea70c2588b133a3316ab0d0e7cc08a024))
- ci, docs: releases from GitHub Actions: prepare (notes by the homelab's model, git-cliff's changelog, the release PR), cut on merge, promote rc to stable ([9ce87cd](https://github.com/bromigos-org/bromigOS-archive/commit/9ce87cd63541f891aeefd15b4c382db733920fff))
- packaging: paru, the AUR helper, built into [bromigos] (2.1.0-2, the AUR's recipe with its alpm crates pinned) ([8755140](https://github.com/bromigos-org/bromigOS-archive/commit/875514055fbe6e62b1e03425122aa0a28900bd20))
- ci: the release workflows upload their artifacts with upload-artifact v7 (v4 runs on the deprecated Node 20) ([27a9f07](https://github.com/bromigos-org/bromigOS-archive/commit/27a9f070ba6bb8f26721f5b6d0de04b56bccd553))
- ci: pull requests run on GitHub's hosted runners, never the homelab's ([021ad58](https://github.com/bromigos-org/bromigOS-archive/commit/021ad58214ed84fbeca5265fa9dcd911193c392d))

### Other

- manual: a new outline (getting started, using bromigOS, reference), a glossary, and the Keys and Commands pages grouped by task in plain words ([f52aa31](https://github.com/bromigos-org/bromigOS-archive/commit/f52aa315e13ae877ded5bde1311e586b5174c227))
- manual: getting started rewritten for a new user: Welcome, Install, First run, Getting around, The menu, Windows and workspaces, and a Common tasks page ([579b030](https://github.com/bromigos-org/bromigOS-archive/commit/579b0307d0a704d7df4f84b2e7e5fbf6216f4f96))
- manual: every chapter rewritten in plain words and checked against the code, with new Holograms and Your own shortcuts chapters ([7223bf6](https://github.com/bromigos-org/bromigOS-archive/commit/7223bf6091072ee508ff2e7f350f104350ffb10d))
- manual, docs: pictures next to the steps: the desktop with callouts, the nine themes, the worlds, the screensaver, the gallery, the launcher and eight Settings pages; ASSETS rows for each ([72b00ed](https://github.com/bromigos-org/bromigOS-archive/commit/72b00ed181962499f9ce3825b54db4201b9b1842))
- code comments: the doc sections they cite, by the names the docs rewrite gives them ([da5a0a1](https://github.com/bromigos-org/bromigOS-archive/commit/da5a0a14dc21e233043428540eff1f16dd45404f))
- manual: the desktop on the Welcome page; a colon chain and two semicolons split; VECTOR's brain may not be chosen yet ([6d9123c](https://github.com/bromigos-org/bromigOS-archive/commit/6d9123ce15b39394b868a9da149598b7291a6c3a))
- manual: lab upscale jobs (SeedVR2, built today) and the two upscale services in where AI runs ([1d8c1da](https://github.com/bromigos-org/bromigOS-archive/commit/1d8c1da7eba8d8773908233573ce17af917ba42b))
- manual, docs: the offscreen render set on its pages: the menu, VECTOR, Settings, the theme switcher, Cinder, Mire and Tidewell on the desktop, the holo deck, the timeline, the Drift map, bromigos lab and both boot menus; an ASSETS row each ([04c6ef1](https://github.com/bromigos-org/bromigOS-archive/commit/04c6ef12c41d645ea318bd95dc6b847b0f72406d))
- manual: VECTOR's emergency switch (Super+Ctrl+Esc, the bar's power mark, Settings, bromigos vector off|on) replaces the kill switch; the guard only logs (bromigos vector guard log) ([ba76a56](https://github.com/bromigos-org/bromigOS-archive/commit/ba76a561048bf4758c1103de4b6f9d457b43a2aa))
- manual: What's new's introduction in the manual's style, and linked from Updating and rolling back ([34a06e6](https://github.com/bromigos-org/bromigOS-archive/commit/34a06e675f8520e2fbbe7ef1d0a4dd2c8adb5f03))
- tools: screenshots/render.py, the README's and the manual's pictures drawn offscreen: the desktop in scenes (the hero, the worlds, colour themes), the nine themes as one sheet, VECTOR, the holo deck, the timeline, the Drift map, the menu, Settings, the switcher, bromigos lab and the boot menu, an animated loop of a world behind the panels; every picture read back with tesseract against the words none may show (and the private overlay's names) before it's kept; the switcher's render takes a --backdrop ([a57e121](https://github.com/bromigos-org/bromigOS-archive/commit/a57e121bc4469b0031d31604db66325ddf956fb3))
- test: aur-e2e.sh, the AUR in the fresh-machine VM: a fresh install, an opted-out one, a machine with the AUR's own paru ([1d4c10c](https://github.com/bromigos-org/bromigOS-archive/commit/1d4c10c9dbd6cc87e6278404ab8d239a995af7aa))
- manual: the AUR: installing an app with paru and reading its recipe, AUR packages in bromigos update, the first run's AUR question, --no-aur at install, an older NVIDIA card's driver through hw setup, and a glossary entry ([3de762a](https://github.com/bromigos-org/bromigOS-archive/commit/3de762a7cd8f2c3ca5ab1d4dc515d165af719551))
- test: the VM harnesses' QEMU stops when the session that started it ends ([c491733](https://github.com/bromigos-org/bromigOS-archive/commit/c4917339a82bca3591a4887f891cb29c9f13438e))
- tests, tools: the private-name checks no longer spell the names they look for ([2d80486](https://github.com/bromigos-org/bromigOS-archive/commit/2d80486f0b2dc74aecea4b88dae94f780987d9cb))

### VECTOR (bromigos-vector)

#### Added

- The holograms follow bromigOS's motion setting (accessibility.toml: full, reduced, still) ([ee0c832](https://github.com/bromigos-org/vector-archive/commit/ee0c8321fc8bab2efc52b95abfc638783b340dbf))
- The lab console for VECTOR: lab_console, lab_jobs, lab_job_submit, lab_job_cancel; his terminal reads bromigos lab and refuses what changes the lab ([c5f67cb](https://github.com/bromigos-org/vector-archive/commit/c5f67cb496585edcc2635558b9a997ad33b667d3))
- VECTOR and the hologram gallery in the app launcher: desktop entries with their icons, and gallery-show (opens, never a toggle) ([d6f66cb](https://github.com/bromigos-org/vector-archive/commit/d6f66cbf7cc7b82e64af5ff74a67dfd3b758123c))
- The worlds' holograms in the gallery, shelf by shelf, each in its world's colours ([39145cc](https://github.com/bromigos-org/vector-archive/commit/39145cc46327fe990faf9c1a829a3937934bd9aa))
- The lab's settings are read-only to him: ~/.config/bromigos/lab.toml (the model planner, the upgrade policy, the catalog bench) ([76a1a50](https://github.com/bromigos-org/vector-archive/commit/76a1a50e1afec7901162f871c2ae8f3b5d5ec27e))
- The operator's emergency switch (bromigos vector off|on, SUPER+CTRL+ESCAPE, the bar, Settings); Changed: the guard's sentinel only audits, it never switches VECTOR off ([988f945](https://github.com/bromigos-org/vector-archive/commit/988f945b58402330addabd247667af69179d8c06))
- VECTOR's own clones and pull requests (work_clone, work_status, work_branch, work_commit, work_push, pr_open, pr_watch, pr_merge, pr_close; bromigos-holo work) as his GitHub account bromigodev; pr_merge never merges a PR that touches the code behind his limits (devflow.LIMITS, CODEOWNERS) ([4f6d14e](https://github.com/bromigos-org/vector-archive/commit/4f6d14e09ad7cd2acfbe967dd844b9047e10a918))

#### Changed

- His homelab making follows the lab's new models: cutouts are Lucida, 3D is Pixal3D (shape only, stood upright), and lab_job_submit's upscale takes an image or a short clip (SeedVR2 7B) ([f235825](https://github.com/bromigos-org/vector-archive/commit/f235825cf70c63b3115c16985d0cdc7901da4e12))
- VECTOR names no one's trading system: a user's own system comes in through plugin hooks, and their real money through vector.toml [real_money] ([6f3e202](https://github.com/bromigos-org/vector-archive/commit/6f3e202737c3ea6c2f1926f029fdd52a11599dc0))

#### Fixed

- The state file is written before VECTOR's scene exists (voices and colour empty until then), not a traceback at startup ([09218bf](https://github.com/bromigos-org/vector-archive/commit/09218bfd037aa0777bf0bb319e8f659f54423423))
- A voice change publishes VECTOR's state at once, so a keyboard dial steps through every voice (it read a stale mode and only ever reached the first and last) ([ee3fbdf](https://github.com/bromigos-org/vector-archive/commit/ee3fbdf12bc88a805059547773431b321a0f0d8d))
- The privacy guard reads a list's lists in a sops file (- - ENC[…]) as encrypted, not as plaintext values ([cb51f48](https://github.com/bromigos-org/vector-archive/commit/cb51f48b9377513e3d3a56e8843edcefc2bd368f))
- The guard's notice says his terminal stays off until you run bromigos-holo shell on, not until he's restarted (a restart leaves it off) ([897ab9e](https://github.com/bromigos-org/vector-archive/commit/897ab9e74b49bf73bbd4a31032a95324f7a31ec0))
- Bromigos-holo stop now stops at once (the launcher dropped "now"); stop and restart [now] return once the daemon has gone, so restart during a turn starts a new one; a started daemon no longer holds the caller's output open; the usage names the real verbs (history, voice by its key) and evals has no timer ([9c05dd4](https://github.com/bromigos-org/vector-archive/commit/9c05dd42db6dd4716be2b976d4f4e6e4027d288d))
- Pr_merge merges by rebase, so his commits land on main authored by bromigodev's noreply address (a squash merge was authored with the account's own email) ([4375763](https://github.com/bromigos-org/vector-archive/commit/437576378bf2b9365c050f03cc94ff193f310e80))
- The privacy guard's sops test uses made-up node names ([1a26563](https://github.com/bromigos-org/vector-archive/commit/1a2656334df76c65bdbf67cd5558eaabf1f47b91))
- Test-plugin-systems.py's child keeps this user's pip packages (CI installs them with --user) ([8cff3a7](https://github.com/bromigos-org/vector-archive/commit/8cff3a7983246e1392cc2a546081ddfc4eb85e38))

#### Docs

- docs: reduced motion in the holograms: what each setting changes, how still frames are drawn, the tests ([49a21e9](https://github.com/bromigos-org/vector-archive/commit/49a21e91846f2e9c7df22ca0c8f7a1806e153f69))
- docs: VECTOR for a newcomer: a task-first README with a console render, and docs/ pages for safety, configuration, tools, holograms, interfaces and development ([9f8b5d7](https://github.com/bromigos-org/vector-archive/commit/9f8b5d77ebf29f3cfcb602ee385194c4d95b528f))
- docs: the emergency switch (where it is, what off does, why it works with VECTOR hung, why only you switch him on, its files) and the guard as an audit log ([f04a3b8](https://github.com/bromigos-org/vector-archive/commit/f04a3b83b55b12f5ec80f57b3e489bd43e1f3277))
- docs: CHANGELOG.md, the technical log release by release (v0.1.0, v0.1.1 from the tags) ([806bab0](https://github.com/bromigos-org/vector-archive/commit/806bab071023af5e21cfb73be5a2c811b3490e78))
- docs: SECURITY.md, issue templates and the brand assets' licence ([db5ce4a](https://github.com/bromigos-org/vector-archive/commit/db5ce4a890180edbb0fd8daa34109747234c76ed))
- docs: his pull requests (safety.md: his clones, his account, what his merge tool never merges and why it's the enforcement; tools.md; development.md: test-devflow.py and the PR checks; README) ([3a51b95](https://github.com/bromigos-org/vector-archive/commit/3a51b9594e8944a595f9df1c408a9b4c193a0b31))
- docs: README: the guard audits his safety code, it doesn't switch him off (#3) ([fadb522](https://github.com/bromigos-org/vector-archive/commit/fadb522a870efa7f11c2ce50d40932ae99c52667))
- docs: propose-a-change: when his terminal refuses a test script for what its text names, he says so and lets CI run it ([67f98a8](https://github.com/bromigos-org/vector-archive/commit/67f98a8a0e3a9716ef8af5d0a7bcc7e502529681))
- docs: the hologram previews rendered again over the empty den with made-up readings (offscreen.py OFF_DEMO=1) ([ef1a550](https://github.com/bromigos-org/vector-archive/commit/ef1a5502091165d36d462f4f9d9259016332e94a))

#### Packaging and CI

- packaging: ship every docs page in /usr/share/doc/bromigos-vector, not only plugins.md ([b80b2dd](https://github.com/bromigos-org/vector-archive/commit/b80b2dd438e9795699d5b8680feee2ed856e4cef))
- packaging: a tag's publish copies bromigos-vector from another channel, signed, instead of building it; release tags only from main ([ac0863a](https://github.com/bromigos-org/vector-archive/commit/ac0863ace01293fdb00c87050091b925e2621758))

## [0.1.1] - 2026-10-08
<!-- release: 0.1.1 -->

Since v0.1.0.

### Core (the bromigos command)

- core: bromigos update starts the OSD when it's installed but not running, and restarts it when stale ([d7e3d77](https://github.com/bromigos-org/bromigOS-archive/commit/d7e3d775d3733de8afc640a21d75923ee98e6072))
- install: the rollback step's pacman doesn't stop to ask under --yes ([23d9d59](https://github.com/bromigos-org/bromigOS-archive/commit/23d9d59ebdf588dbad900e18242a3585cfd5a775))
- cli: bromigos update --check prints the OSD's 'start' (fixes the build after d7e3d77) ([e77713a](https://github.com/bromigos-org/bromigOS-archive/commit/e77713a3ae2f7caa9686777c13f5ff82d443411d))
- core: bromigos ext, extensions from git (manifest, ledger, trust, updates, starters) ([8047425](https://github.com/bromigos-org/bromigOS-archive/commit/804742565c628ebc93cfed162071c974a796a7ce))
- core: a channel switch drops the old channel's sync database ([cdc78af](https://github.com/bromigos-org/bromigOS-archive/commit/cdc78af001f4b43f0e6efe27ba289b3422b8a111))
- core: rollback: GRUB seen without /boot, wheel may list root's snapshots, the overlay hook, an install chroot ([88556a2](https://github.com/bromigos-org/bromigOS-archive/commit/88556a234ecb7814d7f5513420074b4949deb610))
- core: rollback status: a systemd initramfs can't take the overlay hook, so setup isn't asked for it ([6903a3f](https://github.com/bromigos-org/bromigOS-archive/commit/6903a3f5dc604ddff1a9f00babb5f58e589e2209))
- core: rollback setup sees an arch-chroot: its root mount isn't PID 1's ([db950b8](https://github.com/bromigos-org/bromigOS-archive/commit/db950b8b7ba8e6831ee1aafdadae93c7bbc18bd7))

### Desktop

- desktop: the theme switcher asks bromigos ext for catalog themes directly (it's a built-in, not an executable) ([72e3a15](https://github.com/bromigos-org/bromigOS-archive/commit/72e3a15b9ebc658448fbed43b865756463c763a2))

### Boot and the ISO

- iso: GRUB, LUKS2 by default, btrfs with snapper, the stable channel; the install tested end to end ([7b730d9](https://github.com/bromigos-org/bromigOS-archive/commit/7b730d9bbca938afb53799a765b883e6a9ddb825))
- iso: the installer sets up rollback with `bromigos rollback setup`; the harness proves it as the user ([c4ab3be](https://github.com/bromigos-org/bromigOS-archive/commit/c4ab3be9effb5731df919d6792ff9e54a09e3f94))

### Tests and tools

- test/vm: the app bundle's checks run (they sat after the exit) ([d85c321](https://github.com/bromigos-org/bromigOS-archive/commit/d85c321f0382f94d8405b3ff0c201c5bb8491632))
- test/vm: shellcheck: ext_repo is called through check (declare -f) ([d703de2](https://github.com/bromigos-org/bromigOS-archive/commit/d703de29e8192d731bc9d1b37bd4ee8fdbe25873))

### Docs

- docs: extensions (the author's guide), the manual's page, plugins, theming, PLAN ([39603df](https://github.com/bromigos-org/bromigOS-archive/commit/39603dfcea148e0c227b4d3b7c8aab230cd85bac))
- docs: the command reference, key table and package tables are generated, and CI checks them ([91a3448](https://github.com/bromigos-org/bromigOS-archive/commit/91a344857625c26e8eec764105b41efb9a445e24))
- docs: a whole documentation run: the README, docs/ by topic, the manual, the folder READMEs ([5f05a5a](https://github.com/bromigos-org/bromigOS-archive/commit/5f05a5a1cd00629516536c2dee2c54d4c48777b7))
- docs: PLAN: phase 3 is complete; the update -> rollback VM run is done (the ISO's) ([6c3d163](https://github.com/bromigos-org/bromigOS-archive/commit/6c3d1634dd792f5d9da6c2b7139ce20c1c3635f1))
- (withheld by the privacy check) ([c05e6d9](https://github.com/bromigos-org/bromigOS-archive/commit/c05e6d9c28863275ca21dfb6280ea786b1a1dc0c))
- docs: ASSETS: the world art, den and holograms are cleared under their model terms; the ByteDance clips are not ([36a3c48](https://github.com/bromigos-org/bromigOS-archive/commit/36a3c4821e231f20f01397f13846f5e2e6883a9a))

### Packaging and CI

- ci: docs: build the CLI with two jobs and no debug info (the small runner ran out of memory) ([555a28d](https://github.com/bromigos-org/bromigOS-archive/commit/555a28d9114713d35d016efd72f6275ed0376680))
- ci: docs: the command reference's cargo build runs on the package builder with its own cache ([c286208](https://github.com/bromigos-org/bromigOS-archive/commit/c286208246b761592dd370d30df2a2939b2dd1b1))

### VECTOR (bromigos-vector)

#### Added

- His state file names his voices and the colour of the one in use ([afc7592](https://github.com/bromigos-org/vector-archive/commit/afc75921634700644bfe838974b6987bf9187456))

#### Changed

- VECTOR's guard knows extensions: it accepts only what bromigos ext recorded, and he can't install them ([cfa24e2](https://github.com/bromigos-org/vector-archive/commit/cfa24e2f87388272ead7b08780fc0f5b3be76808))

#### Docs

- docs: VECTOR as a product: the README, the guard as it is, the skills index ([8682f23](https://github.com/bromigos-org/vector-archive/commit/8682f23423fd498ef3e8ed0172f8c7d319ddf5b9))
- docs: the guard watches extensions' plugin and homelab links, not skills ([437b771](https://github.com/bromigos-org/vector-archive/commit/437b77160b03ea9152fee43076adbe92455bde61))

#### Packaging and CI

- ci: one packages concurrency group per channel, so a tag's stable publish isn't cancelled by pushes to main ([bbf4da4](https://github.com/bromigos-org/vector-archive/commit/bbf4da48e1710b8d30a61b85752a863b6eed694e))

## [0.1.0] - 2026-10-08
<!-- release: 0.1.0 -->

The first release.

### Added

- BromigOS plan, asset checklist and agent rules ([529eeb2](https://github.com/bromigos-org/bromigOS-archive/commit/529eeb2306fe4c1ce344dc9ae9f2d9b29f5f186d))

### Changed

- Audience is the Bromigos community first; no feature regressions on the operator's desktop ([d1f20dc](https://github.com/bromigos-org/bromigOS-archive/commit/d1f20dccda96932eb0c85be51c574da23700c726))
- PLAN.md and ASSETS.md against the desktop as it is today — an inventory of every piece (VECTOR's brain, memory, voices, read/desk/shell/act/Vault/herdr tools, change tracking, skills, the holograms, the Razer module) split into core and plugin; status line (planning, nothing moved yet); memory, web search and default voice as open decisions; asset rows for the starship, avatar, sound cues, designed caretaker voices, skills and Razer files, with the Brodec cast as a personal plugin; README target rows ([a36354a](https://github.com/bromigos-org/bromigOS-archive/commit/a36354a8d822fd8be533ea72713eef2b921e4878))

### Core (the bromigos command)

- core: Rust core library and bromigos CLI ([0bacbae](https://github.com/bromigos-org/bromigOS-archive/commit/0bacbaea70ecd37fe3dd42045f51ccc207a7faf3))
- core: end quietly on a closed pipe (SIGPIPE default); ci: set PACKAGER ([c0c10ed](https://github.com/bromigos-org/bromigOS-archive/commit/c0c10ed472369515d9ab96cacdd5b705ff333d03))
- core: bromigos profile, who the user is and what VECTOR calls them ([87bb360](https://github.com/bromigos-org/bromigOS-archive/commit/87bb3604c2696b43af48d8c0072923aad17f9614))
- core: profile values edited by hand that break the rules read as absent ([ab63e9f](https://github.com/bromigos-org/bromigOS-archive/commit/ab63e9f85642e507825789c7bafcdc1cb8239449))
- core: bromigos theme list|current|set renders the theme with minijinja and swaps it in atomically ([c05892b](https://github.com/bromigos-org/bromigOS-archive/commit/c05892b4640690b58ca3806b3f2ef1494450b5ea))
- core: theme set brings a world's backgrounds/ and live/ into current/ and tells the live layer ([4262030](https://github.com/bromigos-org/bromigOS-archive/commit/42620308b10f553cbd5bd56bd5619b8b2baeaed0))
- core: bromigos art plans, makes and tracks a world's art through the nolgia SDK ([80c4a6a](https://github.com/bromigos-org/bromigOS-archive/commit/80c4a6aadd87d69144c837569f9c2c635247bb1f))
- core: the nolgia SDK on the system's OpenSSL, so the package builds with makepkg's flags ([9969b24](https://github.com/bromigos-org/bromigOS-archive/commit/9969b24073075014b086217ec781af1a80e41e95))
- core: theme set recolours everything: palette.json, the bar's icons, hooks ([c00ccbd](https://github.com/bromigos-org/bromigOS-archive/commit/c00ccbd639c8f205ef88ae468a644df446be1759))
- core: the worlds test reads a flyby's sprites from its craft ([40bde0e](https://github.com/bromigos-org/bromigOS-archive/commit/40bde0eda914931139b1a75fb9dba29e35665b12))
- core: bromigos vector uses the packaged bromigos-holo (bromigos-vector) when installed ([a0e8f01](https://github.com/bromigos-org/bromigOS-archive/commit/a0e8f01242e7a13cf7d98beba2e22f2d77db4fc6))
- install: install.sh, bromigos install, bromigos setup, and the bromigos meta-package ([2442459](https://github.com/bromigos-org/bromigOS-archive/commit/2442459105e5062c3446243c4b72b0ac7f77971d))
- core: bromigos setup homelab runs bromigos-homelab's detector; with --homelab/--answers FILE the built-in copy ([e57b70d](https://github.com/bromigos-org/bromigOS-archive/commit/e57b70dfd10285e9129973b3ca8af7b88ab00857))
- core: bromigos private, secrets and emblem; the brand's shareable sources in brand/ ([4c7a926](https://github.com/bromigos-org/bromigOS-archive/commit/4c7a9261f47358da8df11085b1070ff92458bf23))
- core: the session tests wait for their fake process to exec (a flaky check() broke a publish) ([6668f44](https://github.com/bromigos-org/bromigOS-archive/commit/6668f44949ed232900f9ba89c8672743efc4bfd4))
- setup: monitors (primary, order, scale, refresh) in the user's hyprland.lua; creation tools (create.toml format 1) ([d17847f](https://github.com/bromigos-org/bromigOS-archive/commit/d17847f8d134c9b9c9d5b45f3809c58af4b54025))
- update: replace the hand-installed theme files bromigos-settings now ships, instead of failing ([0026b20](https://github.com/bromigos-org/bromigOS-archive/commit/0026b2086ce52f844fc9223193f26a4d87c79b51))
- core: bromigos update no longer hangs after restarting a daemon ([9bb349f](https://github.com/bromigos-org/bromigOS-archive/commit/9bb349f3246bc7716a696c5c244faecc351c26b9))
- core: bromigos update restarts VECTOR's voice server too ([1cf3208](https://github.com/bromigos-org/bromigOS-archive/commit/1cf3208681be0381b2e7e90323b3638d7c581973))
- setup: nolgia sign-in without a terminal (--nolgia-token-file / nolgia_token_file) ([3e91596](https://github.com/bromigos-org/bromigOS-archive/commit/3e915960e72e722a487b790c7578b50da38f3c92))
- core: where AI runs: targets.toml (homelab, local, cloud) and bromigos target ([0e80938](https://github.com/bromigos-org/bromigOS-archive/commit/0e80938c0be34def9f9ef8db2a097b2d58d4e2c3))
- migrations: the start page waits for an old user unit to go, then enables the packaged timer ([b8515bd](https://github.com/bromigos-org/bromigOS-archive/commit/b8515bd1973d6646c02262ed1d3812603b73f87c))
- core: theme set and bromigos update restart waybar instead of reloading it ([ede8fb0](https://github.com/bromigos-org/bromigOS-archive/commit/ede8fb05a897210ffbb6cc0b98705864289dc211))
- core: bromigos theme install <git url|dir> and remove; bromigos mute says it on the OSD ([b0aca7c](https://github.com/bromigos-org/bromigOS-archive/commit/b0aca7c5059372d098df5cb28af17d29c1d932d2))
- update: a snapshot around every update and --rollback; channels (stable, rc, edge, dev); the manual ([10788b4](https://github.com/bromigos-org/bromigOS-archive/commit/10788b4d78e85a93c0896df04e50d8d2bd5e09a8))
- core: bromigos channel aligns its channel list ([6d1dd8e](https://github.com/bromigos-org/bromigOS-archive/commit/6d1dd8e5d11ce2c6eddf830930735fb795a3ec45))

### Desktop

- desktop: the desktop's configs ship as defaults (bromigos-desktop); bromigos update with migrations ([a824c16](https://github.com/bromigos-org/bromigOS-archive/commit/a824c1665836c7e7bde3ce9a80e2d788ab158ccf))
- desktop: the hooks, the wallpaper tool and the Wick's den ship; the session's plumbing is declared ([0cb44e1](https://github.com/bromigos-org/bromigOS-archive/commit/0cb44e197906e31e2cfec11a9e1d9929bf5bb1b0))
- settings: bromigos-settings, what exists before a user does ([4545204](https://github.com/bromigos-org/bromigOS-archive/commit/45452046a83ee8c43d73aed155be7fcb5bb1a1c4))
- settings: the login screen is Bromigos's (zz-bromigos.conf, read after sddm's own default.conf) ([9a1491a](https://github.com/bromigos-org/bromigOS-archive/commit/9a1491a38e6e548e6b9fd160991a2328cc56f352))
- desktop, live, widgets: monitors are plug and play ([df61095](https://github.com/bromigos-org/bromigOS-archive/commit/df61095302f2977e44d34803c23fcf26c498e906))
- wallpaper: one swaybg restart at a time (login's apply and monitor.added raced: two per output); test/vm: --heads N, shot NAME [HEAD] ([79e9fc0](https://github.com/bromigos-org/bromigOS-archive/commit/79e9fc0fe7332a86689f06a567fe09afeaa97c49))
- desktop: hotplug, tested: workspaces split in place and fold back; the wallpaper follows unplugs ([693855c](https://github.com/bromigos-org/bromigOS-archive/commit/693855cf9aeae77214e48bb9b41e30fc4e499d8d))
- desktop: the start page ships (bromigos-desktop): a self-contained per-user folder, the lab from bromigos-homelab, links from startpage.toml ([c58b622](https://github.com/bromigos-org/bromigOS-archive/commit/c58b622ca2debef536a6c06f7a74422e448c0857))
- desktop: the lock screens name the packaged emblem hook's path ([c09f19f](https://github.com/bromigos-org/bromigOS-archive/commit/c09f19f3b8f5eef787d614760fb1c8637460756b))
- desktop: the start page's folder can be set in startpage.toml (dir), so an existing browser setup keeps its path ([ae2f9e1](https://github.com/bromigos-org/bromigOS-archive/commit/ae2f9e1ecb7f76a4bae36d563e861b050bcc186f))
- desktop: one mute for the whole desktop (bromigos mute): the theme's sounds and VECTOR's voice together ([84901ef](https://github.com/bromigos-org/bromigOS-archive/commit/84901efdd03ceac365946509dd23539e1062e25a))
- desktop: the bar pip's middle-click is the desktop mute (theme + VECTOR) ([b913e28](https://github.com/bromigos-org/bromigOS-archive/commit/b913e281b92d812fa5e21a391b82852fcccf6d18))
- desktop: the bar pip's middle-click mutes VECTOR alone again; bromigos mute is the keys' and the dial's ([d33ffc3](https://github.com/bromigos-org/bromigOS-archive/commit/d33ffc3af21a47ca6f11be3a312548ee44bdf59d))
- settings: the Bromigos boot splash (a Plymouth theme from the emblem kit) ([891a8e7](https://github.com/bromigos-org/bromigOS-archive/commit/891a8e744d5ee12f7d58fbccfa93de77fed23d82))
- desktop: the bar's VECTOR pip says MUTED, not VOICE MUTED, when the desktop mute is on ([eacb286](https://github.com/bromigos-org/bromigOS-archive/commit/eacb286ae35ee7a6b32b781d260ab09be6d42a25))
- desktop: floating windows go back where they were, per workspace and app (bromigos windows) ([7e8eb45](https://github.com/bromigos-org/bromigOS-archive/commit/7e8eb4506916eca760f44ce70700ce62a04dcd04))
- desktop: the menu (SUPER+SPACE), the theme switcher, web apps, setup menus and the OSD ([917d0c8](https://github.com/bromigos-org/bromigOS-archive/commit/917d0c882bc28f54ae3991e33a91ab5e2df97d3a))
- desktop: a command places itself in the menu (bromigos:menu=, bromigos:prompt=); the switcher lists a catalog's themes ([ab8dca2](https://github.com/bromigos-org/bromigOS-archive/commit/ab8dca2fa864038a62e8589a4a7bfa191ac26731))
- desktop: the start page snapshot copies through a private temporary name ([48d4779](https://github.com/bromigos-org/bromigOS-archive/commit/48d477952dc3c476cf2264553d3f61237b158d02))

### Live layer

- live: worlds -> Wick: the den's glyph rain came up in the last theme's colour ([47c66b2](https://github.com/bromigos-org/bromigOS-archive/commit/47c66b29bff949c5c72b1d84598ad5cd4d6e83f6))
- live: a crowd's per-member art (sprites = [...]) is glow art too: no box around it ([82ff2d9](https://github.com/bromigos-org/bromigOS-archive/commit/82ff2d9f633279ccc01314e09f8a1ba68401b001))
- live: VECTOR from the installed package (bromigos-vector) or the dotfiles' copy, and steps aside without him ([cccf789](https://github.com/bromigos-org/bromigOS-archive/commit/cccf789a56c19475ae2297659382be87943f2e0e))
- live, widgets, wallpaper: the output is this machine's, not a hard-coded DP-1 ([b4e4fcb](https://github.com/bromigos-org/bromigOS-archive/commit/b4e4fcb84fd06f596b12510ac2b9bb6884796c07))
- live: no DP-1 fallback for the activity watcher (the resolved output, or none) ([f1e9767](https://github.com/bromigos-org/bromigOS-archive/commit/f1e976709baa60e089e79ddb1964651fe2611db6))
- live: config.toml layers merge (packaged, then the user's thin file); menus and screenshots in the theme's colours ([2cf0e09](https://github.com/bromigos-org/bromigOS-archive/commit/2cf0e097e2dbdb8873fdc2a235b41b2980e11b86))
- live: screens that aren't 16:9 get the scene cropped to cover them, never stretched ([42d6a66](https://github.com/bromigos-org/bromigOS-archive/commit/42d6a6656ac927c02fda04b3ca415e1e1ad071a5))

### Boot and the ISO

- iso: the bromigOS live and install medium (archiso's releng with bromigOS on top) ([e4fc4a1](https://github.com/bromigos-org/bromigOS-archive/commit/e4fc4a182a03d13143576c7bb7710353a6607129))
- iso: the install is btrfs on LUKS2 by default, Limine boots it, snapper's snapshots in its menu ([c3c85e0](https://github.com/bromigos-org/bromigOS-archive/commit/c3c85e0e8e2a4d185aac39181b17198b881c8d00))
- iso: the installer reads find's limine.conf paths with a while loop (shellcheck SC2044) ([9208d96](https://github.com/bromigos-org/bromigOS-archive/commit/9208d96c15a7f9906b61a60aa15776b33aa25208))
- iso: the offline repository's sign options as archinstall names them (Optional, TrustedOnly) ([c2ddfc1](https://github.com/bromigos-org/bromigOS-archive/commit/c2ddfc1a02612536aa329988e867c24d642703be))
- iso: no second [bromigos] section for pacstrap; the offline copy carries what archinstall straps on its own ([b6a4679](https://github.com/bromigos-org/bromigOS-archive/commit/b6a4679acf307477ac704855be924bd2628af789))

### Widgets

- widgets: a weather panel (Open-Meteo) and a NetworkManager panel, off by default ([5be597c](https://github.com/bromigos-org/bromigOS-archive/commit/5be597c301585b9686e51bb616a52414346c09a7))

### Themes and art

- theme: wick, the first theme, as data; templates for waybar, gtklock, rofi, kitty, dunst, Hyprland, KDE ([756efc4](https://github.com/bromigos-org/bromigOS-archive/commit/756efc4a45450ce5cbff6981a86a1cccdff8b778))
- theme: mire and tidewell, the first worlds, with placeholder art; the world format ([e94125c](https://github.com/bromigos-org/bromigOS-archive/commit/e94125cf0912eb638cf4da9e6c9240fdebcd4c7f))
- theme: tidewell seen from under the surface; mire's keeper clear of the lantern ([4a4c403](https://github.com/bromigos-org/bromigOS-archive/commit/4a4c403fc33a761a55d6763a7c3f09656b2c7533))
- theme: mire and tidewell fitted to the approved comps; Sleeper heads in Mire's foreground; worlds.md mapping ([c68874c](https://github.com/bromigos-org/bromigOS-archive/commit/c68874c25da13f779c97695b7c897738c70b1ceb))
- theme: mire and tidewell describe their art in art.toml, seeded from the first pass ([2afef00](https://github.com/bromigos-org/bromigOS-archive/commit/2afef00af4a01bb5dc176c8b8ec3b9b5137a8f2b))
- theme: mire's Sleepers rise and submerge with their agents; live fireflies; one-shot clips in the format ([9689b30](https://github.com/bromigos-org/bromigOS-archive/commit/9689b30855864f765aff76c3e897133b933c7152))
- theme: mire and tidewell real art: approved comps, layers, actors, loops and Sleeper clips ([3ba639a](https://github.com/bromigos-org/bromigOS-archive/commit/3ba639ab397043f6752a7cd251224c8d1f2f8c79))
- theme: mire and tidewell run on the real art; the placeholders go ([0a92993](https://github.com/bromigos-org/bromigOS-archive/commit/0a929937c8ec097fa0e75a9ccf7cf43af8db880a))
- theme: mire's art log records the hand clips and Hollis's loop as made ([de6cfe8](https://github.com/bromigos-org/bromigOS-archive/commit/de6cfe86b1054795ed336a0c2c1b07c8f3e3632a))
- theme: mire keeps Hollis's loop on the GPU at half size (it is drawn at 204x221) ([28fc415](https://github.com/bromigos-org/bromigOS-archive/commit/28fc41550b88e0c4c054786033b866eeabe33457))
- theme: tidewell: the nets trail behind the trawlers, real silver fish, no moored ship ([3ad0946](https://github.com/bromigos-org/bromigOS-archive/commit/3ad0946f393032d8fb1bbe83fce2b870bae4389a))
- theme: mire and tidewell: craft overhead, now and then, sooner with network traffic ([dbdd549](https://github.com/bromigos-org/bromigOS-archive/commit/dbdd549a700bf0fac679f55f28531aed1d9778c2))
- theme: each world's post has its own emblem (Mire's and Greywater Light's marks) ([fa791c0](https://github.com/bromigos-org/bromigOS-archive/commit/fa791c0beb4fd77cd00f6cd5658939160c8d60c8))
- theme: tidewell: every craft overhead passes behind Greywater Light, sized and hazed as farther off ([f50869f](https://github.com/bromigos-org/bromigOS-archive/commit/f50869ff22e41fc74d9c5eeb8e4059b4c30f0ba1))
- theme: tidewell: the Choir waits under the water and breaches now and then, not every 8 s on top of it ([904d473](https://github.com/bromigos-org/bromigOS-archive/commit/904d473d103c0735eea6c09d50ba02fa5b0c2405))
- theme: mire: rain from the work going on: agents drizzle, the homelab's models rain, CPU pours ([0d5f08f](https://github.com/bromigos-org/bromigOS-archive/commit/0d5f08f4331d707e88c1f2ab461258c4e41b99c2))
- theme: tidewell: its own sea life (lampfry, veilwings, burrs) instead of fish; the painted fish painted out ([38955b1](https://github.com/bromigos-org/bromigOS-archive/commit/38955b19e2ac6cae81a78c7dce65805027513967))
- theme: tidewell: the lampfry spread into three loose shoals, drifting slower ([3750190](https://github.com/bromigos-org/bromigOS-archive/commit/3750190c62923bb198d9667929fbea225cbb6463))
- theme: mire and tidewell: the unlock intercept takes the world's look ([64d9481](https://github.com/bromigos-org/bromigOS-archive/commit/64d9481ca1cb02773f23b218a08bd2300f9ddcaf))
- theme: tidewell: the whole water to the Sliver's flank, resident jellyfish, linebloom ([d13f2a7](https://github.com/bromigos-org/bromigOS-archive/commit/d13f2a779886eee6e7109391e1c4514ec3ff44e6))
- theme: tidewell: the Choir glows: brighter at work, brightest when it needs you, dim when done ([c9c99bd](https://github.com/bromigos-org/bromigOS-archive/commit/c9c99bd1315d7488be2cad3258be41610f97a6b6))
- theme: tidewell: the resident jellyfish in pink, orange, violet, cyan, mint and gold ([80c57eb](https://github.com/bromigos-org/bromigOS-archive/commit/80c57eb45d94e8d57dffe0ed50aaa48efa069852))
- theme: tidewell: linebloom in its own colours: violet, pink, orange, gold and cyan, calmer ([25913ed](https://github.com/bromigos-org/bromigOS-archive/commit/25913ed96db59a29c5aed5d704dbff8d83c25121))
- theme: tidewell: the healthy linebloom bright enough for its colours to read ([0f50f2c](https://github.com/bromigos-org/bromigOS-archive/commit/0f50f2c3ed41cee8350a0e93fc3cb230312e4050))
- theme: tidewell: the linebloom holds steady instead of throbbing ([5f18189](https://github.com/bromigos-org/bromigOS-archive/commit/5f1818935f070000195b90d7f26cf3d8858869b4))
- theme: tidewell: the healthy linebloom's own breathing barely there (±4%) ([739f7f9](https://github.com/bromigos-org/bromigOS-archive/commit/739f7f99e998a216454df5968319ee71c9dc6978))
- theme: tidewell: the resident jellyfish are two-tone: a primary and a contrasting accent ([cb25658](https://github.com/bromigos-org/bromigOS-archive/commit/cb256584973d7e1a6881d79aa2e7acdace62294f))
- theme: tidewell: the rose jellyfish's cyan arms hang down its centre ([0a88ff6](https://github.com/bromigos-org/bromigOS-archive/commit/0a88ff6142609764af46057b6c428c65335a8da2))
- art: a homelab backend: model = "homelab:qwen-image-2.1" runs on the user's ComfyUI for no credits ([f9227aa](https://github.com/bromigos-org/bromigOS-archive/commit/f9227aa9a9bb625d95b36d00fddb60343a1594a7))
- theme: the bar icons' builder (theme/tools/build-icons.py) moves in from the operator's dotfiles ([60f677a](https://github.com/bromigos-org/bromigOS-archive/commit/60f677a67a44140eac4f7e01b4ad8db47eeb40b0))
- art: creation providers (create.toml), local cutout and 3D, bromigos art make ([9f515e9](https://github.com/bromigos-org/bromigOS-archive/commit/9f515e944552ab30aa7f42ee7872f08c2d0e59e3))
- art: a nolgia 3D job has no paid texture pass unless asked; art make --extra KEY=VALUE ([da3a879](https://github.com/bromigos-org/bromigOS-archive/commit/da3a879c9ed5424332018c3e21d0a182eca5638e))
- theme: reaches neovim, btop, tmux, Chromium, Firefox and the OSD; six colour themes from the Drift ([6fa1327](https://github.com/bromigos-org/bromigOS-archive/commit/6fa132746ee6687baae0ebe67f3a48e2d9d9e7e4))
- theme: the OSD's stylesheet is swayosd.css (the shell batch's); the duplicate osd.css template goes ([cee6cfa](https://github.com/bromigos-org/bromigOS-archive/commit/cee6cfac553612c035cc80c771a6e0e6b5e32528))

### Homelab

- homelab: bromigos-homelab: connect any homelab to the desktop (capabilities, adapters, setup, declared panels) ([cd80dc4](https://github.com/bromigos-org/bromigOS-archive/commit/cd80dc4cc188ab978f89a26753b33bfa6d39e49f))
- homelab: the rack hologram ships with bromigos-homelab (shown with a homelab configured) ([bb078ea](https://github.com/bromigos-org/bromigOS-archive/commit/bb078ea34b6e8405098e420c0d926c1f14102665))
- homelab: voice and media capabilities (bromigos-voice and comfyui adapters) ([4cc43c1](https://github.com/bromigos-org/bromigOS-archive/commit/4cc43c10290437c0ea3e39a6d601f5bccfc4c8ad))
- homelab: Proxmox and Netdata adapters (hosts, workloads; metrics, hosts), tested on recorded answers ([42c14b5](https://github.com/bromigos-org/bromigOS-archive/commit/42c14b5f04e3da9bf4c52cd478c376903bdd0d8b))

### Apps

- apps: bromigos-apps, the app bundle: LazyVim, tmux, lazygit, mise, Chromium, Spotify, Signal (1Password built into the repo) ([9a8e1b0](https://github.com/bromigos-org/bromigOS-archive/commit/9a8e1b0f8c2f60a70dc8be4c917b54dd20f9afcd))

### Tests and tools

- test/vm: the CA copied writable (a second up), the SDDM check passes shellcheck ([e8d1894](https://github.com/bromigos-org/bromigOS-archive/commit/e8d18949880754b9922918101ebfbe5d467d6e4d))
- test/vm: --heads N gives N outputs (a virtio GPU each: QEMU leaves a second head of one GPU disconnected without a display client) ([5e6282f](https://github.com/bromigos-org/bromigOS-archive/commit/5e6282fda2ba0821e82edeb5be4e9236707e4603))
- test/vm: the fresh-machine test can install optional packages (BROMIGOS_VM_WITH) and checks the app bundle ([ac09278](https://github.com/bromigos-org/bromigOS-archive/commit/ac09278736e69218d1c7cb0d34df32ccf27d0c77))

### Docs

- docs: the repo is bromigOS ([71fb0d9](https://github.com/bromigos-org/bromigOS-archive/commit/71fb0d971223034520ba6ba7e2a92c01b3cfda78))
- (withheld by the privacy check) ([2f60731](https://github.com/bromigos-org/bromigOS-archive/commit/2f607315cc831c5092defcda56cd4f6c89a293f6))
- docs: decisions: MIT OR Apache-2.0, local-first brain, designed default voice, configurable SearXNG, SQLite memory; licenses added ([87e06e6](https://github.com/bromigos-org/bromigOS-archive/commit/87e06e6bb3ee8a60ec3a395546f29c83e48bd699))
- (withheld by the privacy check) ([a5c1bf6](https://github.com/bromigos-org/bromigOS-archive/commit/a5c1bf64f67fc4099703f2a8f55f4982a1a22300))
- docs: worlds: the view from each post, its keeper, and the real data every inhabitant shows ([59ae2fd](https://github.com/bromigos-org/bromigOS-archive/commit/59ae2fdfaf2b09be55dd11185434fea9bde71a15))
- docs: worlds: Tidewell is mostly underwater, Greywater Light small on the Sliver ([4cc07c1](https://github.com/bromigos-org/bromigOS-archive/commit/4cc07c18234c7d2f426679456480793d635cee3a))
- docs: worlds: Mire centres on the shack, with a crashed gunship and wreckage ([084e3be](https://github.com/bromigos-org/bromigOS-archive/commit/084e3be594ec34f3ffe6532268c9289e14f6e2be))
- docs: PLAN: VECTOR is packaged (bromigos-org/vector, bromigos-vector); what stays in his core ([905ce41](https://github.com/bromigos-org/bromigOS-archive/commit/905ce41565a086e4e0fd2b65d71e27bb6722a71f))
- docs: what bromigOS is about (holograms, homelab integrations, themes, widgets); bromigos-homelab closes phase 1 ([43f5c97](https://github.com/bromigos-org/bromigOS-archive/commit/43f5c97a9f812b6b33e29535de533290d8184806))
- docs: install.md (install.sh, bromigos install and setup, the packages, the VM test); the VM script passes shellcheck ([144305f](https://github.com/bromigos-org/bromigOS-archive/commit/144305f1e3d010102c2ea48f381ad5d98c734af0))
- docs: art: create.toml (format 1): capabilities, provider ids, endpoints and references, workflows, art make ([dd86d0f](https://github.com/bromigos-org/bromigOS-archive/commit/dd86d0f7336c2b88ac3fa7c1df59e0b9980db414))
- docs: monitors are plug and play (desktop.md); setup monitors and create, and the VM run's results (install.md) ([e788e99](https://github.com/bromigos-org/bromigOS-archive/commit/e788e99cf3bf59ad690e72497af03306e4ea85e1))
- docs: PLAN: phase 2's progress (a fresh install works end to end; what's left) ([fd81679](https://github.com/bromigos-org/bromigOS-archive/commit/fd8167945adfb0a754e5451610463fb6921667c3))
- docs: what the fresh-machine VM test needs to run in CI (KVM, ~8 GiB) and why it waits ([63178f3](https://github.com/bromigos-org/bromigOS-archive/commit/63178f3c48a8d4d7f1dfa142d66ceebebd3f339b))
- docs: PLAN: phases 1 and 2 complete (lock screens and live config thin, start page packaged, cover fit, unattended nolgia, Proxmox/Netdata); follow-ups listed ([39a21a2](https://github.com/bromigos-org/bromigOS-archive/commit/39a21a2d6988abc86eb56993091129120ec7f99c))
- (withheld by the privacy check) ([97f218c](https://github.com/bromigos-org/bromigOS-archive/commit/97f218c49279a3d84ecf249e8486799a5f6b3e60))
- docs: the theme's new outputs and colour themes, the weather and connections panels, windows, the app bundle ([4508a54](https://github.com/bromigos-org/bromigOS-archive/commit/4508a54e3a5acc30cb9d489c78a6841901da637b))
- docs: PLAN: the reach batch is done (themes past the desktop, six colour themes, weather and connections, windows, the app bundle) ([c8cd137](https://github.com/bromigos-org/bromigOS-archive/commit/c8cd13729c844ef7c8954af926a6c95f1fa790c8))

### Packaging and CI

- packaging: bromigos-keyring, bromigos-core, publish and setup scripts ([5376b0e](https://github.com/bromigos-org/bromigOS-archive/commit/5376b0ec91c15d8a97ee4bfe624376172eddd618))
- ci: build, sign and publish packages on push to main ([28249ef](https://github.com/bromigos-org/bromigOS-archive/commit/28249ef538f41549d6e862609999318020cb35c8))
- packaging: the live layer and the widgets move into bromigOS (bromigos-live, bromigos-widgets) ([bba3164](https://github.com/bromigos-org/bromigOS-archive/commit/bba31645254aa8f3cada5e7919280bba6b6e8337))
- packaging: CI installs only build-time dependencies (bromigos-live depends on bromigos-core) ([e75d3ee](https://github.com/bromigos-org/bromigOS-archive/commit/e75d3eea2b4953ac233c6f769c08b30b9110a193))
- packaging: bromigos-live and bromigos-widgets make no -debug package ([3b7cb10](https://github.com/bromigos-org/bromigOS-archive/commit/3b7cb10a9502c532d977d039440a9faafa31f372))
- packaging: one publisher at a time across repositories (a lease in the bucket) ([a186b60](https://github.com/bromigos-org/bromigOS-archive/commit/a186b6038c620dd12eec042f6b5169c38cb610b9))
- packaging: Geist Mono, built into bromigOS's repository (ttf-geist-mono) ([73db314](https://github.com/bromigos-org/bromigOS-archive/commit/73db31440260bfb843f1454ee43669cbf3ea13a6))
- packaging: bromigos-settings builds again (gresource is glib2-devel's; Pillow for the cursors) ([488b8d2](https://github.com/bromigos-org/bromigOS-archive/commit/488b8d2c2fc15fcad8c962c55c5ae3de98453eb6))
- ci: install.sh's smoke test; publish on settings/ and install.sh; the fresh-machine VM test ([dfb8a20](https://github.com/bromigos-org/bromigOS-archive/commit/dfb8a2004c74a4d9a88653940dda18646df22877))
- packaging: herdr, built into bromigOS's repository ([a77dcaa](https://github.com/bromigos-org/bromigOS-archive/commit/a77dcaae16cd50918d39cb975cbff55eca8aae31))
- ci: cargo's registry and bromigos-core's target persist in the runners' node cache ([ab0c68d](https://github.com/bromigos-org/bromigOS-archive/commit/ab0c68d7a7980cd0207b23778052a039ccf8cd88))
- ci: iso-check's bash steps run in bash (the runner's default shell is sh), with file_permissions declared as mkarchiso does ([0d90324](https://github.com/bromigos-org/bromigOS-archive/commit/0d9032474e26e60ce1a905b4adf9fc8930143076))
- packaging: bromigos-desktop ships bromigos-windows and starts it at login; bromigos-apps is an option of the meta-package; CI builds on apps/ ([16e99d0](https://github.com/bromigos-org/bromigOS-archive/commit/16e99d04ada9372526cb92958ca7b8c743b73f6f))
- packaging: bromigos-desktop ships bromigos-windows and starts it at login; CI builds on apps/ ([8658815](https://github.com/bromigos-org/bromigOS-archive/commit/8658815e26c30fc0890e93c12230b08d7c9a466a))
- ci: one packages concurrency group per channel, so a tag's stable publish isn't cancelled by pushes to main ([4ae00b5](https://github.com/bromigos-org/bromigOS-archive/commit/4ae00b54673f00122f0ebb23ab2a1f6dbd6a130a))

### VECTOR (bromigos-vector)

#### Added

- Bromigos-vector, VECTOR as a bromigOS package ([95dd61b](https://github.com/bromigos-org/vector-archive/commit/95dd61b1c0d980c3f183d34644a9f6d3204cddc6))
- VECTOR's hologram models ship with him; the tools take a collection (--root) ([b4ce347](https://github.com/bromigos-org/vector-archive/commit/b4ce3478555a3cd605cc41d442cab05ed0578f08))
- VECTOR speaks and listens through the lab first (engine lab), his own GPU only as the fallback ([4b7a3ad](https://github.com/bromigos-org/vector-archive/commit/4b7a3adb7ddf23f8f51bca51f138e951cdbbd953))
- VECTOR makes images, cutouts, 3D meshes and holograms on the homelab, never a paid provider on his own ([a1b448e](https://github.com/bromigos-org/vector-archive/commit/a1b448e87fa2a5b4dd0392e0842aff177cedbe8a))
- VECTOR's voice, hearing, brain and creation follow bromigOS's targets.toml (homelab, local, cloud) ([bb26d64](https://github.com/bromigos-org/vector-archive/commit/bb26d644238d5e07ef3580001b1d5b8cafccb34e))
- VECTOR's input box grows with what you type (up to 8 lines, then scrolls) ([1834fde](https://github.com/bromigos-org/vector-archive/commit/1834fde9bbe1b1bc4eb65c5cb851a21b16172cc3))
- VECTOR's mute takes on|off|toggle|status (for bromigos mute, the desktop's one mute) ([c627475](https://github.com/bromigos-org/vector-archive/commit/c6274751be15868529c751022728125493bd9cec))

#### Changed

- VECTOR from the operator's dotfiles (linux/.config/bromigos/holo at c136274) ([4ef0b1e](https://github.com/bromigos-org/vector-archive/commit/4ef0b1e365463732e8eba7a485ddca8cff86ce36))
- The operator's voice-cast tool (make-refs.py) from the package; it lives in his dotfiles ([b602414](https://github.com/bromigos-org/vector-archive/commit/b6024149d7053d3db8c204435704b044436b7369))
- The homelab read tools out of VECTOR's core into bromigos-homelab's VECTOR plugin ([c11de54](https://github.com/bromigos-org/vector-archive/commit/c11de548a4f254a67ca527f2077c5e07ea7e9938))
- VECTOR keeps his connections to the lab voice alive (a small pool), so a line doesn't pay a TLS handshake ([959b468](https://github.com/bromigos-org/vector-archive/commit/959b468409f499fd7ee58319dc4dcc2b66dd90e3))
- VECTOR's mute tooltip: the pip's middle-click mutes all sound (theme + VECTOR) ([9b7776f](https://github.com/bromigos-org/vector-archive/commit/9b7776f6ebfeb56fe71c4b3cfe4e4d74532362ff))
- VECTOR's mute tooltip: the bar pip mutes him alone; the keys mute all sound ([87d21d7](https://github.com/bromigos-org/vector-archive/commit/87d21d74e6a5b8c534e9e193e446c13e1da7b722))

#### Fixed

- The guard names paths.py and llm.py by path only (common names elsewhere) ([63300f1](https://github.com/bromigos-org/vector-archive/commit/63300f15c2bf87de639a595f2716f525eac9d6a6))
- Bromigos-holo's help lists evals and setup ([40cd472](https://github.com/bromigos-org/vector-archive/commit/40cd4725595045aa91107e9f24184ad5b8f87eba))
- The hyprland-config skill describes bromigos-desktop's layout (defaults in /usr/share, the user's thin hyprland.lua) and the auto-reload rule ([9662820](https://github.com/bromigos-org/vector-archive/commit/966282017f0b49b4b1d719cd07ed69074a199d0a))
- The build loop changes Hyprland's config without tripping its emergency mode ([92342ee](https://github.com/bromigos-org/vector-archive/commit/92342ee321bd321e0e60466c1bd39116a51e6702))
- A reading whose name has a digit (wick.solar2) is known to make-holo and the gallery's source map ([7515bc0](https://github.com/bromigos-org/vector-archive/commit/7515bc0ed71b589accf919c6667baebb4f63b548))
- With the lab voice up, the local cast voice no longer loads onto his GPU ([164e9bf](https://github.com/bromigos-org/vector-archive/commit/164e9bf48a10ae590aa61a153634c0fe31a8cecf))
- The guard's tripwire watches what VECTOR runs, and accepts verified package updates ([521a3b0](https://github.com/bromigos-org/vector-archive/commit/521a3b0e1e0885ff2bda5fe10f8c4159a3b7dfeb))

#### VECTOR

- holo: the hologram's output is bromigOS's primary, not a hard-coded DP-1 ([f381d67](https://github.com/bromigos-org/vector-archive/commit/f381d6724641a0513efd2240b944cca0e83c5429))

#### Tests and tools

- tools/holo: gen3d.py runs on bromigOS's creation providers (bromigos art make model3d.generate) ([49fb85d](https://github.com/bromigos-org/vector-archive/commit/49fb85d5c1f5ad0cbd81725898398a6d75d9f423))

#### Packaging and CI

- packaging: channels: a version tag publishes bromigos-vector to stable (vX.Y.Z) or rc (-rcN); main stays edge ([cf333d4](https://github.com/bromigos-org/vector-archive/commit/cf333d47e6c213d80bebb61c12ff6d9040a6ee64))
