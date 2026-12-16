# M4.1 – A Fire Country harmadik évadának független lektorálása

**2026. december 14. · 20/20 magyar SRT · 18 788 egyedi bejegyzés · 0 blokkoló hiba**

A [korábbi M4-es átadáshoz](m4-acceptance.hu.md) képest minden részben csökkent a gyorsan olvasandó feliratok száma. A 20 karakter/másodperc feletti jelzések aránya 16,2%-ról 3,8%-ra esett. A fordítás képhez és hanghoz illeszkedését még nem ellenőriztük videóval.

## A két ellenőrzött ZIP összevetése

| Olvashatóság | M4 | M4.1 | Változás |
|---|---:|---:|---:|
| 20 látható karakter/mp felett | 3048 | 718 | −2330 (−76,4%) |
| Ebből 30 karakter/mp felett | 331 | 17 | −314 (−94,9%) |
| Két sornál több | 132 | 5 | −127 (−96,2%) |
| 42 karakternél hosszabb sorral | 0 | 0 | 0 |

A küszöböket meghaladó időzített bejegyzéseket számoljuk. A második sor az első részhalmaza. Az egyes oszlopok összegzésekor nem adunk össze különböző típusú figyelmeztetéseket.

### Mi változott a tördeléstől és mi a lektorálástól?

| Állapot | 20 felett | 30 felett | Két sornál több | 42 karakternél hosszabb sorral |
|---|---:|---:|---:|---:|
| M4 mentett magyar szöveg | 3065 | 338 | 99 | 586 |
| M4 eredeti ZIP | 3048 | 331 | 132 | 0 |
| Ugyanaz a fordítás M4.1 tördeléssel, az első lektori kör előtt | 3051 | 334 | 22 | 0 |
| M4.1 mentett szöveg az összes javítás után | 740 | 17 | 8 | 459 |
| M4.1 végleges ZIP | 718 | 17 | 5 | 0 |

Az új tördelés önmagában 110 esetben megszüntette a két sor túllépését az összesített mérés szerint. A sortörés helyére kerülő szóköz is látható karakter, ezért a két sebességi küszöböt hárommal több jelzés lépte át. A gyors feliratok számát elsősorban a szöveg tömörítése csökkentette. A lektorok egyes mondatokat hosszabbra hagytak az eredeti közlés megőrzéséhez.

## A próba menete

