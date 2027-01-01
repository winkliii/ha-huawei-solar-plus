# Huawei Solar Plus

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub release](https://img.shields.io/github/release/winkliii/ha-huawei-solar-plus.svg)](https://github.com/winkliii/ha-huawei-solar-plus/releases/)

Integrare Home Assistant pentru instalațiile Huawei (invertor SUN2000, baterii LUNA2000,
EMMA, SDongle, SmartLogger, contor, optimizatoare, **stație de încărcare SCharger**) prin Modbus,
local, fără cloud.

Este o **bifurcație (fork) a integrării [Huawei Solar](https://github.com/wlcrs/huawei_solar)**
scrisă de **wlcrs (Thijs W.)** — tot meritul pentru partea de bază îi aparține. Huawei Solar Plus
are tot ce are originalul (versiunea 2.4.0b1) și în plus:

| Ce | Detalii |
|---|---|
| **Stația de încărcare (SCharger)** | Conectorul (SmartAcGun) e găsit singur la „unitatea stației + 1” — fără el existau doar ~12 entități. Senzori noi: *Mașină conectată*, *Se încarcă*, *Energie sesiune de încărcare* (kWh de la conectarea mașinii), contor extern, siguranța principală (doar citire), putere nominală conector, putere minimă de pornire din surplus. Setări noi: *Curent la pierderea contorului*, *Prioritate consum*. Plus cele din original: mod de lucru (rapid / surplus PV), curent maxim, comutare mono / trifazat, încuietoare conector, putere maximă din rețea, prag de surplus PV, putere dinamică. |
| **EMMA respectat** | Setările invertorului pe care le controlează EMMA **nu mai dispar** (în 2.4.0b1 dispăreau): rămân vizibile, **doar citire** (atribut `controlled_by: EMMA`), iar scrierea dă un mesaj clar. Senzorul *Setări controlate de EMMA* le listează. |
| **Mutare fără pierderi** | Preia entitățile integrării originale cu **aceleași entity_id** (istoric, statistici, panouri, automatizări rămân). Vezi mai jos. |
| **Fără citire dublă** | Nu se conectează cât timp integrarea originală e activă pentru același dispozitiv (invertorul / SDongle / EMMA acceptă puține conexiuni Modbus). |
| Din 2.4.0b1 | Diagnostic, SOC țintă la încărcare / descărcare forțată, alarme, senzorul „charging wait reason” reparat, numele comutatorului de pornire (`switch.inverter_none` avea nume gol). |

Setările periculoase (grid code, putere reactivă, AFCI, resetare din fabrică) **nu** sunt expuse.

## Instalare (HACS)

1. HACS → ⋮ → *Custom repositories* → `https://github.com/winkliii/ha-huawei-solar-plus`, tip *Integration*.
2. Instalează **Huawei Solar Plus**, repornește Home Assistant.
3. Setări → Dispozitive și servicii → *Adaugă integrare* → **Huawei Solar Plus**.

## Trecerea de la integrarea originală Huawei Solar

> Nu le ține pe amândouă active: ar citi același dispozitiv în același timp.

1. Setări → Dispozitive și servicii → **Huawei Solar** → ⋮ → **Dezactivează** (NU șterge încă).
2. Instalează Huawei Solar Plus (HACS), repornește HA, adaug-o cu aceeași adresă IP / port / ID-uri.
3. La pornire preia toate entitățile vechi cu **aceleași entity_id**, nume, zone. O notificare în
   *Reparații* spune câte a preluat și care nu mai există.
4. Verifică panourile, apoi șterge integrarea veche (dezactivată).
5. Serviciile se numesc acum `huawei_solar_plus.*` (ex. `huawei_solar_plus.forcible_charge_soc`) —
   schimbă-le în automatizări, dacă le folosești.

Dacă ai șters deja integrarea veche, Huawei Solar Plus încearcă să redea entităților ID-urile vechi
(cât timp Home Assistant le mai ține minte, ~30 de zile).

## Switching from the original Huawei Solar (English)

Disable (don't delete) the original *Huawei Solar* config entry, install and add *Huawei Solar Plus*
with the same connection settings. Its entities are taken over with the same entity IDs (history,
statistics, dashboards and automations keep working). Then delete the disabled original entry.
Services are now `huawei_solar_plus.*`.

## Documentație

Conectare, frecvența citirii, depanare: vezi [README-ul original](docs-upstream-README.md) și
[wiki-ul proiectului original](https://github.com/wlcrs/huawei_solar/wiki) — se aplică la fel
(înlocuiește `huawei_solar` cu `huawei_solar_plus` în numele serviciilor și al logger-ului).

## Licență și autori

- Copyright © 2021–2026 wlcrs (Thijs W.) și contribuitorii [Huawei Solar](https://github.com/wlcrs/huawei_solar).
- Modificările Huawei Solar Plus: © 2027 winkliii.
- Licență: **GNU AGPL v3** ([LICENSE](LICENSE)), ca originalul. Codul sursă complet e în acest repo.
- Folosește biblioteca [`huawei-solar`](https://pypi.org/project/huawei-solar/) (instalată din PyPI,
  nu copiată), așa că reparațiile bibliotecii ajung și aici.
- Actualizări din original: `scripts/sync-upstream.sh <tag>` (vezi comentariile din script).

Nu e un produs Huawei și nu e afiliat Huawei.
