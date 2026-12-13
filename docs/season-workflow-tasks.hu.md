# M4 – Egy évad vagy filmgyűjtemény a felvételtől a letöltésig

**28/28 feladat teljesült · 2026-12-13 · [Átvételi jegyzőkönyv](m4-acceptance.hu.md)**

A felhasználó egyszer kijelöli a mappát vagy a fájlokat, megadja a célhelyet és a nyelvpárt, majd elindítja a munkát. Már felvett évadot, évadokra nem bontott sorozatot vagy filmgyűjteményt is választhat. A külső agent sorban feldolgozza a feliratokat. A végén egyetlen ZIP tölthető le. Hibamentes futáskor közben senkinek sem kell újabb epizódot indítania, fájlokat másolnia, nyugtákat egyeztetnie vagy szöveget jóváhagynia. A felügyelet és a kézi javítás végig elérhető.

Az [M4 mérföldkő](tool-first-development-plan.md) mind a 28 feladatát ebben a listában követjük. Az alábbi hét terület közös átvétellel zárul. A függőségek és a hibapróbák a dokumentum végén találhatók.

A kész műveleteket az [1.4-es szerződés](tool-v1-contract.md) és az [agentes útmutató](workflow-m4.md) írja le. Az 1–3. és 7–10. feladat tesztjei a test_http_api.py és test_workflow.py fájlban vannak. A felvételt és az átadást a test_collection.py, a keresést, döntéseket és javításokat a test_review.py, a közös böngészős utat a season_smoke.py ellenőrzi. Az ellenőrzőlista fejlesztési státuszt jelöl. Az önálló évadpróba és a felügyelt filmgyűjtemény eredményét az [átvételi jegyzőkönyv](m4-acceptance.hu.md) tartalmazza.

## Mit igazolt az M4 előtti próba?

Az első, M4 előtti próba alapja a `08449411` változat, az 1.3-as szerződés és a [projektkönyvtár](project-library.hu.md). A 4-es séma már kezeli a filmeket, változatokat, évadokat, a helyi kivételeket, az örökölt szabályokat és a fordítási sort. A felület több fájlt is megnyit, majd fájlonként több műveletet végez. A próba az agent útját vizsgálta. Az eredeti feliratok, fordítások és a helyi tesztmunkatér tartalma nem részei a repónak.

| Tapasztalat | Kapcsolódó feladat |
|---|---|
| A helyi HTTP-szerver kész állapotot jelzett, de külön kliensből időtúllépést kaptunk. A pontos ok nyitott. A hivatalos JSON CLI működött. Az első export nyugtájának azonosítóját a próbakliens rossz mezőben kereste. | M4-01–03 |
| 20 külön import, 53 könyvtárművelet. A sorrendet és a besorolást az agent állította össze. Két fájl nevéből hiányzott az SDH-jelölés. | M4-04–06 |
| A lapozást, a munkaszakaszok átadását és a 366 írás nyugtáit helyi segédprogramok kezelték. Egy hangjelzés két szakasz vázlatába is bekerült, ezt beküldés előtt kellett kiszűrni. | M4-07–10 |
| 10 közös döntés, 20 történet, 299 jelenet. A visszautalásokhoz külön stíluslap és keresés kellett. Hat alkalommal új csomag készült, egyszer egy névelő javítása 73 jelzés elvárt verzióját módosította. | M4-11–15 |
| 18 szótári jelzés magyar névalakok miatt, 139 részleges formázási jelzés. Külön kellett vizsgálni az olvashatóságot, a beszélők kilétét, a megszólításokat és a forrás ellentmondásait. 73 egyedi utólagos szerkesztés történt. | M4-15–20 |
| A sor a fordítás után tovább tudott lépni. Javítás után a korábbi export továbbra is létezett. A ZIP-et, a fájlok visszaellenőrzését és az évadjelentést külön kellett elkészíteni. | M4-21–25 |
| 20/20 kész rész, 16 007 egység, 18 788 időzített bejegyzés. A folyamatos próba nem vizsgálta a megszakítás utáni helyreállítást, a böngészős letöltést vagy a videós elfogadást. | M4-26–28 |

## 1. Megbízható kapcsolat és folytatható műveletek