1. A munkatér beépített mentését külön célhelyre állítottuk vissza. A kiindulás a teljes M4-es magyar fordítás, ugyanaz a 20 angol eredeti, tíz közös szabály, 20 történet és 412 jelenet volt. Így a változást azonos bemeneten lehet mérni. Új első fordítás nem készült.
2. Az első körben három, az eredeti fordítóktól különböző agent kapta meg a teljes évadot, részenként három szakaszra osztva. Minden csomag tartalmazta a forrást, a magyar szöveget, a jelenet- és névhasználati kontextust, a szomszédos párbeszédet és az olvashatósági adatokat. A szakaszhatár teljes fordítási egységek közé került.
3. Az utólagos pontosítások miatt a 6., 8., 9., 14. és 16. részhez három további független lektor kapott új csomagokat. Így 25 teljes epizódellenőrzés történt, 75 szakaszban. A 23 532 ellenőrzött előfordulásból 18 788 a különálló bejegyzés.
4. A lektorok összesen **3746 javítást** mentettek. Az okok szerint 2931 sebességi, 281 beszélővel vagy megszólítással kapcsolatos, 253 jelentésbeli, 85 terminológiai, 78 tördelési, 54 helyesírási, 52 stilisztikai és 12 hangjelzési vagy kiemelési módosítás történt. Ugyanaz a jelzés többször is változhatott. A koordinátor nyolc további célzott javítást végzett a hatásvizsgálattal védett felülvizsgálati műveletekkel. A teljes munkatér 3801 korrekciójában benne van az M4 47 korábbi módosítása is.
5. Az aktív revíziókhoz a normál folytatás hozta létre az SRT-ket és az egyetlen aktuális ZIP-et. A teljes próba CLI-n történt, közvetlen SRT- vagy adatbázis-módosítás, külön pilotprogram, képernyővezérlés és tulajdonosi beavatkozás nélkül. A szöveges lektori válaszokat a [beépített műveletek](workflow-m4.md#independent-proofreading) fogadták.
6. A repóból és egy külön virtuális környezetbe telepített végső csomagból futtatott `workflow verify --folder` teljes adateredménye egyezett. A két évadjegyzékben mind a 20 projekt azonosítója, sorrendje, forráslenyomata és bejegyzésszáma egyezik. A ZIP-ellenőrzés visszaolvasta a fájlokat, a jóváhagyásokat, az időzítést és a tördelt tartalmat. Nem változott időbélyeg vagy eredeti fájl.

## Eredmények részenként

A nyilak a két ZIP közti változást jelölik. A javítások oszlopa a független lektori körök mentett módosításait számolja.

| Rész | Bejegyzés | Javítás | 20 felett | 30 felett | Két sornál több |
|---|---:|---:|---:|---:|---:|
| 01 | 965 | 156 | 139 → 40 | 12 → 0 | 4 → 0 |
| 02 | 981 | 158 | 128 → 31 | 13 → 0 | 6 → 0 |
| 03 | 942 | 169 | 136 → 35 | 14 → 1 | 5 → 0 |
| 04 | 912 | 146 | 119 → 33 | 16 → 0 | 5 → 0 |
| 05 | 953 | 162 | 135 → 35 | 13 → 0 | 5 → 0 |
| 06 | 1037 | 193 | 142 → 38 | 16 → 0 | 14 → 0 |
| 07 | 899 | 184 | 155 → 33 | 18 → 0 | 4 → 1 |
| 08 | 842 | 192 | 141 → 25 | 11 → 0 | 2 → 0 |
| 09 | 900 | 185 | 142 → 37 | 17 → 2 | 4 → 0 |
| 10 | 938 | 177 | 144 → 31 | 8 → 0 | 7 → 0 |
| 11 | 1026 | 222 | 189 → 31 | 21 → 0 | 9 → 0 |
| 12 | 860 | 106 | 75 → 8 | 2 → 0 | 0 → 0 |
| 13 | 923 | 161 | 123 → 26 | 10 → 0 | 4 → 0 |
| 14 | 987 | 238 | 170 → 33 | 20 → 2 | 7 → 1 |
| 15 | 937 | 194 | 163 → 31 | 19 → 0 | 8 → 1 |
| 16 | 978 | 283 | 220 → 73 | 33 → 6 | 6 → 0 |
| 17 | 931 | 173 | 161 → 37 | 14 → 1 | 5 → 0 |
| 18 | 826 | 166 | 143 → 33 | 10 → 0 | 10 → 1 |
| 19 | 989 | 225 | 199 → 44 | 26 → 0 | 11 → 1 |
| 20 | 962 | 256 | 224 → 64 | 38 → 5 | 16 → 0 |
| **Összesen** | **18 788** | **3746** | **3048 → 718** | **331 → 17** | **132 → 5** |

## Mit mutatott a nyelvi ellenőrzés?

- A 6. rész egyik korai szlengkifejezéséről csak később derült ki, hogy egyetlen személyre utal. A 8. részben egy beszélőnév utáni hiányzó szóközt a régi ellenőrzés miatt nem lehetett javítani. Az új felismerést regressziós teszt védi.
- A 9. részben egy rádióhívásból kimaradt az újoncok megjelölése, és egy másik válaszból egy tagadás. A 14. részben egy túl rövid kérdés elvesztette az írott szövegre utalást. A 16. részben egy félreérthető családi utalást és a tábor nevét pontosítottuk. A javítások után a rendszer újra megkövetelte az érintett változatok lektorálását.
- A magyarul elfogadott szerepnevek és szűken kezelt toldalékok mellett kevesebb a fölösleges ellenőrzés. A két átadási jegyzékben a beszélőeltérések száma 74-ről 4-re, a szótári jelzéseké 14-ről 3-ra csökkent. Ebben a fordítás és az ellenőrzési szabályok változása is szerepet játszott. Az ismétlődő párbeszéd eltérő fordítására adott jelzések száma 349-ről 365-re nőtt, a részleges kiemeléseké 139 maradt.
- A 17 különösen gyors jelzésből 11 a 16. és a 20. részben található. A maradék öt többsoros felirat a 7., 14., 15., 18. és 19. részben van. Több megszólalás vagy hangjelzés összevonása ronthatná a követhetőséget. A 897 videós mintajavaslat továbbra is nyitott. A jelzések száma nem jelent nyelvi hibaarányt.

## Visszaellenőrzés

Mind a 233 szolgáltatási, 7 szerződés- és 20 webes állapotteszt sikerült. A három külön böngészős próba a teljes évadot, a kontextust és a könyvtárat vizsgálta demóadatokon.

Az API 1.5 az 5-ös munkatérsémát használja. A szolgáltatás a fordításhoz és szerkesztéshez rögzített szerzőneveket ellenőrzi. Az agentek tényleges elkülönítéséről a futtató gondoskodik. A név önmagában nem hitelesíti a modellt. A szerkesztőben a lektori módosításokat az eredeti szöveggel, a korábbi és új fordítással, időponttal és indokkal együtt lehet visszanézni.

- M4 ZIP SHA-256 `4d10ffcffd33496282f33a24a11742cba3253bee093639b281409ecdbffd6a12`
- M4.1 ZIP SHA-256 `0d4d23fb0dcd260504bbe9146cfc495bd29dc18885a9049d016febe020080f3f`

Az eredetik, a fordítások, a munkaterek és a jelentések helyi, verziókezelésből kizárt adatok. Az ellenőrző tesztek önálló demóanyagot használnak. A [lektorálási tesztek](../tests/tool/test_proofread.py) ellenőrzik a külön szerzőt, a védett szöveg megőrzését, az elavult csomag elutasítását, a szünetet és a megismételt lektorálást. A [böngészős próba](../tests/web/season_smoke.py) a kijelöléstől a letöltésen át a javítások megjelenítéséig ellenőrzi a felületet.

~~~powershell
python -S -m unittest discover -s tests/tool -q
python -m unittest discover -s tests/contracts -q
node --test tests/web/test_season.mjs tests/web/test_editor_state.mjs
python tests/web/season_smoke.py
python tests/web/context_smoke.py
python tests/web/library_smoke.py
~~~
