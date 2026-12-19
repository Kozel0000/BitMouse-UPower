# ATK BitMouse Battery Monitor for Linux and UPower

Download the Debian, RPM, or Arch Linux package from the releases page and install it with your distribution's package manager. Then enable the service:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now atk-battery.service
```

Check the logs and UPower:

```sh
journalctl -u atk-battery.service -b
upower -e
upower -i /org/freedesktop/UPower/devices/DEVICE_PATH
```

Default settings:

- Battery polling interval: 600 seconds (`--interval`)
- Device scan interval: 5 seconds (`--scan-interval`)
- Timeout per HID query: 2 seconds (`--timeout`)
- After a failed read, retry every 10 seconds, or at the polling interval if it is shorter.

To change the settings, run:

```sh
sudo systemctl edit atk-battery.service
```

Enter the following, adjusting the values in seconds as needed:

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/python3 /usr/local/lib/atk-battery/atk_battery.py --interval 600 --scan-interval 5 --timeout 2
```

Devices supported in theory

| PID | Name |
| --- | --- |
| `1154` | ATK ZERO |
| `1155` | Wireless mouse 8k dongle-L1 |
| `11db` | ATK A9 Pro Max 2.0 NK |
| `11dc` | NK mouse 8K NANO dongle |
| `1211` | ATK A9 Ultimate 3.0 |
| `1213` | VXE V3 NK |
| `1214` | VXE V3 PRO NK |
| `1215` | VXE V3 Plus |
| `1216` | NK mouse NANO dongle |
| `1222` | ATK A9 SE NK |
| `1223` | ATK A9 2.0 NK |
| `1224` | ATK A9 Plus NK |
| `123a` | ATK Ghost Ultimate |
| `124c` | VXE R1 NK |
| `124d` | VXE R1 S NK |
| `124f` | Wireless mouse 8k dongle-L0 |
| `1251` | ATK A9 Mini + |
| `1263` | ATK A9 Plus NK |
| `1264` | ATK A9 Pro Max 2.0 NK |
| `1268` | ATK A9 Mini |
| `127b` | VXE V3 PRO Max |
| `1287` | ATK A9 Ultimate + |
| `1288` | ATK A9 Air + |
| `128f` | ATK A9 ULTRA MAX 2.0 |
| `1290` | Wireless mouse 8k dongle-M1 |
| `1291` | Wireless mouse 8k NANO dongle-M1 |
| `1299` | ATK X1 SE Nearlink |
| `129a` | VXE R1 PRO MAX 2.0 NK |
| `129e` | ATK ZERO + |
| `12a3` | Mouse |
| `12af` | Wireless mouse 8k NANO dongle-L |
| `12b1` | VXE R2 SE NK |
| `12cd` | Wireless mouse 8k NANO dongle-M1 |
| `12ce` | ATK PHANTOM ULTIMATE |
| `12d0` | ATK A9 NB ULTRA |
| `12d1` | Wireless mouse -8K TOWER dongle |
| `12d2` | VXE V3 NK |
| `12d8` | Mouse |
| `12d9` | ATK X1 ULTIMATE 2.0+ |
| `12dc` | VXE R1 SE+ |
| `12de` | ATK X1 Ultra Max 2.0 + Tri-Mode |
| `12e1` | Mouse |
| `12e3` | ATK U2 Plus NK |
| `12ea` | Wireless mouse 8k dongle-G |
| `12ec` | ATK X1 Air+ |
| `12f1` | ATK A9 Ultimate + |
| `12f5` | Wireless mouse 8k dongle-M1 |
| `1300` | ATK A9 Plus NK |
| `1301` | ATK A9 Pro Max 2.0 NK |
| `1302` | Wireless mouse 8k dongle-O |
| `1304` | ATK F1 V3 ULTIMATE+ |
| `1305` | ATK A9 3.0 NK |
| `1306` | VXE V3 PRO NK |
| `1307` | ATK F1 V3 ULTRA MAX |
| `1308` | ATK F1 V3 ULTIMATE+ |
| `130b` | Mouse |
| `130e` | ATK X1 SE NK |
| `130f` | ATK A9 SE 3.0 NK |
| `1310` | VXE R1 S NK |
| `1311` | VXE R1 NK |
| `1312` | ATK PHANTOM ULTIMATE |
| `1314` | ATK A9 Ultimate |
| `1315` | Wireless mouse 8k NANO dongle-M1 |
| `1324` | Mouse |
| `1325` | Mouse |
| `1326` | Mouse |
| `1331` | ATK ZERO + GENGAR EDITION |
| `1332` | Wireless mouse 8k dongle-G |
| `1337` | ATK A9 Plus 3.0 NK |
| `1338` | ATK A9 Pro Max 3.0 NK |
| `133c` | Mouse |
| `133d` | Mouse |
| `133e` | Wireless mouse 8k NANO dongle-A1 |
| `133f` | NK mouse NANO dongle |
| `1343` | ATK A9 Air |
| `1344` | ATK F1 V3 ULTIMATE |
| `1345` | ATK F1 V3 ULTIMATE+ |
| `1346` | Wireless mouse 8k dongle-M2 |
| `1347` | Wireless mouse 8k NANO dongle-M1 |
| `1348` | Wireless mouse 8k NANO dongle-M1 |
| `134b` | Wireless mouse 8k dongle |
| `134c` | Mouse |
| `134d` | ATK A9 SE 3.0 NK |
| `134e` | ATK A9 3.0 NK |
| `134f` | ATK A9 Plus 3.0 NK |
| `1350` | ATK A9 Pro Max 3.0 NK |
| `1357` | Mouse |
| `135a` | Mouse |
| `135b` | VXE R1 S NK |
| `135c` | VXE R1 NK |
| `135d` | VXE V3 NK |
| `135e` | VXE V3 Pro NK |
| `1366` | VXE V3 Silent NK |
| `1367` | VXE V3 Pro Silent NK |
| `1368` | VXE R1 SE+ |
| `1369` | Mouse |
| `1371` | Mouse |
| `1372` | ATK Flux 9 |
| `1374` | Mouse |
| `1375` | Wireless mouse 8k dongle-O |
| `1376` | ATK X1 V3 SE NK |
| `137e` | ATK PHANTOM ULTIMATE |
| `137f` | Mouse |
| `1383` | VXE V3 Silent NK |
| `1384` | VXE V3 Pro Tact NK |
| `1385` | Mouse |
| `1387` | ATK Flux 9 EX |
