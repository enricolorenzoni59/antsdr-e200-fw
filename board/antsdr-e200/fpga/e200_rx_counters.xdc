# SPDX-License-Identifier: MIT
# The requester waits for the acknowledgement through two synchronizer
# stages before consuming the bundled snapshot. Bound the data bus delay
# independently of the phase of the ADC and 100 MHz processor clocks.
set rx_hold [get_cells -hier -filter {IS_SEQUENTIAL && NAME =~ *i_e200_rx_counters/adc_hold_reg*}]
set rx_snapshot [get_cells -hier -filter {IS_SEQUENTIAL && NAME =~ *i_e200_rx_counters/cpu_snapshot_reg*}]
set_max_delay -datapath_only 8.000 -from $rx_hold -to $rx_snapshot

# Only the first stage samples the asynchronous request or acknowledgement.
set rx_request_sync [get_cells -hier -regexp {.*i_e200_rx_counters/adc_request_sync_reg\[0\]}]
set rx_ack_sync [get_cells -hier -regexp {.*i_e200_rx_counters/cpu_ack_sync_reg\[0\]}]
set_false_path -to $rx_request_sync
set_false_path -to $rx_ack_sync
