# Sporto klubo valdymo informacinė sistema

ISPK kompleksinio projekto 4 dalis – suprogramuota sistema.
PRIf-23/1 grupė, VILNIUS TECH.

**Technologijos:** Python 3.12+, Django 5.2, MySQL 8, HTML/CSS (Django šablonai).

---

## 1. Diegimas ir paleidimas

### 1.1. Reikalinga programinė įranga

| Priemonė | Versija | Kam reikia |
|---|---|---|
| Python | 3.12 arba 3.13 | sistemos vykdymui |
| MySQL Server | 8.0 arba naujesnė | duomenų bazei |
| Git | bet kuri nauja | kodui parsisiųsti |
| IDE | PyCharm arba VS Code | kodo redagavimui |

MySQL Windows sistemoje paprasčiausia įsidiegti per [Laragon](https://laragon.org/) arba
[MySQL Installer](https://dev.mysql.com/downloads/installer/). XAMPP netinka – jame
esanti MariaDB 10.4 per sena Django 5.2.

### 1.2. Duomenų bazės sukūrimas

MySQL konsolėje (arba HeidiSQL / MySQL Workbench) įvykdykite:

```sql
CREATE DATABASE sporto_klubas CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 1.3. Projekto paruošimas

```bash
git clone https://github.com/<savininkas>/sporto-klubas.git
cd sporto-klubas

python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

Jei PowerShell neleidžia aktyvuoti aplinkos, vieną kartą įvykdykite
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 1.4. Konfigūracija

Nukopijuokite `.env.example` į `.env` ir įrašykite savo MySQL slaptažodį:

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

Slapti duomenys laikomi tik `.env` faile, kuris į GitHub nekeliamas.

### 1.5. Lentelių sukūrimas ir testiniai duomenys

```bash
python manage.py migrate
python manage.py uzpildyti_duomenis
```

Pirma komanda pagal migracijas sukuria visas lenteles, antra užpildo jas testiniais
duomenimis. Norint duomenis sukurti iš naujo: `python manage.py uzpildyti_duomenis --perrasyti`.

### 1.6. Paleidimas

```bash
python manage.py runserver
```

Sistema pasiekiama adresu <http://127.0.0.1:8000/>.

### 1.7. Testiniai naudotojai

| Rolė | El. paštas | Slaptažodis | Pastaba |
|---|---|---|---|
| Administratorius | admin@sportoklubas.lt | Admin12345 | prisijungimo kodas rodomas terminale |
| Treneris | jonas.treneris@sportoklubas.lt | Treneris123 | taip pat egle.trenere@…, tomas.treneris@… |
| Klientas | ona@pastas.lt | Klientas123 | aktyvi narystė |
| Klientas | ieva@pastas.lt | Klientas123 | narystė baigiasi po 5 d. |
| Klientas | marius@pastas.lt | Klientas123 | pasibaigusi narystė |
| Klientas | agne@pastas.lt | Klientas123 | narystė laukia mokėjimo |
| Klientas | darius@pastas.lt | Klientas123 | nepatvirtinta paskyra |

Kuriant sistemą el. laiškai (patvirtinimo nuorodos, atkūrimo nuorodos, administratoriaus
kodas) nesiunčiami, o išvedami terminale, kuriame paleista `runserver`.

### 1.8. Patikra

```bash
python manage.py check
python manage.py test
```

Testams MySQL naudotojas turi turėti teisę kurti duomenų bazes (root ją turi).

### Trenerio ir administratoriaus tvarkaraščio funkcijos

Realizuoti DR13–DR15, DR23–DR31, DR42, DR46, PF1, PF4, treniruočių filtravimas PF5
ir atitinkami PF6 veiksmai, įskaitant faktinį lankomumą ir statistines ataskaitas.
Detalus demonstravimo ir patikros aprašas: [tvarkarastis/README.md](tvarkarastis/README.md).

Po atnaujinimo vykdykite `.\.venv\Scripts\python.exe manage.py migrate`.
Migracija prideda pasiūlymų lentelę, tvarkaraščio užrakto įrašą ir paskelbimo laiką;
esamos treniruotės bei rezervacijos išlieka. Anksčiau paskelbtų treniruočių istorinis
paskelbimo laikas paliekamas nežinomas.
Migracija `tvarkarastis.0003_lankomumas` papildomai sukuria lankomumo lentelę,
susietą su esamomis rezervacijomis, nekeisdama rezervacijų istorijos.

### 1.9. Kasdienė narystės patikra

`python -X utf8 manage.py tikrinti_narystes` pažymi pasibaigusias narystes ir siunčia
priminimus likus 7 dienoms iki jų pabaigos. Galiojimo pabaigos diena įskaitoma.

„Windows Task Scheduler“ sukurkite kasdienę užduotį. Programos laukelyje įrašykite
pilną kelią į `.venv\Scripts\python.exe`, argumentų laukelyje įrašykite
`-X utf8 manage.py tikrinti_narystes`, o „Start in“ laukelyje nurodykite projekto
aplanką. Užduotis naudoja projekto `.env` nustatymus. Su numatytąja konsolei
skirta el. pašto posisteme priminimas išvedamas terminale, o siuntimui adresatams
reikia SMTP nustatymų.

---

## 2. Projekto struktūra ir atsakomybės

| Programėlė | Lentelės | Kas programuoja | Reikalavimai |
|---|---|---|---|
| `paskyros` | naudotojas, paskyros_zetonas | 1 žmogus | DR1–DR5, NR28–NR30 |
| `bendra` | veiksmu_zurnalas | 1 žmogus | bendras šablonas, pradiniai langai, PF6 |
| `narystes` | narystes_planas, naryste, mokejimas | 2 žmogus | DR6–DR12, NR27 |
| `rezervacijos` | rezervacija | 3 žmogus | DR16–DR22, PF2, PF3, PF5 |
| `tvarkarastis` | treniruote, trenerio_galimas_laikas | 4 žmogus | DR13–DR15, DR23–DR24, PF1, PF4, PF6 |

Lentelių ir stulpelių pavadinimai sutampa su ER diagrama (11 pav.), tik be lietuviškų raidžių.
Visos 9 lentelės jau sukurtos – savo programėlėje rašykite `views.py`, `forms.py`,
`urls.py` ir šablonus.

```
sporto-klubas/
├── manage.py
├── requirements.txt
├── .env.example
├── sporto_klubas/          # nustatymai, pagrindiniai URL
├── bendra/                 # base.html, _forma.html, style.css, veiksmų žurnalas, testiniai duomenys
├── paskyros/               # naudotojai, prisijungimas, rolės
├── narystes/
├── rezervacijos/
└── tvarkarastis/
```

---

## 3. Taisyklės komandai

### Git

1. Kiekvienas dirba savo šakoje: `git checkout -b narystes` (rezervacijos, tvarkarastis…).
2. Į `main` jungiama tik per Pull Request, tiesiai į `main` nepushinama.
3. Prieš kuriant PR: `git pull origin main` ir patikrinti, ar sistema pasileidžia.

### Migracijos

- Pradinės migracijos jau yra repozitorijoje, todėl po `git pull` užtenka `python manage.py migrate`.
- Pakeitus savo programėlės modelius: `python manage.py makemigrations <programele>` ir
  migracijos failą įkelti kartu su kodu.
- Kitų programėlių modelių ir migracijų nekeiskite – jei reikia pakeitimo, parašykite komandai.

### Kodo rašymas

- **Prieigos teisės (NR28).** Kiekvienas langas apsaugomas pagal rolę:

  ```python
  from paskyros.decorators import role_required, patvirtinta_paskyra_required
  from paskyros.models import Naudotojas

  @role_required(Naudotojas.Role.KLIENTAS)
  @patvirtinta_paskyra_required
  def rezervuoti(request, treniruotes_id):
      ...
  ```

  Klientas turi matyti tik savo duomenis: `Rezervacija.objects.filter(klientas=request.user)`.

- **Veiksmų žurnalas (PF6, NR30).**

  ```python
  from bendra.models import VeiksmuZurnalas
  from bendra.zurnalas import registruoti_veiksma

  registruoti_veiksma(request.user, VeiksmuZurnalas.Veiksmas.SUKURTA, treniruote)
  ```

- **Šablonai.** Kiekvienas langas pradedamas `{% extends "bendra/base.html" %}`, turinys rašomas
  `{% block content %}`. Formoms naudokite `{% include "bendra/_forma.html" with forma=forma %}` –
  klaidos bus rodomos prie laukų (NR09). Mygtukams klasė `mygtukas`, lentelėms `lentele`.
- **Pranešimai (NR08).** `messages.success(request, "Rezervacija sukurta.")` – pranešimas atsiras
  automatiškai. Nesėkmės atveju nurodykite priežastį ir ką daryti toliau.
- **Rezervacijos ir vietų limitas (NR15).** Rezervacija kuriama transakcijoje, užrakinant treniruotę:

  ```python
  from django.db import transaction

  with transaction.atomic():
      treniruote = Treniruote.objects.select_for_update().get(pk=treniruotes_id)
      # patikrinti laisvas vietas ir ar klientas dar neturi aktyvios rezervacijos
      ...
  ```

  MySQL nepalaiko sąlyginių unikalumo apribojimų, todėl taisyklė „viena aktyvi rezervacija
  kliento ir treniruotės porai“ tikrinama kode.
- **Datos.** Ieškant pagal dieną naudokite intervalą (`pradzia__gte=…, pradzia__lt=…`), o ne
  `pradzia__date=…` – MySQL be papildomų laiko juostų lentelių `__date` neveikia.

### Django administravimo sritis

Adresu <http://127.0.0.1:8000/django-admin/> administratorius gali peržiūrėti ir taisyti visų
lentelių duomenis. Tai pagalbinė priemonė testavimui, o ne sistemos langai.
