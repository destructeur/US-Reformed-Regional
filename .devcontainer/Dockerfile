FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates fonts-freefont-ttf libcairo2 libxkbcommon0 make xkb-data \
        gcc-mingw-w64-x86-64 gcc-mingw-w64-i686 wixl msitools \
    && apt-get clean
USER vscode
