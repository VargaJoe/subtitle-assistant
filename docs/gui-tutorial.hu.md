# Felhőposta – az első közös fordításod egy agenttel

Egy csomagot kell eljuttatni a Holdra, de hiányzik a cím, és mindjárt indul
az utolsó felhő. A feladatod, hogy a nyolc bejegyzésből álló angol feliratból
magyar SRT-t készíts. Útközben kijavítasz egy elírást, kipróbálsz egy
félkész változatot, és eldöntöd, hogyan szólítsák magyarul Pipet.

A gyakorlathoz a projekt letöltött példánya, Python 3.10 vagy újabb
és egy böngésző kell.
A [helyi demó](../examples/cloud-mail/demo.py) játssza az agent szerepét.
Előre megírt fordításokat küld a Feliratműhelynek. A mentés, a szerkesztés
és a letöltés ugyanúgy működik, mint valódi fordításkor. Videó, AI-előfizetés,
API-kulcs és külön telepítendő Python-csomag nélkül is végigérsz.

## 1. Indítsd el a demót és nyisd meg a feliratot

A projekt gyökérmappájában Windows alatt nyiss egy PowerShell-ablakot,
és futtasd ezt a parancsot.

```powershell
.\Start-SubtitleAssistant.cmd --demo
```

Linuxon és macOS-en a `python3 -S examples/cloud-mail/demo.py` parancsot
használd. A sima dupla kattintás a saját szerkesztődet nyitja meg.

Hagyd nyitva a terminált a böngésző mellett. A demó minden indításkor új,
külön munkateret hoz létre. **Öt alkalommal kér majd Entert a terminálban.**
A következő lépésig mindig megvár, nyugodtan nézelődhetsz.

1. A megnyíló Feliratműhelyben kattints a **Felirat megnyitása** gombra.
2. A **Forrásfelirat** mezőben válaszd ki az
   [examples/cloud-mail/cloud-mail.en.srt](../examples/cloud-mail/cloud-mail.en.srt)
   fájlt. A terminálban a teljes elérési utat is megtalálod. Hagyd érintetlenül
   a fájlt, a benne lévő elírást később a szerkesztőben javítjuk.
3. A **Projekt neve** legyen `Felhőposta`. A forrásnyelv `en`, a célnyelv
   `hu`, a karakterkódolás **UTF-8 / automatikus**.
4. Kattints a **Projekt létrehozása** gombra. A számláló **0 / 8**.

**Terminál · 1. Enter** – Megérkezik az első három magyar szöveg.
A böngészőben a **Felhőposta · demó** mellett a **Dolgozik** állapotot látod,
a számláló **3 / 8**.

## 2. Állítsd meg a munkát

Kattints egyszer a **Szünet kérése** gombra. A **Szünet kérve** jelzés azt
jelenti, hogy a kérésed megérkezett az alkalmazáshoz.

**Terminál · 2. Enter** – A demó visszaigazolja a kérést. Várd meg a
**Szünetel** állapotot. A következő négy lépés alatt hagyd így.

> Ha hosszabban nézelődtél, már itt láthatsz **Elavult munkajelzés**
> feliratot. A **Szünet kérése** ilyenkor is működik. Kattints rá egyszer,
> majd a terminálban nyomj Entert a visszaigazoláshoz.

## 3. Írd át a magyar szöveget és védd meg a javítást

1. A 2. bejegyzésben kattints a **Csomag a Holdnak?** szövegre.
   A sorszámra kattintva csak kijelölöd a bejegyzést. A szöveget
   **a lista alatti szerkesztőben**, a jobb oldali **Fordítás** mezőben írhatod át.
2. Írd be, hogy `Küldemény a Holdnak?`
3. A **Kézi javítás védelme** maradjon bekapcsolva.
   Az **Átnézett fordítás** négyzetet egyelőre hagyd üresen.

![A második bejegyzés mentés előtt. A magyar mezőben már a Küldemény szó áll, csak a kézi védelem van bejelölve.](images/cloud-mail-editor.png)

Kattints a **Javítás mentése** gombra, vagy nyomj **Ctrl+Entert**.
A **Mentve** visszajelzés után a bejegyzésnél az **Ellenőrizendő** és
a **Kézi védelem** jelzést is látod.

**Miért lett 2 / 8?** A számláló a végleges exporthoz kész bejegyzéseket
mutatja. A javításod megmaradt, és a védelem megakadályozza, hogy az agent
felülírja. A jóváhagyásról külön dönthetsz.

## 4. Tölts le egy félkész változatot

Kattints a **Munkaváltozat letöltése ↓** gombra. A megerősítésben
**6 függő bejegyzést** látsz, ebből **5 fordítás nélkül**.
Válaszd a **DRAFT letöltése** gombot, majd az **Ellenőrzési lista letöltése**
lehetőséget is.

Nyisd meg a letöltött SRT-t egy szövegszerkesztőben.

| Bejegyzés | Mit találsz a munkaváltozatban? |
| --- | --- |
| 1. és 3. | A magyar fordítást külön jelzés nélkül. |
| 2. | Az `[ELLENŐRIZENDŐ]` jelzést és a saját magyar szövegedet. |
| 4–8. | A `[NINCS FORDÍTÁS]` jelzést és az angol szöveget az eredeti időzítéssel. |

A külön letöltött szövegfájlban megtalálod a hat függő bejegyzést.
A letöltés után a számláló továbbra is **2 / 8**.

## 5. Frissítsd az oldalt és hagyd jóvá a javítást

Miután minden javítást mentettél, frissítsd a böngészőt **F5**-tel.
A projekt, a szünet és a 2. bejegyzésben a **Küldemény a Holdnak?**
szöveg visszatér.

