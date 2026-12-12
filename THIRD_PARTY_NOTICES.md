# Third party notices

This repository does not bundle the OpenMausBot application. It ships patches and tools that are applied to a pinned checkout of the upstream source on your own computer. This file credits that work. It is a notice, not a license for the original code in this repository.

## OpenMausBot

* Source: https://github.com/milind-soni/OpenMausBot
* Pinned revision: `551b3a887f8fca2b2302af36e27132512177d92e` (upstream 0.1.199), set in `Native/Prepare.py`.
* License: Apache License 2.0 for everything outside its `enterprise/` folder. Copyright 2026 Milind Soni and OpenMausBot contributors. The upstream `LICENSE`, `NOTICE` and `LICENSING.md` are fetched with the source, and setup stops if any of them is missing.
* What this repository holds from it: the unified diff files in `Native/` (`*.patch`) contain context lines and small excerpts of upstream source so that they apply. Those excerpts keep their upstream copyright and stay under the Apache License 2.0. The preparation tool also contains short anchor strings from upstream files that it searches for and replaces.
* The upstream `enterprise/` folder is source available under a separate license and is not part of the open source edition. The setup tool removes it from the working checkout, and this repository contains none of it.
* Upstream `NOTICE` credits further components, including T3 Code (MIT License, Copyright 2026 T3 Tools Inc.). Read it in the checkout that setup creates, together with `third_party/` and the lock file, before building or distributing anything.
* Trademarks: the OpenMausBot and MausBot names and the mascot are trademarks of Supamaus Software Private Limited. The Apache License does not grant trademark rights. Core Bot uses its own name and its own pentagon artwork in `Native/Branding/`. This project is not published or endorsed by the OpenMausBot project, and a built desktop package should not be distributed before its remaining upstream marks, installer identifiers and update paths are reviewed.

## Tencent WeKnora and DeepSeek Harness

`Upstream/Prepare_Weknora_Patch.py` prepares a proposed fix to the DeepSeek Harness WeKnora plugin client in https://github.com/Tencent/WeKnora, pinned to revision `3e7749a8d9082336adf0e532393f3f806937426f`. See `Upstream/WEKNORA_CONTRIBUTION.md`. That code belongs to its authors and keeps its own license. GitHub does not identify a single license for the WeKnora repository, so read its license files directly before reusing anything from it.

## Dependencies

`Native/pnpm-lock.secured.yaml` is a lock file for the upstream dependency tree with the security overrides described in `Native/SECURITY_OVERRIDES.md`. Every package in it keeps its own license. The Python runtime in this repository uses the standard library and `aiohttp`, which is installed separately and is not included.

## Original code

No license is granted for the original code in this repository. It is published for reading and review, and all rights are reserved by the owner.
