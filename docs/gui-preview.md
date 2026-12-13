# Feliratműhely — felügyelt szerkesztés és kontextus

Az M7a és M7b felülete a közös helyi projektet kezeli. A mentések ugyanazt a
revíziós API-t használják, mint az agent. Nincs külön modellbelépés vagy MCP.
Joe az M7a fő kézi próbáját visszaigazolta. Az M7b technikai próbája és
[nyitott használati elfogadása](m3-m7b-pilot.md) külön követhető.

## Megnyitás és munkatér

A repository gyökeréből az indító elindítja vagy eléri a helyi kiszolgálót,
és megnyitja a böngészőt:

```powershell
.\Start-SubtitleAssistant.cmd
```

Az alapmunkatér `.local/subtitle-assistant`. Új próbához válassz új mappát.

```powershell
.\Start-SubtitleAssistant.cmd --workspace ".local\context-sandbox"
```

A munkatér útvonala az oldalsáv alján látszik. Az adatok ebben a könyvtárban,
`workspace.sqlite3` adatbázisban maradnak; másik munkatér megnyitása másik
projektlistát mutat. A böngésző URL-je önmagában nem indítja el a kiszolgálót.

A [projektkönyvtárban](project-library.hu.md) a **＋** gombbal hozhatsz létre
filmet, sorozatot vagy gyűjteményt. A **…** menüben átnevezhetsz, áthelyezhetsz
és visszaállíthatóan törölhetsz. Egyszerre több SRT-t is megnyithatsz.

Korábbi munkatérben a **Munkatér frissítése** gombbal kérhető az 5-ös séma.
Előbb zárd be a régi klienseket. A frissítés ellenőrzött mentést készít, meglévő
mentés esetén megáll. Ugyanahhoz a futó régi kiszolgálóhoz csatlakozva előbb
a régi folyamatot kell leállítani a mentések befejezése után.

## Évad vagy filmgyűjtemény fordítása

1. Válaszd ki együtt a feliratokat. Az előnézetben ellenőrizd a nyelvpárt, az évadot, a számozást, a hiányokat és az SDH-jelölést. A hiányzó jelölés bizonytalan. Két vágat ugyanahhoz a filmhez tartozhat eltérő változatnévvel.
2. Vedd fel a kijelölést a kívánt sorrendben. Az [agent](workflow-m4.md) a közös munkatérben végzi a fordítást. Amíg nem csatlakozik, a felület várakozik. A sor szüneteltetése az összes kijelölt részre hat. Az egyedi munka külön vezérelhető.
3. A **Keresés és ellenőrzés** nézetben mindkét nyelven kereshetsz. A találatról a pontos jelzéshez ugorhatsz. A közös szabály és a javítások mentése előtt nézd át a hatásukat, majd válaszd a **Módosítás mentése** gombot. A védett célszövegre javaslat érkezhet. A ragozott névalak felvétele külön döntés az egyszeri elfogadástól.
4. A **Futás és letöltések** nézet külön mutatja a kész fordításokat, az ellenőrzött fájlokat és a ZIP-et. Utólagos javításkor a szükséges fájlokat újra elő kell állítani. A ZIP csak kész SRT-ket tartalmaz. Mellette olvasható és gépi jelentés is elérhető. A jelölt munkaváltozat külön marad.

## Egy megszólítás javítása

1. A listában a szövegre kattintva rögtön a megfelelő szerkesztőmezőbe kerülsz.
   A sorszám csak kijelöl. Az Enter a fordítást, a Shift+Enter a forrást nyitja.
2. A **Jelenetek** alatt időrések és szöveges jelek alapján javasolt határokat
   találsz. A **Határok szerkesztése** megnyitja a tartományt. A jelenet nem
   vághat ketté fordítási egységet. Az időzítés érintetlen marad.
3. A **Kontextus és glosszárium** alatt válaszd az **Új adat** vagy a
   **Szerkesztés** gombot. A megszólításnál állítsd be a jelenet első és
   utolsó bejegyzését, a döntést, az eredetet és a forrást. Az ismeretlen
   beszélőt vagy címzettet hagyd üresen. A bizonyíték sorszáma a listában
   megjelenő pozíció. A **Kérdések** alatt a következtetések is megjelennek.
4. Mentés után az érintett sorokra kattinthatsz. A keresés tovább szűkítheti
   a listát. A **Célzott újrafordítás előkészítése** a látható sorok teljes
   fordítási egységeit teszi egy csomagba. Egyetlen sornál a kijelölés melletti
   **Célzott újrafordítás** gombbal indulhatsz.
5. A **Javaslatok** alatt látható csomagot egy külső agent veszi át a közös
   eszközzel. Add meg neki a munkatér elérési útját és a csomagazonosítót.
   Az előkészítés önmagában nem indít nyelvi modellt. A felület mutatja a beérkező
   eredményt a forrás és a jelenlegi szöveg mellett.