A kapcsolat és az adatkezelés kiindulópontjai a [tool.py](../subtitle_translator/tool.py), [http_api.py](../subtitle_translator/project/http_api.py), [common.py](../subtitle_translator/project/common.py) és a [store.py](../subtitle_translator/project/store.py).

- [x] **M4-01 · A HTTP-kapcsolat tényleges ellenőrzése.** Külön folyamatból reprodukáljuk az indítást és a kliens kapcsolódását Windowson. Különüljön el a cím közzététele, a sikeres `health` és az azonos munkatérben sikeres hitelesített `doctor`. Naplózzuk a szakaszt, eltelt időt és a konkrét hibát titkok nélkül.
  - **Elfogadási próba** — késleltetett indulás, elavult regisztráció, foglalt munkatér, hibás azonosítás és elérhetetlen végpont esetén sincs hamis siker vagy másik szerver leállítása. Dokumentáljuk a környezeti korlátot is, ha a hiba csak izolált folyamatok között jelentkezik.
- [x] **M4-02 · Közös kérés- és nyugtakezelés.** A támogatott kliens mentse írás előtt a pontos kérést és UUID-t, a válasz felső szintjéről olvassa a `request_id` mezőt. Bizonytalan eredménynél először `request.receipt`, majd szükség esetén az eredmény és a fájl lenyomatának ellenőrzése következzen.
  - **Elfogadási próba** — elveszett válasz, függő nyugta és HTTP-ről azonos munkatérbeli CLI-re váltás után is egyetlen hatás marad. Azonos UUID eltérő kéréssel ütközést jelez. Amíg a kimenetel ismeretlen, a kliens nem ismétli meg az írást új azonosítóval.
- [x] **M4-03 · Tartós futás és helyreállítható munkatér.** Mentsük a futás azonosítóját, a kijelölést, a beállításokat, a feliratonkénti utolsó igazolt lépést, a kapcsolódó csomagot, nyugtát és a következő teendőt. Legyen verziózott átállás a 4-es sémáról, ha változik a tárolás.
  - **Elfogadási próba** — külön másolat mentése, visszaállítása és újranyitása után azonosak a források, kézi javítások, szabályok és nyitott ügyek. A mentés nem visz át belépési adatokat vagy élő szerverregisztrációt. Hiányzó exportnál az állapot újraellenőrizhető.

## 2. Mappa vagy fájllista felvétele

A felvétel kiindulópontjai a [service.py](../subtitle_translator/project/service.py), [library.py](../subtitle_translator/project/library.py), [library.mjs](../subtitle_translator/web/library.mjs) és a [srt.py](../subtitle_translator/project/srt.py).

- [x] **M4-04 · Közös, írásmentes importelőnézet.** Ugyanaz a művelet szolgálja ki a CLI-t, a helyi API-t és a többfájlos felületet. Fájlonként legyen cím, célhely, évad és rész vagy film és változat, nyelvpár, kódolás, SDH-jelölés, jelzésszám, lenyomat és felismerési bizonytalanság.
  - **Elfogadási próba** — kevert sorrendű, ékezetes fájlnevek, számozatlan filmek, kétféle nyelvkód és hiányzó SDH-jelölés is megjelenik. Az ismeretlen érték látható, a felismert adatok felülbírálhatók. Böngészőből csak a ténylegesen átadott fájlok olvashatók.
- [x] **M4-05 · Ütközések, hiányok és változatok rendezése.** Külön jelezzük a sorszámhézagot, az azonos sorszámú eltérő feliratot, a már létező besorolást, az azonos bájttartalmat, a hibás SRT-t és az eltérő nyelvpárt.
  - **Elfogadási próba** — a rendszer meglévő elemhez rendelést, külön változatot, javítást vagy kihagyást kínál, nem dönt egyedül kétértelmű egyezésnél. Ellenőrzi a számsorrendet, filmeknél megőrzi a megadott sorrendet. A lista végén hiányzó epizódot csak ismert elvárt darabszám alapján jelzi.
- [x] **M4-06 · Egyetlen folytatható felvételi művelet.** Az ellenőrzött tervből hozzuk létre vagy használjuk újra a csoportokat, importáljuk és soroljuk be a feliratokat, majd rögzítsük a kiválasztott sorrendet. A művelet induláskor ellenőrizze újra a terv verzióját és a forrásokat.
  - **Elfogadási próba** — leállás az import és besorolás között, majd újraindítás a nyolcadik fájlnál. A már igazolt lépések nem ismétlődnek, nincs árva vagy kettős projekt. Böngészős újrakiválasztáskor tartalom alapján egyeztet. Közben módosult fájlt nem vesz fel csendben.

