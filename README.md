# Huawei Solar Plus

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![GitHub release](https://img.shields.io/github/release/winkliii/ha-huawei-solar-plus.svg)](https://github.com/winkliii/ha-huawei-solar-plus/releases/)

Integrare Home Assistant pentru instalațiile Huawei (invertor SUN2000, baterii LUNA2000,
EMMA, SDongle, SmartLogger, contor, optimizatoare, **stație de încărcare SCharger**) prin Modbus,
local, fără cloud.

Pornește de la integrarea **[Huawei Solar](https://github.com/wlcrs/huawei_solar)**
scrisă de **wlcrs (Thijs W.)** — tot meritul pentru partea de bază îi aparține. Huawei Solar Plus
are tot ce are originalul (versiunea 2.4.0b1) și în plus:

| Ce | Detalii |
|---|---|
| **Stația de încărcare (SCharger)** | Conectorul (SmartAcGun) e găsit singur la „unitatea stației + 1” — fără el existau doar ~12 entități. Senzori noi: *Mașină conectată*, *Se încarcă*, *Energie sesiune de încărcare* (kWh de la conectarea mașinii), contor extern, siguranța principală (doar citire), putere nominală conector, putere minimă de pornire din surplus. Setări noi: *Curent la pierderea contorului*, *Prioritate consum*. Plus cele din original: mod de lucru (rapid / surplus PV), curent maxim, comutare mono / trifazat, încuietoare conector, putere maximă din rețea, prag de surplus PV, putere dinamică. |
| **EMMA respectat** | Setările invertorului pe care le controlează EMMA **nu mai dispar** (în 2.4.0b1 dispăreau): rămân vizibile, **doar citire** (atribut `controlled_by: EMMA`), iar scrierea dă un mesaj clar. Senzorul *Setări controlate de EMMA* le listează. |
| **Mutare fără pierderi** | Preia entitățile integrării originale cu **aceleași entity_id** (istoric, statistici, panouri, automatizări rămân). Vezi mai jos. |
| **Fără citire dublă** | Nu se conectează cât timp integrarea originală e activă pentru același dispozitiv (invertorul / SDongle / EMMA acceptă puține conexiuni Modbus). |
| Din 2.4.0b1 | Diagnostic, SOC țintă la încărcare / descărcare forțată, alarme, senzorul „charging wait reason” reparat, numele comutatorului de pornire (`switch.inverter_none` avea nume gol). |

### Putere reactivă (Q, cos φ, curba Q-U)

Ajută la scăderea tensiunii în rețea (invertorul nu mai reduce puterea din cauza supratensiunii).

- **Implicit doar citire:** setarea de factor de putere (cos φ fix), compensarea Q/S, modelul curbei Q-U
  și pragurile ei, timpii de ajustare, modul de control, grid code (doar afișare, dezactivat implicit).
  Puterea reactivă și factorul de putere actuale erau deja senzori.
- **Scrierea** doar după ce pornești în *Configurează* (opțiunile integrării) bifa
  **„Permite modificarea puterii reactive”** (oprită implicit). Operatorul de rețea (de ex. DEER) și
  regulile ANRE pot cere valori anume — folosește doar valori acceptate de operator.
- **EMMA:** invertorul spune singur dacă EMMA deține factorul de putere / Q/S; atunci rămân doar citire.
  EMMA nu are registre Modbus proprii pentru putere reactivă, deci nu se poate scrie „prin EMMA”.
- După o scriere valoarea e citită înapoi; dacă ceva (de ex. EMMA) o schimbă, apare în *Reparații*
  „Setare de putere reactivă suprascrisă” și **nu** se rescrie automat (fără luptă cu EMMA, fără uzura memoriei).
- Punctele curbelor (cos φ(P), PF-U, Q-P, punctele Q-U) nu sunt încă definite în biblioteca `huawei-solar`.

**Grid code, AFCI și resetarea din fabrică nu sunt disponibile în nicio formă** (nici entitate, nici serviciu).

## Pagina „Fotovoltaic”

La instalare, integrarea adaugă singură în bara laterală pagina **Fotovoltaic**, cu carduri în stil modern:
**Azi** (produs, consum, cumpărat / trimis în rețea, baterie, autoconsum), **Putere acum** (panouri, baterie,
rețea, casă), **Invertor** (stare, șiruri PV, tensiune, temperatură, putere maximă de încărcare a bateriei) și
**Stație de încărcare** (dacă există; setările sunt restrânse sub „Setări stație”). Entitățile se găsesc singure
după tipul lor, deci merge oricum s-ar numi entitățile la tine, fără să configurezi nimic. Se ascunde din
opțiunile integrării („Arată pagina Fotovoltaic în bara laterală”).

**Cardul Acoperiș pe tabloul tău:** adaugă un card manual cu `type: custom:huawei-solar-plus-roof-card`.

**Cardul Acoperiș** desenează clădirile în 3D: fiecare față de acoperiș (din prognoza inclusă sau din Dynamic
Battery) e pusă pe latura casei după orientarea ei, iar fiecare panou e desenat după optimizatorul lui (șirul și
locul în șir) și colorat după puterea pe care o dă acum; panoul mult sub vecinii din șir e încercuit cu roșu.
Cu butonul **✎ Clădiri** (doar administratorii) adaugi o clădire nouă, alegi pe ce clădire e fiecare față, pe ce
față e fiecare șir de optimizatoare și câte panouri fără optimizator are fiecare față. La instalare integrarea
întreabă dacă toate panourile au optimizator (se poate schimba din opțiuni).

**Pe harta din satelit:** în editorul cardului Acoperiș marchezi fiecare față cu panouri (3 apăsări pe poză) și
numărul de panouri; poza e ortofoto ANCPI în România sau Esri. Detecția folosește apoi direcțiile de pe hartă.

**Orientarea din istoric:** integrarea citește istoricul optimizatoarelor din Home Assistant (ultimul an; vremea din arhiva Open-Meteo, iar dacă arhiva nu răspunde, ultimele 90 de zile) și se reface singură în fiecare zi la apus, cu producția zilei
și află orientarea și înclinarea fiecărui șir, cu precizia ei, fără să aștepte zile senine noi. Vremea acelor zile
vine de la Open-Meteo (gratuit, fără cont).

## Stația de încărcare și SDongle

Stația de încărcare Huawei (SCharger) se vede prin Modbus **doar printr-un EMMA**: cu EMMA integrarea găsește
singură stația, cu date și control (mod de lucru, curent maxim, încărcare din surplus PV). Cu doar SDongle /
invertor, Huawei nu expune stația prin Modbus — rămâne în aplicația FusionSolar; integrarea te anunță la instalare.
Înainte de instalare pornește Modbus TCP pe SDongle / EMMA: FusionSolar → Dispozitive → SDongle sau EMMA →
Setări → Modbus TCP → „Activat (nerestricționat)”.

## Prognoza de producție

- **Ai deja o prognoză** (Dynamic Battery, Solcast, Forecast.Solar sau Open-Meteo Solar Forecast): la instalare
  integrarea îți spune că nu e nevoie de altă prognoză, iar pagina Fotovoltaic o folosește pe a ta.
- **Nu ai niciuna:** pornește singură **prognoza inclusă** — aceeași metodă ca Dynamic Battery (Open-Meteo,
  gratuită, fără cont; P10 / P50 / P90 din ansambluri de modele meteo):
  - **detectează sistemul**: puterea panourilor din optimizatoare (ex. 20 × SUN2000-450W-P2 = 9 kWp), altfel din
    invertor; limita invertorului (tăierea la vârf); producția reală din EMMA sau din invertoare;
  - **învață** din producția ta: factorul de corecție zilnic (mediana ultimelor 14 zile) și orientarea panourilor
    (din forma producției în zilele senine, cu umbrele recunoscute) — te anunță când a învățat-o;
  - senzori cu aceleași nume ca Solcast / Dynamic Battery (prognoză azi, mâine, rămasă, ora asta, vârf,
    `detailedForecast`) și prognoza în panoul **Energie**.
- Din opțiuni: *Prognoză producție* → Automat (implicit) / Mereu pornită / Oprită.


## Instalare (HACS)

1. HACS → ⋮ → *Custom repositories* → `https://github.com/winkliii/ha-huawei-solar-plus`, tip *Integration*.
2. Instalează **Huawei Solar Plus**, repornește Home Assistant.
3. Setări → Dispozitive și servicii → *Adaugă integrare* → **Huawei Solar Plus**.

## Trecerea de la integrarea originală Huawei Solar (automat)

1. Instalează Huawei Solar Plus din HACS și repornește Home Assistant (o singură dată).
2. Setări → Dispozitive și servicii → *Adaugă integrare* → **Huawei Solar Plus**.
3. Dacă integrarea originală e instalată, primul pas te întreabă **„Preia de la Huawei Solar”**.
   Alegi integrarea veche și gata:
   - setările de conectare (IP, port, ID-uri Modbus, permisiuni) se copiază singure;
   - integrarea veche se **dezactivează** (nu se șterge; te poți întoarce oricând);
   - entitățile trec la Huawei Solar Plus cu **aceleași entity_id**, denumiri, camere, istoric și
     statistici, deci automatizările și panourile merg mai departe; camerele și numele dispozitivelor
     se copiază și ele.
4. În *Reparații* o notificare spune câte entități a preluat și care nu mai există.
5. Serviciile se numesc acum `huawei_solar_plus.*` (ex. `huawei_solar_plus.forcible_charge_soc`) —
   schimbă-le în automatizări, dacă le folosești.

Cele două integrări nu citesc niciodată dispozitivul în același timp: cât integrarea veche e activă,
Huawei Solar Plus nu se conectează. Dacă alegi „configurez o conexiune nouă” sau ai dezactivat-o de
mână înainte, preluarea entităților se face la fel la pornire. Dacă ai șters deja integrarea veche,
Huawei Solar Plus încearcă să redea entităților ID-urile vechi (cât timp Home Assistant le mai ține
minte, ~30 de zile).

## Switching from the original Huawei Solar (English)

Install *Huawei Solar Plus*, restart, then add it. When the original *Huawei Solar* is installed, the
first step offers **"Take over Huawei Solar"**: it copies the connection settings, disables (never
deletes) the original entry and takes over its entities with the same entity IDs, names, areas,
history and statistics, so dashboards and automations keep working. Services are now
`huawei_solar_plus.*`.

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
