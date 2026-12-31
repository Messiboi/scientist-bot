# Isolated Docker Execution Design — Case A (R 4.5.0, ARM64)

> **PROPOSAL ONLY — IMAGE NOT PULLED, NOT BUILT, NO CONTAINER EXECUTED IN MILESTONE 4D**

## 1. Host Environment Baseline (Measured)
- **Hardware:** Apple Silicon `arm64`, `10` CPU cores, `16 GiB` RAM, `32 GiB` free disk
- **Docker:** `29.8.2` (`Docker Desktop` on macOS)
- **Local R / Rscript:** Not installed

## 2. Base Image & Pinning Strategy
- **Candidate image:** `rocker/r-ver:4.5.0` (multi-platform image supporting `linux/arm64`)
- **Pinning rule:** `DockerIsolatedBackend` **rejects floating tags** (`:4.5.0`, `:latest`) and requires an immutable `@sha256:<64-hex>` digest.
- **Current status:** Digest **not yet resolved or pinned** (no image pull performed in Milestone 4D). After human approval, run `docker buildx imagetools inspect rocker/r-ver:4.5.0` to record the exact `linux/arm64` manifest digest before pinning `docker/case_a/Dockerfile` and `docker/case_a/runtime_manifest.json`.
- **Reproducibility:** Build-time package installation (using a dated Posit Package Manager / CRAN snapshot aligned with the paper's submission period, clearly documented as a *reproduction environment*) must be separated completely from offline execution, emitting `installed_packages.json` and `sessionInfo.txt` during build verification.

## 3. Non-Bypassable Hardening Controls (`DockerIsolatedBackend`)

| Control | Flag / Mechanism | Rationale |
| --- | --- | --- |
| Non-root user | `--user 65534:65534` | Drops root UID inside container |
| Read-only rootfs | `--read-only` | Prevents tampering with R libraries or binaries |
| No network | `--network none` | Blocks data exfiltration & runtime `install.packages()` |
| Drop capabilities | `--cap-drop ALL` | Removes Linux kernel capabilities |
| Privilege lock | `--security-opt no-new-privileges:true` | Prevents setuid/execve privilege escalation |
| Ephemeral container | `--rm` + timeout `docker rm -f` | Guarantees cleanup on success, error, or timeout |
| Resource limits | `--cpus 2 --memory 4096m --memory-swap 4096m --pids-limit 128` | Prevents CPU/RAM/fork-bomb exhaustion |
| Isolated temp | `--tmpfs /tmp:rw,noexec,nosuid,size=256m` | Limits scratch writes; blocks executing from `/tmp` |
| Mount isolation | **Snapshot-only** clean `snapshots/<id>/workspace:/workspace:ro`, `script:ro`, `data:ro`, declared `inputs/:ro`, `artifacts/:rw` — original repository directory is **never mounted** | Blocks indirect loading of unapproved/modified repo files |
| Env scrubbing | `env={}` to subprocess; only `HOME=/tmp` & `R_LIBS_USER` inside | Zero host secrets, tokens, or API keys forwarded |
| No Docker socket | Never mounted | Prevents container breakout to host daemon |
| No arbitrary flags | `extra_docker_flags` rejected; args starting with `-` rejected | Eliminates flag injection |
| Approval & hash gate | Acyclic 13-point chain: `hash_execution_manifest`, `hash_scientific_approval_packet`, `approval_packet_sha256`, `approved_image_digest`, 3/3 decisions, `target_frozen=True`, zero blockers, structured `DatasetComparisonReport` verification, and single-write read-only `ExecutionInputSnapshot` mounted `:ro` | Blocks stale packets, substituted datasets, altered snapshots, and mismatched manifests |

> **Integrity & permission limits:** Hashes detect accidental or unauthorized changes to records; they are **not** cryptographic signatures or authenticated human identities. Snapshot permissions (`0o400`/`0o500`) prevent accidental writes only — they do not defend against a privileged host attacker or same-user `chmod`.

## 4. macOS Docker Desktop Isolation Limitations (Honest Risk Statement)
- Docker Desktop on macOS runs containers inside a **shared Linux VM** (Apple Virtualization framework / Hypervisor); all containers share that VM kernel and are **not** equivalent to hardware-virtualized microVMs (e.g., Firecracker/Kata).
- Shared host-directory bind mounts (`virtiofs`/`osxfs`) bridge macOS APFS semantics with Linux permissions (`65534:65534` ownership quirks on `:rw` mounts must be checked explicitly before the first real run).
- Therefore, **Docker alone does not guarantee complete security**. It must be paired with static inspection, offline `--network none`, read-only source/data mounts, hash verification, and explicit human approval.

## 5. Proposed Files (Unbuilt)
- [docker/case_a/Dockerfile](file:///Users/messi_boi/Projects/scientist-bot/docker/case_a/Dockerfile) — proposed recipe with explicit placeholder digest
- [docker/case_a/runtime_manifest.json](file:///Users/messi_boi/Projects/scientist-bot/docker/case_a/runtime_manifest.json) — machine-readable spec (`"image_digest_pinned": false`, `"approved": false`)
