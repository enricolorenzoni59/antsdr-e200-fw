# SPDX-License-Identifier: MIT
# Tap the packed FIFO write strobe and the DMAC transfer-active flag.
ad_connect axi_ad9361_adc_dma/e200_dma_status axi_ad9361/e200_dma_status
