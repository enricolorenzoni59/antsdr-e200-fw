# Flash the SD image and choose the RX mode

The E200 image carries two FIT configurations:

| Configuration | Device tree | Channels |
| --- | --- | --- |
| single RX (default) | `adi,ad9364` | RX1 I/Q, TX1 I/Q |
| dual RX | `adi,ad9363a` + `adi,2rx-2tx-mode-enable` | RX1/RX2 I/Q, TX1/TX2 I/Q |

The choice is a file on the FAT partition, `/e200.cfg`:

```text
e200_2r2t=0     # single RX
# e200_2r2t=1   # dual RX
```

`uEnv.txt` loads it with `env import -t` and boots `config@1` or `config@2`.
Changing the mode needs only editing this file and rebooting: no reflash, no
different image, no runtime driver switch.

## Flashing

`scripts/flash/e200-flash.py` writes the image, verifies the readback and sets
`e200.cfg`:

```sh
sudo python3 e200-flash.py \
    --image e200-sd.img.xz \
    --target /dev/sdc \
    --configuration 2r2t
```

- `--target` must be the whole disk (`/dev/sdc`, `/dev/disk4`), not a partition.
- The tool refuses the running system disk, partitions, and non-removable
  media unless `--force` is given.
- It verifies `e200-sd.img.xz.sha256` when present, writes with `fsync`, reads
  the image back and compares SHA256, then writes `e200.cfg`.
- `--dry-run` checks the image and target and prints the plan.
- `--yes` skips the `WRITE` confirmation.

Linux and macOS are supported. On macOS the raw device (`/dev/rdiskN`) is used
for writing. Windows users can flash with balenaEtcher and edit `e200.cfg` on
the `E200BOOT` volume.

## Changing the mode later

Edit `e200.cfg` on the FAT partition and reboot:

```sh
# Linux
sudo mount /dev/sdc1 /mnt
sudo sed -i 's/^e200_2r2t=.*/e200_2r2t=1/' /mnt/e200.cfg
sync && sudo umount /mnt
```

On macOS the `E200BOOT` volume is mounted automatically.

## Tradeoffs

| | single RX (1R1T) | dual RX (2R2T) |
| --- | --- | --- |
| IIO channels | 2 RX / 2 TX | 4 RX / 4 TX |
| Data per sample | 4 bytes | 8 bytes when both RX stream |
| AD9361 power/heat | lower | higher, both paths active |
| TX2 | off | active, `tx_amp_en` is tied high |
| Runtime switch | no | no |

There is no sysfs or libiio command to change the mode at runtime. The driver
reads it once at probe and the IIO channel layout is fixed when the device is
registered; even disabling RX2 scan elements only saves DMA/network traffic,
not chip power.
