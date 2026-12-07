# Trenerio ir administratoriaus funkcijos

## Paleidimas ir patikra

Iš projekto šakninio aplanko:

```powershell
.\.venv\Scripts\python.exe -X utf8 manage.py migrate
.\.venv\Scripts\python.exe -X utf8 manage.py check
.\.venv\Scripts\python.exe -X utf8 manage.py test --noinput
.\.venv\Scripts\python.exe -X utf8 manage.py runserver
```

Testai naudoja atskirą testinę MySQL bazę; pagrindinės bazės įrašų jie nekeičia.

## Demonstravimas naršyklėje

1. Atidarykite http://127.0.0.1:8000/ ir prisijunkite trenerio paskyra.
   Skiltyje **Galimi darbo laikai** pridėkite būsimą intervalą. Išbandykite jo
   redagavimą ir pašalinimą. Administratorius šiuos laikus gali peržiūrėti.
2. Administratoriaus paskyroje atidarykite **Tvarkaraštis → Sukurti treniruotę**.
   Pasirinkite trenerį, jo galimo laiko intervalą, salę, teigiamą trukmę ir vietų
   limitą. Žemiau formos matomi trenerių pateikti galimi laikai.
3. Išsaugotas juodraštis turi laiko pasiūlymą. Trenerio paskyroje atidarykite
   **Laiko pasiūlymai**, pasirinkite **Patvirtinti arba atmesti**, pateikite atsakymą.
   Administratoriui rodomas atsakymas ir komentaras. Atmestą pasiūlymą galima koreguoti.
4. Administratoriaus paskyroje pasirinkite **Paskelbti**, peržiūrėkite siūlomus
   duomenis, pažymėkite **Patvirtinu veiksmą** ir patvirtinkite. Tik tada treniruotė
   matoma kliento tvarkaraštyje ir trenerio skiltyje **Mano treniruotės**.
5. Kliento paskyroje rezervuokite treniruotę su galiojančia naryste. Trenerio
   paskyroje paspauskite dalyvių skaičių: pateikiami tik aktyvių rezervacijų klientų
   vardai ir pavardės. Galima filtruoti savo treniruotes pagal laikotarpį ir pavadinimą.
6. Administratoriaus paskyroje redaguokite paskelbtos treniruotės pasiūlymą.
   Dabartinis tvarkaraštis ir rezervacijos galioja iki naujo paskelbimo.
   Bet koks pasiūlymo redagavimas panaikina ankstesnį trenerio patvirtinimą.
   Pakartokite trenerio patvirtinimą ir administratoriaus paskelbimą.
7. Pabandykite nustatyti per mažą vietų limitą, laiką už trenerio galimo intervalo,
   užimtą salę arba užimtą trenerį. Bandant perkelti rezervuotą treniruotę į dieną,
   kai kliento narystė nebegalioja, pakeitimas atmetamas ir pateikiama priežastis.
8. Atšaukite rezervuotą treniruotę. Treniruotės ir aktyvių rezervacijų būsenos
   pakeičiamos į **Atšaukta**, istorija lieka. Fizinis pašalinimas atmetamas net
   tada, kai visos rezervacijos jau atšauktos. Be rezervacijų istorijos treniruotę
   galima pašalinti per atskirą patvirtinimo puslapį.
9. Treneris ir administratorius pranešimus mato skiltyje **Pranešimai**, klientas –
   **Mano rezervacijos**. El. laiškai, naudojant numatytą pašto posistemę, rodomi
   serverio terminale. Administratorius veiksmus peržiūri **Veiksmų žurnale**.

Esamos testinės paskyros aprašytos pagrindiniame README. Administratoriaus
prisijungimo kodas pateikiamas serverio terminale; autentifikavimo tvarka nepakeista.
Patogu trenerį ir administratorių atidaryti atskiruose naršyklės profiliuose.

## Sprendimai ir reikalavimai

| Reikalavimai | Realizacija |
| --- | --- |
| DR13–DR14, DR29 | Juodraštis ir atskiras naujausio pasiūlymo duomenų rinkinys. Paskelbtų duomenų redagavimas įsigalioja tik paskelbus. |
| DR15 | Atšaukimas su rezervacijų istorija ir laikais; fizinis šalinimas tik be jokios rezervacijų istorijos. |
| DR23–DR24 | Trenerio publikuotos treniruotės pagal laikotarpį; dalyviai iš aktyvių rezervacijų, tik vardas ir pavardė. |
| DR25–DR26 | Savo galimų laikų CRUD; negalima pažeisti būsimos ar vykstančios paskelbtos treniruotės. Gretimi intervalai gali padengti vieną treniruotę. |
| DR27–DR29 | Tik pasiūlymo gavėjo atsakymas; būsena, komentaras, atsakymo laikas, versija; redagavimas panaikina patvirtinimą. |
| DR28 | Administratoriaus laikų peržiūra ir filtrai, galimų laikų lentelė treniruotės formoje. |
| DR30, PF1 | Galutinė duomenų, galimų laikų, salės, trenerio, vietų ir narysčių patikra vienoje transakcijoje prieš paskelbimą. |
| PF4 | Pranešimai ir laiškai treneriams bei aktyvių rezervacijų klientams; pakeitus trenerį informuojami abu treneriai. |
| PF6 | Esamas veiksmų žurnalas: treniruotės, pasiūlymai, galimi laikai ir atšaukiamos rezervacijos. |

Visiems šiame modulyje kuriamiems ar keičiamiems pasiūlymams reikalingas trenerio
patvirtinimas. Juodraščiai ir pasiūlymai neužima salės – konfliktas su paskelbtomis
treniruotėmis pakartotinai tikrinamas paskelbimo metu. Intervalai laikomi pusiau
atvirais: viena treniruotė gali prasidėti tiksliai tada, kai baigiasi kita.

Tvarkaraščio pakeitimai užrakina migracijoje sukurtą bendrą įrašą, o rezervuotų
treniruočių pakeitimai – ir treniruotės eilutę. Tai neleidžia dviem administratoriams
vienu metu paskelbti skirtingų trenerių toje pačioje laisvoje salėje. Rezervacijų
modulio naudojamas treniruotės užraktas išlieka suderinamas su šiuo procesu.

Pranešimai saugomi esamame `RezervacijosPranesimas` modelyje. Laiškai siunčiami
tik sėkmingai užbaigus transakciją per esamą pašto siuntimo funkciją. Pašto klaida
registruojama, paskelbimas išlieka, o pranešimas sistemoje neprarandamas.

Django administravimo srityje tvarkaraščio modeliai yra tik peržiūrai; pakeitimai
atliekami sistemos languose, kuriuose veikia tikrinimai ir veiksmų žurnalas.

## Automatiniai testai

Modulyje yra 32 testai: visas derinimo ir paskelbimo ciklas, atmetimas, pasenusios
formos, patvirtinimo anuliavimas, konfliktai ir gretimos treniruotės, narysčių
galiojimas (įskaitant paskutinę dieną), vietų limitas po naujų rezervacijų,
atšaukimas, šalinimas ir audito išlikimas, galimų laikų CRUD ir apsauga,
prieigos ribojimas, CSRF, puslapių atvaizdavimas ir pranešimų gavėjai.
Atskiras testas paleidžia dvi MySQL jungtis ir patikrina vienalaikį paskelbimą.
Datos įvedamos per kalendorių, o laikas – atskirame HH:MM lauke (00:00–23:59),
kad naršyklės regioniniai nustatymai nepakeistų jo į AM/PM formatą.
