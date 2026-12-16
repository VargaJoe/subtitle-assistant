# Projektkönyvtár, filmgyűjtemények és évadok

Indítsd el a [Feliratműhelyt](gui-preview.md). A bal oldali **Projektek** mellett a **＋** gombbal hozhatsz létre csoportot. Az egyes sorok végén a **…** gomb nyitja meg a szerkesztőt. Egy már felvett felirat is áthelyezhető. Az eredeti fájl, az időzítés, a kézi javítások és az előzmények a felirathoz tartoznak.

## Egy évad megnyitása

1. Hozz létre egy **Sorozat** típusú projektet. A **… → ＋ Évad vagy epizód** menüben adj hozzá egy évadot. Évad nélküli sorozatba közvetlenül is felvehetsz epizódokat.
2. Az évad **… → Felirat megnyitása** menüjében jelöld ki együtt az SRT-ket. Az előnézetben nézd át a címet, a besorolást és az epizódszámot. A nyilakkal változtathatsz a sorrenden. A feliratok közös nyelvpárral és kódolással kerülnek be. Másik nyelvhez vagy kódoláshoz külön megnyitás használható.
3. Ellenőrizd a kiválasztott célhelyet. Sorozat vagy évad alatt fájlonként új epizód készül. Ha egy konkrét epizódot választasz, a fájlokat az adott rész külön feliratváltozataiként kezeli a program.
4. A sorozat vagy az évad **… → ＋ Új szabály** gombjával add meg például egy visszatérő szereplő becenevét. A szabály a később felvett részekre is érvényes.
5. Az évad **… → Fordítási sor** menüjében ellenőrizd a kijelölt feliratokat, majd indítsd el a sort. A sorrend az indításkor rögzül. A közben átállított listasorrend a következő kijelölésre vonatkozik.

Az import fájlonként ment. Megszakításkor ellenőrizd a listát és az utolsó fájl helyét, mielőtt a hiányzókat újra kiválasztod. Ha egy felirat már megvan, a **Besorolás** mezővel helyezd át.

## Filmek és változatok

Egyetlen felirat önállóan is használható. A **Gyűjtemény** típus alá több film és sorozat kerülhet. A Jesse Stone- vagy az Alien-filmekhez elég egy gyűjtemény és filmenként egy cím. A gyűjteménybe egyszerre felvett fájlok külön filmek lesznek. A **Hely a listában** mezővel megadhatod a kívánt sorrendet.

Ugyanannak a filmnek a mozis és bővített változatához válaszd ki célként a meglévő **Filmet**. Mindkét felirat használhatja a film közös kontextusát, de a fordításuk, időzítésük és exportjuk külön marad. Egy felirat egy helyre sorolható be. Egy már megkezdett fordítást, javaslatot vagy helyi kontextust tartalmazó felirat nyelvpárja védett. Más célnyelvhez nyiss külön változatot.

## Mikor melyik döntés érvényes?

Az azonos nyelvpárú szabályok közül az azonos típusú és kulcsú döntéseknél a felirathoz legközelebbi az elsődleges. A név, becenév és kifejezés közös szótári kulcsot használ. A felirat helyi döntése felülírhatja az örököltet, a jelenet kivétele csak a kijelölt tartományban érvényes. Például egy évad elején még magázódó szereplők későbbi tegeződését a váltás utáni jelenettől rögzítsd.

A **Kontextus és glosszárium** megmutatja a közös adat forrását. A **Helyi kivétel** egy szűkebb döntést hoz létre. A **Közössé tétel** megerősítést kér a cél kiválasztása után. A kiinduló helyi döntés megmarad, a helyi sorszámok és bizonyítékok kimaradnak a közös példányból. A régebbi **Sorozatszótár átvétele** továbbra is egyszeri másolás.

Közös módosításkor a program újraértékeli az érintett fordítási egységeket. A mentett célszöveget megőrzi. Az ellenőrzésre váró helyeket a szerkesztőben lehet áttekinteni. Elavult csomag helyett frisset kell előkészíteni.

