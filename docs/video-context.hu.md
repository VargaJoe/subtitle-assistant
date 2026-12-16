# Helyi videó és képi bizonyíték

[Angol CLI- és API-példák](video-context.md) · [A szerkesztő használata](gui-preview.md) · [Az előző évadpróba](m41-acceptance.hu.md)

A videó segíthet eldönteni, mit jelent egy többértelmű mondat. A kép félre is vezethet, például ha a jelenet közepén már más látszik, mint az első mondat alatt. Az összevetésben külön marad a kép nélküli válasz, a látvány, a következtetés és az értékelés.

## Kipróbálás saját film nélkül

A videóhoz az FFmpeg és az FFprobe programnak elérhetőnek kell lennie a PATH-on. JPEG-kódolást, a rövid részlethez libvpx és libopus támogatást tartalmazó kiadást használj. A szöveges szerkesztéshez egyik sem kell. A korábbi kiszolgálót előbb állítsd le a **Bezárás** gombbal.

```powershell
.\Start-SubtitleAssistant.cmd --video-demo
```

Linuxon és macOS-en futtasd a `python3 -S examples/video_demo.py` parancsot. A demó minden indításkor külön munkateret hoz létre a `.local/video-demo` alatt egy helyben előállított MKV-videóval és három angol felirattal. A szöveges Felhőposta demó továbbra is a `--demo` kapcsolóval indítható.

1. Az első sorban az „It's a square.” mondatot látod. Nyisd meg a **Videó** panelt. Írd be a kérdést és az első válaszodat, mielőtt megnéznéd a képet. Négyzet vagy városi tér?
2. Kattints a **Képkocka** gombra. A mentett sor közepe 1500 ms. A demó +1000 ms-os eltolása miatt a program 2500 ms-nál keres képet. Az **Eredet és azonosítók** alatt ellenőrizd a tényleges kép időbélyegét is.
3. Írd le, amit látsz. A sötétkék háttér előtt sárga négyzet jelenik meg. A válasz lehet „Ez egy négyzet.” Válaszd a **Segített** eredményt, majd az **Összevetés mentése** gombot. A **Kontextus és glosszárium** alatt visszanyithatod a bizonyítékot. A fordítást külön szerkesztheted.
4. A második sornál azt vizsgáld, hogy ki beszél. Ha a kép nem ad rá választ, válaszd a **Nem dönthető el** értéket. A harmadik sorban a szöveg önmagában is megnevezi a színt. A **Felesleges volt** és a **Félrevezetett** eredményt is külön számoljuk.

Csak a **Segített** értékelésnél kerül a látható tény a fordítóhoz. A válasz és a minősítés az összevetésben marad. A beszélő és a címzett ismeretlen, egy látható arc önmagában nem igazolja egyiküket sem. A mentés nem írja át a felirat szövegét vagy időzítését. A már lefordított érintett egységek új ellenőrzést igényelhetnek. A kézi védelem megmarad.

## Saját videó hozzárendelése

```powershell
.\Start-SubtitleAssistant.cmd --allowed-root "D:\Media\Aktuális rész"
```

Az engedélyezett mappa a helyi API fájlműveleteire is vonatkozik. A lehető legszűkebb mappát válaszd. Új gyökérhez állítsd le a korábbi kiszolgálót, majd indítsd újra. A feliratprojektben nyisd meg a **Videó** panelt, add meg a kijelzett mappán belüli fájlnevet vagy teljes útvonalat, majd kattints a **Hozzárendelés** gombra. Csak megbízható helyi videót használj. Az első megnyitásnál a program végigolvassa a filmet az azonosításhoz. Nagy fájlnál ez időbe telhet.

