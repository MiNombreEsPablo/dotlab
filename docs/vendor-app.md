# What the vendor's phone app sends

The printer maker recommends **4Barcode** (Android package `com.xinye.barcode4`, v3.2.0, Google Play). Captured on a
Pixel 7a (Android 17) on 2026-11-28 with the Bluetooth HCI snoop log; one print job decoded. The APK is not in this repo.

## The app

- React Native (Hermes bytecode in `assets/index.android.bundle`) over a Java print layer, `net.posprinter` (the
  Xprinter/Gprinter SDK: `addBitmapForTscOrCpcl`, `addBitmapForESC`, `addBitmapForPos76`). The UI offers TSPL, CPCL and
  ESC modes ("Label mode - CPCL command") and a print-density setting.
- Connects with `PosPrinterDev$BluetoothPort` and the SPP UUID `00001101-0000-1000-8000-00805F9B34FB`: **classic
  Bluetooth serial (RFCOMM), not BLE**, the same route as our Web Serial path.

## The job it sent (50x30 mm label, blank except for a border, density 7)

```
DENSITY 7
DIRECTION 1
GAP 2.0 mm,0.0 mm
SIZE 50.0 mm,30.0 mm
SET TEAR ON
SET PEEL OFF
CLS
BITMAP 0,0,400,240,3,<1918 bytes>
PRINT 1
```

Written in 100-byte chunks with no pause (all 2.9 kB in about 0.1 s).

- **No `REFERENCE`, `OFFSET`, `SET CUTTER` or `SPEED`.** `docs/vendor-driver.md` lists those as suspects for the
  continuous-paper "Label error"; the phone app does without them. `SET TEAR ON` and `SET PEEL OFF` are the lines we
  don't send that it does. (Not yet captured on continuous paper.)
- **`BITMAP ...,3,` is a compressed mode.** Width is in *dots* (400), not bytes. The data is run-length coded:
  - byte >= 0x80: a run of `(b & 0x3f)` dots, colour = bit 6 (1 = black);
  - byte < 0x80: 7 literal dots, bits 6..0 (bit 6 first, 1 = black).

  Decoded to exactly 400x240 = 96000 dots and the picture was the border. 1918 bytes against 12000 raw (~6x less).
  The printer accepted it, so the firmware supports it; we send plain mode 0 today. Untested by us.
- **Status polling.** `10 04 01` (DLE EOT 1) about every 0.6 s for the whole session. Reply `01` idle; `03` once right
  after `PRINT` (busy), then `01`. At connect there is also a `10 04 0e` answered `02`. We use `ESC !?` (see AGENTS.md).

## How to capture again

1. Developer options > *Enable Bluetooth HCI snoop log* = **Enabled** (not "Enabled Filtered": that drops the payloads;
   `settings put secure bluetooth_hci_log 1` gives the filtered one). Toggle Bluetooth, print from the app.
2. `adb bugreport out/`, then take `FS/data/misc/bluetooth/logs/btsnoop_hci.log` from the zip.
3. btsnoop records (24-byte big-endian header: orig len, incl len, flags, drops, timestamp); keep HCI ACL (type 2),
   reassemble L2CAP per connection handle and direction, take the channel carrying RFCOMM, strip the RFCOMM UIH header
   (address, control `0xEF`, 1- or 2-byte length) and concatenate the data. No Wireshark needed.
4. Turn the logging back off afterwards.

## Ideas, not done

- Offer the RLE bitmap as a faster path (test on the printer first).
- Try `SET TEAR ON` / `SET PEEL OFF` on continuous paper, and capture 4Barcode printing on it.