## Fordítási sor és megszakítás

A munkatérben egyszerre egy sor használható. A fordítást a csatlakozó külső agent végzi. A **Sor indítása** rögzíti a sorrendet, és az első befejezetlen feliratot jelöli ki. Az agentet külön kell felkérni. A következő rész akkor kerül sorra, amikor az előző összes bejegyzése aktuális és átnézett. A szünet, a hiba és a mentett fordítások az alkalmazás újraindítása után is látszanak.

- A **Sor szüneteltetése** megakadályozza a sorhoz tartozó csomag előkészítését és beküldését. A már előkészített csomag folytatható.
- Ha a sor ellenőrzésre vár, nyisd meg az aktuális feliratot. Oldd fel a kérdéses helyeket kézi javítással vagy célzott javaslatokkal. A külön leállított felirat munkáját a saját vezérlőivel indíthatod újra.
- A **Sor leállítása** feloldja a sorrendi korlátozást. A külső agent munkáját és a felirat saját munkamenetét külön tudod leállítani.

## Lektorálás és közös letöltés

A fordítási sor a sorrendet kezeli. A teljes futás emellett az elemzést,
a fordítást, a választható független lektorálást és az aktuális letöltéseket
is követi. A **Keresés és ellenőrzés** nézet **Futás és letöltések** lapján
a meglévő sorral is indíthatsz futást. A [részletes útmutató](gui-preview.md#független-lektorálás-és-letöltés)
megmutatja, mikor kérhetsz második olvasatot, és hogyan készül a közös ZIP.

## Törlés és felbontás

A **Lomtárba helyezés** elrejti a kiválasztott elemet és a tartalmát. A **Lomtár → Visszaállítás** visszahozza a csoportot. Egyenként korábban törölt feliratok külön állíthatók vissza. Aktív sorban szereplő felirat törlése előtt állítsd le a sort.

A **Csoport felbontása** a feliratokat önállóvá teszi, a kiürített csoportot a lomtárba helyezi. A csoport visszaállítása után a feliratokat újra be kell sorolni. A közös szabályok leválása ellenőrzési igényt okozhat. Az eredeti SRT-k és a már elkészített exportok mindkét műveletnél megmaradnak.

## Használat CLI-ből vagy a helyi API-ból

A [v1.5 szerződés](tool-v1-contract.md) leírja a frissítést és a nyugtákat. Ugyanazt az abszolút munkatérútvonalat használd, mint a felületen. Az alábbi példa új, külön próbamunkateret hoz létre, és elmenti az első kérés pontos tartalmát.

```powershell
$work = Join-Path (Get-Location) (".local/library-demo-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work
$library = python -S -m subtitle_translator.tool library get --workspace $work --json | ConvertFrom-Json
$request = Join-Path $work "series.json"
@{
    request_id = [guid]::NewGuid().ToString()
    expected_revision = $library.data.revision
    action = "create"
    kind = "series"
    name = "Kikötő (demó)"
} | ConvertTo-Json | Set-Content -LiteralPath $request -Encoding utf8
python -S -m subtitle_translator.tool library edit --workspace $work --request $request --json
python -S -m subtitle_translator.tool library get --workspace $work --json
```

Minden további módosításhoz külön mentett kérés és friss könyvtárrevízió tartozik. A sor indításakor az `action` értéke `queue`, a `project_ids` a kijelölt feliratok azonosítóit tartalmazza a kívánt sorrendben. A `library.get` válaszában a `queue.current_project_id` jelöli a következő feliratot. A teljes évad vagy gyűjtemény feldolgozásához az [agentes munkafolyamat](workflow-m4.md) szerint indítsd el vagy folytasd a futást. A `workflow.status` mutatja a következő lépést, a `workflow.verify` ellenőrzi a kész csomagot.