6. Az elfogadás az egész egységet átnézett, védett szövegként menti. Védett
   szöveg cseréjéhez külön megerősítés kell. Az elutasítás meghagyja a jelenlegi
   szöveget és a fennálló ellenőrzési igényt. Elavult javaslatot csak elvetni lehet.
   A **Problémák** alatt közvetlenül is javíthatsz.

A név, becenév és kifejezés más forrásalakjait és elfogadott magyar alakjait
soronként add meg. A második részlet projektjében a **Sorozatszótár átvétele**
átmásolja a kiválasztott azonos nyelvpárú projekt sorozatszintű szótárából az
új tételeket. Az átvétel egyszeri. A kapcsolatokat és a jelenetszintű döntéseket
külön kezeli a két projekt. A **Kérdések** jelzi, ha egy lefordított egységben
az elfogadott alakok egyikét sem találja. Ilyenkor ellenőrizd a ragozást.
A helyes változatot felveheted az alakok közé, vagy kézzel átnézheted az egységet.

## Mit jelent a Cody név?

Az agent munkajelzésben küldi az `agent_label` címkét, mentéseknél az `actor`
mezőt. A felület ezt a projektben rögzített nevet mutatja. A címke önmagában
nem hitelesített személyazonosság; más jogosult helyi kliens is küldhet címkét.

A hozzáférés ettől külön működik: a helyi API saját generált privát tokent
használ, a böngésző pedig egyszer használható indítási hivatkozásból kap helyi
session-cookie-t. Ez nem fordítóprovider API-kulcsa, és nem Codex/SuperGrok OAuth.
A privát runtime-fájlokat ne másoljuk promptba vagy forráskezelőbe.

## Agentmunka, ellenőrzés és letöltés

Az agent munkafázisa és a fordítás exportálhatósága külön állapot. Az agent
befejezheti a fordítást úgy, hogy néhány forráshelyet vagy célszöveget még
ellenőrizendőnek jelöl. Az „agent végzett” ezért nem jelent automatikusan
letölthető végleges SRT-t.

A fordítás státuszkártyája mutatja az átnézett/összes bejegyzést, az elmaradt
vagy ellenőrizendő sorokat és a hozzájuk vezető műveletet. Befejezetlen munka
is letölthető **munkaváltozatként**, megerősítés után. A `.draft.srt` a videóban
is jelöli a függő helyeket: `[ELLENŐRIZENDŐ]`, `[ELAVULT FORDÍTÁS]`, illetve
hiányzó célnál `[NINCS FORDÍTÁS]` és a forrásszöveg. Külön letölthető az
időbélyeges ellenőrzési lista. A letöltés az adott mentett revízió pillanatképe,
nem jelöli átnézettnek a szöveget; a szerkezeti/időhorgony-ellenőrzés továbbra is fut.

A végleges célnyelvi export minden bejegyzéshez aktuális, átnézett fordítást és
sikeres szerkezeti ellenőrzést igényel. A forrás is külön letölthető.

Kézi javításnál az **Átnézett fordítás** jelölést a szöveg/idő szerkesztése után
állítsd be, ha ellenőrizted az eredményt. A forrás vagy időzítés javítása
felülvizsgálandóvá teszi a korábbi fordítást. A kézi cél alapból védett.

A karakter/másodperc jelzés olvashatósági segítség, nem általános minőségi
garancia. A szöveg tömöríthető, vagy az időzítés kifejezetten javítható;
sortörés nem mozgathatja el az időhorgonyokat.

A részben megírt fordítást is el lehet menteni az **Átnézett fordítás** jelölés
nélkül; ilyenkor tartós munkaváltozatként marad meg. Az átnézettség nem mentési feltétel.

## Mi marad meg bezárás vagy frissítés után?

- A sikeresen **mentett** kontextus, javaslat, forrás, fordítás, időzítés, védelem, előzmény és
  munkajelzés tartós, ugyanazon munkatérből újranyitható.
- A még **nem mentett** szerkesztés a nyitott lap memóriájában él. Az alkalmazás
  távozás előtt figyelmeztet; frissítés előtt mentsd vagy vesd el a javításokat.
- Ha egy mentés eredménye hálózati hiba miatt ismeretlen, a lap megőrzi a pontos
  kérésazonosítót. Nyugtával ellenőrizhető vagy azonos kérésként újraküldhető;
  új azonosítóval megismételni nem szükséges.
- A böngészőlap bezárása nem töröl projektet. A felület **Bezárás** gombja a
  helyi kiszolgálót állítja le; a munkatér akkor is megmarad.

A teljes munkafolyamat és műveleti határok az
[agentes eszközleírásban](agent-tool-workflow.md) találhatók.
