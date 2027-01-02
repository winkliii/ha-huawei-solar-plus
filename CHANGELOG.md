# Changelog

## 0.10.13

- Editorul cardului Acoperiș: „⇩ Preia fețele din Dynamic Battery” când Dynamic Battery (≥ 0.27.1) are fețe marcate
  pe harta lui (comanda `solar_forecast_free/roof_faces`): direcția, înclinarea, punctele de pe hartă, numărul de
  panouri (din kWp dacă lipsește) și clădirea (după nume). Verifici și salvezi; nu le mai marchezi a doua oară.

## 0.10.12

- Un șir pus de mână pe o față (lista „Șirurile de optimizatoare” din editor — de exemplu invertorul de pe a doua
  clădire) își ia locurile pe fața aceea înainte de împărțirea automată; istoricul împarte doar celelalte panouri, pe
  locurile rămase. Înainte panourile șirului se numărau și pe alte fețe și împingeau panouri pe clădirea greșită.

## 0.10.11

- Detecția orientării recunoaște invertorul supradimensionat (mai mulți kWp de panouri decât kW de invertor, de
  exemplu 20,7 kWp pe 12 kW): la prânz producția stă plată la limita lui ore întregi, iar forma zilei nu mai arată
  direcția panourilor (ieșeau fețe prea spre est / vest). Orele de lângă plafonul invertorului se lasă deoparte
  (`clipped_hours`) doar la invertoarele care chiar stau pe plafon în zilele senine; cardul spune câte ore.

## 0.10.10

- Reparat 0.10.9: după prima încercare nereușită, descărcarea ortofoto ANCPI nu se mai reîncerca singură (reîncercarea
  rula într-un fir separat și nu pornea). Acum reîncearcă la 2 minute, apoi la 10, cum scrie.

## 0.10.9

- Ortofoto ANCPI descărcat și păstrat de Home Assistant: serverul ANCPI pică des (502 după 15 s), iar din browser poza
  nu apărea și se vedea doar Esri. Acum Home Assistant cere în fundal zona casei (360 × 360 m, 2048 px, ~0,18 m/pixel),
  reîncearcă singur (la 2 minute, apoi la 10) până răspunde serverul, o păstrează în `.storage` și cardul o arată de
  acolo (link semnat). Sub hartă scrie cât așteaptă. Doar în România.

## 0.10.8

- Harta din satelit se mărește cum trebuie și pe ecranele dense (telefon, Mac): zoomul se socotește în pixeli de
  ecran, deci casa apare la fel de mare ca în SunCalc / alte hărți (înainte un nivel 19 arăta cât un 18).
- Poza implicită e Esri (World Imagery, aceeași ca „Esri satellite” din SunCalc); ortofoto ANCPI rămâne de ales din
  listă (e mai veche și serverul lor răspunde des greu).

## 0.10.7

- Clădirile stau în casa 3D la locul lor real: în editor, la fiecare clădire, „📍 pune pe hartă” și un clic pe ea pe
  harta din satelit (sau, fără punct, mijlocul fețelor ei marcate pe hartă). Distanțele se măresc doar cât să nu se
  suprapună desenele. Fără poziții, ca înainte, una lângă alta.

## 0.10.6

- Cardul Acoperiș întreabă singur „Sunt două clădiri?” când detecția găsește două fețe pe aceeași direcție cu
  înclinări clar diferite (de exemplu vestul casei la 30° și vestul garajului la 17°). „Da” deschide editorul cu a
  doua clădire făcută și fețele împărțite (cea mai plată din pereche pe a doua clădire); verifici numerele și salvezi.
  „Nu” nu mai întreabă.

## 0.10.5

- Reparat 0.10.4: istoricul înregistrat cât ceasul / fusul orar al Home Assistant era greșit (producția mutată cu
  ore întregi) ieșea ca fețe spre nord. Săptămânile cu mijlocul producției la peste o oră de restul anului se lasă
  acum deoparte (`shifted_days`), iar cardul spune câte zile au fost scoase.