- A pozitív eltolás későbbi, a negatív korábbi képet keres. Ha csak az eltolás változik, hagyd üresen a fájlmezőt. A videó határán túl a program hibát jelez. Ellenőrizd a rész elejét és végét is. Eltérő vágást egyetlen eltolás nem feltétlenül javít ki.
- A **Videó a sornál** a mentett sor közepére ugrik. A **Rövid részlet** a sor elejétől legfeljebb nyolc másodpercet játszik vissza WebM formátumban, elérhető hangsávval. A **Jelenet** a mentett, aktuális jelenet közepét mutatja. A megfigyelés ekkor az egész jelenetre vonatkozik.
- A **Feliratidő** mezőben például `00:00:02,900` alakban kereshetsz. Két sor között és átfedésben nézelődni lehet. Mentéshez válassz egy konkrét sort vagy jelenetet. Vágásnál ellenőrizd mindkét oldalt.
- Videócsere, leválasztás vagy eltoláskorrekció után a korábbi képi állításokat újra ellenőrizni kell. Az érintett forrás, időzítés vagy jelenet változása is felülvizsgálatot jelez. A régi megfigyelést eltávolíthatod a kontextusból, az újhoz kérj új képet. Frissítsd az előkészített fordítási csomagot.

## Adatvédelem és visszakeresés

A feliratprojekt a videóra hivatkozik. A film az eredeti helyén marad. A képkockákat, útvonalakat és a kérések naplóját tartalmazó munkateret tartsd helyben. A leválasztás nem törli a gyorsítótárat vagy az összevetéseket. A leállított kiszolgáló mellett a munkatér `video/frames` és `video/queries` mappája együtt üríthető, ha már nincs szükség a képekre. A külön exportált JPEG-eket ez nem érinti.

Az SQLite-mentésben megmaradnak a szöveges összevetések és az azonosítók. A videó, az útvonalhivatkozások és a képfájlok külön maradnak. Visszaállítás után rendeld hozzá ugyanazt a filmet, majd kérd újra az eredeti időpontot vagy jelenetet. Az eltérő kép új azonosítót kap. A képet csak engedélyezett, képfogadásra alkalmas agentnek add át. A GUI nem küld képet modellnek. Az önálló, helyi Ollama-próba külön [CLI-művelet](video-context.md#image-receivers-and-privacy).

## M8 műszaki próba · 2026. december 16.

| Vizsgálat | Eredmény |
| --- | --- |
| FFmpeg 7.1.1, szintetikus MP4 és MKV | 25 kép/mp mellett 1999 ms-nál az 1960 ms-os piros kép, 2000 ms-nál a kék kép érkezett. Az utolsó képet és a tartományhibát is vizsgáltuk. |
| Külső agent | Az alkalmazás által exportált JPEG-en felismerhető volt a kék kép, majd a sárga négyzet. |
| Helyi Ollama, qwen3.5:2b | Három színpróbából három helyes. Azonos kérdésnél kép nélkül ismeretlen, képpel kék. A „square” jelentése kép nélkül ismeretlen, képpel geometriai négyzet. |
| Helyi llama3.2:latest | Nem jelzett képfogadást. A program nem adott át képet. |
| Kijelölt esetek a szintetikus regresszióban | Egy segítő színazonosítás, egy félrevezető jelenetközép, egy felesleges színmegerősítés és egy eldönthetetlen beszélő. Előre meghatározott tesztesetek, ebből nem számolható modellpontosság. |
| Fordítás és export | A négyzetes képi megfigyelés bekerült a fordítási csomagba. Három magyar sor, változatlan időzítés, érvényes célexport, bájtra azonos eredeti. |
| Chromium | MKV-ból készült WebM lejátszása némítva, időeltolás ellenőrzése a megjelenített kép színével, védett javítás, újratöltés és előzmények. |

A valós videó, a hallható hang, a hosszú felvétel időillesztése és a nyelvi haszon még külön átvételt igényel. A [Fire Country S03 lektorálási eredménye](m41-acceptance.hu.md) továbbra is szöveges mérés. A pilot nem érintette a személyes évadot, és nem adott automatikus videós jóváhagyást a ZIP-nek.