Kattints újra a 2. magyar szövegre. Jelöld be az **Átnézett fordítás**
négyzetet is, és ments. Az **Átnézve** és a **Kézi védelem** jelzés
együtt marad látható. A számláló ismét **3 / 8**.

## 6. Javítsd ki az angol szöveget és az időzítést

1. Kattints a 3. bejegyzés **angol** szövegére. A bal oldali
   **Forrásszöveg** mezőben javítsd az `adress` szót `address` alakra.
   A teljes mondat `There's no address on the label.` legyen.
   A magyar szöveget és a jelölőket hagyd érintetlenül, majd ments.
   Az új forrás miatt a fordítás ismét ellenőrzésre vár. A számláló **2 / 8**.
2. Jelöld ki az **1.** bejegyzést. Csak a **Vége** mezőt írd át
   `00:00:02,500` értékről `00:00:02,800` értékre, majd ments.
   A csengetés így 0,3 másodperccel tovább látszik, és még a következő
   felirat előtt eltűnik. A számláló **1 / 8**.

Az **Előzmények** alatt megnézheted, mi változott. A gyakorlathoz tartsd meg
az új időzítést.

## 7. Folytasd a fordítást és figyeld az életjelet

Kattints a **Folytatás** gombra. A **Várakozik** állapotban a felület az
agent következő jelentkezésére vár.

**Terminál · 3. Enter** – A demó újra jelentkezik, majd szándékosan elhallgat.
Várj körülbelül 12–15 másodpercet. Az **Elavult munkajelzés** azt jelzi, hogy
egy ideje nincs friss hír az agenttől. A mentett bejegyzések továbbra is megvannak.

**Terminál · 4. Enter** – Megérkeznek a hátralévő fordítások.
A számláló **8 / 8**. A 2. bejegyzésben megmaradt a saját szöveged.
A 4. és az 5. bejegyzést olvasd össze.

> Ha lekéssük az utolsó felhőt,\
> hajnalig várhatunk.

Egy mondat, két külön időzítés. A fordítás összefügg, és mindkét rész
a saját időpontjában jelenik meg.

## 8. Adj magyar nevet Pipnek

A 6. bejegyzésben még Pip szerepel. Tegyük fel, hogy a magyar változatban
Pöttynek fogják hívni. Rögzítsd ezt a döntést az egész filmre.

Nyisd meg a **Kontextus és glosszárium** lapot, majd kattints a **＋ Új adat**
gombra. A következő mezőket töltsd ki, a többit hagyd változatlanul.

| Mező | Érték |
| --- | --- |
| Típus | Névhasználat |
| Hatókör | Film |
| Forrásalak | `Pip` |
| Kötött célnyelvi alak | `Pötty` |
| Állítás eredete | Emberi döntés |
| Forráshivatkozás | `Felhőposta névjegyzék` |

Kattints a **Kontextus mentése** gombra. **A változtatás hatása** ablakban
ellenőrizd, hogy egy jelzés és egy egység érintett. Kattints a
**Módosítás mentése** gombra. A találatok között csak a
6. bejegyzés érintett (**1 / 1**). A fordítás készültsége **7 / 8**.
Válaszd a **Célzott újrafordítás előkészítése** gombot.
A **Javaslatok** lapon megjelenik az előkészített csomag.

**Terminál · 5. Enter** – A demó elküldi a javaslatot, majd befejezi a munkát.
A böngészőben egymás mellett olvashatod az eddigi és a javasolt fordítást.

![A hatodik bejegyzés összehasonlítása. A javaslat Pip helyett Pöttyöt használ, az elfogadásról te döntesz.](images/cloud-mail-proposal.png)

Kattints a **Javaslat elfogadása** gombra. Most kerül be a feliratba
a `Pötty, eléred a csengőt?` szöveg. A számláló ismét **8 / 8**.

## 9. Ellenőrizd a kész feliratot

Kattints a **Fordítás letöltése ↓**, majd a **Forrás letöltése** gombra.
Nyisd meg a két fájlt, és ellenőrizd, hogy minden javítás a helyére került-e.

- Mindkét fájl nyolc bejegyzésből áll. Az első vége `00:00:02,800`.
- A magyar változatban a 2. bejegyzésben **Küldemény**, a 6.-ban **Pötty**
  szerepel. A munkaváltozat figyelmeztetései eltűntek.
- A 4. és az 5. időzítés külön maradt. A 8. bejegyzésben megvannak
  a dőlt betűt jelölő `<i>` és `</i>` címkék.
- A letöltött angol változatban már `address` szerepel. A mellékelt
  mintafájlban megmaradt az eredeti `adress` és az eredeti időzítés.

## Bezárás és újranyitás

A **Bezárás** gombbal leállíthatod a gyakorláshoz indított helyi szolgáltatást.
A mentett projekt a terminál első sorában kiírt munkatérben marad.
Ha később visszanéznéd, Windows alatt a projekt gyökeréből indítsd el az
alábbi parancsot, az idézőjelek közé a saját munkatered teljes útvonalát írva.

```powershell
.\Start-SubtitleAssistant.cmd --workspace "a terminálban kiírt munkatér"
```

Ez a szerkesztőt nyitja meg a mentett adatokkal. Ha elölről gyakorolnál,
futtasd újra az első parancsot. A demó új munkatérben indul.

**Saját tempóban is kipróbálnád?** A [szerkesztőben](gui-preview.md)
a mintafájlt önállóan is megnyithatod és kézzel fordíthatod. A szünethez,
az életjelhez és az automatikusan érkező javaslathoz a demó vagy egy
[csatlakozó agent](agent-tool-workflow.md) szükséges.
