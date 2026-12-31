# ==============================================================================
# PROPOSAL ONLY — DO NOT BUILD OR RUN WITHOUT EXPLICIT HUMAN APPROVAL
# Case A Isolated R 4.5.0 Runtime (Apple Silicon linux/arm64)
# ==============================================================================
# TODO (after human approval to inspect registry):
#   Replace <PINNED_ARM64_SHA256_DIGEST> with the verified manifest digest from:
#     docker buildx imagetools inspect rocker/r-ver:4.5.0
#
# FROM --platform=linux/arm64 rocker/r-ver:4.5.0@sha256:<PINNED_ARM64_SHA256_DIGEST>

FROM --platform=linux/arm64 rocker/r-ver:4.5.0

# Record build-time metadata cleanly. All system dependencies required by tidyverse/fs/pROC:
RUN apt-get update && apt-get install -y --no-install-recommends \
      libcurl4-openssl-dev \
      libssl-dev \
      libxml2-dev \
      libfontconfig1-dev \
      libfreetype6-dev \
      libharfbuzz-dev \
      libfribidi-dev \
      libpng-dev \
      libtiff5-dev \
      libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

# NOTE: Package versions are UNRESOLVED in primary sources (no author renv.lock).
# After human review, pin exact versions from a dated CRAN snapshot during build
# (never during offline experiment execution) and emit sessionInfo.txt.
#
# Required packages (from R Script.R:L24-L43):
#   tidyverse, glmnet, pROC, rsample, yardstick, broom, fs, glue, forcats, patchwork

USER 65534:65534
WORKDIR /workspace
CMD ["Rscript", "--version"]