- Casa 3D se învârte: tragi stânga / dreapta ca s-o rotești, sus / jos ca s-o privești de mai sus sau mai din lateral;
  dublu clic o pune înapoi.

## 0.10.4

- Detecția orientării din istoric folosește acum tot anul de istoric al optimizatoarelor (365 de zile în loc de 90),
  cu vremea din arhiva Open-Meteo (historical-forecast-api; dacă nu răspunde, ultimele 90 de zile ca înainte): mai
  multe zile senine, deci orientare și înclinare mai precise, iar soarele de vară și de iarnă deosebește mai bine
  înclinarea.
- Se reface singură în fiecare zi la apus (+15 minute), cu producția zilei respective inclusă, nu la ora fixă 19:07.

## 0.10.3

- Editorul cardului Acoperiș: fețele găsite din istoric apar direct la „Fețele cu panouri” — pentru fiecare alegi
  clădirea, corectezi numărul de panouri (și direcția, dacă vrei); la salvare devin fețe fixe și panourile se împart
  din nou după numerele tale, fără să le mai marchezi pe hartă.

## 0.10.2

- Pagina Fotovoltaic: un card „Invertor” pentru fiecare invertor (cu numele lui), nu doar pentru primul; invertoarele
  SUN5000 (de ex. SUN5000-12K-MAP0) sunt recunoscute (înainte doar SUN2000, deci pagina lua entități la întâmplare).
- Cardul Acoperiș arată invertoarele cu numele lor din Home Assistant (cel preluat din integrarea originală sau dat
  de om, de ex. „InvertorMaster”), nu cu finalul seriei; optimizatoarele cu numele dat de om, dacă au.

## 0.10.1

- Cardul Acoperiș: cu mouse-ul pe un panou apare producția lui de azi (kWh, din statisticile de 5 minute ale
  optimizatorului) și puterea de acum; pe panourile fără optimizator, producția de azi a șirului (tensiune × curent
  pe intrarea PV a invertorului). Fără chenarul alb de la trecerea mouse-ului.

## 0.10.0

- Cardul Acoperiș → ✎ Clădiri → „Pe harta din satelit”: poza casei (coordonatele din Home Assistant) și „＋ Față pe
  hartă” — 3 apăsări (streașina la un capăt, la celălalt, un punct spre coamă) dau direcția exactă a feței; scrii câte
  panouri are (și, dacă știi, înclinarea). Poza: ortofoto ANCPI în România (gratuit, fără cont; vine peste poza Esri
  când răspunde serverul lor) sau Esri (zoomul cel mai mare pe care îl are locul).
- Cu fețele marcate, autodetecția ia direcțiile și numărul de panouri de pe hartă și din istoricul optimizatoarelor
  află doar ce panou e pe fiecare față și înclinarea ei. Două fețe pe aceeași direcție (casă și garaj): deosebite
  după înclinare (cea scrisă, altfel panourile mai înclinate merg pe fața mai mare). Pe un acoperiș real (casă
  12 / 9 / 9, garaj 4 / 4) împărțirea iese exact.

## 0.9.2

- Fețele detectate mai aproape de acoperișul real: un panou cu potrivire nesigură care iese spre nord (de obicei
  o față puțin înclinată, umbrită dimineața) se aliniază la direcțiile clădirii (aflate din panourile sigure; fețele
  unei case sunt la 90° una de alta); înclinarea cântărește mai mult la grupare (un garaj mai plat pe aceeași
  direcție e altă față); grupurile de cel mult 3 panouri se lipesc de fața mare apropiată.
- Test cu datele reale ale unui acoperiș (casă sud 12 / est 9 / vest 9, garaj est 4 / vest 4).

## 0.9.1

