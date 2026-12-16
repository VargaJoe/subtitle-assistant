# Feliratműhely — felügyelt szerkesztés és kontextus

Első alkalommal kövesd a [Felhőposta gyakorlati útmutatót](gui-tutorial.hu.md).
A mellékelt SRT-vel és a helyi demóval a teljes folyamatot kipróbálhatod.

Az M8 szerkesztője és a külső agent ugyanazokat a mentett adatokat látja
az 1.6-os helyi API-n keresztül. Kézzel azonnal szerkeszthetsz. Automatikus
fordításhoz a munkatérhez hozzáférő agentet külön kell felkérned.

A [helyi videó útmutatója](video-context.hu.md) bemutatja az eltolás beállítását,
a sor vagy jelenet szerinti képkérést, a rövid visszajátszást és a bizonyíték
mentését. Próbáld ki a `.\Start-SubtitleAssistant.cmd --video-demo` paranccsal.

## Megnyitás és munkatér

A kicsomagolt projektet írható mappába tedd. Python 3.10 vagy újabb és
egy böngésző szükséges. Windows alatt kattints duplán a
[Start-SubtitleAssistant.cmd](../Start-SubtitleAssistant.cmd) fájlra.
PowerShellben a projekt gyökérmappájából is indíthatod.

```powershell
.\Start-SubtitleAssistant.cmd
```

Linuxon és macOS-en ugyanitt a `python3 -S -m subtitle_translator.tool gui`
parancsot használd. A kiszolgáló a saját gépeden fut, és az alapértelmezett
böngésződben nyitja meg a Feliratműhelyt. A Windows-indító ablaka bezárulhat.

Az alapmunkatér `.local/subtitle-assistant`. Új próbához válassz új mappát.

```powershell
.\Start-SubtitleAssistant.cmd --workspace ".local\context-sandbox"
```

A munkatér útvonala az oldalsáv alján látszik. A mentéseket a munkatér
`workspace.sqlite3` adatbázisa őrzi. Másik munkatérhez másik projektlista
tartozik. A program mappájának törlése előtt gondoskodj a munkatér mentéséről.

### Ha nem nyílik meg a szerkesztő

- **A Windows nem találja a Pythont.** Az indító először a `py -3`, majd
  a `python` parancsot próbálja. Ellenőrizd a verziót a `py -3 --version` vagy
  a `python --version` paranccsal. Telepítés után új terminált nyiss.
- **A böngésző üres vagy belépést kér.** Állíts be alapértelmezett böngészőt,
  majd futtasd újra az indítót. A könyvjelzőből hiányozhat az egyszeri
  belépés. Az indító ugyanahhoz a futó munkatérhez új belépést kér.
- **A kiszolgáló nem indul.** Ellenőrizd a mappa írhatóságát és a munkatér
  `gui-api.stderr.log` fájlját. Ha elérhető a Python, a projekt gyökeréből
  a `python -S -m subtitle_translator.tool doctor --json` paranccsal kérhetsz
  állapotjelentést. Másik munkatérnél add meg a `--workspace` kapcsolót is.

### Saját vagy korábbi projektek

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

## Hogyan adjam át a munkát az agentnek?

Az agentnek el kell érnie a projekt fájljait és a kiválasztott munkateret.
A **Keresés és ellenőrzés** nézetben nyisd meg a **Futás és letöltések**
lapot, ellenőrizd a kijelölést, és indítsd el a futást a kijelöléssel vagy a
meglévő sorral. Ha külön lektort szeretnél, indítás előtt jelöld be a
**Független lektorálás a letöltés előtt** lehetőséget.

Az alábbi mintában az útvonalat cseréld a sajátodra, és pontosítsd a nyelvpárt.
A munkatérben lévő belépési fájlokat és a böngészőcímet tartsd meg magadnak.

> A Subtitle Assistantban a „D:\Feliratok\Évad” munkatér már elindított
> futását folytasd az alkalmazás saját eszközével. Ellenőrizd a kijelölést,
> készítsd el a közös kontextust és a jeleneteket, majd fordítsd a részeket
> sorrendben angolról magyarra. Őrizd meg az időzítést és a védett javításokat.
> Ha kértem lektorálást, külön agent ellenőrizze a teljes fordítást.
> Ellenőrizd a kész SRT-ket és a ZIP-et, és jelezd, ha bármi nyitva maradt.

A **Várakozik** állapotnál ellenőrizd, hogy az agent ugyanazzal a munkatérrel
dolgozik-e. Megszakításkor a meglévő futást folytasd. A [műveleti útmutató](workflow-m4.md)
leírja az állapot lekérdezését és a korábban mentett munka ellenőrzését.

## Független lektorálás és letöltés

1. Már elindított fordításnál válaszd ki ugyanazokat a feliratokat azonos
   sorrendben. A **Független lektorálás kérése** a teljes futásra érvényes.
2. A lektor összeveti a forrást a fordítással. A **Lektori javítások**
   alatt a régi és az új szöveget, az időpontot és az indokot is látod.
   A védett kézi javítások megmaradnak. A végleges letöltéshez a lektornak
   az aktuális változatot végig kell ellenőriznie.
3. A **Futás és letöltések** lapon ellenőrizd a kész fájlok számát, majd
   válaszd a **ZIP készítése és letöltése** vagy a **ZIP letöltése** gombot.
   A jelentéseket külön töltsd le. Egy későbbi javítás után az érintett
   feliratot újra kell ellenőrizni, és friss ZIP kell.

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

## Mit jelent az agent neve?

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
