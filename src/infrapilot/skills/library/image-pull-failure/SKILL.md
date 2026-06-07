---
name: image-pull-failure
description: A workload cannot start because its image cannot be pulled (ImagePullBackOff / ErrImagePull / wrong tag).
when_to_use: Use when a pod is stuck in ImagePullBackOff/ErrImagePull, or a container references an image/tag that doesn't exist.
triggers:
  - imagepullbackoff
  - errimagepull
  - image pull
  - cannot pull
  - can't pull
  - pull image
  - manifest unknown
  - bad tag
  - not found image
---

## Goal
Confirm the workload is failing to obtain its image and identify why.

## Evidence to gather (in order)
1. `inspect_workload` — read `reason` (`ImagePullBackOff`/`ErrImagePull`) and the exact `image` reference (name + tag).
2. `get_recent_events` — pull failures surface as events with messages like `manifest unknown`, `not found`, `unauthorized`, or `repository does not exist`. Quote the message.
3. (Docker) `list_images` — check whether the referenced tag actually exists locally / is what was intended.

## How to interpret
- `manifest unknown` / `not found` → the **tag is wrong or doesn't exist** (typo, never pushed, deleted).
- `unauthorized` / `pull access denied` → a **registry auth / private-image** problem (missing or wrong pull secret).
- A correct image that still won't pull → a registry-reachability/network issue.

## How to report
State the precise cause (wrong tag vs auth vs registry reachability), quoting the `image` reference and the event message as evidence. Recommend the corresponding fix (correct the tag, add/repair the pull secret, or restore registry access) — labeled as a recommendation. Note confidence.