- Instalarea lângă integrarea originală Huawei Solar încă pornită nu mai dă „Config flow could not be loaded:
  Invalid handler specified”. Cauza: integrarea originală încarcă biblioteca ei mai veche (huawei-solar 3.2.4), iar
  Home Assistant nu poate ține două versiuni deodată. Acum formularul se deschide și atunci, preia setările și
  oprește integrarea originală, apoi anunță că e nevoie de **o repornire**; după repornire Huawei Solar Plus
  pornește cu aceleași nume de entități. Testat în CI cu biblioteca veche încărcată.

## 0.9.0

- Orientarea se află pe fiecare panou (fiecare optimizator are istoricul lui), iar panourile cu aceeași orientare
  se grupează singure în fețe — și când un șir trece peste mai multe fețe ale acoperișului. Cardul Acoperiș
  arată fețele găsite („Fața N (detectată)”), cu panourile lor, până când salvezi altă așezare din editor.
- Editor: o față se poate ascunde („— nu afișa —”); un șir întreg se poate muta în continuare pe o față.

## 0.8.1

- Pe un Home Assistant fără biblioteca `probatio` formularul de instalare nu se mai deschidea („Config flow could not
  be loaded: Invalid handler specified”): acum se folosește `voluptuous` când `probatio` lipsește.

## 0.8.0

- Orientarea fiecărui șir de optimizatoare se învață din istoricul pe care Home Assistant îl are deja (mediile pe
  oră ale optimizatoarelor, ultimele 90 de zile) și vremea acelor zile de la Open-Meteo: zile senine și parțial
  senine, umbră recunoscută. Rezultatul e gata la câteva minute după pornire (apoi în fiecare seară), nu după
  săptămâni de zile senine noi. `huawei_solar_plus/string_orient/run` (doar administratori) o pornește pe loc.
- Cardul Acoperiș: pe fiecare față „din optimizatoare: azimut, înclinare, precizie” (portocaliu dacă diferă de ce
  e setat), precizia din detecția pe șiruri, în editor orientarea detectată a fiecărui șir și butonul
  „⟳ Detectează orientarea din istoric”.
- Prima alocare a șirurilor pe fețe ține cont de orientarea detectată (fața cea mai apropiată ca direcție).

## 0.7.0

- Cardul Acoperiș în 3D: casa cu acoperișul în două / patru ape (sau plat), fețele puse pe laturi după orientarea
  și înclinarea lor, mai multe clădiri una lângă alta, busolă.
- Fiecare panou după optimizatorul lui (șirul, locul în șir, puterea nominală), colorat după puterea de acum; la
  apăsare: puterea, tensiunea, temperatura și legătura spre entitate. Panoul mult sub vecinii din șir e încercuit.
- **✎ Clădiri** (doar administratorii): clădire nouă, fața pe ce clădire, șirul pe ce față, panouri fără
  optimizator pe față. Se salvează în integrare (`huawei_solar_plus/layout`, `huawei_solar_plus/layout/save`).
- La instalare (și în opțiuni): „Toate panourile au optimizator?”, câte nu au și puterea lor; intră și în kWp-ul
  prognozei incluse.

## 0.6.2

- Pagina Fotovoltaic și cardul Acoperiș urmează limba din Home Assistant: română dacă HA e în română,
  altfel engleză (și numerele în formatul limbii).

## 0.6.1

- Cardul Acoperiș se poate pune pe orice tablou: `type: custom:huawei-solar-plus-roof-card` (se încarcă singur,
  apare și în lista de carduri). Pagina Fotovoltaic îl folosește pe același.

## 0.6.0

- Curba Q-U a invertorului (doar citire): numărul de puncte și fiecare punct U/Un / Q/S
  (`sensor.<invertor>_q_u_curve_points`, `sensor.<invertor>_q_u_curve_point_<N>_u_un` / `_q_s`, N = 1…10) și
  modul de reglaj activ (`sensor.<invertor>_reactive_power_curve_adjustment`). Registrele din documentația Huawei
  (40154, bloc de 21; 35304) se citesc separat, la 30 min: un invertor care nu le are nu mai oprește pornirea
  integrării. Nimic nu se scrie.