## 3. Az agent végig tudja vinni a munkát

A vezérlés kiindulópontjai a [queue.py](../subtitle_translator/project/queue.py), [translation.py](../subtitle_translator/project/translation.py), [context.py](../subtitle_translator/project/context.py) és a [grouping.py](../subtitle_translator/project/grouping.py).

- [x] **M4-07 · Egy indítás és egy folytatási pont.** Az agent forrásmappából vagy kész kijelölésből indíthasson futást. A szolgáltatás a mentett állapotból adja vissza a következő feladatot és bemenetét a kontextuselemzéstől a fordításon, ellenőrzésen és javításon át a csomagolásig. A csatlakozott agent rögzítse a közös szereplőket, kapcsolatokat és kifejezéseket, majd részenként a történetet és a forrással alátámasztott jeleneteket. A csomag már a mentett döntésekkel jusson el a fordító agenthez.
  - **Elfogadási próba** — a második rész a közös döntések ismételt megadása nélkül készül el. Szabályos bemenetnél nem kell epizódonkénti emberi kérés, külön Python-vezérlő vagy közvetlen adatbázis-hozzáférés. Agent nélkül a felület várakozást jelez, nem színlel fordítást.
- [x] **M4-08 · Lapozás és egyértelmű munkaszakaszok.** A kliens automatikusan járja be az elemzési oldalakat. Csak teljes fordítási egységek kerülhetnek külön szakaszokba. A kontextusként olvasható szomszédok, a kézzel védett sorok és az írható azonosítók minden nézetben különüljenek el.
  - **Elfogadási próba** — egy több időzítésből álló mondat az oldalhatáron és egy hangjelzés a 600. helyen pontosan egyszer írható. Több részfeladat válaszából a hiány, duplázás, idegen azonosító és rossz sorrend mentés előtt azonosítható. A sorban egyszerre egy felirat aktív.
- [x] **M4-09 · Folytatás, szünet és hibakezelés.** Kapcsoljuk a futást a meglévő sorhoz, a feliratonkénti állapothoz és az agent életjeléhez. Új kliens az utolsó igazolt lépéstől folytasson, élő csomagot használjon újra, elavultnál kérjen frisset. A már elkészült fordítás exporthibáját külön lehessen újrapróbálni.
  - **Elfogadási próba** — megszakítás, szünet, leállítás, lejárt életjel és kliensváltás után nincs párhuzamos dupla munka, kihagyott rész vagy elveszett jóváhagyás. A blokkolás oka és a feloldó lépés látszik.
- [x] **M4-10 · Közös felügyeleti nézet.** A könyvtárban jelenjen meg az aktuális rész, fázis, utolsó aktivitás, kész jelzések, ellenőrizendő helyek és az exportok állapota. A sor és az egyedi munka vezérlése legyen megkülönböztethető.
  - **Elfogadási próba** — automatikus frissítés mellett a mentetlen szerkesztés megmarad, a szünetkérés elkülönül a visszaigazolt szünettől, a felhasználó az érintett sorhoz ugorhat és visszatérhet a futáshoz.

## 4. Folytonosság a részek és filmek között

A meglévő [kontextuskezelés](../subtitle_translator/project/context.py), [szójegyzék](../subtitle_translator/project/story.py) és [öröklés](../subtitle_translator/project/library.py) kibővítése.

- [x] **M4-11 · Kétnyelvű kereső és visszaugrás.** Keresés a kiválasztott sorozatban, évadban, filmgyűjteményben vagy változatban, forrásban és célban, nevekre, aliasokra és kifejezésekre. Találatonként legyen epizód vagy film, időpont, környező párbeszéd, fordítás és aktuális ellenőrzési állapot.
  - **Elfogadási próba** — egy harmadik részben megmagyarázott becenevet az ötödik rész fordításakor vissza lehet keresni. Találatról megnyitható a pontos jelzés. Módosítás, áthelyezés vagy lomtárba helyezés után a találat és a hozzáférési kör is frissül.
