# M4 átvételi jegyzőkönyv · 2026-12-13

**Mind a [28 fejlesztési feladat](season-workflow-tasks.hu.md) műszaki próbája teljesült.** A Fire Country harmadik évadának mind a 20 magyar SRT-je egy ellenőrzött ZIP-ben tölthető le. A videóval összevetett nyelvi és időzítési átvétel nyitott.

## Valós évad, önálló agentmunka

Az [1.4-es eszközzel](workflow-m4.md) új, 5-ös sémájú munkateret használtunk. A kiindulás a teljes eredeti angol mappa volt. A korábbi fordítás és a korábbi munkatér megmaradt. A sorozat tíz közös döntését átvettük a korábbi munka alapján. Új történet, jelenetleírás és magyar fordítás készült mindegyik részhez. A 12. és 13. fájl nevében nem volt SDH-jelölés. Az előnézetben sem volt hang-, zene- vagy beszélőjel, így az agent ezeket SDH nélkül sorolta be. A többi 18 rész SDH-jelölést kapott.

Az agent az előnézet után egyszer indította az évadot. Egyszerre egy epizód volt aktív. Az epizódon belül három agent egymástól elkülönített, teljes fordítási egységeket dolgozott fel. A koordinátor összegezte a forráshelyekhez kötött jeleneteket, átnézte az átmeneteket, a megjelölt kifejezéseket és a visszatérő felvezetéseket. Az eszköz a három ellenőrzött szakasz után egyben mentette a részt és ellenőrizte a kimenetet. A nyelvi munkához csatlakozott agent kell.

| A végső ellenőrzés tárgya | Eredmény |
|---|---|
| Felvétel, történet, jelenet | 20 projekt, 20 történet, 412 jelenet |
| Fordítás | 16 007 egység, 18 788 időzített bejegyzés, mind agent által ellenőrzött |
| Azonosság | 18 788 különböző azonosító, 0 hiányzó, 0 kettős, 0 időzítésváltozás |
| Javítás | 47 korrekció, 0 kézi módosítás, 601 tördeléskor változó bejegyzés |
| Ellenőrzési lista | 0 blokkoló, 7570 tájékoztató jelzés, 897 videós mintajavaslat, 1 külön elfogadott észrevétel |
| Átadás | 20 aktuális magyar SRT, 1 aktuális ZIP, külön TXT-jelentés és JSON-jegyzék |
| Eredetik és ZIP | Az összes forráslenyomat egyezik. A fájlnevek, sorrend, CRC, SHA-256, időpontok és a visszaolvasott tördelés megfelelnek. |

A repóból és egy külön virtuális környezetbe, függőségek nélkül telepített végső csomagból futtatott `workflow verify --folder` teljes adateredménye egyezett. A ZIP SHA-256 lenyomata `4d10ffcffd33496282f33a24a11742cba3253bee093639b281409ecdbffd6a12`. A források, a modell válaszai, a munkatér és az átadási fájlok a verziókezelésen kívül maradnak.

## Mi történt menet közben?

- A valós munkához az agent a termék CLI-műveleteit és az azokhoz tartozó szöveges bemeneteket használta. Nem volt külön pilotprogram, közvetlen SRT- vagy adatbázis-szerkesztés, képernyővezérlés, külső fordítószolgáltatás vagy epizódonkénti emberi jóváhagyás.
- A próba közben két termékhibát javítottunk. A PowerShell csövén érkező UTF-8 bájtsorrendjelet a fájlokkal azonos módon kezeli a kliens. A külön sorban álló beszélőcímkét a tördelés megváltoztatása után is felismeri. Mindkét esetre regressziós teszt készült. A valós próba egy folytatott futás volt, a két javítás után a teljes végállapotot újra ellenőriztük.
- Az első csomagolást két beszélőjelzés megállította. Az E03 171–172. bejegyzésében a megszólalás elejét a forrás szerinti helyre igazítottuk, az E06 90. bejegyzésében a szerep után került a sorszám. A 8. rész lezárása után érkezett két javítást az elavult fordítási csomag már nem fogadta. Ezeket a mentett szöveg alapján a felülvizsgálatban javítottuk, köztük a láb és méter közti átváltást.
- Az E13 egyik határán egy kétszer fordított igét az egymás melletti szövegek összevetése mutatott ki. Az olvashatósági lista alapján rövidítettünk több nagyon gyors megszólalást is. Az első kész ZIP után további négy rész változott. A régi ZIP elvesztette az aktuális státuszát. A vele számoló előnézeteket újra kellett kérni. A normál folytatásból készült a fenti végleges csomag.
- A 14 folytatás tartalmazza a javítások utáni frissítéseket. A naplóban nulla bejelentett kerülőút és nulla külön bejelentett újrapróbálkozás szerepel. Ez utóbbi számláló nem méri az összes klienshívást. Előfordult átmeneti `workspace_busy` állapotlekérés, elutasított előnézet és elavult csomag is. A folytatáshoz az eszköz saját állapotát és nyugtáit használtuk.

