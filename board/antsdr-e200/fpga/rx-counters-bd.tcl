# SPDX-License-Identifier: MIT
# Tap the packed FIFO write strobe and the DMAC transfer-active flag.
ad_connect axi_ad9361_adc_dma/e200_dma_status axi_ad9361/e200_dma_status

set impl [get_runs impl_1]
set_property STEPS.PHYS_OPT_DESIGN.ARGS.DIRECTIVE AggressiveExplore $impl
set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED true $impl
set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.ARGS.DIRECTIVE AggressiveExplore $impl