- [x] **M4-12 · Közös fordítási szabályok és változó megszólítások.** A találatból lehessen a meglévő közös döntések közé menteni nevet, szakkifejezést, rangot, becenevet, visszatérő mondatot vagy megszólítást. Őrizzük meg a visszakereshető eredetet, a nyelvpárt, az indoklást és az érvényességi kört.
  - **Elfogadási próba** — két szereplő egy adott jelenettől tegeződik. A korábbi jelenetek és az ellenkező irányú megszólítás változatlanok, a későbbi részek megkapják a helyes alakot. Egy film helyi kivétele nem terjed át a többi filmre. A következő agent külön szövegfájl nélkül is megkapja a döntéseket.
- [x] **M4-13 · Hatásvizsgálat mentés előtt.** Mutassuk meg helyi vagy örökölt szabály, jelenethatár, kivétel, átsorolás és közössé tett döntés változtatásakor az érintett projekteket, egységeket, védett sorokat, aktív csomagokat és letöltéseket. A számítás ugyanazt az öröklési logikát használja, mint a mentés.
  - **Elfogadási próba** — a 73 jelzést érintő leírásmódosítás előnézete és tényleges hatása egyezik. Közben változó adatoknál új előnézet kell. Pusztán a leírás hasonlósága alapján nem marad jóváhagyva egy megváltozott jelentés.
- [x] **M4-14 · Meglévő munka átvétele friss csomagba.** Tartsuk meg a még be nem küldött vázlatot is. Elavult csomagból csak változatlan azonosítójú, forrású, időzítésű, egységhatárú, effektív kontextusú és írási jogosultságú munka legyen átvehető. A többit különbséggel együtt újra kell ellenőrizni.
  - **Elfogadási próba** — a régi beküldést továbbra is visszautasítja a szolgáltatás. Csak az érintett egységek kerülnek újra sorra, a kézi javítás sértetlen. Kész korábbi részt érintő szabálymódosításnál a sor megmutatja, miért nyílt újra az a rész.
- [x] **M4-15 · Magyar névalakok és kontextusfüggő terminológia.** Bővítsük a már létező `forms` és `aliases` kezelést. Egy találatnál legyen külön válasz az egyszeri elfogadásra, új ragozott alak felvételére és valódi javításra. A döntés hatóköre legyen látható.
  - **Elfogadási próba** — ragos és kötőjeles tulajdonnevek, helynévből képzett melléknév, hasonló kezdetű másik név, valamint a hajó kapitánya és a tűzoltó százados külön esete. A 18 korábbi jelzés megfelelői indokolhatóan kezelhetők, egy szándékosan elrontott név továbbra is feltűnik. Nincs általános szókezdet-egyezés vagy vak szövegcsere.

## 5. Minőségellenőrzés és javítás

A [tördelő](../subtitle_translator/formatting.py), az [egységellenőrzés](../subtitle_translator/project/grouping.py), az [előzmények](../subtitle_translator/project/translation.py) és a [szerkesztő](../subtitle_translator/web/app.js) közös eredményt használjon.

- [x] **M4-16 · Olvashatóság mérése a végleges tördeléssel.** Mérjük forrásban és célban a látható sorhosszt, sorok számát, időtartamot és karakter/másodperc értéket. A pilot kiinduló szűrői a 20 és 30 karakter/másodperc, 42 karakter/sor és két sor. Ezek állítható figyelmeztetések.
  - **Elfogadási próba** — a HTML-címkék nem számítanak, az entitások látható alakja, a szóközök és a hangjelzések igen. A sortörés kezelését dokumentáljuk. A szerkesztett és az exportált szöveg eltérése látható. A rövidítés javaslatként ellenőrizhető, az eszköz nem módosít időpontot vagy vág le szöveget.
- [x] **M4-17 · SDH, dalszöveg és részleges formázás.** Egészítsük ki a meglévő címke-, beszélőváltás-, hangjegy- és szögleteszárójel-ellenőrzést a zárójeles hangjelzések, dalszöveget keretező csillagok, beszélőcímkék, színes kreditek és több jelzésen átívelő kiemelések eseteivel.
  - **Elfogadási próba** — szándékosan elvesztett marker, megváltozott szín és tévesen kibővített dőlt rész felismerhető. A forrást és a célt kiemelve, egymás mellett lehessen ellenőrizni, ha a magyar szórend miatt a hangsúly máshová kerül. A közönséges zárójel vagy csillag önmagában nem hiba. A kétféle felirat együtt is kezelhető.
