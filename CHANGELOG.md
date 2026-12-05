# Changelog

## [0.7.1](https://github.com/seatrial-sh/seatrial/compare/v0.7.0...v0.7.1) (2026-12-05)


### Bug Fixes

* give the plugin listing its documentation, support, privacy, and terms links ([#100](https://github.com/seatrial-sh/seatrial/issues/100)) ([3416d80](https://github.com/seatrial-sh/seatrial/commit/3416d809aad7223aa4342def14d05ea19139303b))

## [0.7.0](https://github.com/seatrial-sh/seatrial/compare/v0.6.0...v0.7.0) (2026-12-05)


### Features

* add seatrial ci to write the pull request workflow ([#98](https://github.com/seatrial-sh/seatrial/issues/98)) ([9ece090](https://github.com/seatrial-sh/seatrial/commit/9ece090bd79a444e553cd5f8cbe6029029b681b2))
* check a branch's change with one command, `seatrial check` ([#83](https://github.com/seatrial-sh/seatrial/issues/83)) ([7183ed5](https://github.com/seatrial-sh/seatrial/commit/7183ed5f85da5491d0f2149cd5864a9eb2b35363))
* check cases without a model with `seatrial check-case` ([#80](https://github.com/seatrial-sh/seatrial/issues/80)) ([df40e1c](https://github.com/seatrial-sh/seatrial/commit/df40e1c1c3fe6d710304ad53c7f3b68019552cb4))
* draft cases from real commits with `seatrial new-case --from-commit` ([#86](https://github.com/seatrial-sh/seatrial/issues/86)) ([523feed](https://github.com/seatrial-sh/seatrial/commit/523feeddbabcc64496ce7f186d19bc8799895b82))
* estimate the baseline's cost with a pilot before spending the rest ([#85](https://github.com/seatrial-sh/seatrial/issues/85)) ([3bf30ae](https://github.com/seatrial-sh/seatrial/commit/3bf30ae5f5df38387dbf0e3600b4df6b86715b61))
* install seatrial as a Claude Code or Codex plugin ([#96](https://github.com/seatrial-sh/seatrial/issues/96)) ([ef7d4dd](https://github.com/seatrial-sh/seatrial/commit/ef7d4dd73a5ca423ac2d57e44196a30a12effd38))
* match the terminal output to the Sonar design system ([#97](https://github.com/seatrial-sh/seatrial/issues/97)) ([26244aa](https://github.com/seatrial-sh/seatrial/commit/26244aaa7e386fa00b81e33d416b4be02e1726e2))
* open every report with a plain-language headline ([#82](https://github.com/seatrial-sh/seatrial/issues/82)) ([135d2b8](https://github.com/seatrial-sh/seatrial/commit/135d2b8880eed28d7ca59a35a96dfb8dde6c56d6))
* prepare the CLI for the skill rewrite ([#88](https://github.com/seatrial-sh/seatrial/issues/88)) ([1fa2ac8](https://github.com/seatrial-sh/seatrial/commit/1fa2ac8df71452dcc2f1663b0a040589f250b6eb))
* rewrite the seatrial skill around the journey ([#92](https://github.com/seatrial-sh/seatrial/issues/92)) ([5c588ae](https://github.com/seatrial-sh/seatrial/commit/5c588ae21cb201d3e60177b2070ea62562c6dbb4))
* share a run as a README badge or an HTML page ([#87](https://github.com/seatrial-sh/seatrial/issues/87)) ([87474d5](https://github.com/seatrial-sh/seatrial/commit/87474d5cef0cb8a622076e3edf20f6ed0ece7277))
* take stock of the agent setup in `seatrial init` and offer a graded baseline ([#84](https://github.com/seatrial-sh/seatrial/issues/84)) ([28c0606](https://github.com/seatrial-sh/seatrial/commit/28c060600d210fdac5189d44d0059ac82931d9f6))


### Bug Fixes

* **init:** give nested instruction files to arm current only ([#94](https://github.com/seatrial-sh/seatrial/issues/94)) ([081d651](https://github.com/seatrial-sh/seatrial/commit/081d65156d8bc64f3f25fae481c5fe3e08ee46ef))
* keep cli call logs, name hidden failures, and let a $0 cap run free hosts ([#93](https://github.com/seatrial-sh/seatrial/issues/93)) ([0c8c98d](https://github.com/seatrial-sh/seatrial/commit/0c8c98dbcb8e6afd9ee7adcfa6eb2e320615c41b))
* keep no-skill trials and runs valid under real agent behavior ([#89](https://github.com/seatrial-sh/seatrial/issues/89)) ([ee2b071](https://github.com/seatrial-sh/seatrial/commit/ee2b071b1e8da03bde211975f9f87abc54c964b2))


### Documentation

* rewrite README as a product page and migrate to seatrial-sh ([#95](https://github.com/seatrial-sh/seatrial/issues/95)) ([149aa6d](https://github.com/seatrial-sh/seatrial/commit/149aa6d7e9b32ddc2c82e919de6572a837bee2a0))

## [0.6.0](https://github.com/seatrial-sh/seatrial/compare/v0.5.0...v0.6.0) (2026-12-01)


### Features

* add runnable examples per use case and `init --example` ([#75](https://github.com/seatrial-sh/seatrial/issues/75)) ([097b2d1](https://github.com/seatrial-sh/seatrial/commit/097b2d1f235dcf1924f401ec8f1cc23bc54cab26))
* attach MCP servers to an arm with `mcp` in seatrial.toml ([#71](https://github.com/seatrial-sh/seatrial/issues/71)) ([0cbe4f3](https://github.com/seatrial-sh/seatrial/commit/0cbe4f34fe0e672c7070c24a588edf23f8cb3b9d))
* compare two models on the same setup ([#72](https://github.com/seatrial-sh/seatrial/issues/72)) ([f18677d](https://github.com/seatrial-sh/seatrial/commit/f18677d75855b9af03f04e4b5a7a440d1e904ef8))
* define compare arms as named setups in seatrial.toml ([#67](https://github.com/seatrial-sh/seatrial/issues/67)) ([454f477](https://github.com/seatrial-sh/seatrial/commit/454f4775735e11cb353928d7f2896b05f28ac3f3))
* flag drift in seatrial trend and keep its summary readable at scale ([#74](https://github.com/seatrial-sh/seatrial/issues/74)) ([1338e7d](https://github.com/seatrial-sh/seatrial/commit/1338e7df1b94e42e06ad12db7482a1ea427b7e9b))
* mount project instruction files in an arm ([#73](https://github.com/seatrial-sh/seatrial/issues/73)) ([d96829f](https://github.com/seatrial-sh/seatrial/commit/d96829fdad9ac64fd5878006c15a743559b7aab8))
* publish the CI workflow as a GitHub Marketplace action ([#69](https://github.com/seatrial-sh/seatrial/issues/69)) ([9c5fa8f](https://github.com/seatrial-sh/seatrial/commit/9c5fa8fbab63f9627d3cd7488a5b787aced23717))


### Bug Fixes

* **doctor:** say user Claude skills cannot load in trials ([#70](https://github.com/seatrial-sh/seatrial/issues/70)) ([5d9082f](https://github.com/seatrial-sh/seatrial/commit/5d9082f499dff2392dd9f46c9c5885a93f98bddd))
* let `seatrial init` set up a project without skills ([#79](https://github.com/seatrial-sh/seatrial/issues/79)) ([e5bf244](https://github.com/seatrial-sh/seatrial/commit/e5bf24450e4a9971686deee3769542d755e19670))


### Documentation

* position seatrial for agent setups, not only skills ([#77](https://github.com/seatrial-sh/seatrial/issues/77)) ([3fd9480](https://github.com/seatrial-sh/seatrial/commit/3fd948022db8824af3dfedfaacf51a2be2d7aaf8))

## [0.5.0](https://github.com/seatrial-sh/seatrial/compare/v0.4.0...v0.5.0) (2026-11-27)


### Features

* keep results across runs and show them with seatrial trend ([#52](https://github.com/seatrial-sh/seatrial/issues/52)) ([fe09b70](https://github.com/seatrial-sh/seatrial/commit/fe09b706988de531e1013fc0d810fb6a4c22fb01))
* measure each case's noise floor with an A/A run ([#51](https://github.com/seatrial-sh/seatrial/issues/51)) ([e769070](https://github.com/seatrial-sh/seatrial/commit/e7690707c6421ed7b96315f3ef87c3375fa74aa7))
* pool a verdict per skill across its cases ([#53](https://github.com/seatrial-sh/seatrial/issues/53)) ([c806ebe](https://github.com/seatrial-sh/seatrial/commit/c806ebe6d6e88fd99d35882272215de40a43b7a6))


### Bug Fixes

* evaluate the seatrial skill in CI and stop counting harmless Git files as changes ([#58](https://github.com/seatrial-sh/seatrial/issues/58)) ([1e8099d](https://github.com/seatrial-sh/seatrial/commit/1e8099d8788cab9e8faf782c0500241b6a217d85))
* **skill:** plan compare runs and ask for a budget before trials ([#59](https://github.com/seatrial-sh/seatrial/issues/59)) ([46129a5](https://github.com/seatrial-sh/seatrial/commit/46129a5ecc808ad4cc20edb136d998d3592ca89f))


### Documentation

* add the end-to-end workflow and close gaps after recent features ([#56](https://github.com/seatrial-sh/seatrial/issues/56)) ([0da8ecb](https://github.com/seatrial-sh/seatrial/commit/0da8ecb6f9d21d57ea580b91a208e318ac95b555))
* keep the nightly base-ref example out of release-please version bumps ([#57](https://github.com/seatrial-sh/seatrial/issues/57)) ([60ab9f3](https://github.com/seatrial-sh/seatrial/commit/60ab9f3b4653c2824b01acf1a2f1bf92705922e5))

## [0.4.0](https://github.com/seatrial-sh/seatrial/compare/v0.3.0...v0.4.0) (2026-11-25)


### Features

* compare cost between arms and report effect sizes ([#49](https://github.com/seatrial-sh/seatrial/issues/49)) ([162138d](https://github.com/seatrial-sh/seatrial/commit/162138d05bc292db10ca5c42f9331d4511a65f67))
* correct verdicts for multiple comparisons across cases ([#45](https://github.com/seatrial-sh/seatrial/issues/45)) ([6aabf5d](https://github.com/seatrial-sh/seatrial/commit/6aabf5dd599d72a1a7a3ef8654ae983bdd80b90c))
* record tool calls and add trajectory grading helpers ([#38](https://github.com/seatrial-sh/seatrial/issues/38)) ([b4ca33f](https://github.com/seatrial-sh/seatrial/commit/b4ca33f45680d2a9df74201d122264fd4182a13a))
* run trials sequentially and stop when the verdict is clear ([#46](https://github.com/seatrial-sh/seatrial/issues/46)) ([e410d3b](https://github.com/seatrial-sh/seatrial/commit/e410d3b6e8ad0c16c18ffcf53481720213498923))
* select cases from changed files with --changed REF ([#43](https://github.com/seatrial-sh/seatrial/issues/43)) ([466699b](https://github.com/seatrial-sh/seatrial/commit/466699b059c410fe1755ed31657e77e112ed2c47))
* serve stub MCP tools from a case ([#50](https://github.com/seatrial-sh/seatrial/issues/50)) ([93c65fb](https://github.com/seatrial-sh/seatrial/commit/93c65fb664b93582773622bb09f200cf375e6270))
* ship a reusable GitHub workflow for pull request and nightly runs ([#48](https://github.com/seatrial-sh/seatrial/issues/48)) ([ecaf944](https://github.com/seatrial-sh/seatrial/commit/ecaf944b8c9b170ae200bf7129b936144b5531f2))
* show Wilson intervals, a combined verdict reading, and --format comment ([#44](https://github.com/seatrial-sh/seatrial/issues/44)) ([7fa3fd3](https://github.com/seatrial-sh/seatrial/commit/7fa3fd3aec82262a30be91160b78c2f58cda1f2b))

## [0.3.0](https://github.com/seatrial-sh/seatrial/compare/v0.2.0...v0.3.0) (2026-11-23)


### Features

* compare a skill against running without it ([#16](https://github.com/seatrial-sh/seatrial/issues/16)) ([867b430](https://github.com/seatrial-sh/seatrial/commit/867b430ffa475a4326a6f9bfa04270b12f597daf))
* test whether the agent picks up a skill on its own ([#17](https://github.com/seatrial-sh/seatrial/issues/17)) ([ab520e7](https://github.com/seatrial-sh/seatrial/commit/ab520e73d3b0db440a7078194890a6c9b3ad2541))


### Bug Fixes

* record the skill an explicit Claude prompt invokes ([#24](https://github.com/seatrial-sh/seatrial/issues/24)) ([ab9bf0b](https://github.com/seatrial-sh/seatrial/commit/ab9bf0b8342595997416f9f792ede8de821244d5))
* stop the plan when a case cannot load ([#23](https://github.com/seatrial-sh/seatrial/issues/23)) ([749017a](https://github.com/seatrial-sh/seatrial/commit/749017a02757a73e9c6b806071bb425ead5a795f))

## [0.2.0](https://github.com/seatrial-sh/seatrial/compare/v0.1.0...v0.2.0) (2026-11-22)


### Features

* hold cases out of tuning with holdout = true ([#14](https://github.com/seatrial-sh/seatrial/issues/14)) ([4bbc7ec](https://github.com/seatrial-sh/seatrial/commit/4bbc7ecc8e3a0ce4e5b34649b4dfcc747e7ad07c))

## 0.1.0 (2026-11-21)


### Features

* add seatrial package, docs, and CI ([8fef77a](https://github.com/seatrial-sh/seatrial/commit/8fef77a279e988c353eea93e5c6cade4df1eb3ab))
