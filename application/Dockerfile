# The `asymille` application as an image: Asymille's engine and page, Node, and
# the runtime that serves it on a HAPS.
#
# NOT BUILT YET. Written beside the runtime it packages; the machine the pack
# was made on had no Docker daemon. What WAS run is the same runtime from a
# virtual environment, against a local HAPS (tests/test_application.py). Build
# it, run the tests against it, and put its digest in --image before publishing:
# the digest is what makes a job's record say which code ran.
#
#   docker build -f application/Dockerfile \
#       --build-context asymille=/path/to/a/checkout/of/asymille \
#       --build-arg ASYMILLE_COMMIT=$(git -C /path/to/a/checkout/of/asymille rev-parse HEAD) \
#       -t asymille-application .
#
#   docker run --rm -e HAPS_PASSWORD asymille-application \
#       --ebservice https://…/api/v1 --ebuffer https://…/api/v1 --username maintainer \
#       --workdir /runs --image "<this image's digest>"
#
# Asymille comes from a build context, not a clone: the image then needs no
# access to its repository, and holds exactly the commit you named.
FROM python:3.12-slim

# Node lays the figures out (the page's own plot.js); Liberation Sans has the
# metrics of Arial and Helvetica, which the journal presets ask for.
RUN apt-get update && apt-get install -y --no-install-recommends nodejs fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "numpy>=1.26" "scipy>=1.11" "lmfit>=1.3" "matplotlib>=3.8" "pillow>=10" \
    "haps-client>=0.5,<0.6" "haps-runtime-executor>=0.5,<0.6" \
    "execution-kit @ git+https://github.com/SciBlocks/execution-kit.git@v0.2.0"

# The engine and the page's scripts: nothing else of the checkout is read.
COPY --from=asymille asymille /opt/asymille/asymille
COPY --from=asymille page/js /opt/asymille/page/js
COPY application/asymille_job.py application/page.js application/runtime.py /opt/application/

ARG ASYMILLE_COMMIT=unknown
ENV ASYMILLE_HOME=/opt/asymille ASYMILLE_COMMIT=${ASYMILLE_COMMIT} PYTHONDONTWRITEBYTECODE=1

RUN useradd --create-home runner && mkdir /runs && chown runner /runs
USER runner
ENTRYPOINT ["python", "/opt/application/runtime.py"]