- [x] **M4-18 · Nyelvi folytonosság és forrásbizonytalanság.** Az agent kapjon összehasonlítást ismétlődő párbeszédekről, összefoglalókról és szakaszhatárokról. Ellenőrizze a fordítatlan szöveget, neveket, egy-egy kilógó tegezést, a szereplők felcserélését és a jelenetleírás állításait a forráshelyekkel együtt.
  - **Elfogadási próba** — elírt beszélőnév, név nélküli megszólalás, két nyelven eltérő kapcsolat és bizonytalan félrehallás külön rögzíthető. Címeket, dalszerzőket és tulajdonneveket ne minősítsen automatikusan lefordítatlannak. Bizonyíték nélkül a beszélő ismeretlen maradhat.
- [x] **M4-19 · Egyetlen szűrhető ellenőrzési lista.** Különüljön el a blokkoló hiba, az agent által rendezhető észrevétel és az opcionális videós minta. A lista tartalmazzon időpontot, jelzésazonosítót, okot, bizonyítékot, döntést és revíziót. A GUI-ból a párbeszédre lehessen ugrani, a CLI-ből időpontos listát lehessen exportálni.
  - **Elfogadási próba** — az üres `issue.list` mellett is látszanak a formázási és szótári jelzések. Egy rendezett észrevétel nem jelenik meg újra változatlan szövegre. A hibás sor nem nyilvánítható késznek egy figyelmeztetés elrejtésével.
- [x] **M4-20 · Több javítás ellenőrzött mentése.** Legyen előnézet és csoportos beküldés javításonkénti azonosítóval, eredeti és új szöveggel, indokkal, szerzővel és visszaállítható előzményekkel. A védett kézi célhoz javaslat készülhet.
  - **Elfogadási próba** — több rövidítés és névjavítás közben érkező kézi módosításnál az ütközés látható, nincs csendes felülírás vagy bizonytalan részleges siker. Csak a megváltozott helyeken kell újraellenőrzés. A visszaállítás is frissíti a letöltési állapotot.

## 6. Letölthető eredmény

A [projektvalidálás és export](../subtitle_translator/project/service.py), a [fordítási sor](../subtitle_translator/project/queue.py), a [helyi HTTP-kiszolgáló](../subtitle_translator/project/http_api.py) és a [felület állapotkezelése](../subtitle_translator/web/state.mjs) ugyanazt a készültséget mutassa.

- [x] **M4-21 · Fordítás, fájl és csomag külön állapota.** Tartsuk meg a fordítási sor `completed` jelentését. A `target_ready` az exportálhatóságot mutatja. Külön tároljuk, melyik revízióhoz van ellenőrzött célfájl, és melyik kijelöléshez aktuális a ZIP.
  - **Elfogadási próba** — egy utólagos javítás után 20/20 fordítás lehet kész, miközben csak 19/20 fájl aktuális. A korábbi nyugta továbbra is igazolja a régi exportot, a régi ZIP nem jelenik meg frissként. A sor átrendezése csak a sorrendtől függő csomagot érinti.
- [x] **M4-22 · Automatikus, ellenőrzött export feliratonként.** Minden kész feliratnál ellenőrizzük a tényleges célkészenlétet, a forrás épségét, a jóváhagyásokat és a blokkoló hibákat. Friss kimeneti helyre exportáljunk, majd olvassuk vissza a fájlt. Ellenőrizzük a nyugtát, SHA-256 lenyomatot, darabszámot, sorrendet, időket és a formázott célszöveget.
  - **Elfogadási próba** — az eredeti archívum bájtpontos marad. A cél a legutóbbi engedélyezett időzítést követi. Hiányzó, sérült vagy közben elavult fájl javítható újrafordítás és a korábbi fájl felülírása nélkül.
- [x] **M4-23 · Egyetlen ZIP a teljes kijelöléshez.** Az összeállítás rögzítse a sorrendet, változatokat és revíziókat, ütközésmentes fájlneveket adjon a célnyelv, az SDH-jelölés és a változat alapján. Csak az aktuális, ellenőrzött cél-SRT-ket tartalmazza. Közzététel előtt ellenőrizzük ismét a kijelölést, a fájlokat, a ZIP tartalomjegyzékét, CRC-jét és az egyes fájlok lenyomatát.
  - **Elfogadási próba** — azonos nevű filmek, két vágat és eltérő nyelvek sem írják felül egymást. Nincs abszolút vagy kilépő útvonal, forrás, napló vagy titok. Megszakításkor nincs félkész letöltés. Egy javításkor csak a szükséges SRT készül újra.
