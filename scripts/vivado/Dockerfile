# Vivado ML Standard 2023.2 for building the E200 FPGA bitstream (issue #64).
# Built by scripts/vivado/build-image.sh on the build machine only. The image contains
# AMD software under the AMD EULA: never push it to a registry.
#
# Stage "base" is also used by build-image.sh to run the interactive installer steps
# (AMD login token, install configuration) in a known environment.

FROM ubuntu:22.04 AS base
ENV DEBIAN_FRONTEND=noninteractive LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates locales git make python3 xz-utils unzip file \
        libtinfo5 libncurses5 libx11-6 libxext6 libxrender1 libxtst6 libxi6 \
        libfreetype6 fontconfig libglib2.0-0 libgtk2.0-0 \
    && locale-gen en_US.UTF-8 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS vivado
ARG VIVADO_VERSION=2023.2
# The extracted web installer and the install configuration come from the build
# context and are only bind-mounted; the AMD token is a BuildKit secret. None of
# them ends up in an image layer.
RUN --mount=type=bind,source=installer,target=/installer \
    --mount=type=bind,source=install_config.txt,target=/config/install_config.txt \
    --mount=type=secret,id=xilinx_token,target=/root/.Xilinx/wi_authentication_key \
    /installer/xsetup --agree XilinxEULA,3rdPartyEULA --batch Install --config /config/install_config.txt \
    && rm -rf /tools/Xilinx/.xinstall /tmp/*
ENV PATH=/tools/Xilinx/Vivado/${VIVADO_VERSION}/bin:${PATH}
RUN vivado -version | head -1
WORKDIR /work
