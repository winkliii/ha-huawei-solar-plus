# Changelog

## 0.1.0 (2027-01-01)

First release of Huawei Solar Plus, based on wlcrs/huawei_solar 2.4.0b1
(library `huawei-solar==3.3.0b2`).

- New domain `huawei_solar_plus`: can be installed next to the original.
- Switch-over: takes over the entities of a disabled original entry with the
  same entity IDs; restores entity IDs of an already deleted original entry;
  copies device areas; repair notice with what was taken over / is stale.
- Refuses to connect while the original integration is enabled for the same
  device (no double Modbus polling); the config flow aborts too.
- SCharger: connector (SmartAcGun) found automatically at charger unit + 1;
  new Vehicle connected / Charging binary sensors, Charging session energy,
  external meter, main breaker capacity (read-only), connector rated power,
  minimum surplus start power, current when meter is lost, consumption priority.
- Inverter settings held by the EMMA stay visible read-only (2.4.0b1 hid them)
  with a clear error on write, plus a "Settings held by EMMA" diagnostic sensor.
- Romanian and English translations for everything new.