- [x] **M4-24 · Letöltés a könyvtárból és az agent felületéről.** A sorozat, évad, filmgyűjtemény és film mutassa a fordítás és a letölthető fájlok darabszámát. Egy művelettel lehessen kérni a teljes csomagot és külön az egyes feliratokat. A hiányzó résznél legyen konkrét ok és folytatási lehetőség.
  - **Elfogadási próba** — a régi böngészőlap sem ad ki elavult ZIP-et. A meglévő, külön megerősített piszkozatletöltést nem szabad összekeverni a kész eredménnyel. A letöltés az engedélyezett munkatérben marad, az agentnek nincs szüksége böngészőre.
- [x] **M4-25 · Olvasható és gépi ellenőrzési jelentés.** A futás végén a ZIP mellett külön készüljön rövid összefoglaló és géppel olvasható jegyzék. Tartalmazza a sorrendet, verziókat, forrás- és célellenőrzéseket, nyugták eredményét, darabszámokat, javításokat, minőségi jelzéseket, időpontos mintákat, újraindításokat és szükséges kerülőutakat.
  - **Elfogadási próba** — mérhető a kézi lépések, újrapróbálások és ismétlődő műveletek száma, valamint a betöltött kontextus mennyisége. A jelentésből ellenőrizhető a ZIP tartalma, és egyértelmű, mi volt technikai, agent általi, emberi vagy videós ellenőrzés. Alapból nincs benne teljes párbeszéd, személyes útvonal vagy hozzáférési adat.

## 7. A teljes csomag közös átvétele

- [x] **M4-26 · Szerződés, telepített eszköz és útmutatók.** A közös szolgáltatás műveleteit fedje le a CLI, helyi API, `capabilities`, [JSON-séma](schemas/tool-v1.schema.json), [OpenAPI](schemas/tool-v1.openapi.json), [skill](../skills/subtitle-assistant/SKILL.md), [agentes leírás](agent-tool-workflow.md) és [GUI-útmutató](gui-preview.md). Egyeztessük az aktuális verziókat, a szerződés táblázatában még `user_version=3` szerepel a 4-es séma mellett.
  - **Elfogadási próba** — a repóból és frissen telepített csomagból is felfedezhető az indítás, folytatás, ellenőrzés és letöltés. A nyugtaazonosító helyét valós siker- és hibaválasszal teszteljük. A régi egyfeliratos kliens továbbra is működik.
- [x] **M4-27 · Automatizált végponttól végpontig tartó regressziós próbák.** Készítsünk jogtisztán megosztható, saját demóadatot egy 20 részes évadhoz, egy többfilmes gyűjteményhez két vágattal és egy önálló SRT-hez. A modell nélküli próbákban előre megírt tesztválaszokat használjunk a valódi műveleteken át.
  - **Elfogadási próba** — a lent felsorolt hibákat célzottan előidézzük, majd új folyamatból ellenőrizzük a mentett állapotot. Legyen külön HTTP-s és böngészős ZIP-letöltés, azonos fájltartalommal. A teszt nem támaszkodik személyes feliratokra.
- [x] **M4-28 · Új, önálló teljes próba és felügyelt változat.** Friss, elkülönített munkatérben ismételjük meg a valós évadot a szállított eszközzel, saját modelljét használó agenttel. Külön próbáljunk ki egy filmsorozatot, több változatot és egy megszakított, kézzel javított munkát.
  - **Elfogadási próba** — az eredeti évadnál 20/20 aktuális magyar SRT, 18 788 időzített bejegyzés, 0 hiányzó vagy kettős azonosító, 0 nyitott blokkoló hiba, változatlan eredetik és időzítések, egyetlen ellenőrzött ZIP. A sikeres agentpróbához nem kell egyedi segédprogram, közvetlen adatbázis- vagy SRT-módosítás, képernyővezérlés vagy részenkénti emberi beavatkozás. A felügyelt változatban a tulajdonos szerkesztése elsőbbséget élvez.

