# The SocraCode server. Student programs do not run in here: each one gets a container of its own (see sandbox/).
FROM docker:29-cli AS docker

FROM python:3.13-slim
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /app
COPY requirements.txt .
# The processor-only version of PyTorch. The normal one brings several gigabytes for graphics cards.
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY app app
# Number 1000 is also the account inside the sandbox.
RUN useradd --uid 1000 socracode && mkdir /data && chown socracode /data
USER socracode
# One thread for the maths libraries: the model is small, and each thread would reserve memory.
ENV PYTHONUNBUFFERED=1 SOCRA_DB_PATH=/data/socracode.db OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
# One process: running programs and rate limits are kept in its memory.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
