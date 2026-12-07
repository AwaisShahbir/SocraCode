# SocraCode Multi-Language Isolated Execution Sandbox
FROM python:3.11-slim

# Install C++ (g++) and Java (openjdk headless) toolchains without extra recommends
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ default-jdk-headless \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged runner user
RUN useradd -m -s /bin/bash sandbox_user

# Create workspace directory with limited permissions
WORKDIR /sandbox/work
RUN mkdir -p /sandbox/work && chown -R sandbox_user:sandbox_user /sandbox

USER sandbox_user