## Függőségek és ellenőrzési terv

| Együtt fejleszthető terület | Szükséges közös döntés | Bizonyíték |
|---|---|---|
| Kapcsolat, nyugták, tárolás · M4-01–03 | Egységes futásazonosító, válasz és visszaállítási szabály | Második folyamat azonos munkatéren felismeri a legutóbbi sikeres lépést |
| Felvétel · M4-04–06 | Az előnézet önállóan fejleszthető. A mentéshez M4-02–03 szükséges. | Fájlonkénti döntések és egy változatlan sorrendű kijelölés |
| Kontextus és minőség · M4-11–20 | A keresés és a mérések a jelenlegi adatokon indulhatnak. Mentéskor M4-02–03, az átvételhez M4-08 és M4-13 kell. | Az agent és a felület ugyanazokat a változásokat, kérdéseket és védett helyeket látja |
| Vezérlés és letöltés · M4-07–10, M4-21–25 | A futás a kijelölést, a rendezett blokkoló tételeket és az aktuális revíziókat használja. | A kijelölt feliratok, a letöltött ZIP és a jelentés egyeznek |
| Dokumentáció és tesztek · M4-26–28 | Az egyes műveletekkel együtt készülnek. A teljes próba az összes útvonalat együtt méri. | Egy közös elfogadási jegyzőkönyv az eltérésekkel és a még nyitott döntésekkel |

| Előidézett helyzet | Kötelező eredmény újranyitás után |
|---|---|
| Import mentve, a besorolás vagy a válasz hiányzik | Az eredeti nyugta alapján pontosan egy projekt és egy besorolás marad |
| Kontextus mentése közben leállás, majd szerkesztés másik kliensből | Egyértelmű verzió és érintettlista, nincs régi csomaggal felülírt munka |
| Beküldés után elveszett válasz, lejárt életjel vagy kért szünet | Egyetlen beküldés, ismert folytatási pont, szünet alatt nincs továbblépés |
| Kézi forrás-, cél- vagy időjavítás aktív csomag mellett | A kézzel mentett érték és az előzmény megmarad, csak az érintett egység szorul új ellenőrzésre |
| Export közben megtelt lemez, törölt vagy módosított fájl | A fordítás megmarad, a hiányzó hiteles fájl külön pótolható |
| ZIP-készítés közben új revízió, átrendezés vagy megszakítás | A régi összeállítás nem kap aktuális státuszt. Ellenőrzés után egy érvényes csomag tölthető le |

Az automatizált ellenőrzések a [szolgáltatási tesztek](../tests/tool/), a [szerkesztő állapottesztje](../tests/web/test_editor_state.mjs), a [könyvtár](../tests/web/library_smoke.py) és a [kontextus](../tests/web/context_smoke.py) böngészős próbái.

```powershell
python -S -m unittest discover -s tests/tool -q
node --test tests/web/test_editor_state.mjs
python tests/web/library_smoke.py
python tests/web/context_smoke.py
python tests/web/season_smoke.py
node --test tests/web/test_season.mjs
python -m unittest discover -s tests/contracts -q
```

A három böngészős próbához Playwright és Chromium kell. Ezek a felület külön ellenőrzései. Az agent normál munkája továbbra is működjön böngésző, külső fordítószolgáltatás, OAuth és Obsidian nélkül.

**Összehasonlítási alap.** A korábbi magyar célszövegben 3319 jelzés volt 20, ebből 312 volt 30 karakter/másodperc felett. 59 jelzés két sornál hosszabb volt. A 42 látható karaktert egy sor sem lépte túl. Az új mérésnél külön közöljük a mentett és a ténylegesen exportált szöveg eredményét, valamint a változás okait. A darabszámok összehasonlításra szolgálnak. Egy gyors szakasz megoldása nem járhat jelentésvesztéssel vagy automatikus időzítésmódosítással.

**Lezárás.** A közös átadás része az egyfeliratos működés megőrzése, az önálló teljes futás, a kézi beavatkozásos próba, a hiba utáni folytatás és a letöltött csomag visszaellenőrzése. A videós nyelvi elfogadást csak tényleges lejátszás után lehet igazolni. A képkocka-elemzés és a beszédfelismerés megmarad a külön M8 és M9 tervben.
