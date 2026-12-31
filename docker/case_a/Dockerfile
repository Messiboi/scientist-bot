# ==============================================================================
# PROPOSAL ONLY — UNBUILT, UNAPPROVED — DO NOT BUILD WITHOUT BUILD AUTHORIZATION
# Case A Isolated R 4.5.0 Runtime (Apple Silicon linux/arm64)
#
# IMPORTANT PROVENANCE NOTE:
# - Metadata compatibility (346/346 constraints, 118/118 HEAD binary headers,
#   14/14 apt packages resolvable) does NOT prove image build, installation,
#   shared-library linking, or package loading succeeds.
# - The FROM digest below pins the UPSTREAM BASE IMAGE only.
# - Final execution approval MUST bind the FINAL BUILT RUNTIME IMAGE ID
#   (sha256:<64-hex>), NEVER this upstream base digest.
# - Neither the author's R script nor any dataset is copied into this image.
# - No secrets, tokens, or host credentials are used or mounted.
# ==============================================================================

FROM --platform=linux/arm64 rocker/r-ver:4.5.0@sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9

LABEL org.opencontainers.image.title="scientist-bot-case-a-r-runtime" \
      org.opencontainers.image.description="Unapproved proposal runtime for PLOS ONE 10.1371/journal.pone.0353489 (R 4.5.0, PPM 2026-01-29, Ubuntu 20260129T000000Z)" \
      org.scientist_bot.base_image_digest="sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9" \
      org.scientist_bot.ppm_snapshot="2026-01-29" \
      org.scientist_bot.ubuntu_snapshot="20260129T000000Z"

# Configure Ubuntu 24.04 Noble Deb822 Snapshot (official two-stanza Snapshot: form)
RUN rm -f /etc/apt/sources.list /etc/apt/sources.list.d/ubuntu.sources && \
    printf '%s\n' \
      'Types: deb' \
      'URIs: http://archive.ubuntu.com/ubuntu' \
      'Suites: noble noble-updates noble-backports' \
      'Components: main universe' \
      'Architectures: arm64' \
      'Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg' \
      'Snapshot: 20260129T000000Z' \
      '' \
      'Types: deb' \
      'URIs: http://security.ubuntu.com/ubuntu' \
      'Suites: noble-security' \
      'Components: main universe' \
      'Architectures: arm64' \
      'Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg' \
      'Snapshot: 20260129T000000Z' \
      > /etc/apt/sources.list.d/ubuntu-snapshot.sources

# Install verified Ubuntu Noble ARM64 OS libraries (prefer libfreetype-dev and libtiff-dev)
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      gfortran \
      pkg-config \
      libicu-dev \
      libcurl4-openssl-dev \
      libssl-dev \
      libxml2-dev \
      libfontconfig1-dev \
      libfreetype-dev \
      libharfbuzz-dev \
      libfribidi-dev \
      libpng-dev \
      libtiff-dev \
      libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

# Build-time ONLY: copy the hash-locked 118-package PPM canonical metadata manifest
# (NO author R script, NO dataset, NO credentials enter any image layer)
COPY docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json /opt/scientist-bot/ppm_binary_manifest.json

# Install the 10 direct Case A packages (and hard dependencies only; Suggests excluded).
# PPM strategy (reconciled in M4D.10):
# - Effective R repo URL: https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5
# - On Linux, install.packages() requests /src/contrib/<pkg>_<ver>.tar.gz (type="source");
#   with the HTTPUserAgent below, PPM dynamically routes requests to precompiled
#   4.5-noble-arm64 binaries (118/118 HTTP HEAD probes returned X-Package-Type: binary).
# - Conservative safety: because ZERO .tar.gz bodies have been downloaded/extracted yet,
#   binary archive delivery is NOT conclusively verified until build time. Therefore
#   build-essential, gfortran, pkg-config, and all -dev headers are retained so any
#   source-fallback package can compile cleanly during the authorized build.
RUN Rscript --vanilla -e ' \
  options( \
    repos = c(PPM = "https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5"), \
    HTTPUserAgent = sprintf("R/%s R (%s %s %s %s)", getRversion(), getRversion(), R.version$platform, R.version$arch, R.version$os) \
  ); \
  pkgs <- c("broom", "forcats", "fs", "glmnet", "glue", "pROC", "patchwork", "rsample", "tidyverse", "yardstick"); \
  install.packages(pkgs, dependencies = c("Depends", "Imports", "LinkingTo"), Ncpus = 2L); \
  missing <- setdiff(pkgs, rownames(installed.packages())); \
  if (length(missing) > 0) stop("Failed to install: ", paste(missing, collapse = ", ")); \
  matrix_ver <- as.character(packageVersion("Matrix")); \
  if (utils::compareVersion(matrix_ver, "1.0-6") < 0) stop("Bundled Matrix < 1.0-6: ", matrix_ver); \
  writeLines(matrix_ver, "/opt/scientist-bot/matrix_version.txt"); \
  for (p in pkgs) suppressPackageStartupMessages(library(p, character.only = TRUE)); \
  writeLines(capture.output(sessionInfo()), "/opt/scientist-bot/sessionInfo.txt"); \
  ip <- installed.packages()[, c("Package", "Version", "Priority", "License", "Built")]; \
  write.csv(ip, "/opt/scientist-bot/installed_packages.csv", row.names = FALSE); \
  ' && chmod -R a+rX /usr/local/lib/R/site-library /opt/scientist-bot

# Unprivileged non-root runtime user; compatible with --read-only and --network none
USER 65534:65534
ENV HOME=/tmp \
    R_LIBS_USER=/usr/local/lib/R/site-library
WORKDIR /workspace
CMD ["Rscript", "--version"]