## Olvashatóság és további kockázatok

| Szöveg | 20 karakter/mp felett | Ebből 30 felett | 42 karakternél hosszabb sorral | Két sornál több |
|---|---:|---:|---:|---:|
| Angol forrás | 3720 | 409 | 5 | 407 |
| Előző próba magyar kimenete | 3319 | 312 | 0 | 59 |
| M4 mentett magyar szöveg | 3065 | 338 | 586 | 99 |
| M4 magyar SRT a ZIP-ben | 3048 | 331 | 0 | 132 |

A táblázat bejegyzéseket számol. A két magyar futás fordítása eltér. A végső tördelés megszüntette a 42 karakternél hosszabb sorokat, közben több szöveg került harmadik sorba. A sortörésre cserélt szóköz nem növeli a látható karakterek számát. Az előző kimenethez képest 271-gyel kevesebb a 20 karakter/mp feletti jelzés, 19-cel több a 30 feletti és 73-mal több a két sort meghaladó. A gyors dialógusok, szerepcímkék, hangjelzések és stáblisták rövidítésénél a tartalom megőrzése és az eredeti időzítés elsőbbséget kapott.

A jelzések száma nem azonos a hibás fordítások számával. A lista tartalmaz forrásoldali jelzéseket, jelenetbizonyítékokat, ismétléseket, részleges kiemeléseket és ellenőrizendő szakaszhatárokat is. A magyarra fordított szerepnevek és egyes ragozott tulajdonnevek téves riasztást adhatnak. Az ismétlődő párbeszéd jelentését és az egyes mondatrészek helyét továbbra is nyelvileg kell megítélni. A videós minták csak javaslatok. Lejátszásos ellenőrzés nem történt.

## Független próbák és megismétlés

| Feladatok | Ellenőrzés |
|---|---|
| M4-01–03 | [Külön folyamatú HTTP](../tests/tool/test_http_api.py), azonos munkatér, elveszett válasz, nyugta, mentés és helyreállítás, áttérés a 4-es sémáról |
| M4-04–06 | [Import](../tests/tool/test_collection.py) hibás, ismételt, hiányos és eltérő változatokkal, megszakítás a nyolcadik fájlnál és folytatás |
| M4-07–10 | [Munkafolyamat](../tests/tool/test_workflow.py) 20 generált résszel, lap- és szakaszhatárral, új klienssel, szünettel és védett kézi javítással |
| M4-11–15 | [Keresés és döntések](../tests/tool/test_review.py), öröklés, hatásvizsgálat, ragos alakok, változatlan vázlat átvétele és elavult terv elutasítása |
| M4-16–20 | Forrás és cél mérése, SDH és kiemelés, szűrhető lista, védett sorok, csoportos javítás és visszakereshető előzmény |
| M4-21–25 | Módosult és hiányzó fájl, sikertelen export, sérült ZIP, új revízió, azonos HTTP-s és [böngészős letöltés](../tests/web/season_smoke.py), külön jelentések |
| M4-26–28 | Szerződés, telepített CLI, önálló felirat, teljes valós évad, külön [felügyelt filmgyűjtemény](../tests/tool/test_supervised_collection.py) |

A felügyelt próba generált demóadatot használt. Két film, az egyikből két vágat, összesen három fájl és kilenc időzített bejegyzés szerepelt benne. Minden CLI-lépés új folyamatban futott. Szünetben a teszt egy kézi javítást védetté tett. A régi csomagot a rendszer elutasította, csak az érintett egység írható részét kellett újra beküldeni. A ZIP-ben a megfelelő vágat megőrizte a javítást. Egy kézi és nyolc agentes jóváhagyás maradt. A felületet külön, szintetikus példákon ellenőriztük.

A szolgáltatás 212, a szerződés 7, a webes állapotkezelés 20 tesztje és három böngészős próba sikerült. A böngészős próbákhoz Playwright és Chromium szükséges.

~~~powershell
python -S -m unittest discover -s tests/tool -q
python -m unittest discover -s tests/contracts -q
node --test tests/web/test_season.mjs tests/web/test_editor_state.mjs
python tests/web/season_smoke.py
python tests/web/context_smoke.py
python tests/web/library_smoke.py
~~~

A valós futás megismétléséhez az [agentes útmutató](workflow-m4.md) lépéseit új munkatérben kell elvégezni. Már elkészült futás esetén a következő két olvasási művelet elég az állapot és az eredeti mappa ellenőrzéséhez. A változók a helyi munkatér és a teljes kiválasztott forrásmappa abszolút útvonalát jelölik.

~~~powershell
subtitle-assistant --workspace $work workflow status --brief --json
subtitle-assistant --workspace $work workflow verify --folder $source --json
~~~
