# syntax=docker/dockerfile:1
#
# The `asymille` application as an image: Asymille's engine and page, Node, and
# the runtime that serves it on a HAPS.
#
#   docker build -f application/Dockerfile \
#       --build-context asymille=/path/to/a/checkout/of/asymille \
#       --build-arg ASYMILLE_COMMIT=$(git -C /path/to/a/checkout/of/asymille rev-parse HEAD) \
#       -t asymille-application .
#
#   IMAGE=$(docker inspect -f '{{.Id}}' asymille-application)        # what a job's record will name
#   docker run --rm -e HAPS_PASSWORD -e ASYMILLE_IMAGE=$IMAGE asymille-application \
#       --ebservice https://…/api/v1 --ebuffer https://…/api/v1 --username maintainer --workdir /runs
#
# Built and tested on 2026-12-13 (DESIGN.md §8): tests/test_image.py serves the
# application FROM THE IMAGE on a local HAPS and submits a job with the agent's
# own tools.
#
# Asymille comes from a build context, not a clone: the image then needs no
# access to its repository, and holds exactly the commit you named.
#
# Behind a proxy that intercepts TLS, give its certificate for the time of the
# build, and nothing of it stays in the image:
#       --secret id=ca,src=/path/to/ca-bundle.crt

# By digest: a tag can move, a digest cannot. python:3.12-slim as of 2026-12-13.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Node lays the figures out (the page's own plot.js); Liberation Sans has the
# metrics of Arial and Helvetica, which the journal presets ask for.
RUN apt-get update && apt-get install -y --no-install-recommends nodejs fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# The engine's libraries, the HAPS runtime, and execution-kit for its archive
# rules — from its tagged archive, so that the image needs no git. What was
# installed is written down: a digest says THAT an image is the same, this file
# says what is in it.
RUN --mount=type=secret,id=ca,required=false \
    if [ -s /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi \
    && pip install --no-cache-dir "numpy>=1.26" "scipy>=1.11" "lmfit>=1.3" "matplotlib>=3.8" "pillow>=10" \
       "haps-client>=0.5,<0.6" "haps-runtime-executor>=0.5,<0.6" \
       "execution-kit @ https://github.com/SciBlocks/execution-kit/archive/refs/tags/v0.2.0.tar.gz" \
    && mkdir -p /opt/application && pip freeze > /opt/application/installed.txt

# The engine and the page's scripts: nothing else of the checkout is read.
COPY --from=asymille asymille /opt/asymille/asymille
COPY --from=asymille page/js /opt/asymille/page/js
COPY application/asymille_job.py application/page.js application/runtime.py /opt/application/

ARG ASYMILLE_COMMIT=unknown
ENV ASYMILLE_HOME=/opt/asymille ASYMILLE_COMMIT=${ASYMILLE_COMMIT} PYTHONDONTWRITEBYTECODE=1

RUN useradd --create-home runner && mkdir /runs && chown runner /runs
USER runner
ENTRYPOINT ["python", "/opt/application/runtime.py"]