- Cardul Acoperiș: textul de jos spune corect sursa când fețele vin din Dynamic Battery.

## 0.5.1

- Cardul Acoperiș cu Dynamic Battery: fețele poartă numele lor fără paranteză, iar orientarea detectată se
  potrivește cu fața ei după identificator (nu după ordine).

## 0.5.0

- Pagina Fotovoltaic, jos: cardul **Acoperiș** — acoperișul desenat de sus (nordul sus), cu panourile pe fiecare
  față spre orientarea ei, azimutul și înclinarea fiecărei fețe, kWp și **precizia detecției** în procente (zile
  senine, cât de îngust e azimutul găsit, cât de bine se potrivește forma producției). Cu cât precizia e mai mare,
  cu atât panourile din desen se văd mai clar. Din prognoza inclusă sau din Dynamic Battery.
- Prognoza inclusă încearcă și un acoperiș est-vest (două fețe) și îl păstrează când se potrivește clar mai bine.

## 0.4.2

- Anunțul de la pornirea prognozei incluse spune că detecția automată a orientării se face în decursul mai multor
  zile însorite (cel puțin 3 senine din ultimele 14); până atunci panourile sunt socotite spre sud, la 30°.

## 0.4.1

- La instalare: pașii de pe echipament (Modbus TCP pornit pe SDongle / EMMA din FusionSolar) apar în formular și
  în mesajul de eroare la conectare.
- Fără EMMA (doar SDongle / invertor): anunț o singură dată că stația de încărcare Huawei se vede prin Modbus doar
  cu un EMMA.
- Pagina Fotovoltaic fără EMMA: consumul casei din invertor și contor.

## 0.4.0

- **Prognoza de producție inclusă** (motorul Dynamic Battery, MIT): pornește doar când nu există altă prognoză;
  detectează kWp din optimizatoare / invertor și senzorul de producție; învață factorul de corecție și orientarea
  panourilor din producția reală; senzori compatibili Solcast și prognoză în panoul Energie.
- Cu altă prognoză instalată: anunț la instalare că nu e nevoie de prognoza inclusă.
- Pagina Fotovoltaic: cardul **Prognoză producție** (Dynamic Battery, Solcast, Forecast.Solar, Open-Meteo sau
  cea inclusă), cu celelalte surse pentru comparație.
- Opțiunea *Prognoză producție* (Automat / Mereu pornită / Oprită).

## 0.3.0

- Pagina **Fotovoltaic** în bara laterală, adăugată la instalare: Azi, Putere acum, Invertor, Stație de încărcare.
  Entitățile se găsesc automat; se poate ascunde din opțiuni.

## 0.2.0

- Instalare: dacă integrarea originală **Huawei Solar** e instalată, primul pas oferă „Preia de la Huawei Solar”:
  copiază setările de conectare, dezactivează (nu șterge) integrarea veche și preia entitățile cu aceleași nume,
  denumiri, camere și istoric. Integrarea deja preluată nu mai e oferită.

## 0.1.1

- Preluarea entităților: entitățile pe care Home Assistant le-a dezactivat odată cu integrarea originală („dezactivate de intrarea de configurare”) sunt pornite din nou când trec la Huawei Solar Plus. Cele oprite de mână rămân oprite.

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
- Reactive power: read-only settings (fixed power factor, Q/S, Q-U model and
  thresholds, adjustment times, control mode, grid code display). Writing only
  with the option "Allow changing reactive power" (off by default); EMMA-held
  settings stay read-only; read-back and a repair issue when something
  overwrites the value (never re-written automatically). Grid code, AFCI and
  factory reset are never writable.
- Options flow: take over entities, allow reactive power writes.
- Romanian and English translations for everything new.
